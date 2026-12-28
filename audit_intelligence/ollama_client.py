"""Send a prompt to a language model that runs on this computer through Ollama."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

_URL = "http://127.0.0.1:11434"
_TIMEOUT_SECONDS = 600  # A computer without a graphics card can need several minutes.

# Ignore proxy settings: the request must never leave the computer.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class ModelError(Exception):
    """The language model could not answer. The message is written for the user."""


def list_models() -> list[str]:
    """Return the installed models that can answer questions on this computer. Empty if Ollama is not running."""
    try:
        with _opener.open(f"{_URL}/api/tags", timeout=3) as response:
            names = [model["name"] for model in json.load(response)["models"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return sorted(name for name in names if not name.endswith("cloud") and "embed" not in name)


def chat(model: str, system: str, prompt: str, schema: dict) -> str:
    """Return the model's reply as JSON text that follows the schema. Raises ModelError."""
    if model.endswith("cloud"):
        raise ModelError(f"{model} körs i molnet. Välj en modell som körs på den här datorn.")

    body = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        "format": schema,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "seed": 1, "num_ctx": 8192, "num_predict": 2048},
    }
    request = urllib.request.Request(
        f"{_URL}/api/chat", data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}
    )
    try:
        with _opener.open(request, timeout=_TIMEOUT_SECONDS) as response:
            reply = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise ModelError(f"Modellen {model} är inte installerad. Kör: ollama pull {model}") from error
        raise ModelError(f"Ollama rapporterade ett fel (HTTP {error.code}).") from error
    except TimeoutError as error:
        raise ModelError("Modellen tog för lång tid på sig. Prova en mindre modell.") from error
    except urllib.error.URLError as error:
        raise ModelError("Ollama svarar inte. Starta appen Ollama och försök igen.") from error
    except (OSError, ValueError) as error:
        raise ModelError("Anslutningen till Ollama bröts. Försök igen.") from error

    if reply.get("done_reason") == "length":
        raise ModelError("Modellens svar blev för långt och klipptes av. Ställ en mer avgränsad fråga.")
    return (reply.get("message") or {}).get("content") or ""
