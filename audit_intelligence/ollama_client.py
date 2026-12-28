"""Send a prompt to a language model that runs on this computer through Ollama."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

_URL = "http://127.0.0.1:11434/api/chat"
_TIMEOUT_SECONDS = 600  # A computer without a graphics card can need several minutes.

# Ignore proxy settings: the request must never leave the computer.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class ModelError(Exception):
    """The language model could not answer. The message is written for the user."""


def chat(model: str, system: str, prompt: str, schema: dict) -> str:
    """Return the model's reply as JSON text that follows the schema. Raises ModelError."""
    if model.endswith("cloud"):
        raise ModelError(f"{model} runs in the cloud. Choose a model that runs on this computer.")

    body = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        "format": schema,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "seed": 1, "num_ctx": 8192, "num_predict": 2048},
    }
    request = urllib.request.Request(
        _URL, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}
    )
    try:
        with _opener.open(request, timeout=_TIMEOUT_SECONDS) as response:
            reply = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise ModelError(f"The model {model} is not installed. Run: ollama pull {model}") from error
        raise ModelError(f"Ollama reported an error (HTTP {error.code}).") from error
    except TimeoutError as error:
        raise ModelError("The model took too long to answer. Try a smaller model.") from error
    except urllib.error.URLError as error:
        raise ModelError("Ollama did not respond. Start the Ollama app and try again.") from error
    except (OSError, ValueError) as error:
        raise ModelError("The connection to Ollama was interrupted. Try again.") from error

    if reply.get("done_reason") == "length":
        raise ModelError("The model's answer was too long and was cut off. Try a more specific question.")
    return (reply.get("message") or {}).get("content") or ""
