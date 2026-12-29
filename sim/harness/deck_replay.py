"""Check batch provenance and read unit-bound ngspice logs for a deck-list replay."""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import evidence, klt_sim, toolchain


def worker_info(report: dict, pdk_variant: str, open_pdks_commit: str) -> dict:
    """Run-level facts of one complete batch job on the target PDK, or raise."""
    info = klt_sim.run_info(report)
    if info["resolved_backend"] not in ("batch", None) or info["sharded"] or not info["job_id"]:
        raise ValueError("expected a single batch job with a job ID")
    job, remote = info["jobs"][0], info["remote"]
    if (remote.get("provider") != "aws-batch-fleet" or report.get("backend") != "batch"
            or report.get("mode") != "decks" or remote.get("shards")):
        raise ValueError("expected a batch deck-list report")
    if (job["state"] != "done" or str(job["exit_code"]) != "0"
            or report.get("status") != "pass" or report.get("error")):
        raise ValueError(f"batch job incomplete ({job['state']}, exit {job['exit_code']})")
    klt_sim.job_klt_versions(job)
    waited = (remote.get("capacity_wait") or {}).get("requested_s")
    if not klt_sim.finite(waited) or waited < 600:
        raise ValueError("missing batch capacity wait of at least 600 seconds")
    worker = remote["worker_environment"]
    pdk = worker.get("pdk") or {}
    if pdk.get("variant") != pdk_variant or klt_sim.executed_pdk_stamp(pdk) != f"open_pdks {open_pdks_commit}":
        raise ValueError(f"expected executing PDK {pdk_variant} @ {open_pdks_commit}, got {info['worker_pdk']}")
    digest = info["worker_ngspice_binary_sha256"]
    if not digest or digest != worker["simulator"].get("binary_sha256"):
        raise ValueError("missing or inconsistent executing worker binary SHA-256")
    version = info["worker_ngspice"]
    floor = json.loads((toolchain.SIM_DIR / "toolchain.json").read_text())["ngspice_min_major"]
    banner = report["environment"]["engine_build"].get("version_banner") or ""
    if (not re.fullmatch(r"ngspice-\d+", version or "") or int(version.split("-")[1]) < floor
            or klt_sim.ngspice_from_banner(banner) != version):
        raise ValueError("missing or unsupported executing ngspice version")
    return info


def unit_log(unit: dict, out: Path, deck: str) -> str:
    """Read this unit's streams and match ngspice's circuit title to the submitted deck."""
    uid = unit["id"]
    unit_dir = out.resolve() / uid
    streams = []
    for stream in ("stdout", "stderr"):
        name = unit.get(stream)
        if not isinstance(name, str) or not name:
            raise ValueError(f"{uid}: missing {stream} path")
        path = (out / name).resolve()
        if not path.is_relative_to(unit_dir) or not path.is_file():
            raise ValueError(f"{uid}: expected {stream} in {unit_dir}")
        digest = unit.get(f"{stream}_sha256")
        if digest is not None and evidence.sha256_bytes_file(path) != digest:
            raise ValueError(f"{uid}: {stream} digest differs from the batch report")
        streams.append(path)
    if streams[0].samefile(streams[1]):
        raise ValueError(f"{uid}: stdout and stderr name the same file")
    text = "".join(path.read_text() for path in streams)
    titles = [line.casefold() for line in text.splitlines() if line.casefold().startswith("circuit:")]
    if titles != ["circuit: " + deck.split("\n", 1)[0].casefold()]:
        raise ValueError(f"{uid}: circuit header differs from the submitted deck")
    return text
