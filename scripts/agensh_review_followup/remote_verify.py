"""Download a follow-up volume into empty LFS storage and rehash every remote member."""
import argparse
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import urllib.request

from backup import ROOT, DEST, STUDIES, checksum, verify


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=STUDIES)
    parser.add_argument("--transport", choices=("git-lfs", "github-media"), default="git-lfs",
                        help="Download through Git LFS or GitHub's pinned-commit public media endpoint")
    args = parser.parse_args()
    stem = STUDIES[args.study]["stem"]
    folder = DEST.relative_to(ROOT).as_posix()
    remote_commit = git("ls-remote", "origin", "refs/heads/main").decode().split()[0]
    git("fetch", "origin", "main")
    inventory = json.loads(git("show", f"{remote_commit}:{folder}/{stem}.inventory.json"))
    compressed = git("show", f"{remote_commit}:{folder}/{stem}.manifest.tsv.gz")
    assert hashlib.sha256(compressed).hexdigest() == inventory["manifest_sha256"]
    records = list(csv.DictReader(io.StringIO(gzip.decompress(compressed).decode()), delimiter="\t"))
    for row in records:
        row["bytes"] = int(row["bytes"])
    assert len(records) == inventory["regular_files"]
    assert sum(row["bytes"] for row in records) == inventory["logical_bytes"]
    assert len({row["path"] for row in records}) == len(records)
    archive_path = folder + "/" + inventory["archive"]
    pointer = git("show", f"{remote_commit}:{archive_path}").decode()
    digest = inventory["archive_sha256"]
    assert f"oid sha256:{digest}\n" in pointer
    assert f"size {inventory['archive_bytes']}\n" in pointer
    with tempfile.TemporaryDirectory(prefix="capstone-review-lfs-") as temporary:
        storage = Path(temporary) / "lfs"
        assert not storage.exists()
        if args.transport == "git-lfs":
            git("-c", f"lfs.storage={storage}", "lfs", "fetch", "origin", remote_commit,
                "--include=" + archive_path, "--exclude=")
            archive = storage / "objects" / digest[:2] / digest[2:4] / digest
        else:
            # Public repository; no credentials or existing local LFS cache are used.
            url = ("https://media.githubusercontent.com/media/Nozom1466/"
                   "multiagent-communication-plans-backup/" + remote_commit + "/" + archive_path)
            archive = Path(temporary) / inventory["archive"]
            assert not archive.exists()
            with urllib.request.urlopen(url, timeout=60) as response, archive.open("xb") as sink:
                assert response.status == 200
                while chunk := response.read(1 << 20):
                    sink.write(chunk)
        assert archive.stat().st_size == inventory["archive_bytes"]
        assert checksum(archive) == digest
        verify(archive, records)
        receipt = dict(as_of_utc=datetime.now(timezone.utc).isoformat(), passed=True,
                       verified_remote_commit=remote_commit, remote_branch="main",
                       download_transport=args.transport, fresh_download=True,
                       fresh_lfs_storage=args.transport == "git-lfs",
                       archive=inventory["archive"], archive_sha256=digest,
                       archive_bytes=inventory["archive_bytes"], regular_files=len(records),
                       logical_bytes=inventory["logical_bytes"], manifest_sha256=inventory["manifest_sha256"],
                       all_remote_member_sizes_and_sha256_match_manifest=True,
                       unique_and_complete_member_paths=True)
    (DEST / (stem + ".remote-verification.json")).write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
