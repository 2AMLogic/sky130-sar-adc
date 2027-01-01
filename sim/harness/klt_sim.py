"""One `klt sim` submit path for every batch campaign driver (issue #865).

A campaign driver's job is to build a deck and a request and to decode the
report it gets back. The part in between -- write the request, run `klt sim`,
read the JSON report off stdout (or scan stderr for the error envelope the
client writes there, behind its own warnings), refuse an error envelope
rather than read it as zero
corners, cache the report so a resumed campaign does not re-spend fleet
capacity -- is identical for every campaign, and lives here.

It is here because the four drivers that had their own copy had already
drifted apart on the one thing a shared dispatch host cannot get wrong:
**fleet-capacity policy**. The Spot batch fleet is vCPU-budgeted (CLAUDE.md),
so a burst of submits is refused with `batch_no_capacity`; that refusal is
"no capacity right now", never "the design failed". Of the four copies, two
passed `--wait-for-capacity`, one set `batch.capacity_wait_s` plus a private
retry loop, and one passed nothing at all, which made a capacity refusal a
hard campaign failure. `submit()` below gives every non-`local` submit the
flag by default, so a new campaign inherits the policy instead of re-deciding
it.

The deck side of a request is shared here for the same reason (issue #1030):
`split_fragment()` cuts a committed stimulus/measurement fragment into the
three pieces a `klt sim` request needs them in (circuit body, `.meas` cards,
`.tran` arguments), asserted against the expected measurement names the
CALLING campaign passes in, and `saved_vectors()` reduces those cards to the
sorted save set. The reference-drive budget and the input sweep had each
carried a private copy of both, so a correction to card handling had to
reach two campaigns at once.

The request side of an OAT corners campaign is shared here for the same
reason (issues #1052, #1054): `oat_corners_from_points()` expands a grid of
`(process, temperature_c, supply_v)` tuples into the `corners` axis block
plus the Cartesian-complement `exclude` list (`klt sim` has no
one-at-a-time axis form), `oat_corners()` is the same expansion over
corner-id strings, and `build_oat_request()` assembles the `klt sim`
request dict around them. The six drivers that had each carried a private
copy of that assembly are thin wrappers over it now, so a request-schema
change is one edit, not six; the three that zip extra `params` rows against
the supply keep their own `corners` block and take only `exclude` from the
helper (issue #1341).

The local `klt --version` metadata probe used during record rendering is
shared here for the same reason (issue #1086): `client_version()` returns
the stripped version string when available and `CLIENT_VERSION_UNAVAILABLE`
when the client is absent, fails, or writes empty stdout, so a missing
local executable cannot abort record generation after a simulation report
already exists.

The executing-worker attribution a record renders right after `run_info()`
is shared here for the same reason (issue #1094): `executing_environment()`
takes the submitting host's provenance and one or more `run_info()` dicts and
returns the Environment block's PDK / ngspice lines, the two extras that say
whose they are, and the sentence that says the same in prose. The seven
batch drivers that had each carried a private copy had drifted four ways:
two filled the block's two lines independently and so labelled a half-known
run by the wrong host, four said in prose that the block named the
SUBMITTING host while it stamped the worker's values, six re-parsed and
re-hardcoded `"sky130A @ ..."` over a string `run_info()` had already
formatted, and two compared the host's ngspice version by different rules.

Campaigns archive worker evidence before their scratch context closes.
`copy_corner_logs()` archives flat, slug-named ngspice logs (issue #1345).
It delegates to `copy_corner_artifacts()`, which also archives generated decks
and accepts the per-corner naming convention used by a campaign's records.

The check a replay makes on the `.spiceinit` its worker reports is shared
here for the same reason (issue #1401): `check_worker_init()` refuses a
report that lacks a setting line the request declared, and
`solver_init_sentence()` words what the report shows for the record. The
acquisition and CDAC handoff grid replays had each carried an identical
copy, and the end-of-SAMPLE replay called the handoff copy, for the
sentence through two forwarders of its own. Both functions read the
worker's REPORT of its init; whether ngspice applied those lines is a
separate claim, which a record makes or declines itself.

Stdlib plus one pure harness sibling (`corners.corner_id` -- string
formatting, still no PDK), and the subprocess runner is injectable
(`runner=`), so these paths are unit-testable without `klt`, the PDK or
the fleet.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Collection, Mapping, Sequence
from pathlib import Path

from .corners import corner_id, parse_corner_id

#: Seconds a non-`local` submit waits for fleet capacity instead of failing
#: the step. CLAUDE.md's host rule ("pass `--wait-for-capacity 600` on every
#: batch `klt sim`", 2am#6872); a caller that genuinely wants the old
#: fail-fast behaviour passes `capacity_wait_s=None`.
DEFAULT_CAPACITY_WAIT_S = 600.0

#: How much of a non-JSON `klt sim` failure is quoted in `SubmitError`. One
#: value for every campaign: the four private copies truncated at 600, 800,
#: 1200 and 600 characters respectively, which was drift, not a decision.
#: It is the TAIL that is quoted (issue #892): `klt` leads with install
#: warnings and per-job progress, so the head of a long stderr is the part
#: that says least about the failure.
ERROR_TEXT_CHARS = 1200

#: A full SHA-256 digest as `klt sim` reports one: 64 lowercase hex
#: characters and nothing else. Anything shorter, upper-case or prefixed is
#: not a digest a record may cite as the executing worker's binary.
SHA256_HEX = re.compile(r"[0-9a-f]{64}")

#: A shared fleet refuses a launch while it is at its concurrency cap, and
#: `klt sim` does not wait that refusal out itself in every pairing of client
#: and runner. Re-submitting to the SAME batch backend is the correct
#: response to these; any other submit error stops the campaign.
CAPACITY_MARKERS = ("BATCH_MAX_CONCURRENT_INSTANCES", "batch_no_capacity", "no capacity")


class SubmitError(RuntimeError):
    """A `klt sim` submission produced no usable report."""


def is_capacity_refusal(message: str) -> bool:
    """True when `message` is the fleet saying "not right now"."""
    return any(m.lower() in message.lower() for m in CAPACITY_MARKERS)


def envelope_from_stderr(text: str) -> dict | None:
    """The `klt` error envelope carried somewhere in `text`, or None.

    `klt` writes its error envelope to stderr, but not necessarily ALONE:
    install warnings and per-job progress lines are written there first, so
    `json.loads(stderr)` raises on a stream that does plainly contain an
    envelope (issue #892). That mattered twice over -- the refusal was
    reported as "no JSON report" (a client malfunction) instead of as the
    fleet's own `batch_no_capacity`, and `submit()`'s capacity retry, which
    is gated on a DECODED envelope, could never fire on that shape.

    So the stream is scanned rather than assumed: every line that opens a
    JSON object is a candidate, and the first one that decodes to a dict
    carrying an `"error"` key wins. Trailing text after the envelope is
    ignored; a candidate line that does not decode (a progress line that
    happens to start with `{`) is skipped rather than ending the scan.
    Deliberately not a strip-the-known-`klt:`-prefixes rule, which would
    be brittle against new wording.

    The `"error"` requirement is the point (issue #898): a report is a
    stdout artifact, so the only dict stderr has a documented reason to
    carry is an envelope. A non-envelope JSON object -- a progress or
    status dict at column 0 -- must neither stand in for a report nor mask
    a real envelope further down the stream; the scan walks past it to the
    envelope behind it, and a stream carrying no envelope yields None.
    """
    decoder = json.JSONDecoder()
    offset = 0
    for line in (text or "").splitlines(keepends=True):
        if line.startswith("{"):
            try:
                value, _ = decoder.raw_decode(text, offset)
            except ValueError:
                pass
            else:
                if isinstance(value, dict) and "error" in value:
                    return value
        offset += len(line)
    return None


def error_excerpt(text: str) -> str:
    """The `ERROR_TEXT_CHARS`-character TAIL of a failed client's output.

    Quoted only when no envelope decoded at all. The tail, not the head:
    see `ERROR_TEXT_CHARS`.
    """
    text = text or ""
    if len(text) <= ERROR_TEXT_CHARS:
        return text
    return "..." + text[-ERROR_TEXT_CHARS:]


#: Placeholder recorded in a simulation record's local client metadata field
#: when `klt --version` cannot be probed or returns empty stdout (issue #1086).
CLIENT_VERSION_UNAVAILABLE = "(klt --version unavailable)"


def default_runner(argv: list[str]) -> tuple[int, str, str]:
    """Run `argv`, returning `(returncode, stdout, stderr)`."""
    done = subprocess.run(argv, capture_output=True, text=True, check=False)
    return done.returncode, done.stdout, done.stderr


def client_version(*, runner=default_runner) -> str:
    """Local `klt --version`, or `CLIENT_VERSION_UNAVAILABLE` when absent.

    Used only for the submitting/rendering host's metadata field in evidence
    records -- never for worker-reported versions (`run_info(report)["jobs"]`)
    and never for simulation submission (where a missing client must still
    fail). Falling back on `OSError`, non-zero exit, or empty stdout ensures
    record rendering cannot abort after a simulation report already exists
    (issue #1086).
    """
    try:
        rc, out, _err = runner(["klt", "--version"])
    except OSError:
        return CLIENT_VERSION_UNAVAILABLE
    if rc != 0:
        return CLIENT_VERSION_UNAVAILABLE
    return (out or "").strip() or CLIENT_VERSION_UNAVAILABLE


def submit_argv(
    request_path: Path | str,
    outdir: Path | str,
    backend: str | None = None,
    *,
    capacity_wait_s: float | None = DEFAULT_CAPACITY_WAIT_S,
) -> list[str]:
    """The `klt sim` argv for one request.

    `--wait-for-capacity` is passed unless the backend is explicitly `local`
    (there is no fleet to wait for) or `capacity_wait_s` is None. With no
    explicit backend, `$KLT_SIM_BACKEND` decides -- which on a dispatch host
    is `batch`, so the flag must still be there.
    """
    argv = ["klt", "sim", str(request_path), "--format", "json", "-o", str(outdir)]
    if backend:
        argv += ["--backend", backend]
    if backend != "local" and capacity_wait_s is not None:
        argv += ["--wait-for-capacity", f"{capacity_wait_s:g}"]
    return argv


def write_inputs(workdir: Path, files: dict[str, str]) -> bool:
    """Write the named input files under `workdir` and fence the report cache.

    `submit()` reuses a `report.json` found beside the request by path alone,
    so a work directory re-used after the deck or request changed would
    attach the OLD report to the NEW inputs. This records a fingerprint of
    every input in `inputs.sha256`; when an existing fingerprint differs (or
    a report exists with none), the stale `report.json` is renamed to
    `report.stale-<fingerprint>.json` -- never deleted -- so the next
    `submit()` re-simulates. Returns True when a stale report was set aside.

    The archive is named after the fingerprint the stale report was written
    beside, so a campaign that revisits an input meets the same name again,
    and `Path.rename` REPLACES an existing destination on POSIX: the second
    report silently took the first one's place (issue #1215). A taken name
    therefore moves to its first free numbered sibling --
    `report.stale-<fingerprint>.1.json`, `.2.json`, ... -- so no archive is
    ever replaced. Every sibling still matches `report.stale-*.json`.

    One writer per `workdir`, as for the inputs and the report themselves:
    the free name is chosen by looking, then the rename lands.
    """
    workdir.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    for name in sorted(files):
        h.update(name.encode() + b"\0" + files[name].encode() + b"\0")
    fp = h.hexdigest()
    stamp = workdir / "inputs.sha256"
    report = workdir / "report.json"
    previous = stamp.read_text().strip() if stamp.is_file() else None
    stale = report.is_file() and previous != fp
    if stale:
        stem = f"report.stale-{(previous or 'unfingerprinted')[:12]}"
        archive = workdir / f"{stem}.json"
        n = 0
        while archive.exists():
            n += 1
            archive = workdir / f"{stem}.{n}.json"
        report.rename(archive)
    for name, text in files.items():
        (workdir / name).write_text(text)
    stamp.write_text(fp + "\n")
    return stale


def submit(
    request_path: Path | str,
    outdir: Path | str,
    *,
    backend: str | None = None,
    capacity_wait_s: float | None = DEFAULT_CAPACITY_WAIT_S,
    report_path: Path | str | None = None,
    label: str | None = None,
    runner=default_runner,
    capacity_retries: int = 0,
    retry_wait_s: float = 120.0,
    sleep=None,
    echo: bool = True,
) -> dict:
    """Submit `request_path` through `klt sim` and return its JSON report.

    An existing report at `report_path` (default: `report.json` beside the
    request) is REUSED rather than re-simulated, so a campaign that died
    partway resumes without re-spending completed fleet jobs. The report is
    written there on a successful submit.

    Raises `SubmitError` when the client produced no JSON at all, or when it
    produced an error ENVELOPE (`error` present and no `corners`). An `error`
    key ALONGSIDE `corners` is a partially-failed run, not an envelope, and
    is returned for the caller's own reader to decode.

    A JSON dict on stderr that carries NO `error` key is a third outcome and
    is refused as "no JSON report" (issue #898): a report is a stdout
    artifact, so a stderr dict that is not an envelope never becomes one --
    it is raised over, not cached.

    `capacity_retries` adds a bounded client-side retry on a capacity refusal
    *on top of* `--wait-for-capacity`, for the client/runner pairings where
    the flag alone does not wait a refusal out; it re-submits to the same
    backend, never to `local`.
    """
    req_path = Path(request_path)
    rep_path = Path(report_path) if report_path is not None else req_path.parent / "report.json"
    if rep_path.is_file():
        return json.loads(rep_path.read_text())

    argv = submit_argv(req_path, outdir, backend, capacity_wait_s=capacity_wait_s)
    tag = f"klt sim ({label})" if label else "klt sim"
    nap = sleep or time.sleep
    if echo:
        print("+ " + " ".join(argv), flush=True)

    for attempt in range(capacity_retries + 1):
        rc, out, err = runner(argv)
        try:
            # A successful report is on stdout and is STRICT json: a report
            # that does not parse whole is not a report.
            report = json.loads(out)
        except json.JSONDecodeError as exc:
            # `klt` writes its error envelope to stderr (rc 1), behind its
            # own warning and progress lines -- so stderr is scanned for the
            # envelope, never required to BE it (issue #892).
            report = envelope_from_stderr(err)
            if report is None:
                raise SubmitError(
                    f"{tag} returned no JSON report (rc={rc}): "
                    f"{error_excerpt(err or out)}"
                ) from exc
        if "error" in report and "corners" not in report:
            msg = json.dumps(report["error"])
            if is_capacity_refusal(msg) and attempt < capacity_retries:
                print(f"fleet at capacity; retrying {tag} in {retry_wait_s:.0f}s "
                      f"({attempt + 1}/{capacity_retries})", file=sys.stderr, flush=True)
                nap(retry_wait_s)
                continue
            raise SubmitError(f"{tag}: {msg}")
        break

    rep_path.parent.mkdir(parents=True, exist_ok=True)
    rep_path.write_text(json.dumps(report, indent=1) + "\n")
    return report


def ngspice_from_banner(banner: str) -> str | None:
    """The `ngspice-NN` token out of a worker's version banner, or None."""
    for line in (banner or "").splitlines():
        token = next((t for t in line.replace("*", " ").split() if t.startswith("ngspice-")), None)
        if token:
            return token.strip(":,")
    return None


def _reported_text(value: object) -> str | None:
    """Return a batch metadata string, treating the producer's placeholders as absent."""
    if isinstance(value, str):
        text = value.strip()
        if text.lower() not in ("", "unknown", "none"):
            return text
    return None


def executed_pdk_stamp(pdk: object) -> str | None:
    """Return the installed PDK stamp when the worker used those models."""
    if (not isinstance(pdk, dict) or pdk.get("stamp_scope") != "executed"
            or pdk.get("models_staged") is not False):
        return None
    return _reported_text(pdk.get("stamp_text"))


def job_klt_versions(job: dict) -> tuple[str, str]:
    """Read the client and runner versions required to attribute a batch job."""
    def version(field: str) -> str:
        text = _reported_text(job.get(field))
        if text is None:
            raise ValueError(f"batch job {job['job_id']}: missing {field}")
        return text

    return version("client_klt_version"), version("runner_klt_version")


def run_info(report: dict) -> dict:
    """Run-level facts, from EITHER batch report shape.

    A one-job batch run carries `job_id` and `worker_environment` directly on
    `environment.remote`; a SHARDED run (`remote.hosts > 1`) carries one
    entry per shard under `environment.remote.fleet[]` instead, and the
    single-job keys are absent. Reading only the single-job shape is how a
    sharded record ends up reporting `job None` -- so both are handled here,
    and the executing PDK/simulator are only reported when EVERY shard
    agrees on them.

    `jobs[]` carries one entry per shard (one entry for a single-job run),
    including that shard's `runner_klt_version` / `client_klt_version` /
    `runner_compatibility` -- the version-skew facts a disclosure section is
    rendered from. Read them from `jobs[]`, never off `remote`: on the
    sharded shape `remote` has no key but `fleet`.
    """
    remote = ((report.get("environment") or {}).get("remote")) or {}
    shards = remote.get("fleet")
    entries = shards if isinstance(shards, list) and shards else [remote]
    jobs = []
    pdks, executed_pdks, ngs, features = set(), set(), set(), set()
    for entry in entries:
        # A LOST shard reports as a null fleet entry (a real campaign hit
        # this: 5 of 9 corners `lost_shard`, and reading the report crashed
        # run_info before the campaign could report the loss). A missing
        # shard has unknown environment values and cannot establish consensus.
        if not isinstance(entry, dict):
            entry = {}
        worker = entry.get("worker_environment") or {}
        worker_pdk = worker.get("pdk")
        worker_pdk = worker_pdk if isinstance(worker_pdk, dict) else {}
        stamp_text = worker_pdk.get("stamp_text")
        pdk_stamp = stamp_text.strip() if isinstance(stamp_text, str) else ""
        variant = worker_pdk.get("variant")
        executed_stamp = executed_pdk_stamp(worker_pdk)
        executed_pdks.add((variant, executed_stamp) if isinstance(variant, str) and executed_stamp else None)
        ng = ngspice_from_banner((worker.get("simulator") or {}).get("version_banner") or "")
        pdk = f"{variant} @ {pdk_stamp.split()[-1]}" if variant and pdk_stamp else pdk_stamp
        pdks.add(pdk or None)
        ngs.add(ng)
        feats = entry.get("runner_request_features") or {}
        if feats.get("status"):
            features.add(str(feats["status"]))
        if entry.get("job_id"):
            jobs.append({
                "job_id": entry.get("job_id"),
                "state": entry.get("state"),
                "exit_code": entry.get("exit_code"),
                "instance_type": entry.get("instance_type"),
                "elapsed_seconds": entry.get("elapsed_seconds"),
                "runner_klt_version": entry.get("runner_klt_version"),
                # Runner/client version skew is a PER-SHARD fact: a sharded
                # run carries these two keys only inside `fleet[]`, never on
                # `environment.remote`, so a campaign that reads them off
                # `remote` reports no skew however the shards disagree
                # (issue #888). They are normalised here so no campaign has
                # to walk `fleet[]` to find them.
                "client_klt_version": entry.get("client_klt_version"),
                "runner_compatibility": entry.get("runner_compatibility"),
            })
    backend = (report.get("environment") or {}).get("backend")
    if isinstance(backend, dict):
        backend = backend.get("resolved") or backend.get("requested")
    engine_host = (report.get("environment") or {}).get("engine_host")
    build = (report.get("environment") or {}).get("engine_build")
    build = build if isinstance(build, dict) else {}
    digest = build.get("binary_sha256")
    digest = digest if isinstance(digest, str) and SHA256_HEX.fullmatch(digest) else None
    return {
        "status": report.get("status"),
        "jobs": jobs,
        # Jobs the report accounts for, including lost shards that `jobs` omits.
        "job_count": len(entries),
        "job_id": jobs[0]["job_id"] if len(jobs) == 1 else None,
        "sharded": bool(isinstance(shards, list) and shards),
        "remote": remote or None,
        "resolved_backend": backend,
        # Only when every shard agrees; a mixed fleet reports None rather than
        # letting one shard's environment stand for the whole run.
        "worker_pdk": next(iter(pdks)) if len(pdks) == 1 else None,
        # Image stamps are useful inventory, but only an executed stamp from
        # every worker can attribute the simulation to a pinned model.
        "worker_executed_pdk": next(iter(executed_pdks)) if len(executed_pdks) == 1 else None,
        "worker_ngspice": next(iter(ngs)) if len(ngs) == 1 else None,
        "worker_pdks_seen": sorted(pdks - {None}),
        "worker_ngspice_seen": sorted(ngs - {None}),
        "request_feature_status": next(iter(features)) if len(features) == 1 else None,
        # The engine that executed the run (`worker` on a batch job, `local`
        # for a one-unit local run) and the sha256 of ITS ngspice executable.
        # `klt sim`'s collector reports a single digest only when every
        # worker hashed the binary it selected and all agreed (klayout-tools
        # #7356); an older or incomplete capture, or two distinct digests,
        # is a null plus a `reason`. So None here means "no single worker
        # digest was reported" -- which a record must say, never fill in
        # from the submitting host's own ngspice (issue #811).
        "engine_host": engine_host,
        "worker_ngspice_binary_sha256": (
            digest if digest is not None and engine_host == "worker" else None
        ),
        "worker_ngspice_binary_sha256_reason": (
            build.get("reason") if digest is None else None
        ),
    }


def replay_info(report: dict) -> dict:
    """Read the run info and cross-check the engine build against the worker's
    simulator capture before crediting its binary digest."""
    info = run_info(report)
    build = (report.get("environment") or {}).get("engine_build") or {}
    banner = ngspice_from_banner(build.get("version_banner")) if isinstance(build, dict) else None
    capture = ((info["remote"] or {}).get("worker_environment") or {}).get("simulator") or {}
    captured_digest = capture.get("binary_sha256")
    worker = info["worker_ngspice"]
    digest = info["worker_ngspice_binary_sha256"]
    if banner and worker and banner != worker:
        info["worker_ngspice_binary_sha256"] = None
        info["worker_ngspice_binary_sha256_reason"] = f"engine_build identifies {banner}, worker reports {worker}"
    elif digest is not None and digest != captured_digest:
        info["worker_ngspice_binary_sha256"] = None
        info["worker_ngspice_binary_sha256_reason"] = (
            "worker capture has no binary_sha256" if captured_digest is None
            else "engine_build digest differs from the worker capture"
        )
    return info


def worker_init(report: dict) -> dict | None:
    """The `.spiceinit` the worker reports it applied (`source` and `lines`),
    or None when the report carries none, or one whose `lines` is not a list
    of strings."""
    init = (((report.get("environment") or {}).get("remote") or {}).get("worker_environment") or {}).get(
        "ngspice_init")
    if not isinstance(init, dict) or not isinstance(init.get("lines"), list):
        return None
    if not all(isinstance(line, str) for line in init["lines"]):
        return None
    return {"source": init.get("source"), "lines": list(init["lines"])}


def check_worker_init(report: dict, request: dict) -> str | None:
    """None when the worker's reported `.spiceinit` carries every setting
    line a replay request declared in `options.ngspice_init` (its
    predecessor's `sim/spiceinit`), each compared as an exact string;
    otherwise the shortfall. The runner may add its own lines on top, which
    are reported, not refused."""
    applied = worker_init(report)
    if applied is None:
        return "the worker reported no .spiceinit"
    missing = [line for line in request["options"]["ngspice_init"] if line not in applied["lines"]]
    if missing:
        return "the worker's .spiceinit does not carry the predecessor's setting lines: " + "; ".join(missing)
    return None


def runner_added_init(report: dict, request: dict) -> list[str]:
    """The `.spiceinit` lines the worker reports beyond the request's own, in
    the worker's order."""
    applied = worker_init(report) or {"lines": []}
    return [line for line in applied["lines"] if line not in request["options"]["ngspice_init"]]


def solver_init_sentence(report: dict, request: dict) -> str:
    """The record sentence for what the worker's report shows as its
    `.spiceinit`, relative to the request. Every added line is worded as a
    thread pin: `set num_threads=1` is the only added line in the committed
    records that carry one."""
    applied = worker_init(report) or {"source": None, "lines": []}
    added = runner_added_init(report, request)
    text = (f"the worker's report shows its `.spiceinit` (`source: {applied['source']}`) as those "
            f"{len(request['options']['ngspice_init'])} lines")
    if added:
        text += (f" plus the runner's own {', '.join(f'`{line}`' for line in added)} "
                 "(a thread pin the predecessor's run never recorded)")
    return text + "."


def shard_jobs_table(info: dict) -> list[str]:
    """Render the batch jobs from run_info() in report order."""
    lines = [
        "| batch job | state | exit | instance | elapsed (s) | runner klt |",
        "|---|---|---|---|---|---|",
    ]
    for job in info.get("jobs") or []:
        lines.append(
            f"| `{job['job_id']}` | `{job['state']}` | `{job['exit_code']}` | "
            f"`{job['instance_type']}` | {job['elapsed_seconds']} | `{job['runner_klt_version']}` |"
        )
    return lines


def pdk_commit_token(text) -> str:
    """The commit token of a PDK line: the last whitespace-separated token
    after the last `@`.

    That is the token `run_info()` reads off a worker's own stamp
    (`stamp.split()[-1]`), so the forms a line takes compare by commit:
    `"{variant} @ {sha}"`, a stamp the worker reported without a variant,
    and the submitting host's own line. A host line carrying
    `pdk.resolved_commit()`'s "(unverified -- ...)" suffix ends in that
    suffix and never in the commit, so an unverifiable install never
    compares equal to a worker's.
    """
    tokens = str(text or "").rsplit("@", 1)[-1].split()
    return tokens[-1] if tokens else ""


def executing_environment(prov, info) -> dict:
    """Resolve the worker environment for a record, with a labelled fallback
    to the submitting host's provenance (issue #1094).

    `info` is one `run_info()` dict, any iterable of them (a campaign that
    submits one request per variant gets one per variant, and its numbers
    come from several workers), or None. `prov` is the submitting host's own
    provenance, read for `pdk_line` and `ng_version` only.

    The worker's environment is `known` only when every run reported BOTH
    its PDK and its simulator and they all agree. One all-or-nothing rule,
    because the Environment block's PDK and ngspice lines are one claim. Two
    of the seven private copies this replaces filled those lines
    independently and then labelled the PAIR by whether both were present,
    so a run reporting one of the two stamped the worker's value under a
    submitting-host label.

    `pdk` is the worker's `worker_pdk` verbatim: `run_info()` already
    formats it `"{variant} @ {sha}"`, so no campaign re-prefixes it.
    `matches_host` compares the PDK commit (`pdk_commit_token()`) and the
    whole ngspice version string. It is true only for a confirmed match.
    A difference in either known field proves a mismatch. If neither field
    proves a mismatch and host provenance is incomplete, the note reports
    that the comparison is undetermined.

    Returns `{known, pdk, ngspice, runner_klt, matches_host,
    attribution_extra, note}`: `pdk` / `ngspice` are the
    `evidence.environment_block()` arguments, `attribution_extra` the two
    block extras saying whose they are, and `note` the sentence saying the
    same in prose. A record renders all three from this one dict, so its
    prose cannot contradict its block.
    """
    if info is None:
        runs: list = []
    elif isinstance(info, Mapping):
        runs = [info]
    else:
        runs = list(info)
    infos = [run if isinstance(run, Mapping) else {} for run in runs]
    pdks = {run.get("worker_pdk") or None for run in infos}
    ngs = {run.get("worker_ngspice") or None for run in infos}
    worker_pdk = next(iter(pdks)) if len(pdks) == 1 else None
    worker_ng = next(iter(ngs)) if len(ngs) == 1 else None
    known = worker_pdk is not None and worker_ng is not None
    runner_klt = next(
        (job.get("runner_klt_version")
         for run in infos for job in (run.get("jobs") or [])
         if job.get("runner_klt_version")),
        None,
    )
    matches_host = False
    if known:
        host_commit = pdk_commit_token(prov.pdk_line)
        pdk_match = None
        # resolved_commit() can display the expected pin of an unverified install.
        if host_commit not in ("", "unknown") and "(unverified" not in prov.pdk_line:
            pdk_match = host_commit == pdk_commit_token(worker_pdk)
        host_ng = (prov.ng_version or "").strip()
        ng_match = host_ng == worker_ng.strip() if ngspice_from_banner(host_ng) else None
        matches_host = pdk_match is True and ng_match is True
        note = ("The Environment block below names the PDK and ngspice of the "
                "EXECUTING worker. The submitting host recorded "
                f"`{prov.pdk_line}` / `{prov.ng_version}`. ")
        if matches_host:
            note += "They are the same for this run."
        elif pdk_match is False or ng_match is False:
            note += ("**They differ for this run**. A comparison with a run on the "
                     "submitting host cannot isolate the effect of a design change.")
        else:
            note += "The host-to-worker comparison is undetermined."
    else:
        note = ("The worker reports do not establish a single PDK and simulator pair. "
                "The Environment block below names the SUBMITTING host's PDK and ngspice.")
    return {
        "known": known,
        "pdk": worker_pdk if known else prov.pdk_line,
        "ngspice": worker_ng if known else prov.ng_version,
        "runner_klt": runner_klt,
        "matches_host": matches_host,
        "attribution_extra": {
            "PDK / ngspice above": "as run by the executing worker" if known
            else "submitting host (worker environment unknown)",
            "submitting host PDK / ngspice": f"{prov.pdk_line} / {prov.ng_version}",
        },
        "note": note,
    }


def finite(x) -> bool:
    """True when `x` is a real, finite JSON number.

    Never `True`/`False` (a JSON boolean is a status, not a measurement) and
    never NaN/inf. One definition for every campaign: the drivers had drifted
    to two, with the bool guard missing from the copy the others were taken
    from (issue #904).
    """
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def report_corners(report: dict) -> list[dict]:
    """Read the corner list, including an empty list, from a klt sim report."""
    if not isinstance(report, dict):
        raise ValueError("klt sim report is not a JSON object")
    if "error" in report and "corners" not in report:
        raise ValueError(f"klt sim error envelope: {json.dumps(report['error'])}")
    corners = report.get("corners")
    if not isinstance(corners, list):
        raise ValueError("klt sim report has no corners[] list")
    return corners


def corner_measurements(corner: dict) -> dict[str, float | None]:
    """Return raw values by measurement name, preserving missing values as None."""
    return {
        measurement["name"]: measurement.get("value")
        for measurement in (corner.get("measurements") or [])
        if isinstance(measurement, dict) and "name" in measurement
    }


def strict_corner_measurements(
    corner: dict, context: str, expected_names: Collection[str]
) -> dict[str, float | None]:
    """Read each requested measurement once, in report order, preserving explicit nulls."""
    measurements = corner.get("measurements")
    if not isinstance(measurements, list):
        raise ValueError(f"{context}: missing measurements array")
    values: dict[str, float | None] = {}
    for measurement in measurements:
        if not isinstance(measurement, dict):
            raise ValueError(f"{context}: invalid measurement {measurement!r}")
        name = measurement.get("name")
        if not isinstance(name, str) or name not in expected_names:
            raise ValueError(f"{context}: unrequested measurement {name!r}")
        if name in values:
            raise ValueError(f"{context}: duplicate measurement {name}")
        if "value" not in measurement:
            raise ValueError(f"{context}: measurement {name} has no value field")
        value = measurement["value"]
        if value is not None and not finite(value):
            raise ValueError(f"{context}: invalid value for {name}: {value!r}")
        values[name] = value
    missing = set(expected_names) - values.keys()
    if missing:
        raise ValueError(f"{context}: missing measurements: {', '.join(sorted(missing))}")
    return values


def corner_error_codes(corner: dict) -> list[str]:
    """Return codes for error-severity diagnostics in report order."""
    return [
        str(diagnostic.get("code"))
        for diagnostic in (corner.get("diagnostics") or [])
        if isinstance(diagnostic, dict) and diagnostic.get("severity") == "error"
    ]


def require_corner_engine_success(corner: dict) -> None:
    """Only completed solves can supply evidence, even when a job reports PASS."""
    exit_code = corner.get("engine_exit_code")
    signal = corner.get("engine_killed_by_signal")
    errors = corner_error_codes(corner)
    if str(exit_code) != "0" or signal or errors:
        raise ValueError(f"{corner.get('corner_id')}: simulator exit {exit_code!r}, "
                         f"signal {signal!r}, error diagnostics {errors}")


def measurements_by_corner(
    report: dict, supply_key: str, *, null_error_corners: bool = True
) -> tuple[dict[str, dict[str, float | None]], dict]:
    """`({corner_id: {"<step>.<name>": value}}, run_info(report))`.

    Refuses a `klt sim` error ENVELOPE rather than inventing numbers, and
    nulls a corner whose own status is `error`/`inconclusive` so a partial
    solve is never read as a measurement. One copy for every campaign: three
    drivers carried byte-identical private readers of this block (issue
    #904, extending #865's `run_info()` consolidation to the one identical
    decoding block it had deliberately left per-driver).

    `supply_key` selects the corner's supply out of its `supply_v` map, or,
    for a `corners.params` request (issue #1213: a deck whose supply is a
    `.param`), out of its `params` map -- the campaign's module constant
    (`SUPPLY_KEY` = "vsup" today) moves to this argument rather than being
    baked into yet another module. A corner that reports the key on neither
    axis is refused by name: keying it on a guessed supply would file one
    corner's measurements under another's id.

    `null_error_corners=False` keeps each MEASUREMENT's own value at a corner
    whose status is `error`/`inconclusive`. A corner can carry that status
    because ONE measurement produced no value while every other measurement
    solved -- the crossing-search case, where a threshold that is never
    crossed is itself evidence the campaign must RETAIN (a settling study's
    small-swing row), not a reason to throw away the corner's other values.
    `klt` already reports per-measurement values and statuses; the default
    nulling stays the safe read for campaigns where "any error" means "the
    solve is suspect". (Found by the DR-027 candidate campaign: two corners
    lost their whole measured grid to one legitimately-missing bit-0
    crossing.)
    """
    out: dict[str, dict[str, float | None]] = {}
    for c in report_corners(report):
        sv = (c.get("supply_v") or {}).get(supply_key)
        if sv is None:
            sv = (c.get("params") or {}).get(supply_key)
        if sv is None:
            raise ValueError(
                f"klt sim corner {c.get('corner_id')!r} reports neither "
                f"supply_v[{supply_key!r}] nor params[{supply_key!r}]"
            )
        cid = corner_id(c["process"], float(c["temperature_c"]), float(sv))
        vals = corner_measurements(c)
        if null_error_corners and c.get("status") in ("error", "inconclusive"):
            vals = {k: None for k in vals}
        out[cid] = vals
    return out, run_info(report)


def budget_row(
    rows: list[dict],
    threshold_lsb: float,
    err_key: str,
    *,
    skip_control: bool = True,
) -> dict | None:
    """The LAST row of an ascending sweep whose `err_key` error magnitude is
    still within `threshold_lsb` -- None when no candidate row passes.

    One copy of the largest-passing-value budget rule the drive-budget
    campaigns report by (issue #939, extending #904's reader consolidation):
    the budget is the largest swept value that still passes, NOT the last
    value before the first failure -- sweep error is not monotonic in the
    swept axis, which each campaign's tests assert rather than assume. A
    result equal to the largest swept value is RIGHT-CENSORED (every swept
    value passed, so the true budget is >= that value, not equal to it), and
    a None means even the smallest non-control point already exceeds the
    threshold; callers render both as such ("< first_nonzero", ">= last"),
    never as a budget of 0.

    `skip_control` excludes the sweep's own FIRST row -- the control row
    every later row's error is measured against, whose own error is
    identically zero by construction and would otherwise pass every
    threshold, turning "no swept value works" into a reported budget of "0"
    that only restates the arithmetic. The exclusion is POSITIONAL (the
    first row), not by swept value: the same helper grades a `C_decouple`
    axis as well as an `R_source` axis, and the control row is the sweep's
    own first row on both. Issue #874 is the history: before it the vcm
    copy could not return None at all, and every downstream "none found" /
    "unrescued" branch was dead.
    """
    candidates = rows[1:] if skip_control else rows
    ok = [r for r in candidates if abs(r[err_key]) <= threshold_lsb]
    return ok[-1] if ok else None


_ARTIFACT_SUFFIXES = {"log": ".ngspice.log", "deck": ".corner.cir"}


def _archive_if_absent(source: Path, target: Path) -> None:
    """Publish complete bytes, keeping the first copy even if two writers race."""
    if target.exists():
        return
    with tempfile.TemporaryDirectory(dir=target.parent) as staging:
        staged = Path(staging) / target.name
        shutil.copyfile(source, staged)
        try:
            target.hardlink_to(staged)
        except FileExistsError:
            pass  # Another writer archived this unit first.


def copy_corner_artifacts(
    report: dict, destinations: Mapping[str, Path], *,
    unit_name: Callable[[dict], str | None] | None = None,
    reject_duplicates: bool = True,
) -> dict[str, list[str]]:
    """Archive logs and/or generated decks before the worker scratch dir closes.

    Map each requested artifact kind (`log`, `deck`) to its destination directory.
    A custom unit name takes precedence over the report slug and the source
    directory name. Validate names before copying, skip missing sources, and
    return sorted basenames per kind, including evidence already archived.
    Repeated names are ambiguous. The legacy logs-only wrapper accepts them
    to preserve its one-inventory-entry-per-row contract.
    """
    plans: dict[str, list[tuple[Path, Path]]] = {kind: [] for kind in destinations}
    seen: set[str] = set()
    for corner in report.get("corners") or []:
        artifacts = corner.get("artifacts") or {}
        sources = {kind: Path(artifacts[kind]) for kind in destinations if artifacts.get(kind)}
        name = unit_name(corner) if unit_name else None
        if not name:
            name = corner.get("slug") or next((p.parent.name for p in sources.values()), None)
        if name is None:
            continue
        if not isinstance(name, str) or Path(name).name != name or name in ("", ".", ".."):
            raise ValueError(f"invalid artifact unit name {name!r}")
        if reject_duplicates and name in seen:
            raise ValueError(f"two report corners name unit {name!r}")
        seen.add(name)
        for kind, source in sources.items():
            if source.is_file():
                target = destinations[kind] / (name + _ARTIFACT_SUFFIXES[kind])
                plans[kind].append((source, target))

    for kind, entries in plans.items():
        destinations[kind].mkdir(parents=True, exist_ok=True)
        for source, target in entries:
            _archive_if_absent(source, target)
    return {kind: sorted(target.name for _, target in entries) for kind, entries in plans.items()}


def require_unit_artifacts(
    corner: dict, out_dir: Path, kinds: tuple[str, ...], tag: str, *, relative_root: Path | None = None,
) -> dict[str, Path]:
    """One report corner's artifacts of the given kinds, each required to be
    a file inside this submission's output directory. `copy_corner_artifacts`
    skips what is missing; a caller that may not publish an incomplete archive
    calls this first. Published reports can name repo-relative artifacts:
    supply the checkout as relative_root to resolve them independently of cwd."""
    artifacts = corner.get("artifacts") or {}
    sources: dict[str, Path] = {}
    for kind in kinds:
        name = artifacts.get(kind)
        if not isinstance(name, (str, Path)) or not name:
            raise ValueError(f"{tag}: the report names no {kind}")
        source = Path(name)
        if relative_root is not None:
            source = relative_root / source
        source = source.resolve()
        if not source.is_relative_to(out_dir.resolve()):
            raise ValueError(f"{tag}: the {kind} is outside the submission's output directory")
        if not source.is_file():
            raise ValueError(f"{tag}: the {kind} is missing")
        sources[kind] = source
    return sources


# Match quoted paths (which may contain spaces) or unquoted path tokens in
# diagnostics. A slash inside a URL, a relative path or v(a)/v(b) is data.
_ABSOLUTE_PATH = r"(?:/(?=[\w.])|[A-Za-z]:[\\/])"
_DIAGNOSTIC_PATH = re.compile(
    rf"""(?<![\w./~$>)])
         (?:
            "{_ABSOLUTE_PATH}[^"\n]*"     # double-quoted path
          | '{_ABSOLUTE_PATH}[^'\n]*'     # single-quoted path
          | {_ABSOLUTE_PATH}[^\s,;()'"`]+  # unquoted token
         )""",
    re.VERBOSE,
)
_CLOUD_FIELDS = {"instance_id", "ami_id", "availability_zone"}


def _relative_text(text: str, root: Path) -> str:
    for prefix in dict.fromkeys((f"{root}/", f"{root.resolve()}/")):
        text = text.replace(prefix, "")
    return text


def _public_locations(text: str) -> str:
    text = re.sub(r"s3://[^/\s]+", "s3://<bucket>", text)
    return _DIAGNOSTIC_PATH.sub("<external-path>", text)


def portable_text(text: str, root: Path) -> str:
    """Publish diagnostic text without install paths or the batch storage location."""
    return _public_locations(_relative_text(text, root))


def portable_metadata(metadata, root: Path, out_dir: Path, publish_to: Path):
    """Make batch metadata refer to its final archive and omit host and fleet locations."""
    staged = f"{out_dir.relative_to(root)}/"
    published_out = f"{publish_to.relative_to(root)}/"

    def portable(value):
        if isinstance(value, dict):
            return {key: portable(item) for key, item in value.items() if key not in _CLOUD_FIELDS}
        if isinstance(value, list):
            return [portable(item) for item in value]
        if isinstance(value, str):
            value = _relative_text(value, root).replace(staged, published_out)
            if value.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", value):
                return None
            return _public_locations(value)
        return value

    return portable(metadata)


def portable_report(report: dict, root: Path, out_dir: Path, *, publish_to: Path | None = None) -> dict:
    """Keep a log reference only when it resolves to an archived worker log."""
    published = portable_metadata(report, root, out_dir, publish_to or out_dir)
    for corner, row in zip(report.get("corners") or [], published.get("corners") or []):
        try:
            require_unit_artifacts(corner, out_dir, ("log",), "corner", relative_root=root)
        except ValueError:
            if row.get("artifacts"):
                row["artifacts"]["log"] = None
    return published


def copy_corner_logs(report: dict, corners_dir: Path) -> list[str]:
    """Archive slug-named logs flat, retaining a basename per available log row."""
    return copy_corner_artifacts(report, {"log": corners_dir}, reject_duplicates=False)["log"]


#: A `.meas` card's measured-signal reference (`v(node)` / `I(vsrc)`), which
#: saved_vectors() scans the committed cards for.
_VECTOR_RE = re.compile(r"\b([vi])\(([^)]+)\)", re.IGNORECASE)


def split_fragment(
    fragment_text: str, expected_measure_names: list[str]
) -> tuple[str, list[str], str]:
    """Split a committed stimulus/measurement fragment into the three pieces
    a `klt sim` request needs them in: the circuit BODY (sources only --
    `klt sim` owns the `.control`/`.end` wrapper), the `.meas` cards (which
    become `measurements[].spice` entries), and the `.tran` card's arguments
    (which become `analysis.args`).

    Asserted rather than assumed: exactly one `.tran` card, and the `.meas`
    card names must be exactly the CALLING campaign's
    `expected_measure_names`, compared as sorted lists so a missing, an
    extra or a repeated name all fail. A fragment that changes shape fails
    here instead of silently producing a deck that measures something else.
    """
    body: list[str] = []
    meas: list[str] = []
    tran_args: str | None = None
    for line in fragment_text.splitlines():
        stripped = line.strip()
        low = stripped.lower()
        if low.startswith(".meas"):
            meas.append(stripped)
            continue
        if low.startswith(".tran"):
            if tran_args is not None:
                raise RuntimeError(
                    "expected exactly one .tran card in the committed fragment, "
                    "found more -- the fragment changed shape; re-derive the "
                    "campaign that reads it."
                )
            tran_args = stripped.split(None, 1)[1].strip()
            continue
        body.append(line)
    if not tran_args:
        raise RuntimeError(
            "no .tran card found in the committed fragment -- the fragment "
            "changed shape; re-derive the campaign that reads it."
        )
    names = sorted(card.split()[2] for card in meas)
    expected = sorted(expected_measure_names)
    if names != expected:
        raise RuntimeError(
            f"committed fragment declares {len(names)} .meas cards, the "
            f"campaign's expected measurement names number {len(expected)}, "
            "and the two sorted lists differ -- the fragment changed shape; "
            "re-derive the campaign that reads it."
        )
    return "\n".join(body) + "\n", meas, tran_args


def saved_vectors(meas_cards: list[str]) -> list[str]:
    """Exactly the vectors the `.meas` cards read, as one sorted,
    de-duplicated `v(node)` / `i(source)` name per measured signal, so a
    whole-ADC transient over ~2000 devices does not carry a `save all`
    rawfile per unit."""
    found = set()
    for card in meas_cards:
        for kind, node in _VECTOR_RE.findall(card):
            found.add(f"{kind.lower()}({node.strip().lower()})")
    return sorted(found)


def shard_count(
    n_units: int, *, serial_budget_s: float, ceiling_s: float, overhead_s: float
) -> int:
    """Return the batch job count assuming each job runs its units serially.

    Reserve overhead once per job. If even one unit exceeds the remaining
    budget, give each unit its own job. An empty grid returns one job.
    """
    units_per_job = max(1, int((ceiling_s - overhead_s) // serial_budget_s))
    return max(1, (n_units + units_per_job - 1) // units_per_job)


#: The two `klt sim` corner axes an OAT campaign's swept point may be
#: spelled on. `supply_v` keys a voltage SOURCE; `params` keys a `.param` --
#: `klt sim` rejects a `.param` name given as a `supply_v` key, and altering
#: only the source would leave every other reader of the parameter at
#: nominal (issue #1213).
OAT_SUPPLY_AXES = ("supply_v", "params")


def oat_corners(
    corner_ids: Sequence[str], supply_key: str, *, axis: str = "supply_v"
) -> tuple[dict, list[dict]]:
    """`oat_corners_from_points()` over corner-id strings.

    The id's third component is `supply_key`'s value on either axis; the
    expansion itself is the same grid. Every axis value comes back as a
    `parse_corner_id()` float, so a grid whose own values are spelled
    differently (an integer temperature) and whose `corners` block is built
    from those values takes `exclude` from `oat_corners_from_points()`
    instead, and gets its own spelling back (issue #1341).
    """
    return oat_corners_from_points(
        [parse_corner_id(c) for c in corner_ids], supply_key, axis=axis
    )


def oat_corners_from_points(
    points: Sequence[tuple[str, float, float]], supply_key: str, *, axis: str = "supply_v"
) -> tuple[dict, list[dict]]:
    """The `corners` axis block and `exclude` list for a one-at-a-time PVT
    grid given as `(process, temperature_c, supply_v)` tuples.

    `klt sim` has no OAT axis form, so a campaign declares the full cross
    product of its distinct process / temperature / supply values and lists
    the points the grid omits under `exclude`. Nine drivers carried
    private copies of this expansion (issues #1052, #1054, #1341); this is
    the one copy. `exclude` is empty when the points already cover the full
    product (a single corner, or a complete grid).

    `axis` is the corner axis the swept point is spelled on (issue #1213):
    the default `supply_v`, or `params` for a deck that reads its supply
    through a `.param`. The points' own values are used verbatim, so a
    driver that keeps a private `corners` block (one zipping extra
    `params` rows against the supply) and takes only `exclude` here spells
    both halves of its request alike.
    """
    if axis not in OAT_SUPPLY_AXES:
        raise ValueError(
            f"unknown OAT supply axis {axis!r}; expected one of {OAT_SUPPLY_AXES}"
        )
    procs = sorted({p for p, _, _ in points})
    temps = sorted({t for _, t, _ in points})
    vdds = sorted({v for _, _, v in points})
    want = set(points)
    exclude = [
        {"process": p, "temperature_c": t, axis: {supply_key: v}}
        for p in procs
        for t in temps
        for v in vdds
        if (p, t, v) not in want
    ]
    corners = {
        "process": procs,
        axis: {supply_key: vdds},
        "temperature_c": temps,
    }
    return corners, exclude


def build_oat_request(
    netlist_name: str,
    corner_ids: Sequence[str],
    supply_key: str,
    *,
    analysis_steps: list[dict] | None = None,
    analysis: dict | None = None,
    measurements: list[dict] | None = None,
    timeout_s: float = 900.0,
    keep_artifacts: bool = True,
    pdk: str = "sky130A",
    models_lib: str = "libs.tech/combined/sky130.lib.spice",
    backend: str | None = None,
    batch: dict | None = None,
    hosts: int | None = None,
    supply_axis: str = "supply_v",
) -> dict:
    """One `klt sim` request for an OAT corners campaign (issues #1052,
    #1054).

    Two request shapes, one per campaign family, and never both or neither:
    `analysis_steps=` (a step-per-point campaign) or the `analysis=` +
    `measurements=` pair (a single-analysis campaign). The dict this
    returns -- keys, values and insertion order -- is byte-for-byte what
    the consolidated drivers assembled privately, so no committed request
    artifact changes shape. `hosts` > 1 appends a `remote` block (the
    shared-fleet sharding knob) after every other conditional key.
    `supply_axis` spells the swept point on `corners.params` instead of
    `corners.supply_v` for a deck that reads its supply through a `.param`
    (`oat_corners()`); the default is the `supply_v` every consolidated
    driver emits.
    """
    has_steps = analysis_steps is not None
    if has_steps and (analysis is not None or measurements is not None):
        raise ValueError(
            "build_oat_request() takes analysis_steps= or the analysis= + "
            "measurements= pair, never both at once"
        )
    if not has_steps and not (analysis is not None and measurements is not None):
        raise ValueError(
            "build_oat_request() takes analysis_steps= or the analysis= + "
            "measurements= pair -- one of the two is required, and the pair "
            "is all-or-nothing"
        )
    corners, exclude = oat_corners(corner_ids, supply_key, axis=supply_axis)
    req: dict = {
        "netlist": netlist_name,
        "engine": "ngspice",
        "models": {"pdk": pdk, "lib": models_lib},
        "corners": corners,
    }
    if has_steps:
        req["analysis_steps"] = analysis_steps
    else:
        req["analysis"] = analysis
        req["measurements"] = measurements
    req["options"] = {"timeout_s": timeout_s, "keep_artifacts": keep_artifacts}
    if exclude:
        req["exclude"] = exclude
    if backend:
        req["backend"] = backend
    if batch:
        req["batch"] = dict(batch)
    if hosts and hosts > 1:
        req["remote"] = {"hosts": hosts}
    return req
