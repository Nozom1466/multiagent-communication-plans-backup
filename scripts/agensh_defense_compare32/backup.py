"""Archive the completed seven-method comparison extension with per-file hashes."""
from pathlib import Path
import csv
import gzip
import hashlib
import io
import json
import os
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/agensh/defense_compare32"
DEST = ROOT / "backups/2026-11-28-comparison"
STEM = "09-agensh-defense-compare32"


def checksum(path):
    result = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def main():
    audit = json.loads((OUT / "audit.json").read_text())
    if not audit.get("complete") or not audit.get("passed"):
        raise RuntimeError("Independent formal audit must pass before backup.")
    analysis = json.loads((OUT / "analysis/audit.json").read_text())
    accounting = json.loads((OUT / "accounting.json").read_text())
    auxiliary = json.loads((OUT / "auxiliary_accounting.json").read_text())
    if (not analysis.get("complete") or not analysis.get("passed")
            or not accounting.get("final") or not auxiliary.get("final")):
        raise RuntimeError("Complete analysis and terminal-job accounting are required before backup.")
    if (DEST / (STEM + ".tar.zst")).exists():
        raise RuntimeError("An existing verified archive must not be overwritten.")
    logical = []
    for parent, directories, files in os.walk(OUT, followlinks=True):
        directories[:] = [d for d in directories if d not in {"__pycache__", ".pytest_cache"}]
        for name in files:
            path = Path(parent) / name
            logical.append(path.relative_to(ROOT).as_posix())
    records = []
    for relative in sorted(logical):
        path = ROOT / relative
        records.append(dict(path=relative, type="file", bytes=path.stat().st_size,
                            sha256=checksum(path), mode=oct(path.stat().st_mode & 0o777)))
    DEST.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DEST) as temporary:
        stage = Path(temporary)
        archive = stage / (STEM + ".tar.zst")
        with archive.open("wb") as sink:
            compressor = subprocess.Popen(["zstd", "-q", "-T2", "-8", "-c"], stdin=subprocess.PIPE, stdout=sink)
            try:
                with tarfile.open(fileobj=compressor.stdin, mode="w|", format=tarfile.PAX_FORMAT) as tar:
                    for record in records:
                        path = ROOT / record["path"]
                        info = tarfile.TarInfo(record["path"])
                        info.size = record["bytes"]
                        info.mode = int(record["mode"], 8)
                        info.mtime = 0
                        with path.open("rb") as source:
                            tar.addfile(info, source)
                compressor.stdin.close()
                if compressor.wait():
                    raise RuntimeError("Compression failed.")
            finally:
                if compressor.poll() is None:
                    compressor.terminate()
                    compressor.wait()
        # Re-read archived bytes independently to check consistency with the manifest.
        decompressor = subprocess.Popen(["zstd", "-q", "-d", "-c", str(archive)], stdout=subprocess.PIPE)
        expected = {r["path"]: r for r in records}
        found = set()
        with tarfile.open(fileobj=decompressor.stdout, mode="r|") as tar:
            for member in tar:
                source = tar.extractfile(member)
                digest = hashlib.sha256()
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(chunk)
                record = expected[member.name]
                if member.name in found or member.size != record["bytes"] or digest.hexdigest() != record["sha256"]:
                    raise RuntimeError("Archived bytes differ: " + member.name)
                found.add(member.name)
        if decompressor.wait() or found != set(expected):
            raise RuntimeError("Archive inventory mismatch.")
        text = io.StringIO(newline="")
        writer = csv.DictWriter(text, fieldnames=list(records[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
        manifest = stage / (STEM + ".manifest.tsv.gz")
        manifest.write_bytes(gzip.compress(text.getvalue().encode(), mtime=0))
        inventory = dict(schema=1, archive=archive.name, archive_sha256=checksum(archive),
                         archive_bytes=archive.stat().st_size, regular_files=len(records),
                         logical_bytes=sum(r["bytes"] for r in records), manifest=manifest.name,
                         manifest_sha256=checksum(manifest),
                         formal_episodes=2880, formal_decisions=921600, reused_episodes=2160, agents_per_episode=32,
                         calibration_episodes=60, source_freeze_sha256=checksum(OUT / "freeze.json"),
                         independent_audit_sha256=checksum(OUT / "audit.json"))
        (stage / "volume-inventory.json").write_text(json.dumps(inventory, indent=2) + "\n")
        members = sorted(stage.iterdir())
        (stage / "SHA256SUMS").write_text("".join(checksum(p) + "  " + p.name + "\n" for p in members))
        for path in stage.iterdir():
            os.replace(path, DEST / path.name)
    print(json.dumps(inventory, indent=2))


if __name__ == "__main__":
    main()
