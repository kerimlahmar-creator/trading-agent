"""Web-grounded answers from the Perplexity Agent API (POST https://api.perplexity.ai/v1/agent).

The official `perplexityai` SDK needs Python 3.10+ and this project's venv is 3.9, so this calls the
documented endpoint directly with `requests` (already a dependency). The key comes from the
PERPLEXITY_API_KEY environment variable and is never printed or logged.

    from web_answer import ask
    r = ask("What did the Fed decide at its last meeting?")
    print(r["text"]); print(r["sources"])

CLI:  .venv/bin/python web_answer.py "your question" [--preset low|medium|...] [--model provider/name]
"""
import argparse
import os
import sys
import time

import requests

AGENT_URL = "https://api.perplexity.ai/v1/agent"
DEFAULT_PRESET = "low"
TIMEOUT = 120
MAX_RETRIES = 3


class PerplexityError(RuntimeError):
    pass


def _api_key():
    key = os.environ.get("PERPLEXITY_API_KEY")
    if not key:
        raise PerplexityError("PERPLEXITY_API_KEY is not set. Create a key at https://console.perplexity.ai "
                              "and export it in your own terminal.")
    return key


def _post(payload):
    headers = {"Authorization": f"Bearer {_api_key()}", "Content-Type": "application/json"}
    for attempt in range(MAX_RETRIES + 1):
        try:
            resp = requests.post(AGENT_URL, json=payload, headers=headers, timeout=TIMEOUT)
        except requests.RequestException as e:
            raise PerplexityError(f"network error: {type(e).__name__}") from None
        if resp.status_code == 429 and attempt < MAX_RETRIES:
            try:
                wait = float(resp.headers.get("Retry-After", ""))
            except ValueError:
                wait = 2 ** attempt
            time.sleep(min(wait, 60))
            continue
        if resp.status_code == 401:
            raise PerplexityError("401: authentication failed - check PERPLEXITY_API_KEY")
        if resp.status_code != 200:
            raise PerplexityError(f"HTTP {resp.status_code}: {resp.text[:300]}")
        return resp.json()


def _parse(data):
    """Pull answer text and sources out of a raw response (no `output_text` helper without the SDK)."""
    text, sources = [], {}
    for item in data.get("output") or []:
        kind = item.get("type")
        if kind == "message":
            for part in item.get("content") or []:
                if part.get("type") != "output_text":
                    continue
                text.append(part.get("text", ""))
                for a in part.get("annotations") or []:
                    if a.get("url"):
                        sources.setdefault(a["url"], a.get("title"))
        elif kind == "search_results":
            for r in item.get("results") or []:
                if r.get("url"):
                    sources.setdefault(r["url"], r.get("title"))
    return {"id": data.get("id"), "model": data.get("model"), "text": "".join(text),
            "sources": [{"url": u, "title": t} for u, t in sources.items()],
            "usage": data.get("usage")}


def ask(question, preset=DEFAULT_PRESET, model=None, previous_response_id=None, tools=None):
    """Ask a web-grounded question. Pass `model` to override the preset; with `model` the web_search
    tool is added explicitly (presets already bundle their tools). Returns text, sources, id, usage."""
    payload = {"input": question}
    if model:
        payload["model"] = model
        payload["tools"] = tools if tools is not None else [{"type": "web_search"}]
    else:
        payload["preset"] = preset
        if tools is not None:
            payload["tools"] = tools
    if previous_response_id:
        payload["previous_response_id"] = previous_response_id
    return _parse(_post(payload))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("question")
    p.add_argument("--preset", default=DEFAULT_PRESET)
    p.add_argument("--model")
    a = p.parse_args(argv)
    try:
        r = ask(a.question, preset=a.preset, model=a.model)
    except PerplexityError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(r["text"])
    for s in r["sources"]:
        print(f"- {s['title'] or ''} {s['url']}".strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
