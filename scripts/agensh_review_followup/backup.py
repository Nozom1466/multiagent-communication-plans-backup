"""Create an immutable, fully hashed review-follow-up archive after its audits pass."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "backups/2026-11-29-review"
STUDIES = {
    "A": {
        "stem": "12-native-handoff-and-private-reference",
        "roots": ["results/agensh/handoff32-2026-11-28"],
        "gates": {
            "results/agensh/handoff32-2026-11-28/audit/accepted_auditor.json": {"regressions_passed": True},
            "results/agensh/handoff32-2026-11-28/calibration_certificate.json": {"complete": 10, "freeze": "709885306d09056e508742958706077b8cda9dc0999bb065a376fb9052003b9c"},
            "results/agensh/handoff32-2026-11-28/audit/calibration/summary.json": {"passed": True, "complete": True, "audited_cases": 10},
            "results/agensh/handoff32-2026-11-28/audit/formal/summary.json": {"passed": True, "complete": True, "expected_cases": 3600, "audited_cases": 3600, "missing": 0, "errors": [], "workers_ended": 115200, "final_raw_hash_revalidation": True, "regression_tests_passed": True},
            "results/agensh/handoff32-2026-11-28/analysis/summary.json": {"complete": True, "formal_episodes": 3600, "actor_trajectories": 115200, "calibration_episodes_included": 0},
            "results/agensh/handoff32-2026-11-28/analysis/independent_statistics.json": {"passed": True, "complete": True, "formal_episodes": 3600, "paired_base_cases": 360, "worlds": 12, "calibration_included": 0, "failures_retained": True},
            "results/agensh/handoff32-2026-11-28/accounting/summary.json": {"requested_final": True, "inference_payload_complete": True, "auxiliary_resource_release_confirmed": True},
        },
        "description": "3,600 native asynchronous 32-agent episodes: 360 base cases, five prompt/privacy conditions, two execution replicates. Includes calibration, retained partial attempts, complete input/action/environment traces, independent audits, analysis, figures and allocation accounting.",
    },
    "B": {
        "stem": "10-controlled-signals-and-review-audit",
        "roots": ["results/agensh/signal_replay32_20261128", "results/agensh/review_followup/existing_audit"],
        "gates": {
            "results/agensh/signal_replay32_20261128/calibration_audit.json": {"passed": True, "complete": True},
            "results/agensh/signal_replay32_20261128/formal_audit.json": {"passed": True, "complete": True},
            "results/agensh/signal_replay32_20261128/analysis/summary.json": {"complete": True},
            "results/agensh/signal_replay32_20261128/analysis/independent_statistics.json": {"passed": True, "rows": 49632},
            "results/agensh/signal_replay32_20261128/accounting.json": {"scientific_payload_complete": True, "sacct_allocations_terminal": True},
            "results/agensh/review_followup/existing_audit/audit.json": {"complete": True, "integrity_passed": True, "all_claims_reproduced": True, "matched_claims": 49},
        },
        "description": "49,632 controlled single decisions from 2,068 source states; calibration separately archived; independent reanalysis of existing traces.",
    },
    "C": {
        "stem": "11-goal-framing-and-checkpoint-extension",
        "roots": ["results/agensh/goal_wording32"],
        "gates": {
            "results/agensh/goal_wording32/models_audit.json": {"passed": True, "complete": True},
            "results/agensh/goal_wording32/calibration_audit.json": {"passed": True, "complete": True},
            "results/agensh/goal_wording32/pilot_audit.json": {"passed": True, "complete": True},
            "results/agensh/goal_wording32/formal_audit.json": {"passed": True, "complete": True},
            "results/agensh/goal_wording32/analysis/summary.json": {"complete": True},
            "results/agensh/goal_wording32/analysis/independent_statistics.json": {"passed": True, "c1_decisions": 31680, "c2_episodes": 96, "c1_primary_interactions_checked": 2},
            "results/agensh/goal_wording32/accounting.json": {"scientific_payload_complete": True, "sacct_allocation_attempts_terminal": True},
        },
        "description": "31,680 goal/framing first decisions plus recipient choices; 96 full 32-agent episodes under matched reward framing at Qwen 4B/8B; pilots/calibration separately archived.",
    },
}


def checksum(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            result.update(chunk)
    return result.hexdigest()


def files(roots):
    found = []
    for root in roots:
        for parent, directories, names in os.walk(ROOT / root, followlinks=True):
            directories[:] = [d for d in directories if d not in {"__pycache__", ".pytest_cache"}]
            found.extend((Path(parent) / n).relative_to(ROOT).as_posix() for n in names)
    if len(found) != len(set(found)) or not found:
        raise ValueError("Empty or overlapping archive roots")
    return sorted(found)


def verify(archive, records):
    expected = {r["path"]: r for r in records}
    seen = set()
    process = subprocess.Popen(["zstd", "-qdc", str(archive)], stdout=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=process.stdout, mode="r|") as tar:
            for member in tar:
                if not member.isfile() or member.name not in expected or member.name in seen:
                    raise ValueError("Unexpected archive member: " + member.name)
                digest = hashlib.sha256()
                source = tar.extractfile(member)
                for chunk in iter(lambda: source.read(1 << 20), b""):
                    digest.update(chunk)
                record = expected[member.name]
                if member.size != record["bytes"] or digest.hexdigest() != record["sha256"]:
                    raise ValueError("Archive mismatch: " + member.name)
                seen.add(member.name)
        if process.wait() or seen != set(expected):
            raise ValueError("Archive membership/decompression mismatch")
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=STUDIES)
    args = parser.parse_args()
    spec = STUDIES[args.study]
    stem = spec["stem"]
    if (DEST / (stem + ".tar.zst")).exists():
        raise RuntimeError("Never overwrite an existing archive")
    gate_hashes = {}
    for name, expected in spec["gates"].items():
        path = ROOT / name
        data = json.loads(path.read_bytes())
        if any(data.get(k) != v for k, v in expected.items()):
            raise RuntimeError("Unmet release gate: " + name)
        gate_hashes[name] = checksum(path)
    if args.study == "A":
        out = ROOT / spec["roots"][0]
        accepted = json.loads((out / "audit/accepted_auditor.json").read_bytes())
        audit = json.loads((out / "audit/formal/summary.json").read_bytes())
        statistics = json.loads((out / "analysis/independent_statistics.json").read_bytes())
        pinned = accepted["accepted_audit_source_sha256"]
        if (audit["audit_source_sha256"] != pinned or statistics.get("accepted_audit_source_sha256") != pinned
                or statistics.get("accepted_auditor_pointer_sha256") != checksum(out / "audit/accepted_auditor.json")
                or statistics["independent_audit_sha256"] != checksum(out / "audit/formal/summary.json")):
            raise RuntimeError("Native archive audit-version/statistical binding differs")
        for name, digest in statistics["source_sha256"].items():
            if checksum(out / "analysis" / name) != digest:
                raise RuntimeError("Native analysis changed after independent verification: " + name)
    members = files(spec["roots"])
    records = []
    for name in members:
        path = ROOT / name
        records.append(dict(path=name, type="file", bytes=path.stat().st_size,
                            sha256=checksum(path), mode=oct(path.stat().st_mode & 0o777)))
    DEST.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DEST) as temporary:
        stage = Path(temporary)
        archive = stage / (stem + ".tar.zst")
        with archive.open("wb") as sink:
            compressor = subprocess.Popen(["zstd", "-q", "-T2", "-8", "-c"], stdin=subprocess.PIPE, stdout=sink)
            try:
                with tarfile.open(fileobj=compressor.stdin, mode="w|", format=tarfile.PAX_FORMAT) as tar:
                    for row in records:
                        info = tarfile.TarInfo(row["path"])
                        info.size, info.mode, info.mtime = row["bytes"], int(row["mode"], 8), 0
                        with (ROOT / row["path"]).open("rb") as source:
                            tar.addfile(info, source)
                compressor.stdin.close()
                if compressor.wait():
                    raise RuntimeError("Compression failed")
            finally:
                if compressor.poll() is None:
                    compressor.terminate()
                    compressor.wait()
        verify(archive, records)
        if files(spec["roots"]) != members:
            raise RuntimeError("Archive source membership changed during backup")
        buf = io.StringIO(newline="")
        writer = csv.DictWriter(buf, list(records[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
        manifest = stage / (stem + ".manifest.tsv.gz")
        manifest.write_bytes(gzip.compress(buf.getvalue().encode(), mtime=0))
        inventory = dict(schema=1, study=args.study, description=spec["description"], roots=spec["roots"],
                         archive=archive.name, archive_sha256=checksum(archive), archive_bytes=archive.stat().st_size,
                         manifest=manifest.name, manifest_sha256=checksum(manifest), regular_files=len(records),
                         logical_bytes=sum(r["bytes"] for r in records), release_gates=gate_hashes,
                         all_member_bytes_independently_rehashed=True)
        inventory_path = stage / (stem + ".inventory.json")
        inventory_path.write_text(json.dumps(inventory, indent=2) + "\n")
        sums = stage / (stem + ".SHA256SUMS")
        sums.write_text("".join(checksum(p) + "  " + p.name + "\n" for p in sorted(stage.iterdir())))
        for path in stage.iterdir():
            os.replace(path, DEST / path.name)
    print(json.dumps(inventory, indent=2))


if __name__ == "__main__":
    main()
