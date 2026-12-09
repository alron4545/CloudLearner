"""Content checks: these catch broken lessons before a student ever sees them.

If someone edits missions.yaml or glossary.yaml and makes a mistake (a question with
no right answer, an explanation that's too long for a high schooler), CI fails.
"""

import pytest

from vault.content import load_glossary, load_missions
from vault.jargon import JargonBuster

MISSIONS = load_missions()
GLOSSARY = load_glossary()


def test_missions_are_numbered_1_to_n_with_no_gaps():
    assert [m.id for m in MISSIONS] == list(range(1, len(MISSIONS) + 1))


@pytest.mark.parametrize("mission", MISSIONS, ids=lambda m: m.slug)
def test_every_question_has_exactly_one_correct_answer(mission):
    for q in mission.questions:
        assert sum(o.correct for o in q.options) == 1, q.prompt
        assert len(q.options) >= 2


@pytest.mark.parametrize("mission", MISSIONS, ids=lambda m: m.slug)
def test_every_option_explains_itself(mission):
    for q in mission.questions:
        for o in q.options:
            assert o.feedback.strip(), f"Missing feedback for: {o.text}"


@pytest.mark.parametrize("mission", MISSIONS, ids=lambda m: m.slug)
def test_every_mission_teaches_some_jargon(mission):
    buster = JargonBuster(GLOSSARY)
    text = " ".join(mission.story + mission.concept_body)
    assert len(buster.find_terms(text)) >= 3, "Each mission should introduce at least 3 cloud terms"


def test_badges_are_unique():
    names = [m.badge_name for m in MISSIONS]
    assert len(names) == len(set(names))


def test_final_mission_has_an_ending_choice():
    assert len(MISSIONS[-1].ending_choices) >= 2


@pytest.mark.parametrize("term", GLOSSARY, ids=lambda t: t.id)
def test_explanations_are_short_enough_for_beginners(term):
    assert len(term.simple.split()) <= 25, f"'{term.term}' explanation is too long"
    assert term.analogy.strip()
    assert 1 <= term.scary <= 5


def test_glossary_ids_are_unique():
    ids = [t.id for t in GLOSSARY]
    assert len(ids) == len(set(ids))
