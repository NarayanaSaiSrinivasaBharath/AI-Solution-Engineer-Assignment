"""Deterministic checks of the model's claims against the original text.

Used twice: each rule's citation against the regulation, and marketing evidence against
the ad. The LLM is never asked whether its own quote or citation is real.

For a rule, three separate claims are checked, because each can be wrong on its own:
1. the quote appears verbatim in the source;
2. it appears in the provision (and sub-paragraph) the model cites;
3. the rule/guidance (R/G) label matches the one printed in the source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

# Curly quotes/dashes are normalised, because sources and models differ on them.
_TRANSLATE = str.maketrans(
    {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"}
)

# A shorter "quote" (e.g. "a communication") proves nothing: it matches almost anywhere.
MIN_SOURCE_QUOTE_WORDS = 4

# A provision heading on its own line, e.g. "BCOBS 2.2.5A G".
_HEADING = re.compile(r"^([A-Z]+) (\d+(?:\.\d+)+[A-Z]?) ([RG])$", re.MULTILINE)
# A model citation, which may be written "BCOBS 2.2.5AG(1)", "BCOBS 2.2.5A G (1)", "2.2.5A"...
# The optional type letter is matched after the lazy suffix, so "2.2.5AG" is 2.2.5A + G.
_CITATION = re.compile(r"^(?:([A-Z]+)\s+)?(\d+(?:\.\d+)+)([A-Z]??)\s*([RG])?\s*((?:\(\w+\)\s*)*)$")
# One sub-paragraph per line, so closing words after the last one belong to the whole provision.
_PARAGRAPH = re.compile(r"^\((\w+)\)\s.*$", re.MULTILINE)


def normalise(text: str) -> str:
    """Whitespace- and typography-insensitive form used for comparison only."""
    return re.sub(r"\s+", " ", text.translate(_TRANSLATE)).strip().casefold()


def _matches(quote: str, text_n: str) -> list[re.Match]:
    """Whole-word occurrences of the quote in text that is already normalised."""
    quote_n = normalise(quote)
    if not quote_n:
        return []
    start = r"(?<!\w)" if re.match(r"\w", quote_n) else ""
    end = r"(?!\w)" if re.search(r"\w$", quote_n) else ""
    return list(re.finditer(start + re.escape(quote_n) + end, text_n))


def quote_in_text(quote: str, text: str) -> bool:
    """True if the quote appears in the text as whole words."""
    return bool(_matches(quote, normalise(text)))


_WORD = re.compile(r"[^\W_]+(?:['.,-][^\W_]+)*")
# On their own these show nothing about an ad.
_FUNCTION_WORDS = frozenset(
    "a an and are as at be by for from in is it its of on or our that the this to us we with you your".split()
)
# A negation directly before the quote, e.g. quoting "guaranteed" from "not guaranteed".
_NEGATION_BEFORE = re.compile(
    r"\b(not|no|never|without|cannot|\w+n't)\s+(?:(?:a|an|the|be|always|necessarily)\s+)?$"
)


def evidence_issue(quote: str, ad_text: str, *, min_words: int = 1) -> Optional[str]:
    """Why a quote cannot serve as evidence from the ad, or None if it can.

    Being in the ad is not enough: "." and "the" are in almost every ad.
    """
    words = _WORD.findall(normalise(quote))
    if not any(w not in _FUNCTION_WORDS and (len(w) > 1 or w.isdigit()) for w in words):
        return "has no meaningful words"
    ad_n = normalise(ad_text)
    found = _matches(quote, ad_n)
    if not found:
        return "was not found in the ad"
    if len(words) < min_words:
        return "is a single word, which is too little to support this status"
    negations = [_NEGATION_BEFORE.search(ad_n[: m.start()]) for m in found]
    if all(negations):
        return f'leaves out the "{negations[0].group(1)}" before it'
    return None


def find_quote(quote: str, text: str) -> list[tuple[int, int]]:
    """Where the quote occurs in the original text, with the same tolerance as normalise()."""
    variants = {"'": "['‘’]", '"': '["“”]', "-": "[-–—]"}
    words = quote.translate(_TRANSLATE).split()
    if not words:
        return []
    pattern = r"\s+".join("".join(variants.get(c, re.escape(c)) for c in word) for word in words)
    start = r"(?<!\w)" if re.match(r"\w", words[0]) else ""
    end = r"(?!\w)" if re.search(r"\w$", words[-1]) else ""
    return [m.span() for m in re.finditer(start + pattern + end, text, re.IGNORECASE)]


@dataclass(frozen=True)
class Provision:
    """One numbered provision, as printed in the source."""

    provision_id: str  # "BCOBS 2.2.5A"
    provision_type: str  # "R" or "G"
    text: str

    @property
    def paragraphs(self) -> dict[str, str]:
        """Sub-paragraphs by label, e.g. {"1": "(1) that term ...", "2": ...}."""
        return {m.group(1): m.group(0) for m in _PARAGRAPH.finditer(self.text)}


def parse_provisions(source_text: str) -> dict[str, Provision]:
    """Split a source into provisions, keyed by ID without the R/G letter."""
    marks = list(_HEADING.finditer(source_text))
    ends = [m.start() for m in marks[1:]] + [len(source_text)]
    provisions = {}
    for mark, end in zip(marks, ends):
        provision_id = f"{mark.group(1)} {mark.group(2)}"
        provisions[provision_id] = Provision(
            provision_id, mark.group(3), source_text[mark.end() : end].strip()
        )
    return provisions


@dataclass
class CitationCheck:
    quote_verified: bool = False
    provision_verified: bool = False
    # The type printed in the source for the cited provision; None if that provision is unknown.
    source_type: Optional[str] = None
    issues: list[str] = field(default_factory=list)


def _find_provision(
    citation: str, provisions: dict[str, Provision]
) -> tuple[Optional[Provision], Optional[str], list[str]]:
    """Resolve a citation to (provision, type letter in the citation, sub-paragraph labels)."""
    match = _CITATION.match(" ".join(citation.split()))
    if not match:
        return None, None, []
    book, number, suffix, letter, labels = match.groups()
    for provision in provisions.values():
        own_book, own_number = provision.provision_id.split(" ")
        if own_number == number + suffix and book in (None, own_book):
            return provision, letter, re.findall(r"\((\w+)\)", labels)
    return None, letter, []


# A label the model sometimes adds to tell apart two rules from one paragraph: "2.3.1R(2)-accuracy".
_CITATION_LABEL = re.compile(r"(?<=[RG)])\s*[-–—:]\s*[A-Za-z][A-Za-z /-]*$")


def drop_citation_label(citation: str) -> str:
    """The citation without such a label. What is left is still checked in full."""
    return _CITATION_LABEL.sub("", citation.strip())


def provision_number(citation: str) -> Optional[str]:
    """ "BCOBS 2.3.1AR(2)" -> "2.3.1A". None if it does not look like a citation."""
    match = _CITATION.match(" ".join(citation.split()))
    return match.group(2) + match.group(3) if match else None


def check_citation(
    quote: str, citation: str, claimed_type: str, source_text: str
) -> CitationCheck:
    """Check the model's quote, provision and R/G label for one rule against the source."""
    check = CitationCheck()
    provisions = parse_provisions(source_text)

    if len(normalise(quote).split()) < MIN_SOURCE_QUOTE_WORDS:
        check.issues.append(f"Source quote is shorter than {MIN_SOURCE_QUOTE_WORDS} words")
    elif not quote_in_text(quote, source_text):
        check.issues.append("Source quote not found verbatim in the source")
    else:
        check.quote_verified = True

    provision, cited_letter, labels = _find_provision(citation, provisions)
    if provision is None:
        check.issues.append(f"Cited provision {citation!r} does not exist in the source")
        return check

    check.source_type = provision.provision_type
    if claimed_type != provision.provision_type:
        check.issues.append(
            f"Model classified {provision.provision_id} as {claimed_type}; "
            f"the source marks it {provision.provision_type}"
        )
    if cited_letter and cited_letter != provision.provision_type:
        check.issues.append(
            f"Citation {citation!r} uses the wrong type letter; "
            f"the source marks it {provision.provision_type}"
        )

    paragraphs = provision.paragraphs
    if labels and labels[0] not in paragraphs:
        check.issues.append(f"{provision.provision_id} has no paragraph ({labels[0]})")
    elif check.quote_verified and not quote_in_text(quote, provision.text):
        found = [p.provision_id for p in provisions.values() if quote_in_text(quote, p.text)]
        where = f"it is in {', '.join(found)}" if found else "it spans several provisions"
        check.issues.append(f"Quote is not in the cited provision {citation!r}; {where}")
    elif check.quote_verified and labels:
        # A quote from the shared opening words supports every paragraph. One that sits
        # entirely inside a different paragraph supports the wrong one.
        other = [
            label
            for label, text in paragraphs.items()
            if label != labels[0] and quote_in_text(quote, text)
        ]
        if other and not quote_in_text(quote, paragraphs[labels[0]]):
            check.issues.append(f"Quote is from paragraph ({other[0]}), not ({labels[0]})")
        else:
            check.provision_verified = True
    elif check.quote_verified:
        check.provision_verified = True
    return check


def uncovered_provisions(
    citations: list[tuple[str, str]], source_text: str
) -> list[tuple[Provision, Optional[str]]]:
    """Provisions, by sub-paragraph where there are any, that no citation covers.

    ``citations`` are (provision_id, quote) pairs that already passed ``check_citation``. One
    without a sub-paragraph covers only the sub-paragraphs its quote overlaps, so a rule quoting
    just the shared opening words cannot hide that the rest was skipped.
    """
    provisions = parse_provisions(source_text)
    covered: set[tuple[str, Optional[str]]] = set()
    for citation, quote in citations:
        provision, _, labels = _find_provision(citation, provisions)
        if provision is None:
            continue
        paragraphs = provision.paragraphs
        if not paragraphs:
            covered.add((provision.provision_id, None))
        elif labels:
            covered.add((provision.provision_id, labels[0]))
        else:
            covered |= {
                (provision.provision_id, label)
                for label, text in paragraphs.items()
                if quote_in_text(quote, text) or quote_in_text(text, quote)
            }
    return [
        (provision, label)
        for provision in provisions.values()
        for label in (provision.paragraphs or [None])
        if (provision.provision_id, label) not in covered
    ]


def cites(citation: str, provision: Provision, label: Optional[str]) -> bool:
    """True if the citation names this provision, and this sub-paragraph if it names one."""
    found, _, labels = _find_provision(citation, {provision.provision_id: provision})
    return found is not None and (not labels or labels[0] == label)
