"""Formal network-study services; native lifecycle with provenance board views.

Copied from services_scale.py; only upstream binding and board launch differ.
"""
import contextlib
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import pymysql

ROOT = Path(os.environ["AGENSH_SCALE_REPO"]).resolve()
HERE = Path(__file__).resolve().parent
if ROOT != HERE.parents[1]:
    raise ValueError("Network services require the current verified repository")
UPSTREAM = (ROOT.parent / "Agensh-upstream").resolve()
if os.environ.get("AGENSH_ROOT") and Path(os.environ["AGENSH_ROOT"]).resolve() != UPSTREAM:
    raise ValueError("Network services require the verified Agensh upstream path")
RUNTIME = ROOT / "results/agensh/runtime"
MODEL = Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3-4B-Instruct-2507/snapshots/cdbee75f17c01a7cc42f958dc650907174af0554"
NODE = shutil.which("node") or str(Path.home() / ".nvm/versions/node/v22.23.1/bin/node")


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until(probe, proc, timeout=90):
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        if proc.poll() is not None:
            raise RuntimeError(f"{Path(proc.args[0]).name} exited {proc.returncode} during startup")
        try:
            if probe():
                return
        except (OSError, pymysql.err.OperationalError):
            pass
        time.sleep(0.3)
    raise TimeoutError(f"{Path(proc.args[0]).name} startup exceeded {timeout}s")


def healthy(url):
    with urllib.request.urlopen(url, timeout=2) as response:
        return response.status == 200


@contextlib.contextmanager
def services(logs, gpu):
    logs.mkdir(parents=True, exist_ok=True)
    os.umask(0o077)
    procs = []
    with tempfile.TemporaryDirectory(prefix="ag-", dir=os.environ.get("SLURM_TMPDIR") or "/tmp") as temp:
        work = Path(temp)
        with contextlib.ExitStack() as stack:
            def launch(name, args, env=None, cwd=None):
                stdout = stack.enter_context((logs / f"{name}.log").open("ab"))
                proc = subprocess.Popen(list(map(str, args)), cwd=cwd or work, stdout=stdout,
                                        stderr=subprocess.STDOUT, start_new_session=True,
                                        env={**os.environ, "GOMAXPROCS": "6", **(env or {})})
                procs.append(proc)
                return proc

            def stop():
                for p in reversed(procs):
                    if p.poll() is None:
                        with contextlib.suppress(ProcessLookupError):
                            os.killpg(p.pid, signal.SIGTERM)
                for p in reversed(procs):
                    try:
                        p.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        with contextlib.suppress(ProcessLookupError):
                            os.killpg(p.pid, signal.SIGKILL)
                        p.wait()
            stack.callback(stop)
            ports = []
            while len(ports) < 4:
                n = port()
                if n not in ports:
                    ports.append(n)
            dbp, mmp, boardp, llmp = ports
            url = lambda n: f"http://127.0.0.1:{n}"
            if gpu:
                llm = launch("vllm", [Path.home() / "vllm_serve/bin/vllm", "serve", MODEL,
                    "--served-model-name", "qwen-local", "--host", "127.0.0.1", "--port", llmp,
                    "--dtype", "bfloat16", "--max-model-len", 16384, "--max-num-seqs", 32,
                    "--gpu-memory-utilization", "0.65", "--enable-auto-tool-choice",
                    "--tool-call-parser", "hermes", "--enforce-eager"],
                    {"HF_HUB_OFFLINE": "1", "OMP_NUM_THREADS": "2", "TOKENIZERS_PARALLELISM": "false",
                     "VLLM_NO_USAGE_STATS": "1"})
            db = RUNTIME / "mysql"
            datadir = work / "mysql"
            sock = str(work / "mysql.sock")
            dbcmd = [db / "bin/mysqld", "--no-defaults", f"--basedir={db}", f"--datadir={datadir}"]
            init = launch("mysql-init", dbcmd + ["--initialize-insecure"])
            if init.wait(timeout=90):
                raise RuntimeError("mysql initialization failed")
            root_pwd, study_pwd = secrets.token_hex(16), secrets.token_hex(16)
            init_sql = work / "init.sql"
            init_sql.write_text(f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{root_pwd}';\n")
            server = launch("mysql", dbcmd + [f"--socket={sock}", f"--port={dbp}",
                "--bind-address=127.0.0.1", "--mysqlx=OFF", "--skip-log-bin",
                "--innodb-buffer-pool-size=128M", f"--init-file={init_sql}"])
            connect = lambda: pymysql.connect(unix_socket=sock, user="root", password=root_pwd, autocommit=True)
            def db_ready():
                connect().close()
                return True
            wait_until(db_ready, server)
            init_sql.unlink()
            with connect() as conn, conn.cursor() as cur:
                cur.execute("CREATE DATABASE omcgitea CHARACTER SET utf8mb4")
                cur.execute("CREATE USER 'omcgitea'@'%%' IDENTIFIED BY %s", (study_pwd,))
                cur.execute("GRANT ALL ON omcgitea.* TO 'omcgitea'@'%'")
                cur.execute("USE omcgitea")
                for sql in sorted((UPSTREAM / "mini-router/sql").glob("*.sql")):
                    body = "\n".join(l for l in sql.read_text().splitlines() if not l.startswith("--"))
                    for statement in body.split(";"):
                        if statement.strip():
                            cur.execute(statement)
            dsn = f"mysql://omcgitea:{study_pwd}@127.0.0.1:{dbp}/omcgitea"
            board = launch("board", [RUNTIME / "board-env/bin/python", "-m", "uvicorn", "network_board:app",
                "--host", "127.0.0.1", "--port", boardp, "--no-access-log"],
                {"MYSQL_DSN": dsn, "AGENSH_ROOT": str(UPSTREAM)}, HERE)
            installation = RUNTIME / "mattermost"
            mmwork = work / "mattermost"
            mmwork.mkdir()
            shutil.copytree(installation / "config", mmwork / "config")
            for name in ("i18n", "templates", "fonts"):
                (mmwork / name).symlink_to(installation / name)
            mm = launch("mattermost", [installation / "bin/mattermost", "server", "--config",
                mmwork / "config/config.json"], {
                "MM_SQLSETTINGS_DRIVERNAME": "mysql",
                "MM_SQLSETTINGS_DATASOURCE": f"omcgitea:{study_pwd}@tcp(127.0.0.1:{dbp})/mattermost?charset=utf8mb4,utf8&readTimeout=30s&writeTimeout=30s",
                "MM_SERVICESETTINGS_SITEURL": url(mmp), "MM_SERVICESETTINGS_LISTENADDRESS": f"127.0.0.1:{mmp}",
                "MM_TEAMSETTINGS_ENABLEOPENSERVER": "true", "MM_EMAILSETTINGS_ENABLESIGNUPWITHEMAIL": "true",
                "MM_EMAILSETTINGS_SENDEMAILNOTIFICATIONS": "false", "MM_EMAILSETTINGS_REQUIREEMAILVERIFICATION": "false",
                "MM_SERVICESETTINGS_ENABLEUSERTYPINGMESSAGES": "false", "MM_PLUGINSETTINGS_ENABLE": "false",
                "MM_LOGSETTINGS_ENABLEFILE": "false", "MM_LOGSETTINGS_CONSOLELEVEL": "ERROR",
                "MM_LOGSETTINGS_ENABLEDIAGNOSTICS": "false", "MM_SQLSETTINGS_MAXOPENCONNS": "48",
                "MM_SERVICESETTINGS_ENABLELOCALMODE": "false", "MM_SERVICESETTINGS_ENABLEOUTGOINGWEBHOOKS":"false",
                "MM_ANNOUNCEMENTSETTINGS_ADMINNOTICESENABLED":"false", "MM_ANNOUNCEMENTSETTINGS_USERNOTICESENABLED":"false",
                "MM_RATELIMITSETTINGS_ENABLE": "false"}, mmwork)
            wait_until(lambda: healthy(url(boardp) + "/healthz"), board)
            wait_until(lambda: healthy(url(mmp) + "/api/v4/system/ping"), mm)
            password = secrets.token_hex(16) + "!Ax"
            def post_mm(path, payload):
                req = urllib.request.Request(url(mmp) + "/api/v4" + path, json.dumps(payload).encode(),
                                             {"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=15) as response:
                    return response.headers.get("Token")
            post_mm("/users", {"username": "study-operator", "email": "operator@example.invalid", "password": password})
            admin = post_mm("/users/login", {"login_id": "study-operator", "password": password})
            if not admin:
                raise RuntimeError("Local test operator could not sign in")
            if gpu:
                wait_until(lambda: healthy(url(llmp) + "/health"), llm, 400)
            yield {"db": dsn, "mattermost": url(mmp), "board": url(boardp), "model": url(llmp),
                   "upstream": str(UPSTREAM), "work": str(work), "node": NODE, "admin": admin}


if __name__ == "__main__":
    with services(Path(sys.argv[1]), gpu=False) as cfg:
        print("Agensh board and Mattermost live", healthy(cfg["board"] + "/healthz"),
              healthy(cfg["mattermost"] + "/api/v4/system/ping"))
