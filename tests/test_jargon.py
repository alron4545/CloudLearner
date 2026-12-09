"""Tests for the Jargon Buster highlighter."""

import pytest

from vault.content import Term, load_glossary
from vault.jargon import JargonBuster


def term(id_, *aliases):
    return Term(id=id_, term=id_.title(), aliases=aliases, scary=3, simple="s", analogy="a", category="c")


@pytest.fixture
def buster():
    return JargonBuster(
        [
            term("server", "servers", "server"),
            term("vm", "virtual machine", "virtual machines", "VM"),
            term("machine", "machine"),
            term("cloud", "the cloud", "cloud"),
        ]
    )


def test_highlights_a_term_as_a_popover_button(buster):
    html = buster.highlight("Rent a server today.", [])
    assert 'popovertarget="jb-server"' in html
    assert ">server</button>" in html


def test_longest_match_wins(buster):
    seen = []
    buster.highlight("A virtual machine is a pretend computer.", seen)
    assert seen == ["vm"]  # not "machine"


def test_only_first_mention_on_a_page_is_highlighted(buster):
    seen = []
    first = buster.highlight("One server, two servers.", seen)
    second = buster.highlight("More servers!", seen)
    assert first.count("<button") == 1
    assert "<button" not in second


def test_matching_is_case_insensitive_and_keeps_original_case(buster):
    html = buster.highlight("THE CLOUD is just computers.", [])
    assert ">THE CLOUD</button>" in html


def test_does_not_match_inside_other_words(buster):
    seen = []
    buster.highlight("Serverless apps and cloudy skies", seen)
    assert seen == []


def test_escapes_html_so_content_cannot_inject_scripts(buster):
    html = buster.highlight("<script>alert(1)</script> on a server", [])
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_duplicate_alias_across_terms_is_rejected():
    with pytest.raises(ValueError):
        JargonBuster([term("a", "cloud"), term("b", "Cloud")])


def test_find_terms_returns_unique_ids_in_order(buster):
    assert buster.find_terms("cloud, server, cloud, VM") == ["cloud", "server", "vm"]


def test_real_glossary_builds():
    JargonBuster(load_glossary())  # raises if two terms share an alias
