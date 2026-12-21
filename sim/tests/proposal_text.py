"""The one comment/fence-stripping regex and `visible_text()` shared by the
proposal-guard tests (issue #1302).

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
record ids. `sim/tests/test_proposal_text.py` pins both behaviours and fails if
a test file grows its own copy again.
"""

from __future__ import annotations

import re

STRIP_COMMENTS_AND_FENCES_RE = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|^ *(?P<ticks>`{3,})[^\n]*\n.*?(?:^ *(?P=ticks)`*[ \t]*$|\Z)"
    r"|^ *(?P<tildes>~{3,})[^\n]*\n.*?(?:^ *(?P=tildes)~*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)


def visible_text(text: str) -> str:
    return STRIP_COMMENTS_AND_FENCES_RE.sub(
        lambda m: re.sub(r"[^\n]", " ", m.group(0)), text
    )
