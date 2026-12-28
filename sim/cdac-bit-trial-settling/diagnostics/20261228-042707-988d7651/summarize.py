#!/usr/bin/env python3
"""Render the per-leg evidence of record 20261228-042707-988d7651 from the
committed leg files beside it (no simulation): each local leg's
`ff_27c_1.80v.<leg>.json` / `.log` / `.deck.spice` / `.spiceinit`, and each
`klt sim` leg's `.summary.json` / `.report.json` / `.klt-log-ngspice.log` /
`.klt-deck-corner.cir`.

Usage: python3 summarize.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WT = HERE.parents[3]
sys.path.insert(0, str(HERE))
import legs  # noqa: E402  (the leg table, for the init/deck labels)

CID = "ff_27c_1.80v"
OLD_NS = 10.51210


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def log_facts(log: str) -> dict:
    solver = next((line.strip() for line in log.splitlines() if line.startswith("Using ")), "?")
    compat = next((line.strip() for line in log.splitlines() if "compatibility mode" in line.lower()), "?")
    checked = [line.strip() for line in log.splitlines() if line.startswith("Checking parameters")]
    clamps = [line.strip() for line in log.splitlines() if line.startswith("Warning: A2")]
    rows = next((line.strip().replace("No. of Data Rows : ", "") for line in log.splitlines()
                 if line.startswith("No. of Data Rows")), "?")
    return {"solver": solver.replace("Using ", "").replace(" as Direct Linear Solver", ""),
            "compat": "hs a" if "hs a" in compat else ("none" if "No compatibility" in compat else compat),
            "checked": checked, "clamp": clamps, "rows": rows}


def init_label(lines: list[str]) -> str:
    keys = [tuple(line.split()[:2]) for line in lines]
    harness = [tuple(line.split()[:2]) for line in legs.init_lines("harness") if line.strip() and not line.startswith("*")]
    if not keys:
        return "none"
    if keys == harness:
        return "harness"
    if keys == [("set", "num_threads=1")]:
        return "pin"
    if keys == [("set", "num_threads=1")] + harness[:1]:
        return "pin+hsa"
    if keys == [("set", "num_threads=1"), ("set", "ng_nomodcheck")]:
        return "pin+nomodcheck"
    if keys == [("set", "num_threads=1"), ("set", "skywaterpdk")]:
        return "pin+skywaterpdk"
    if keys == [("set", "num_threads=1"), ("option", "noinit")]:
        return "pin+noinit"
    if keys == [k for k in harness if k != ("option", "klu")]:
        return "harness-klu"
    return "?".join(" ".join(k) for k in keys)


def local_legs() -> list[dict]:
    out = []
    for path in sorted(HERE.glob(f"{CID}.*.json")):
        if path.name.endswith((".summary.json", ".report.json", ".request.json")) or ".klt-" in path.name:
            continue
        d = json.loads(path.read_text())
        log = (HERE / f"{CID}.{d['leg']}.log").read_text()
        init = [line for line in d["spiceinit_lines"] if line.strip() and not line.strip().startswith("*")]
        out.append({
            "leg": d["leg"], "kind": "local", "t99_s": d["values_s"]["t_settle_99"],
            "banner": d["ngspice_version"][0].strip("* ").split(" :")[0],
            "binary_sha": d["binary_sha256"], "binary_path": d["binary_path"],
            "pin": d["open_pdks_stamp"],
            "init": init, "deck": legs.LEGS[d["leg"]][3],
            "deck_sha": d["deck_sha256"], "host": d["host"],
            "job": "--", "wall_s": d["wall_s"], **log_facts(log),
            "log": HERE / f"{CID}.{d['leg']}.log",
            "files": [HERE / f"{CID}.{d['leg']}{suffix}" for suffix in (".log", ".deck.spice", ".spiceinit", ".json")],
        })
    return out


def klt_legs() -> list[dict]:
    out = []
    for path in sorted(HERE.glob(f"{CID}.*.summary.json")):
        d = json.loads(path.read_text())
        report = json.loads((HERE / f"{CID}.{d['leg']}.report.json").read_text())
        env = report.get("environment") or {}
        remote = d["remote"] or {}
        worker = remote.get("worker_environment") or {}
        sim = worker.get("simulator") or {}
        init_block = worker.get("ngspice_init") or d["ngspice_init"] or {}
        init = init_block.get("lines") or []
        log_path = HERE / f"{CID}.{d['leg']}.klt-log-ngspice.log"
        log = log_path.read_text()
        deck = HERE / f"{CID}.{d['leg']}.klt-deck-corner.cir"
        if sim:
            banner = next((line for line in sim.get("version_banner", "").splitlines() if "ngspice-" in line), "?")
            binary_sha, binary_path = sim.get("binary_sha256") or "?", sim.get("selected_path")
            pin = ((worker.get("pdk") or {}).get("stamp_text") or "--").split()[-1]
            host = f"{remote.get('instance_type')}, {worker.get('cpu_model')}"
        else:
            # The local backend runs the client's own simulator. On this host
            # `ngspice` on PATH is a wrapper script, and that wrapper is the
            # file klt hashed (engine_build.binary_sha256).
            banner = next((line for line in (env.get("engine_build") or {}).get("version_banner", "").splitlines()
                           if "ngspice-" in line), "?")
            binary_sha = (env.get("engine_build") or {}).get("binary_sha256") or "?"
            binary_path = f"{env.get('ngspice_binary')} (wrapper script digest)"
            lib = next((line.split()[1] for line in deck.read_text().splitlines()
                        if line.startswith(".lib ")), "")
            sources = Path(lib).parents[2] / "SOURCES"
            pin = sources.read_text().split()[-1] if sources.is_file() else "--"
            host = "loom-crew-5 (client host, local backend)"
        out.append({
            "leg": d["leg"], "kind": "klt/" + str(d["backend_resolved"].get("resolved")),
            "t99_s": d["values_s"]["t_settle_99"],
            "banner": banner.strip("* ").split(" :")[0],
            "binary_sha": binary_sha, "binary_path": binary_path,
            "pin": pin,
            "init": init, "deck": "replay body via klt (`.options num_threads=1`, `.param` cards, `.include`)",
            "deck_sha": sha(deck), "host": host,
            "job": remote.get("job_id") or "--", "wall_s": remote.get("elapsed_seconds"), **log_facts(log),
            "init_source": init_block.get("source"),
            "log": log_path,
            "files": [HERE / f"{CID}.{d['leg']}{suffix}" for suffix in
                      (".klt-log-ngspice.log", ".klt-deck-corner.cir", ".tb.spice", ".request.json", ".report.json", ".summary.json")],
        })
    return out


def main() -> None:
    legs_ = local_legs() + klt_legs()
    print("| leg | route | ngspice | PDK | init | solver (log) | `ng_nomodcheck` | A2 clamp warning | t_settle_99 (ns) | vs 10.51210 |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for d in legs_:
        label = init_label(d["init"])
        ns = d["t99_s"] * 1e9
        print(f"| `{d['leg']}` | {d['kind']} | {d['banner']} | `{d['pin'][:7]}` | {label} | {d['solver']} | "
              f"{'yes' if label in ('harness', 'harness-klu', 'pin+nomodcheck') else 'no'} | "
              f"{'yes' if d['clamp'] else 'no'} | {ns:.5f} | {ns - OLD_NS:+.5f} |")
    print("\nInit sets (exact `.spiceinit` setting lines; comments omitted here, present in the committed files):")
    seen = {}
    for d in legs_:
        seen.setdefault(init_label(d["init"]), d["init"])
    for label in ("none", "pin", "pin+hsa", "pin+nomodcheck", "pin+skywaterpdk", "pin+noinit", "harness-klu", "harness"):
        if label in seen:
            body = "; ".join(l.split(";")[0].strip() for l in seen[label]) or "(ngspice read no init file)"
            print(f"- `{label}`: {body}")
    print("\nLeg provenance:")
    for d in legs_:
        parts = [f"{d['host']}; job {d['job']}; binary sha256 `{d['binary_sha']}` ({d['binary_path']}); "
                 f"PDK stamp `{d['pin']}`; executed deck sha256 `{d['deck_sha']}`; data rows {d['rows']}; "
                 f"models checked by BSIM4: {len(d['checked'])}"]
        if d["checked"]:
            parts.append(f"`{d['checked'][0].replace('Checking parameters for BSIM 4.5 model ', '')}`")
        if d.get("init_source"):
            parts.append(f"worker `ngspice_init.source` = `{d['init_source']}`")
        print(f"- `{d['leg']}`: " + "; ".join(parts))
    print("\nFile inventory (sha256):")
    for path in sorted(HERE.iterdir()):
        if path.is_file() and path.name != "summarize.py":
            print(f"- `{sha(path)}` `{path.name}`")


if __name__ == "__main__":
    main()
