"""Tests for search and question answering. The language model is replaced by prepared replies."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pymupdf
import pytest

from audit_intelligence import assistant, ollama_client
from audit_intelligence.assistant import answer_question
from audit_intelligence.ollama_client import ModelError
from audit_intelligence.pdf_reader import read_pdf
from audit_intelligence.search import SearchIndex

COST = "Statens samlade it-kostnader uppgick till 40 miljarder kronor under 2025."
SKILLS = "Många myndigheter har svårt att rekrytera specialister inom säkerhet."
AGREEMENTS = "Ramavtalen används av en stor andel av alla statliga verksamheter."


@pytest.fixture
def report_path(tmp_path):
    document = pymupdf.open()
    for heading, text in [("1 Ekonomi", COST), ("2 Personal", SKILLS), ("3 Avtal", AGREEMENTS)]:
        page = document.new_page()
        page.insert_text((60, 60), heading, fontsize=18)
        page.insert_text((60, 120), text, fontsize=11)
    document.save(tmp_path / "report.pdf")
    return tmp_path / "report.pdf"


@pytest.fixture
def index(report_path):
    return SearchIndex(read_pdf(report_path))


def replying(statements):
    """A stand-in for the model. Each statement is (text, source numbers)."""
    reply = {"svar": [{"källor": sources, "påstående": text} for text, sources in statements]}
    return lambda model, system, prompt, schema: json.dumps(reply)


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Hur stor är kostnaden för it?", COST),
        ("Finns det en specialistbrist?", SKILLS),  # No whole word in common with the text.
        ("Vilka ramavtal finns?", AGREEMENTS),
    ],
)
def test_search_matches_swedish_compounds_and_endings(index, question, expected):
    assert index.search(question)[0].sentences[0].text == expected


def test_search_without_matching_words_is_empty(index):
    assert index.search("Vad är det?") == []


def test_no_match_gives_no_answer_without_asking_the_model(index):
    def chat(*_):
        pytest.fail("The model should not be asked")

    assert answer_question(index, "Vad är det?", chat=chat).statements == ()


def test_quote_and_page_come_from_the_report(index):
    answer = answer_question(index, "Hur stora är it-kostnaderna?", chat=replying([("Det var 40 miljarder.", [1])]))
    (statement,) = answer.statements
    assert statement.text == "Det var 40 miljarder."
    assert statement.sources[0].text == COST
    assert statement.sources[0].pages == (1,)
    assert answer.removed == 0


def test_model_sees_numbered_sentences_and_the_question(index):
    seen = {}

    def chat(model, system, prompt, schema):
        seen["prompt"] = prompt
        return json.dumps({"svar": []})

    answer_question(index, "Hur stora är it-kostnaderna?", chat=chat)
    assert f"[1] {COST}" in seen["prompt"]
    assert "Hur stora är it-kostnaderna?" in seen["prompt"]


@pytest.mark.parametrize(
    "statement",
    [
        ("Det var 60 miljarder.", [1]),  # The number is not in the source.
        ("Det var dyrt.", [99]),  # The source does not exist.
        ("Det var dyrt.", [0]),
        ("Det var dyrt.", []),
        ("  ", [1]),
    ],
)
def test_statement_that_fails_the_check_is_removed(index, statement):
    answer = answer_question(index, "Hur stora är it-kostnaderna?", chat=replying([statement]))
    assert answer.statements == ()
    assert answer.removed == 1


def test_question_that_the_report_does_not_answer(index):
    answer = answer_question(index, "Vad blir it-kostnaderna 2030?", chat=replying([]))
    assert answer.statements == ()
    assert answer.removed == 0


@pytest.mark.parametrize("reply", ["", "Hej!", "[]", '{"annat": 1}'])
def test_unusable_reply_is_an_error(index, reply):
    with pytest.raises(ModelError, match="rätt format"):
        answer_question(index, "Hur stora är it-kostnaderna?", chat=lambda *_: reply)


def test_command_line_separates_ai_text_from_quotes(report_path, capsys, monkeypatch):
    monkeypatch.setattr(ollama_client, "chat", replying([("Det var 40 miljarder.", [1])]))
    assert assistant.main([str(report_path), "Hur stora är it-kostnaderna?"]) == 0
    output = capsys.readouterr().out
    assert "1. AI: Det var 40 miljarder." in output
    assert f'Rapporten: "{COST}"' in output


@pytest.fixture
def fake_ollama(monkeypatch):
    """A small web server that answers like Ollama. The test sets status and reply, and can read the request."""
    state = {"status": 200, "reply": {}}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            state["request"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(state["status"])
            self.end_headers()
            self.wfile.write(json.dumps(state["reply"]).encode())

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(state["reply"]).encode())

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(ollama_client, "_URL", f"http://127.0.0.1:{server.server_port}")
    yield state
    server.shutdown()
    server.server_close()


def test_client_sends_the_schema_and_returns_the_reply(fake_ollama):
    fake_ollama["reply"] = {"message": {"content": "{}"}, "done_reason": "stop"}
    assert ollama_client.chat("m", "system", "fråga", {"type": "object"}) == "{}"
    assert fake_ollama["request"]["format"] == {"type": "object"}
    assert fake_ollama["request"]["messages"][1]["content"] == "fråga"


def test_only_local_chat_models_are_listed(fake_ollama):
    names = ["qwen3:4b", "nomic-embed-text:latest", "gpt-oss:120b-cloud", "llama3.2:3b"]
    fake_ollama["reply"] = {"models": [{"name": name} for name in names]}
    assert ollama_client.list_models() == ["llama3.2:3b", "qwen3:4b"]


def test_no_models_are_listed_when_ollama_is_not_running(monkeypatch):
    monkeypatch.setattr(ollama_client, "_URL", "http://127.0.0.1:1")
    assert ollama_client.list_models() == []


def test_client_explains_a_missing_model(fake_ollama):
    fake_ollama["status"] = 404
    with pytest.raises(ModelError, match="ollama pull m"):
        ollama_client.chat("m", "", "", {})


def test_client_refuses_an_answer_that_was_cut_off(fake_ollama):
    fake_ollama["reply"] = {"message": {"content": '{"svar'}, "done_reason": "length"}
    with pytest.raises(ModelError, match="klipptes av"):
        ollama_client.chat("m", "", "", {})


def test_client_explains_that_ollama_is_not_running(monkeypatch):
    monkeypatch.setattr(ollama_client, "_URL", "http://127.0.0.1:1")
    with pytest.raises(ModelError, match="Starta appen Ollama"):
        ollama_client.chat("m", "", "", {})


def test_client_refuses_cloud_models(fake_ollama):
    with pytest.raises(ModelError, match="körs i molnet"):
        ollama_client.chat("gpt-oss:120b-cloud", "", "", {})
    assert "request" not in fake_ollama
