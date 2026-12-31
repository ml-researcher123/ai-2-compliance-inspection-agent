import asyncio
import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from agent import parse_flags
from app import app
from inspection import load_rules, retrieve, split_sections, verify
from service import Document, Inspector

RULES = load_rules()
QUOTE = "All staff share one password."
DOC = Document(documentId="example", text="বাংলা 📄\r\n\r\n" + QUOTE)
FLAG = {
    "passage": QUOTE,
    "severity": "High",
    "rule_id": "SEC-01",
    "reason": "Shared credentials.",
}


def reply(flags):
    return httpx.Response(200, json={"message": {"content": json.dumps({"flags": flags})}})


def run(handler, doc=DOC, service=None, rules=RULES):
    async def execute():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="http://test"
        ) as client:
            return await (service or Inspector("test")).inspect(doc, rules, client)

    return asyncio.run(execute())


def test_retrieval_and_sections():
    sections = split_sections(DOC.text + "\n# Backups\nNever test backup restores.")
    assert len(RULES) == 10
    assert [list(retrieve(s, RULES)) for s in sections] == [[], ["SEC-01"], ["OPS-01"]]
    assert len(split_sections("First line\r\nsecond line")) == 1
    for section in split_sections("A" * 9000):
        assert len(section.text) <= 3500


def test_only_valid_evidence_survives():
    bad = [
        {"rule_id": "FAKE"},
        {"rule_id": "SEC-02"},
        {"severity": "Low"},
        {"passage": "Staff share passwords."},
        {"passage": QUOTE.lower()},
        {"passage": QUOTE.replace(" ", "  ")},
        {"passage": ""},
        {"passage": " "},
        {"reason": "two\nlines"},
        {"status": "Approved"},
        {"start": 0},
        {"passage": "staff"},
        {"passage": None},
    ]
    proposals = [FLAG, FLAG, *[FLAG | change for change in bad], None, {"a": 2}]
    report = run(lambda _: reply(proposals))
    assert report.discarded == len(bad) + 2
    (flag,) = report.flags
    assert DOC.text[flag.start : flag.end] == flag.passage == QUOTE
    assert flag.reason == RULES[0].reason
    assert "status" not in report.model_dump()
    section = split_sections(DOC.text)[1]
    inactive = RULES[0].model_copy(update={"active": False})
    assert verify(FLAG, DOC.text, section, {inactive.rule_id: inactive}) is None
    assert verify(FLAG, "x" * len(DOC.text), section, retrieve(section, RULES)) is None


def test_duplicate_quotes():
    doc = Document(documentId="x", text=QUOTE + "\n\n" + QUOTE)
    report = run(lambda _: reply([FLAG]), doc)
    assert [f.start for f in report.flags] == [0, len(QUOTE) + 2]
    ambiguous = Document(documentId="x", text=QUOTE + " " + QUOTE)
    assert not run(lambda _: reply([FLAG]), ambiguous).flags


def test_strict_single_shot():
    requests = []

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        schema = body["format"]
        assert schema["additionalProperties"] is False
        item = schema["$defs"]["Proposal"]
        assert not item["additionalProperties"]
        assert set(item["required"]) == set(FLAG)
        assert item["properties"]["rule_id"]["enum"] == ["SEC-01"]
        assert json.loads(body["messages"][1]["content"])["excerpt"] == QUOTE
        return reply([FLAG])

    assert len(run(respond).flags) == len(requests) == 1


def test_conservative_repair():
    raw = json.dumps({"flags": [FLAG | {"passage": "password, ]"}]})
    broken = raw[:-2] + ",],}"
    assert parse_flags("```json\n" + broken + "\n```")[0]["passage"] == "password, ]"
    for text in ['{"flags":[],"status":"Approved"}', '{"flags":[],"flags":[]}', "[]", "broken"]:
        with pytest.raises(ValueError):
            parse_flags(text)


def test_backoff():
    responses = iter([httpx.Response(429), httpx.Response(429), reply([FLAG])])
    with patch("agent.asyncio.sleep", new_callable=AsyncMock) as sleep:
        report = run(lambda _: next(responses))
        assert [call.args[0] for call in sleep.await_args_list] == [0.5, 1.0]
        assert report.flags
        sleep.reset_mock()
        assert run(lambda _: httpx.Response(429)).coverage == "unavailable"
        assert sleep.await_count == 2


def test_timeout_and_partial_recovery():
    service = Inspector("test")
    doc = Document(documentId="x", text=QUOTE + "\n\n" + QUOTE)

    def timeout(request):
        raise httpx.ReadTimeout("late")

    assert run(timeout, doc, service).coverage == "unavailable"
    responses = iter([reply([FLAG]), httpx.Response(200, text="no JSON")])
    result = run(lambda _: next(responses), doc, service)
    assert result.coverage == "partial" and result.failed == [2] and len(result.flags) == 1
    assert not service.cache
    assert run(lambda _: reply([]), doc, service).coverage == "complete"


def test_cache_invalidation():
    service = Inspector("one", "v1")

    def respond(_):
        return reply([FLAG])

    first = run(respond, service=service)
    assert not first.cached
    first.flags.clear()
    hit = run(lambda _: pytest.fail("cache miss"), service=service)
    assert hit.cached and len(hit.flags) == 1
    service.model = "two"
    assert not run(respond, service=service).cached
    service.version = "v2"
    assert not run(respond, service=service).cached
    changed = Document(documentId=DOC.documentId, text=QUOTE)
    assert not run(respond, changed, service).cached
    updated_rules = [RULES[0].model_copy(update={"active": False}), *RULES[1:]]
    result = run(respond, changed, service, updated_rules)
    assert not result.cached and not result.flags


def test_no_decision_path():
    client = TestClient(app)
    for status in ["Approved", "Rejected"]:
        payload = DOC.model_dump() | {"status": status}
        assert client.post("/api/inspect", json=payload).status_code == 422
        assert client.post("/api/decision", json=payload).status_code in (404, 405)
        body = json.dumps({"flags": [FLAG], "status": status})
        result = run(
            lambda _, value=body: httpx.Response(200, json={"message": {"content": value}})
        )
        assert not result.flags and result.coverage == "unavailable"


def test_stale_rule_book_is_not_served():
    with (
        patch("app.load_rules", side_effect=[RULES, RULES[1:]]),
        patch("service.analyze", AsyncMock(return_value=[FLAG])),
    ):
        doc = DOC.model_dump() | {"documentId": "rules-change"}
        response = TestClient(app).post("/api/inspect", json=doc)
    assert response.status_code == 409 and "flags" not in response.json()
