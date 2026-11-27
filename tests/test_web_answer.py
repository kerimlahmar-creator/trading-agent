"""Offline unit tests for web_answer.py (no network, no API key needed).

Run from the project folder:  .venv/bin/python tests/test_web_answer.py
"""
import os
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import web_answer as W  # noqa: E402

fails = 0


def expect(name, cond):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name)


RAW = {"id": "resp_1", "model": "m", "output": [
    {"type": "search_results", "results": [{"url": "https://a.com", "title": "A"}]},
    {"type": "message", "content": [{"type": "output_text", "text": "Hello ",
                                     "annotations": [{"type": "url_citation", "url": "https://b.com", "title": "B"}]},
                                    {"type": "output_text", "text": "world", "annotations": []}]}]}
r = W._parse(RAW)
expect("text aggregated", r["text"] == "Hello world")
expect("sources merged", [s["url"] for s in r["sources"]] == ["https://a.com", "https://b.com"])
expect("empty output ok", W._parse({"output": None})["text"] == "")


def fake(status, headers=None, body=None):
    m = mock.Mock(status_code=status, headers=headers or {}, text="x")
    m.json.return_value = body or RAW
    return m


with mock.patch.dict(os.environ, {"PERPLEXITY_API_KEY": "k"}):
    with mock.patch.object(W.requests, "post", return_value=fake(200)) as p:
        W.ask("q", preset="low")
        expect("preset payload", p.call_args.kwargs["json"] == {"input": "q", "preset": "low"})
        W.ask("q", model="openai/gpt-5.6-sol")
        expect("model payload adds web_search", p.call_args.kwargs["json"]["tools"] == [{"type": "web_search"}])
    with mock.patch.object(W.requests, "post", side_effect=[fake(429, {"Retry-After": "0"}), fake(200)]), \
            mock.patch.object(W.time, "sleep") as sl:
        expect("429 retried then ok", W.ask("q")["text"] == "Hello world" and sl.called)
    with mock.patch.object(W.requests, "post", return_value=fake(401)):
        try:
            W.ask("q")
            expect("401 raises", False)
        except W.PerplexityError as e:
            expect("401 raises", "401" in str(e))
with mock.patch.dict(os.environ, {}, clear=True):
    try:
        W.ask("q")
        expect("missing key raises", False)
    except W.PerplexityError:
        expect("missing key raises", True)

sys.exit(1 if fails else 0)
