"""Source-bound rules and evidence. All offsets count Unicode code points, end exclusive."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

Severity = Literal["High", "Medium", "Low"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Rule(Strict):
    rule_id: str
    title: str
    active: bool
    severity: Severity
    terms: list[str]
    reason: str

    def applies(self, text: str) -> bool:
        folded = text.casefold()
        return self.active and any(term in folded for term in self.terms)


def load_rules() -> list[Rule]:
    path = Path(__file__).with_name("rules.json")
    rules = TypeAdapter(list[Rule]).validate_json(path.read_bytes())
    if len({r.rule_id for r in rules}) != len(rules):
        raise ValueError("Rule IDs must be unique")
    return [r for r in rules if r.active]


@dataclass(frozen=True)
class Section:
    start: int
    text: str


def split_sections(text: str) -> list[Section]:
    """Keep original line endings and offsets, including repeated paragraphs."""
    newline = r"(?:\r\n|\r(?!\n)|(?<!\r)\n)"
    boundaries = re.finditer(rf"{newline}[ \t]*{newline}|(?=^#{{1,6}} )", text, re.MULTILINE)
    sections = []
    start = 0
    for end in [m.start() for m in boundaries] + [len(text)]:
        paragraph = text[start:end]
        stripped = paragraph.strip()
        if stripped:
            cursor = start + len(paragraph) - len(paragraph.lstrip())
            stop = cursor + len(stripped)
            while cursor < stop:
                cut = min(cursor + 3500, stop)
                if cut < stop:
                    space = text.rfind(" ", cursor, cut)
                    if space > cursor:
                        cut = space + 1
                sections.append(Section(cursor, text[cursor:cut]))
                cursor = cut
        start = end
    return sections


def retrieve(section: Section, rules: list[Rule]) -> dict[str, Rule]:
    return {r.rule_id: r for r in rules if r.applies(section.text)}


class Proposal(Strict):
    passage: str = Field(min_length=1, max_length=2000)
    rule_id: str
    reason: str = Field(min_length=1, max_length=220)
    severity: Severity


class ModelOutput(Strict):
    flags: list[Proposal] = Field(max_length=30)


class Finding(Proposal):
    start: int
    end: int


def verify(
    candidate: object, document: str, section: Section, applicable: dict[str, Rule]
) -> Finding | None:
    try:
        flag = Proposal.model_validate(candidate)
    except ValidationError:
        return None
    rule = applicable.get(flag.rule_id)
    if not rule or not rule.applies(flag.passage) or flag.severity != rule.severity:
        return None
    if not flag.reason.strip() or len(flag.reason.splitlines()) != 1:
        return None
    index = section.text.find(flag.passage)
    if index < 0 or section.text.find(flag.passage, index + 1) != -1:
        return None  # ambiguous within this section; never guess the intended occurrence
    start = section.start + index
    end = start + len(flag.passage)
    if document[start:end] != flag.passage:
        return None
    # Only the rule book can supply prose to the reviewer, never free-form AI claims.
    return Finding(
        rule_id=rule.rule_id,
        severity=rule.severity,
        reason=rule.reason,
        passage=flag.passage,
        start=start,
        end=end,
    )
