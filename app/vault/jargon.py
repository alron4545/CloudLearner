"""Jargon Buster: finds scary-sounding cloud terms in text and highlights them.

The first time a term appears on a page it becomes a highlighted button. Tapping it
opens a card (using the browser's built-in popover feature, no JavaScript needed)
with a plain-English explanation and an everyday analogy. Later mentions on the
same page stay as plain text so the page doesn't turn into a wall of yellow.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from markupsafe import Markup, escape

from .content import Term


class JargonBuster:
    def __init__(self, terms: Iterable[Term]):
        self.terms = {t.id: t for t in terms}
        self._alias_to_id: dict[str, str] = {}
        for term in self.terms.values():
            for alias in term.aliases:
                key = alias.lower()
                if key in self._alias_to_id and self._alias_to_id[key] != term.id:
                    raise ValueError(f"Alias '{alias}' is used by two glossary terms")
                self._alias_to_id[key] = term.id

        # Longest aliases first, so "virtual machine" wins over "machine" and
        # "access logs" wins over "logs". \b keeps us from matching inside words
        # (e.g. "server" inside "serverless").
        aliases = sorted(self._alias_to_id, key=len, reverse=True)
        pattern = r"\b(" + "|".join(re.escape(a) for a in aliases) + r")\b"
        self._regex = re.compile(pattern, re.IGNORECASE)

    def find_terms(self, text: str) -> list[str]:
        """Return the ids of glossary terms mentioned in text, in order, without repeats."""
        found: list[str] = []
        for match in self._regex.finditer(text):
            term_id = self._alias_to_id[match.group(0).lower()]
            if term_id not in found:
                found.append(term_id)
        return found

    def highlight(self, text: str, seen: list[str]) -> Markup:
        """Escape text and wrap the first mention of each new term in a jargon button.

        `seen` is shared across one page render; term ids get appended as they're
        highlighted so the page can render one explanation card per term.
        """
        out: list[str] = []
        last = 0
        for match in self._regex.finditer(text):
            term_id = self._alias_to_id[match.group(0).lower()]
            out.append(str(escape(text[last : match.start()])))
            word = str(escape(match.group(0)))
            if term_id in seen:
                out.append(word)
            else:
                seen.append(term_id)
                out.append(
                    f'<button type="button" class="jargon" popovertarget="jb-{term_id}" '
                    f'aria-label="{word}: tap for a simple explanation">{word}</button>'
                )
            last = match.end()
        out.append(str(escape(text[last:])))
        return Markup("".join(out))  # noqa: S704 - every piece of user text above was escaped
