"""Tests for the user interface. They run the app without a browser and without a language model."""

import json
from pathlib import Path

import pymupdf
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from audit_intelligence import ollama_client
from audit_intelligence.ollama_client import ModelError

APP = str(Path(__file__).parent.parent / "app.py")


@pytest.fixture
def app(tmp_path, monkeypatch):
    """The app with one saved report and a model that is ready to answer."""
    st.cache_data.clear()
    folder = tmp_path / "data" / "reports"
    folder.mkdir(parents=True)
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 60), "Sammanfattning", fontsize=18)
    page.insert_text((60, 120), "Riksrevisionen bedömer att it-kostnaden är 40 miljarder kronor.", fontsize=11)
    page = document.new_page()
    page.insert_text((60, 60), "1 Bakgrund", fontsize=18)
    page.insert_text((60, 120), "Riksrevisionen bedömer att *underlaget* i bakgrunden är gott.", fontsize=11)
    document.set_metadata({"title": "Testrapport"})
    document.save(folder / "report.pdf")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ollama_client, "list_models", lambda: ["llama3.2:3b", "qwen3:4b"])
    return AppTest.from_file(APP, default_timeout=30)


def reply(text):
    return lambda *_: json.dumps({"svar": [{"källor": [1], "påstående": text}]})


def ask(app, question):
    app.text_input[1].input(question)
    return next(button for button in app.button if button.label == "Fråga").click().run()


def shown_text(app):
    return " ".join(element.value for element in [*app.markdown, *app.info, *app.error]).replace("\\", "")


def test_report_is_shown_with_counts(app):
    app.run()
    assert not app.exception
    assert app.title[0].value == "Testrapport"
    assert {metric.label: metric.value for metric in app.metric} == {
        "Sidor": "2",
        "Rekommendationer": "0",
        "Slutsatser": "1",
        "Problem": "0",
        "Risker": "0",
        "Belopp": "1",
    }


def test_other_chapters_are_shown_on_request_without_changing_the_text(app):
    app.run()
    app.segmented_control[0].set_value("conclusion").run()
    assert "underlaget" not in shown_text(app)
    app.toggle[0].set_value(True).run()
    assert "att *underlaget* i bakgrunden" in shown_text(app)


def test_search_in_findings(app):
    app.run()
    app.segmented_control[0].set_value("conclusion").run()
    app.text_input[0].input("finns inte i texten").run()
    assert "0 fynd" in shown_text(app)


def test_answer_shows_ai_text_and_quote(app, monkeypatch):
    monkeypatch.setattr(ollama_client, "chat", reply("Den är 40 miljarder."))
    app.run()
    assert [box.value for box in app.selectbox if box.label == "Modell"] == ["qwen3:4b"]
    ask(app, "Hur stor är it-kostnaden?")
    assert not app.exception
    text = shown_text(app)
    assert "Den är 40 miljarder." in text
    assert "it-kostnaden är 40 miljarder kronor." in text
    assert app.warning


def test_question_without_support(app, monkeypatch):
    monkeypatch.setattr(ollama_client, "chat", lambda *_: '{"svar": []}')
    app.run()
    ask(app, "Vad blir it-kostnaden 2030?")
    assert "Inget svar med stöd i rapporten" in shown_text(app)


def test_model_error_is_shown_as_a_message(app, monkeypatch):
    def chat(*_):
        raise ModelError("Ollama svarar inte.")

    monkeypatch.setattr(ollama_client, "chat", chat)
    app.run()
    ask(app, "Hur stor är it-kostnaden?")
    assert not app.exception
    assert app.error[0].value == "Ollama svarar inte."


def test_app_explains_what_to_do_without_ollama(app, monkeypatch):
    monkeypatch.setattr(ollama_client, "list_models", lambda: [])
    app.run()
    assert "Starta appen Ollama" in shown_text(app)


def test_app_starts_without_any_report(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = AppTest.from_file(APP, default_timeout=30).run()
    assert not app.exception
    assert "Ladda upp" in app.info[0].value


def test_damaged_report_gives_a_message(app, tmp_path):
    (tmp_path / "data" / "reports" / "report.pdf").write_bytes(b"not a pdf")
    app.run()
    assert not app.exception
    assert "inte en PDF" in app.error[0].value
