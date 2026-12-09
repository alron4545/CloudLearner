"""Loads the story (missions.yaml) and the Jargon Buster glossary (glossary.yaml)."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

CONTENT_DIR = Path(__file__).parent / "content"


@dataclass(frozen=True)
class Option:
    text: str
    correct: bool
    feedback: str


@dataclass(frozen=True)
class Question:
    prompt: str
    options: tuple[Option, ...]

    @property
    def correct_index(self) -> int:
        return next(i for i, o in enumerate(self.options) if o.correct)


@dataclass(frozen=True)
class EndingChoice:
    id: str
    text: str
    epilogue: tuple[str, ...]


@dataclass(frozen=True)
class Mission:
    id: int
    slug: str
    title: str
    tagline: str
    badge_name: str
    badge_icon: str
    story: tuple[str, ...]
    concept_heading: str
    concept_body: tuple[str, ...]
    questions: tuple[Question, ...]
    recap: tuple[str, ...]
    interactive: str | None = None
    ending_prompt: str | None = None
    ending_choices: tuple[EndingChoice, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Term:
    id: str
    term: str
    aliases: tuple[str, ...]
    scary: int
    simple: str
    analogy: str
    category: str


def _parse_mission(raw: dict) -> Mission:
    ending = raw.get("ending") or {}
    return Mission(
        id=int(raw["id"]),
        slug=raw["slug"],
        title=raw["title"],
        tagline=raw["tagline"],
        badge_name=raw["badge"]["name"],
        badge_icon=raw["badge"]["icon"],
        story=tuple(raw["story"]),
        concept_heading=raw["concept"]["heading"],
        concept_body=tuple(raw["concept"]["body"]),
        questions=tuple(
            Question(
                prompt=q["prompt"],
                options=tuple(
                    Option(text=o["text"], correct=bool(o["correct"]), feedback=o["feedback"]) for o in q["options"]
                ),
            )
            for q in raw["questions"]
        ),
        recap=tuple(raw["recap"]),
        interactive=raw.get("interactive"),
        ending_prompt=ending.get("prompt"),
        ending_choices=tuple(
            EndingChoice(id=c["id"], text=c["text"], epilogue=tuple(c["epilogue"])) for c in ending.get("choices", [])
        ),
    )


@lru_cache(maxsize=1)
def load_missions() -> tuple[Mission, ...]:
    raw = yaml.safe_load((CONTENT_DIR / "missions.yaml").read_text(encoding="utf-8"))
    missions = tuple(_parse_mission(m) for m in raw)
    return tuple(sorted(missions, key=lambda m: m.id))


@lru_cache(maxsize=1)
def load_glossary() -> tuple[Term, ...]:
    raw = yaml.safe_load((CONTENT_DIR / "glossary.yaml").read_text(encoding="utf-8"))
    return tuple(
        Term(
            id=t["id"],
            term=t["term"],
            aliases=tuple(t["aliases"]),
            scary=int(t["scary"]),
            simple=t["simple"],
            analogy=t["analogy"],
            category=t["category"],
        )
        for t in raw
    )


def get_mission(mission_id: int) -> Mission | None:
    return next((m for m in load_missions() if m.id == mission_id), None)
