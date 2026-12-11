"""Parse `let <name> = <expr>` / `print <name>` output from an ngspice batch
log into a {name: float} dict.

ngspice's `print <var>` (inside a .control block, after the var has been
`let`) writes a line shaped exactly `name = 1.234500e+00` -- this is more
robust across ngspice versions than `.measure`, which does not support the
plain `op` analysis type at all (verified against the locally installed
ngspice-47; `.measure op ...` errors with "unrecognized analysis type").

`parse()` defaults to a right-anchored match (nothing may trail the value),
which is correct for the plain `.meas tran X find ...` / `print`-style lines
above but rejects ngspice's TRIG/TARG crossing-based `.meas` lines outright
(silently yielding no match, not an exception): those print extra
" targ=... trig=..." context on the SAME line as `name = value`. Pass
`anchored=False` for that shape (issue #229 -- previously duplicated as a
private `_parse_trig_targ()` across three sim/ run scripts).

Only FINITE values are accepted (issue #569). The value regex already keeps
literal `nan`/`inf` tokens out, but an exponent-overflow token such as
`1e999` / `-1e999` still matches it and `float()` turns it into +-inf. Such
a value is treated exactly like an unconvertible token: it is skipped (so a
later, finite occurrence of the same name may still be taken -- the
first-*successful*-value rule) and, if no finite value follows, the name is
reported by `missing()`. A non-finite number therefore never reaches a
caller's threshold/margin/power arithmetic as if it were a measurement.
"""

from __future__ import annotations

import math
import re

_LINE_RE = re.compile(r"^(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?P<value>[-+0-9.eE]+)\s*$")
_PREFIX_LINE_RE = re.compile(r"^(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?P<value>[-+0-9.eE]+)")


def parse_tokens(log_text: str, names: list[str], *, anchored: bool = True) -> dict[str, str]:
    """Return the first finite token for each name, preserving its printed precision."""
    line_re = _LINE_RE if anchored else _PREFIX_LINE_RE
    wanted = set(names)
    out: dict[str, str] = {}
    for line in log_text.splitlines():
        m = line_re.match(line.strip())
        if not m:
            continue
        name = m.group("name")
        if name in wanted and name not in out:
            try:
                value = float(m.group("value"))
            except ValueError:
                continue
            if not math.isfinite(value):
                continue
            out[name] = m.group("value")
    return out


def parse(log_text: str, names: list[str], *, anchored: bool = True) -> dict[str, float]:
    return {name: float(token) for name, token in parse_tokens(log_text, names, anchored=anchored).items()}


def missing(parsed: dict[str, float], names: list[str]) -> list[str]:
    return [n for n in names if n not in parsed]
