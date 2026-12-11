"""Protect the record ID shared by all CDAC evidence writers."""

import fcntl
import os
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def reserve_record(experiment: Path, record_id: str, *, run_dir: Path | None = None):
    """Check for existing artifacts and hold the lock until the writer creates its first one.

    A fleet collection may reuse its own submitted run directory. Its caller
    holds the lock through rollback so a failed collection can retry safely.
    """
    publication_files = [
        experiment / "records" / f"{record_id}.md",
        experiment / "netlist-snapshots" / f"{record_id}.spice",
        experiment / "yield-reports" / f"{record_id}.json",
        experiment / "yield-reports" / f"{record_id}.samples.json",
    ]
    if run_dir is not None:
        publication_files.append(run_dir / "grader-input.json")
    artifact_dirs = [experiment / folder / record_id for folder in ("diagnostics", "mc-draws", "corners")]
    submitted = experiment / "klt-sim" / record_id
    if submitted.resolve() != run_dir:
        artifact_dirs.append(submitted)
    fd = os.open(experiment, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        for path in (*publication_files, *artifact_dirs):
            if os.path.lexists(path):
                raise FileExistsError(f"refusing to replace {path}; use a fresh run ID and --supersedes {record_id}")
        yield publication_files
    finally:
        os.close(fd)
