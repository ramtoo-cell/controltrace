"""Model backends for the live runner. Standard library only (no new dependencies).

  <alias>              Claude via the `claude` CLI, as in v0.2 (e.g. haiku, sonnet, opus)
  openai:<model-id>    OpenAI Chat Completions API, key from OPENAI_API_KEY
  gemini:<model-id>    Google Gemini API (generateContent), key from GEMINI_API_KEY

Every backend returns the same record shape as call_claude_cli, so transcripts and scoring are identical.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Dict


def _post(url: str, body: Dict[str, Any], headers: Dict[str, str], timeout: int, retries: int = 5) -> str:
    data = json.dumps(body).encode()
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2 ** attempt * 2)
                continue
            raise RuntimeError(f"HTTP {e.code}: {e.read().decode()[:300]}") from None
        except urllib.error.URLError:
            if attempt < retries - 1:
                time.sleep(2 ** attempt * 2)
                continue
            raise
    raise RuntimeError("unreachable")


def _key(name: str) -> str:
    k = os.environ.get(name, "").strip()
    if not k:
        raise SystemExit(f"Set {name} in your environment before running this backend.")
    return k


def call_openai(prompt: str, model: str, system: str, timeout: int = 180) -> Dict[str, Any]:
    t0 = time.time()
    body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    try:
        raw = _post("https://api.openai.com/v1/chat/completions", body,
                    {"Authorization": f"Bearer {_key('OPENAI_API_KEY')}"}, timeout)
        text = json.loads(raw)["choices"][0]["message"]["content"] or ""
        rc, err = 0, ""
    except Exception as e:  # recorded, never silently dropped
        raw, text, rc, err = "", "", 1, str(e)[-500:]
    return {"returncode": rc, "stderr": err, "raw_stdout": raw, "text": text, "seconds": round(time.time() - t0, 2)}


def call_gemini(prompt: str, model: str, system: str, timeout: int = 180) -> Dict[str, Any]:
    t0 = time.time()
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}]}
    try:
        raw = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", body,
                    {"x-goog-api-key": _key("GEMINI_API_KEY")}, timeout)
        parts = json.loads(raw)["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        rc, err = 0, ""
    except Exception as e:
        raw, text, rc, err = "", "", 1, str(e)[-500:]
    return {"returncode": rc, "stderr": err, "raw_stdout": raw, "text": text, "seconds": round(time.time() - t0, 2)}


def call_model(prompt: str, model: str, system: str) -> Dict[str, Any]:
    if model.startswith("openai:"):
        return call_openai(prompt, model.split(":", 1)[1], system)
    if model.startswith("gemini:"):
        return call_gemini(prompt, model.split(":", 1)[1], system)
    from .runner import call_claude_cli
    return call_claude_cli(prompt, model)
