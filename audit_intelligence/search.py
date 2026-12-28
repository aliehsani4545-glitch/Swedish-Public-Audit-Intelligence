"""Find the passages in a report that are most relevant to a question.

Words are compared by short character sequences. Swedish compounds and endings then match without a language model:
"kompetensbrist" is close to "brist på kompetens", and "kostnad" to "it-kostnaderna".
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from audit_intelligence.passages import find_passages, find_sentences
from audit_intelligence.pdf_reader import BODY, Report

_SEQUENCE_LENGTH = 5
_MIN_LENGTH = 40  # Shorter passages are labels and fragments.

# Question words and other common words say nothing about the subject.
_STOP_WORDS = frozenset(
    """alla att av bland bli blir de dem den denna deras dess det detta dig din du där eller en enligt er ett finns
    för från ge ha han har hon hur här i in inom inte jag kan man med mellan men mer mot ni nu när någon något några
    och om oss på rapporten rapport riksrevisionen riksrevisionens säger sig sin sina ska skulle som till under ut
    vad var varför vara vem vi vid vilka vilken vilket visar är över""".split()
)

# Settings for BM25, a standard way to rank search results.
_K1 = 1.2
_B = 0.5


@dataclass(frozen=True)
class Sentence:
    """A sentence quoted from the report."""

    text: str
    pages: tuple[int, ...]


@dataclass(frozen=True)
class SearchResult:
    """A passage that matches a question."""

    section: str
    sentences: tuple[Sentence, ...]
    score: float


def _terms(text: str) -> list[str]:
    """Divide the words of a text into overlapping character sequences."""
    terms = []
    for word in re.findall(r"\w+", text.lower()):
        if word in _STOP_WORDS:
            continue
        if len(word) <= _SEQUENCE_LENGTH:
            terms.append(word)
        else:
            terms += [word[i : i + _SEQUENCE_LENGTH] for i in range(len(word) - _SEQUENCE_LENGTH + 1)]
    return terms


class SearchIndex:
    """Search index for one report."""

    def __init__(self, report: Report) -> None:
        entries: dict[str, tuple[str, tuple[Sentence, ...], Counter[str]]] = {}
        for passage in find_passages(report):
            if passage.kind != BODY or len(passage.text) < _MIN_LENGTH:
                continue
            sentences = tuple(
                Sentence(passage.text[start:end].strip(" •"), passage.pages(start, end))
                for start, end in find_sentences(passage.text)
            )
            # Headings are included because a passage often takes its subject from them.
            terms = Counter(_terms(" ".join([*passage.headings[-2:], passage.text])))
            # A passage that is repeated, such as a recommendation, is kept once. The later chapter has more context.
            entries[passage.text] = (passage.headings[-1] if passage.headings else "", sentences, terms)

        self._entries = list(entries.values())
        self._document_count: Counter[str] = Counter()
        for _, _, terms in self._entries:
            self._document_count.update(terms.keys())
        total = sum(terms.total() for _, _, terms in self._entries)
        self._average_length = total / len(self._entries) if self._entries else 0.0

    def search(self, question: str, limit: int = 6) -> list[SearchResult]:
        """Return the best matching passages, best first. The list is empty if nothing matches."""
        query = set(_terms(question))
        results = []
        for section, sentences, terms in self._entries:
            score = 0.0
            for term in query & terms.keys():
                documents = self._document_count[term]
                rarity = math.log(1 + (len(self._entries) - documents + 0.5) / (documents + 0.5))
                length = 1 - _B + _B * terms.total() / self._average_length
                score += rarity * terms[term] * (_K1 + 1) / (terms[term] + _K1 * length)
            if score > 0:
                results.append(SearchResult(section, sentences, score))
        results.sort(key=lambda result: result.score, reverse=True)
        return results[:limit]
