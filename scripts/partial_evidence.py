"""Export a consistent read-only view of committed decisions when Slurm interrupts a worker."""
import contextlib
import json
import os
import sqlite3
import tempfile
from pathlib import Path

from shared_workspace.common import digest, read, write
from shared_workspace.runner import export_case


def journal_export(folder, destination, case):
    """Return an immutable evidence directory, or None if case initialization has not committed."""
    database = folder / "journal.sqlite3"
    if not database.is_file():
        return None
    uri = database.resolve().as_uri() + "?mode=ro"
    with contextlib.closing(sqlite3.connect(":memory:")) as view:
        with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=10)) as live:
            live.backup(view)
        if not view.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='snapshot'").fetchone():
            return None
        snapshot = view.execute("SELECT body FROM snapshot WHERE id=1").fetchone()
        if snapshot is None:
            return None
        state = json.loads(snapshot[0])
        cfg, manifest = read(folder / "effective_config.json"), read(folder / "manifest.json")
        meta = dict(view.execute("SELECT key,value FROM meta"))
        if cfg["case"] != case or meta["config"] != digest(cfg) or cfg["manifest_hash"] != digest(manifest):
            raise ValueError(f"Inconsistent journal provenance for {case['case']}")
        backend = cfg["backend"]
        if backend.get("synthetic") is True:
            origin = "oracle_test"
        elif backend.get("backend") == "transformers":
            origin = "model"
        else:
            raise ValueError("Unrecognized journal backend")
        attempts = view.execute("SELECT id,status,job FROM attempts ORDER BY id").fetchall()
        key = digest([meta["config"], state, attempts])
        parent = destination / case["case"]
        final = parent / key
        if (final / "run.json").is_file():
            return final
        parent.mkdir(parents=True, exist_ok=True)
        complete = state["slot"] >= len(state["order"]) or len(state["done"]) == 8
        with tempfile.TemporaryDirectory(dir=parent) as scratch:
            stage = Path(scratch)
            with contextlib.closing(sqlite3.connect(stage / "journal.sqlite3")) as copy:
                view.backup(copy)
            export_case(view, stage, folder.parent.parent.name, manifest, case, origin, state,
                        "complete" if complete else "checkpointed")
            write(stage / "effective_config.json", cfg)
            write(stage / "manifest.json", manifest)
            write(stage / "checkpoints/parent.json", read(folder / "checkpoints/parent.json"))
            cost = read(stage / "cost.json")
            cost["unsettled_attempts"] = sum(status == "started" for _,status,_ in attempts)
            cost["failed_or_interrupted"] = sum(status in {"failed","interrupted"} for _,status,_ in attempts)
            write(stage / "cost.json", cost)
            info = read(stage / "run.json")
            info.update(export_host=info.pop("host"), last_job=attempts[-1][2] if attempts else None,
                        journal_source=str(database.resolve()), journal_snapshot=key)
            write(stage / "run.json", info)
            try:
                os.rename(stage, final)
            except OSError:
                if not (final / "run.json").is_file():
                    raise
        return final
