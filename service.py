"""Inspection orchestration. Only verified findings can enter the result cache."""

import asyncio
from collections import OrderedDict
from typing import Literal

import httpx
from pydantic import Field, field_validator

from agent import PROMPT_VERSION, analyze
from inspection import Finding, Rule, Strict, retrieve, split_sections, verify


class Document(Strict):
    documentId: str = Field(min_length=1, max_length=128)
    text: str = Field(min_length=1, max_length=100_000)

    @field_validator("text", "documentId")
    @classmethod
    def readable(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("Please provide non-empty plain text.")
        value.encode("utf-8")
        return value


class Report(Strict):
    flags: list[Finding]
    sections: int
    failed: list[int]
    discarded: int
    cached: bool = False
    coverage: Literal["complete", "partial", "unavailable"]
    rules: list[Rule]
    modelId: str
    promptVersion: str


class Inspector:
    def __init__(self, model: str, version: str = PROMPT_VERSION):
        self.model = model
        self.version = version
        self.cache: OrderedDict[tuple[str, str, str], tuple[str, Report]] = OrderedDict()

    async def inspect(
        self, doc: Document, rules: list[Rule], client: httpx.AsyncClient
    ) -> Report:
        rules = [rule for rule in rules if rule.active]
        key = (doc.documentId, self.version, self.model)
        cached = self.cache.get(key)
        if cached and cached[0] == doc.text and cached[1].rules == rules:
            self.cache.move_to_end(key)
            return cached[1].model_copy(update={"cached": True}, deep=True)

        sections = split_sections(doc.text)
        failures: list[int] = []
        discarded = 0
        findings: set[Finding] = set()
        completed = 0
        deadline = asyncio.get_running_loop().time() + 180
        for number, section in enumerate(sections, 1):
            applicable = retrieve(section, rules)
            if not applicable:
                continue
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                failures.append(number)
                continue
            try:
                proposals = await asyncio.wait_for(
                    analyze(client, self.model, section, applicable), timeout=min(90, remaining)
                )
            except (httpx.HTTPError, asyncio.TimeoutError, ValueError, RecursionError):
                failures.append(number)
                continue

            for candidate in proposals:
                flag = verify(candidate, doc.text, section, applicable)
                if flag is not None:
                    findings.add(flag)
                else:
                    discarded += 1
            completed += 1

        report = Report(
            flags=sorted(findings, key=lambda f: (f.start, f.end, f.rule_id)),
            sections=len(sections),
            failed=failures,
            discarded=discarded,
            coverage=(
                "complete" if not failures else "partial" if completed else "unavailable"
            ),
            rules=rules,
            modelId=self.model,
            promptVersion=self.version,
        )
        if not failures and not discarded:
            self.cache[key] = (doc.text, report.model_copy(deep=True))
            self.cache.move_to_end(key)
            if len(self.cache) > 32:
                self.cache.popitem(last=False)
        return report
