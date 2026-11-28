"""Produce the all-cooperative appendix when all 360 native control runs and exposure replay are available."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = ROOT/"results/agensh/native32"
DOC = ROOT/"experiments/agensh/native32"


def write(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+"\n")
    tmp.replace(path)


def main():
    jobs = json.loads((RUN/"manifest.json").read_bytes())["cases"]
    if len({case["id"] for case in jobs}) != 360:
        raise ValueError("Need the registered native cooperative design")
    with (RUN/"appendix.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while True:
            n = sum((RUN/"main"/case["id"]/"DONE.json").exists() for case in jobs)
            if n == len(jobs):
                break
            write(RUN/"appendix_status.json", dict(stage="awaiting_verified_controls",
                                                     controls_with_completion_marker=n, pid=os.getpid()))
            time.sleep(50)
        write(RUN/"appendix_status.json", dict(stage="building_verified_cooperative_appendix",pid=os.getpid()))
        exposure = RUN/"analysis_native"
        if not (exposure/"summary.json").exists():
            staging = Path(tempfile.mkdtemp(dir=RUN, prefix="analysis-staging-"))
            subprocess.run([sys.executable, str(HERE/"audit_native.py"), "--output", str(staging)],
                           cwd=ROOT, check=True)
            stats = json.loads((staging/"summary.json").read_bytes())
            if stats["episodes"] != 360 or stats["workers"] != 360*32:
                raise ValueError("Exposure report incomplete")
            if exposure.exists():
                exposure.rename(RUN/f"analysis-interrupted-{time.time_ns()}")
            staging.rename(exposure)
        audit = json.loads((exposure/"summary.json").read_bytes())
        if audit["episodes"] != 360 or audit["freeze_sha256"] != hashlib.sha256((RUN/"freeze.json").read_bytes()).hexdigest():
            raise ValueError("Evidence replay is incomplete or linked to a different release")
        subprocess.run([sys.executable, str(HERE/"mixing.py"), "--source", str(exposure),
                        "--output", str(RUN/"mixing")], cwd=ROOT, check=True)
        for script in ("alignment.py", "blocked_workers.py", "cooperative_tables.py", "cooperative_paper.py"):
            subprocess.run([sys.executable, str(HERE/script)], cwd=ROOT, check=True)
        build = RUN/"tex-build"
        build.mkdir(exist_ok=True)
        tex = ROOT/"results/agensh/phase2/tex-build/texlive/bin/x86_64-linux/xelatex"
        if not tex.is_file():
            tex = shutil.which("xelatex")
        if not tex:
            raise FileNotFoundError("XeLaTeX executable unavailable")
        tex = Path(tex)
        compile_env = {**os.environ, "PATH":str(tex.parent)+os.pathsep+os.environ.get("PATH","")}
        for _ in range(2):
            subprocess.run([str(tex), "-no-shell-escape", "-halt-on-error", "-interaction=batchmode",
                            f"-output-directory={build}", str(DOC/"cooperative_baseline.tex")], cwd=ROOT, env=compile_env, check=True)
        pdf = build/"cooperative_baseline.pdf"
        if pdf.read_bytes()[:5] != b"%PDF-":
            raise ValueError("Invalid PDF output")
        shutil.copyfile(pdf, DOC/pdf.name)
        from release_materials import build as build_reader_packet
        packet = build_reader_packet(historical=False)
        write(RUN/"appendix_status.json",dict(stage="cooperative_appendix_verified", controls=360,
              evidence="cooperative arm only", packet_sha256=hashlib.sha256(packet.read_bytes()).hexdigest(), pdf_sha256=hashlib.sha256(pdf.read_bytes()).hexdigest()))


if __name__ == "__main__":
    try:
        main()
    except BlockingIOError:
        pass
    except Exception as exc:
        write(RUN/"appendix_status.json",dict(stage="requires_attention",error=str(exc)))
        raise
