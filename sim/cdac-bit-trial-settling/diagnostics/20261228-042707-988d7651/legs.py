#!/usr/bin/env python3
"""Issue #1361 single-corner probe legs: run ONE `ngspice -b` of the
ff_27c_1.80v bit 8/rise deck committed for record 20261001-140017-7487784
under a named combination of {ngspice binary, open_pdks pin, .spiceinit,
deck mechanics}, and write the exact deck, the init file and the raw log
beside this record. One invocation = one leg = one simulator run; nothing
here loops over corners or runs anything in parallel.

Usage: python3 legs.py --list
       python3 legs.py <leg> <outdir>

Every leg is the same corner (ff / 27 C / 1.80 V) and the same row (bit 8,
rise); legs differ only in the factors named in the leg id. `A` runs the
committed deck byte-for-byte (its `.lib` path names the predecessor's own
volare-era install, which this host still carries); every other deck is that
deck with its `.lib` card re-aimed at the pinned install, plus at most one
`.options num_threads=1` card.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WT = HERE.parents[3]  # <repo>/sim/cdac-bit-trial-settling/diagnostics/<id>/
SIM = WT / "sim"
sys.path.insert(0, str(SIM))

from harness import measure, pdk  # noqa: E402

PREDECESSOR = "20261001-140017-7487784"
CID = "ff_27c_1.80v"
COMMITTED = SIM / "cdac-bit-trial-settling" / "corners" / PREDECESSOR / f"{CID}.spice"
HARNESS_INIT = SIM / "spiceinit"
LIB_REL = "sky130A/libs.tech/combined/sky130.lib.spice"

EXPECT_PIN = {
    "c6d73a3": "c6d73a35f524070e85faff4a6a9eef49553ebc2b",
    "f6eeac7": "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7",
}
PDK_ROOTS = {"c6d73a3": "/home/ubuntu/.volare", "f6eeac7": "/home/ubuntu/.ciel"}

#: The host's pinned simulator is a wrapper (`~/.local/bin/ngspice`) that
#: exports SPICE_LIB_DIR and execs the binary below; `ngspice` on PATH is how
#: toolchain.run_ngspice() reaches it, so that is how the ngspice-47 legs
#: invoke it too. The other two binaries are addressed directly.
BINARIES = {
    "bin47": {
        "argv": ["ngspice"],
        "wrapper": "/home/ubuntu/.local/bin/ngspice",
        "binary": "/home/ubuntu/.local/opt/ngspice-47p1/bin/ngspice",
        "env": {},
    },
    "bin46": {
        "argv": ["/tmp/loom-1361-ngspice46/install/bin/ngspice"],
        "wrapper": None,
        "binary": "/tmp/loom-1361-ngspice46/install/bin/ngspice",
        "env": {"SPICE_LIB_DIR": "/tmp/loom-1361-ngspice46/install/share/ngspice"},
    },
    "bin42": {
        "argv": ["/usr/bin/ngspice"],
        "wrapper": None,
        "binary": "/usr/bin/ngspice",
        "env": {},
    },
}

NAMES = ["t_settle_50", "t_settle_90", "t_settle_99", "vtop_confirm"]
TIMEOUT_S = 900.0


def sha256_file(path: Path | str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def init_lines(kind: str) -> list[str]:
    """The exact `.spiceinit` content of an init variant, as file lines."""
    harness = HARNESS_INIT.read_text().split("\n")
    if kind == "harness":
        return harness
    klu = [i for i, line in enumerate(harness) if line.split()[:2] == ["option", "klu"]]
    assert len(klu) == 1, klu
    if kind == "harness-noklu":
        return [line for i, line in enumerate(harness) if i != klu[0]]
    if kind == "klt-pin":
        return ["set num_threads=1", ""]
    if kind == "none":
        return [""]
    # "pin+<setting>": klt's thread pin plus ONE harness setting line, copied
    # verbatim from sim/spiceinit -- each differs from "klt-pin" in one line.
    head = kind.partition("+")[0]
    if head == "pin":
        wanted = {"hsa": "ngbehavior", "nomodcheck": "ng_nomodcheck",
                  "skywaterpdk": "skywaterpdk", "noinit": "noinit"}[kind.partition("+")[2]]
        hits = [line for line in harness
                if len(line.split()) > 1 and line.split()[1].split("=")[0] == wanted]
        assert len(hits) == 1, (kind, hits)
        return ["set num_threads=1", hits[0], ""]
    raise ValueError(kind)


def deck_text(kind: str, pin: str, lib_path: Path) -> str:
    """The exact deck of a deck variant."""
    base = COMMITTED.read_text()
    if kind == "committed":
        assert pin == "c6d73a3"
        return base
    lines = base.split("\n")
    hits = [i for i, line in enumerate(lines) if line.strip().lower().startswith(".lib ")]
    assert len(hits) == 1, hits
    path, section = lines[hits[0]].split()[1:]
    assert path.endswith("/" + LIB_REL) and section == "ff", (path, section)
    lines[hits[0]] = f".lib {lib_path} {section}"
    if kind == "lib":
        return "\n".join(lines)
    if kind == "lib+num_threads":
        temp = [i for i, line in enumerate(lines) if line.strip().startswith(".temp ")]
        assert len(temp) == 1, temp
        lines.insert(temp[0] + 1, ".options num_threads=1")
        return "\n".join(lines)
    raise ValueError(kind)


# leg id -> (binary, pin, init variant, deck variant)
LEGS = {
    "A_bin47_pdk-c6d73a3_init-harness_deck-committed": ("bin47", "c6d73a3", "harness", "committed"),
    "B_bin47_pdk-f6eeac7_init-harness_deck-lib": ("bin47", "f6eeac7", "harness", "lib"),
    "C_bin47_pdk-f6eeac7_init-harness-noklu_deck-lib": ("bin47", "f6eeac7", "harness-noklu", "lib"),
    "F_bin47_pdk-f6eeac7_init-harness_deck-lib-numthreads": ("bin47", "f6eeac7", "harness", "lib+num_threads"),
    "H_bin47_pdk-f6eeac7_init-klt-pin_deck-lib-numthreads": ("bin47", "f6eeac7", "klt-pin", "lib+num_threads"),
    "H0_bin47_pdk-f6eeac7_init-none_deck-lib-numthreads": ("bin47", "f6eeac7", "none", "lib+num_threads"),
    "H1_bin47_pdk-f6eeac7_init-klt-pin+hsa_deck-lib-numthreads": ("bin47", "f6eeac7", "pin+hsa", "lib+num_threads"),
    "H2_bin47_pdk-f6eeac7_init-klt-pin+nomodcheck_deck-lib-numthreads": ("bin47", "f6eeac7", "pin+nomodcheck", "lib+num_threads"),
    "H3_bin47_pdk-f6eeac7_init-klt-pin+skywaterpdk_deck-lib-numthreads": ("bin47", "f6eeac7", "pin+skywaterpdk", "lib+num_threads"),
    "H4_bin47_pdk-f6eeac7_init-klt-pin+noinit_deck-lib-numthreads": ("bin47", "f6eeac7", "pin+noinit", "lib+num_threads"),
    "I_bin47_pdk-f6eeac7_init-harness-noklu_deck-lib-numthreads": ("bin47", "f6eeac7", "harness-noklu", "lib+num_threads"),
    "K_bin47_pdk-f6eeac7_init-klt-pin_deck-lib": ("bin47", "f6eeac7", "klt-pin", "lib"),
    "F_bin47_pdk-f6eeac7_init-harness_deck-lib-numthreads": ("bin47", "f6eeac7", "harness", "lib+num_threads"),
    "DH_bin46_pdk-f6eeac7_init-klt-pin_deck-lib-numthreads": ("bin46", "f6eeac7", "klt-pin", "lib+num_threads"),
    "EH_bin42_pdk-f6eeac7_init-klt-pin_deck-lib-numthreads": ("bin42", "f6eeac7", "klt-pin", "lib+num_threads"),
    "D_bin46_pdk-f6eeac7_init-harness_deck-lib": ("bin46", "f6eeac7", "harness", "lib"),
    "D0_bin46_pdk-c6d73a3_init-harness_deck-committed": ("bin46", "c6d73a3", "harness", "committed"),
    "E_bin42_pdk-f6eeac7_init-harness_deck-lib": ("bin42", "f6eeac7", "harness", "lib"),
}


def resolve_pdk(pin: str) -> pdk.PdkInfo:
    os.environ["PDK_ROOT"] = PDK_ROOTS[pin]
    os.environ.pop("PDK", None)
    info = pdk.resolve()
    assert info.found, info.error
    stamp = pdk.resolved_commit_verified(info)
    assert stamp == EXPECT_PIN[pin], (pin, stamp)
    return info


def run(leg: str, outdir: Path) -> dict:
    binary, pin, init, deck = LEGS[leg]
    spec = BINARIES[binary]
    info = resolve_pdk(pin)
    # The harness spells the library path as <root>/<variant>/<lib>; the
    # re-aimed .lib card uses exactly that string (no symlink resolution).
    assert str(info.ngspice_lib) == f"{PDK_ROOTS[pin]}/{LIB_REL}", info.ngspice_lib
    text = deck_text(deck, pin, info.ngspice_lib)
    lines = init_lines(init)
    scratch = outdir / f"scratch-{leg}"
    if scratch.exists():
        shutil.rmtree(scratch)
    scratch.mkdir(parents=True)
    (scratch / ".spiceinit").write_text("\n".join(lines))
    (scratch / f"{leg}.spice").write_text(text)
    env = {**os.environ, **spec["env"]}
    argv = [*spec["argv"], "-b", f"{leg}.spice"]
    started = time.time()
    proc = subprocess.run(argv, cwd=scratch, capture_output=True, text=True,
                          env=env, timeout=TIMEOUT_S)
    elapsed = time.time() - started
    log = proc.stdout + proc.stderr
    stem = f"{CID}.{leg}"
    (outdir / f"{stem}.log").write_text(log)
    (outdir / f"{stem}.deck.spice").write_text(text)
    (outdir / f"{stem}.spiceinit").write_text("\n".join(lines))
    shutil.rmtree(scratch)
    parsed = measure.parse(log, NAMES, anchored=False)
    version = subprocess.run([*spec["argv"][:1], "--version"], capture_output=True,
                             text=True, env=env).stdout
    banner = [line.strip("* ") for line in log.splitlines() if line.startswith("**")][:3]
    out = {
        "leg": leg,
        "factors": {"binary": binary, "pin": pin, "init": init, "deck": deck},
        "argv": argv,
        "cwd": "scratch dir (removed after the run)",
        "returncode": proc.returncode,
        "wall_s": round(elapsed, 2),
        "host": socket.gethostname(),
        "binary_sha256": sha256_file(spec["binary"]),
        "binary_path": spec["binary"],
        "wrapper_sha256": sha256_file(spec["wrapper"]) if spec["wrapper"] else None,
        "wrapper_path": spec["wrapper"],
        "env_extra": spec["env"],
        "ngspice_version": "\n".join(banner) or version.splitlines()[1:3],
        "pdk_root": PDK_ROOTS[pin],
        "open_pdks_stamp": pdk.resolved_commit_verified(info),
        "models_lib_sha256": sha256_file(info.ngspice_lib),
        "spiceinit_lines": lines,
        "deck_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "committed_deck_sha256": sha256_file(COMMITTED),
        "values_s": parsed,
        "missing": measure.missing(parsed, NAMES),
        "log_sha256": hashlib.sha256(log.encode()).hexdigest(),
        "warnings_errors": [line for line in log.splitlines()
                            if re.search(r"warning|error", line, re.IGNORECASE)],
    }
    (outdir / f"{stem}.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


def main() -> int:
    if len(sys.argv) == 2 and sys.argv[1] == "--list":
        for leg in LEGS:
            print(leg)
        return 0
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    leg, outdir = sys.argv[1], Path(sys.argv[2]).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    out = run(leg, outdir)
    t99 = out["values_s"].get("t_settle_99")
    ns = f"{t99 * 1e9:.5f}" if t99 is not None else "MISSING"
    banner = out["ngspice_version"][0] if out["ngspice_version"] else "?"
    print(f"{leg}: rc={out['returncode']} t_settle_99 = {ns} ns ({banner}) "
          f"wall={out['wall_s']}s")
    print(f"  values_s = {json.dumps(out['values_s'])}")
    if out["warnings_errors"]:
        print(f"  warnings/errors in log: {len(out['warnings_errors'])}")
    return 0 if t99 is not None and out["returncode"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
