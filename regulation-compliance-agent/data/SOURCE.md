# Source provenance

`bcobs_2.txt` holds two sections of the public FCA Handbook, copied verbatim. Provision numbers
are laid out as headings and effective-date stamps are removed.

| Section | URL | Retrieved | Page said "last updated" |
|---|---|---|---|
| BCOBS 2.2 The fair, clear and not misleading rule | https://handbook.fca.org.uk/handbook/bcobs2/bcobs2s2 | 2026-12-17 | 28/02/2025 |
| BCOBS 2.3 Other general requirements for communications and financial promotions | https://handbook.fca.org.uk/handbook/bcobs2/bcobs2s3 | 2026-12-18 | 11/12/2026 |

The wording of both sections was compared with the live pages by hash on 2026-12-18 and matched.
BCOBS 2.3.9 is not in the file because the page did not show it.

Public regulatory text, no client data. Not legal advice.

Why these sections: they are short enough to extract in one call and cover most faults in the
example ad. 2.2 covers misleading claims and "guaranteed" wording. 2.3 covers benefits stated without
relevant risks, the firm's name, omissions, comparisons and interest-rate statements.

Not covered: there is no specific rule on urgency or scarcity wording ("places are limited"), and
investment products fall under other parts of the Handbook.

The app parses headings in the form `BCOBS 2.2.1 R` to check citations, so keep that layout if the
text is updated. `SOURCE_SCOPE` in `regcheck/extract.py` describes what this source covers. It is
hand-written, not FCA text, and must be updated with the source.
