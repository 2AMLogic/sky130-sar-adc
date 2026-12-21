"""The comment/fence-stripping regex, `visible_text()` and `numbered_items()`
shared by the proposal-guard tests (issues #1302 and #1305).

Ten guards under `sim/tests/` read `docs/chipalooza/challenge-4-proposal.md`
and grade what a reader of the rendered document sees, so they first blank the
text a reader does not see: HTML comments (a commented-out stale claim, say)
and fenced code blocks. Each of the ten carried a byte-identical copy of that
regex and seven of them the same one-line `visible_text()` wrapper, so a fix
to one copy -- an unterminated-fence edge case, say -- had to be replicated
ten times, and a copy that missed it graded the document on different text
than its siblings.

Two behaviours, and they are not interchangeable:

- `visible_text(text)` masks each invisible region character for character,
  replacing every non-newline character with a space. The result has the
  input's length and line structure, so a line number or offset taken on it
  names a line of the document itself.
  `test_proposal_dr031_ratification.py` and
  `test_proposal_top_level_layout.py` report such line numbers.
- `STRIP_COMMENTS_AND_FENCES_RE.sub(" ", text)` replaces each whole match with
  one space, newlines included, so offsets into the result are not the
  document's. Three guards (`test_proposal_absent_markers.py`,
  `test_proposal_absolute_limits.py`, `test_proposal_repro_commands.py`) only
  slice a section body out of the result and report no line numbers, so they
  keep that form.

Inline code is visible text: the guards grade backticked paths, versions and
record ids.

Section 7 lists its open items under numbered headings, `7. **The comparator's
reset phase ...`, and seven guards each slice an item out of it. Each carried
the same `ITEM_HEADING_RE` and its own loop finding the next heading or the end
of the body, so a change to the heading grammar took seven synchronized edits,
and a copy that missed one graded a different slice of the same proposal.
`numbered_items(body)` is the one copy: it yields `(number, text)` per heading
in document order, the text running from the heading to the next one or to the
end of `body`. It yields the number as written and yields duplicates, because
the guards' rules for a repeated or zero-padded number differ on purpose and
stay at their call sites: four build `int`-keyed dictionaries where the last
duplicate wins, `test_proposal_review_schedule.py` keys on the string and
keeps the first, `test_proposal_klt_release_gate.py` wants the first heading
numbered exactly `1` or `""`, and `test_proposal_t1_and_plots.py` wants the
first item equal to its integer or raises.

`sim/tests/test_proposal_text.py` pins each behaviour and fails if a test file
grows its own copy again.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

STRIP_COMMENTS_AND_FENCES_RE = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|^ *(?P<ticks>`{3,})[^\n]*\n.*?(?:^ *(?P=ticks)`*[ \t]*$|\Z)"
    r"|^ *(?P<tildes>~{3,})[^\n]*\n.*?(?:^ *(?P=tildes)~*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)

ITEM_HEADING_RE = re.compile(r"^(\d+)\.[ \t]+\*\*", re.MULTILINE)


def visible_text(text: str) -> str:
    return STRIP_COMMENTS_AND_FENCES_RE.sub(
        lambda m: re.sub(r"[^\n]", " ", m.group(0)), text
    )


def numbered_items(body: str) -> Iterator[tuple[str, str]]:
    """Yield `(number, text)` for each numbered item heading in `body`.

    A heading is a line opening with its number, a dot, whitespace and `**`.
    `text` runs from that heading to the next one, or to the end of `body`.
    """
    headings = list(ITEM_HEADING_RE.finditer(body))
    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        yield heading.group(1), body[heading.start() : end]
