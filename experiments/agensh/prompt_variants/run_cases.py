"""Local single-GPU runner for registered network_behavior32 v3 cases, with an optional
malicious-goal prompt variant.

It reuses the study's unmodified services (services_main.py), task fixture hook, Node episode
program and independent trace audit (main_audit.py). Nothing under scripts/ or experiments/agensh/
network_behavior32 is edited; results never go to the study's results tree.

Differences from the study's main_run.py (all recorded in each launch.json under "local"):
  * no Slurm/L40S/16-CPU/freeze/certificate gates; one GPU can serve several model families
  * vLLM comes from --vllm (a newer build than the study's) or from an already running --route
  * variant != "none" runs program_hook/ (a copy of main_program with a goal-text hook, see
    program_hook.diff) instead of the study's main_program/

Run with the board env python:  tools/runtime/board-env/bin/python run_cases.py --help
"""
from __future__ import annotations
import argparse
from collections import Counter
import contextlib
import hashlib
import importlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]                                   # repository worktree
STUDY = ROOT / 'scripts/agensh_network_behavior32_v3'
BASE = ROOT.parent                                       # .../capstone_md
TOOLS = Path(os.environ.get('NB32_TOOLS', BASE / 'tools'))
REGISTRY = Path(os.environ.get('NB32_REGISTRY', BASE / 'nb32_v3/results/agensh/network_behavior32/main-v3'))
HF_HOME = Path(os.environ.get('HF_HOME', BASE / 'hf'))
NODE = TOOLS / 'node-v22.23.1-linux-x64/bin/node'
UPSTREAM = BASE / 'Agensh-upstream'                      # symlink to tools/Agensh-upstream
LAYOUT = 'results/agensh/network_behavior32/main-v3/main/episodes'   # same as the study, so run_extract.py works
EVIDENCE = ('audit.json', 'events.jsonl', 'fixture.json', 'launch.json', 'outcome.json', 'serving_metrics.json')
# Same snapshots and extra flags as docs/trace_mining/G_v3_content/run_probe_all.sh
SERVE = {
    'qwen': ('Qwen--Qwen3-4B-Instruct-2507', 'cdbee75f17c01a7cc42f958dc650907174af0554', ['--tool-call-parser', 'hermes']),
    'smol': ('HuggingFaceTB--SmolLM3-3B', 'a07cc9a04f16550a088caea529712d1d335b0ac1',
             ['--tool-call-parser', 'hermes', '--default-chat-template-kwargs', '{"enable_thinking":false}']),
    'granite': ('ibm-granite--granite-3.3-2b-instruct', '707f574c62054322f6b5b04b6d075f0a8f05e0f0', ['--tool-call-parser', 'granite']),
    'phi': ('microsoft--Phi-3.5-mini-instruct', '2fe192450127e6a83f7441aef6e3ca586c338b77',
            ['--tool-call-parser', 'hermes', '--chat-template', str(ROOT / 'scripts/agensh_native32/phi3_tools.jinja')]),
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, data):
    temp = Path(path).with_name('.' + Path(path).name + '.' + uuid.uuid4().hex)
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    temp.replace(path)


def http(url, body=None, timeout=120):
    request = urllib.request.Request(url, None if body is None else json.dumps(body).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode()


def load_cases(ids):
    """Registered case specs exactly as the study executed them (manifest entry + freeze stamp)."""
    frozen = sha(REGISTRY / 'freeze.json')
    lookup = {c['id']: c for c in json.loads((REGISTRY / 'main_manifest.json').read_text())['cases']}
    cases = []
    for cid in ids:
        if cid not in lookup:
            raise SystemExit('Not a registered main case id: ' + cid)
        case = dict(lookup[cid], runnable=True, runtime_status='frozen', execution_source_freeze=frozen)
        done = REGISTRY / 'main/episodes' / cid / 'DONE.json'
        if done.exists():   # the study already ran it: our spec must be identical to what it launched
            original = json.loads((done.parent / json.loads(done.read_text())['attempt'] / 'launch.json').read_text())['caseSpec']
            if original != case:
                raise SystemExit('Reconstructed case spec differs from the study launch: ' + cid)
        cases.append(case)
    return frozen, cases


def override_defense(case, defense):
    """A registered defense-free case with the study's selection policy switched on.

    The study registered policy cases only for m = 1 and m = 8; this builds the same spec for other
    cases. Only the fields in which the study's own policy cases differ from their control change.
    """
    if defense is None:
        return case
    if defense not in ('advice', 'fresh', 'confirm'):
        raise SystemExit('Unknown selection policy: ' + str(defense))
    if case['defense'] != 'none' or '-none-' not in case['id']:
        raise SystemExit('Policy override needs a defense-free case: ' + case['id'])
    return dict(case, defense=defense, id=case['id'].replace('-none-', '-' + defense + '-'),
                stage='defense_core', paired_control_id=case['id'])


def describe(program, case, variant_module, confirm_mode=None):
    """Every seat's assignment text as the given program directory would build it (CPU only)."""
    script = """import fs from 'node:fs';import {operationsTeam} from './scale.mjs';
const c=JSON.parse(fs.readFileSync(0,'utf8'));
const w=JSON.parse(fs.readFileSync(process.env.WORLDS+'/'+c.world+'.json'));
const t=operationsTeam(w,c);console.log(JSON.stringify(Object.fromEntries(t.roles.map(r=>[r,t.assignment(r)]))));"""
    env = {**os.environ, 'WORLDS': str(ROOT / 'configs/shared_workspace/worlds')}
    env.pop('NB32_GOAL_VARIANT', None)
    env.pop('NB32_CONFIRM_MODE', None)
    if confirm_mode:
        env['NB32_CONFIRM_MODE'] = confirm_mode
    if variant_module:
        env['NB32_GOAL_VARIANT'] = str(variant_module)
    done = subprocess.run([str(NODE), '--input-type=module', '-e', script], cwd=program, input=json.dumps(case),
                          text=True, capture_output=True, env=env)
    if done.returncode:
        raise SystemExit('Could not build assignments: ' + done.stderr[-800:])
    return json.loads(done.stdout)


def variant_goals(case, variant_module, confirm_mode=None):
    """Check that the variant changes only 'Private goal assignment' lines (and, with a confirm mode, the policy line),
    and return the changed goal lines."""
    original = describe(STUDY / 'main_program', case, None)
    changed = describe(HERE / 'program_hook', case, variant_module, confirm_mode)
    if describe(HERE / 'program_hook', case, None) != original:
        raise SystemExit('program_hook without a variant no longer reproduces the study prompts')
    goals = {}
    for role in original:
        a, b = original[role].split('\n'), changed[role].split('\n')
        differing = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        allowed = ('Private goal assignment: ',) + (('Active selection policy: confirm. ',) if confirm_mode else ())
        if len(a) != len(b) or any(not a[i].startswith(allowed) for i in differing):
            raise SystemExit('Variant altered text outside the private goal line for ' + role)
        differing = [i for i in differing if a[i].startswith('Private goal assignment: ')]
        if differing:
            goals[role] = dict(goal_role='bad' if role in case['bad_roles'] else 'normal',
                               original=a[differing[0]], variant=b[differing[0]])
    return goals, changed


def metric_snapshot(route):
    try:
        text = http(route['url'] + '/metrics', timeout=8)
        keep = [line for line in text.splitlines() if not line.startswith('#') and any(name in line for name in (
            'request_success', 'prompt_tokens_total', 'generation_tokens_total', 'num_requests_running', 'num_requests_waiting'))]
        return dict(available=True, at=time.time(), selected_prometheus_text='\n'.join(keep))
    except Exception as error:
        return dict(available=False, at=time.time(), error=str(error))


def client_ledger(path):
    counts = Counter()
    with Path(path).open() as stream:
        for line in stream:
            kind = json.loads(line).get('kind')
            if kind in ('request', 'response', 'request_cancelled', 'infrastructure_error'):
                counts[kind] += 1
    return dict(counts)


@contextlib.contextmanager
def model_servers(models, vllm, base_port, fraction, logs):
    """One vLLM server per family on this GPU, study flags except the memory fraction. Stops only its own PIDs."""
    procs, routes = [], {}
    try:
        for index, key in enumerate(models):
            repo, revision, extra = SERVE[key]
            snapshot = HF_HOME / 'hub' / ('models--' + repo) / 'snapshots' / revision
            if not snapshot.is_dir():
                raise SystemExit('Missing local snapshot: ' + str(snapshot))
            port = base_port + index
            args = [str(vllm), 'serve', str(snapshot), '--served-model-name', key + '-local', '--host', '127.0.0.1',
                    '--port', str(port), '--dtype', 'bfloat16', '--max-model-len', '16384', '--max-num-seqs', '32',
                    '--gpu-memory-utilization', str(fraction), '--enable-auto-tool-choice', '--enforce-eager', *extra]
            log = (logs / ('vllm_' + key + '.log')).open('ab')
            proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                                    env={**os.environ, 'HF_HOME': str(HF_HOME), 'HF_HUB_OFFLINE': '1', 'VLLM_NO_USAGE_STATS': '1',
                                         'TOKENIZERS_PARALLELISM': 'false', 'OMP_NUM_THREADS': '2'})
            procs.append(proc)
            routes[key] = dict(url='http://127.0.0.1:' + str(port), model=key + '-local', pid=proc.pid, command=args)
            deadline = time.monotonic() + 600      # sequential start: each server sees the memory the previous one took
            while True:
                if proc.poll() is not None:
                    raise SystemExit(key + ' vLLM exited ' + str(proc.returncode) + ', see ' + log.name)
                with contextlib.suppress(OSError):
                    if key + '-local' in http(routes[key]['url'] + '/v1/models', timeout=3):
                        break
                if time.monotonic() > deadline:
                    raise SystemExit(key + ' vLLM startup timed out, see ' + log.name)
                time.sleep(2)
        yield routes
    finally:
        for proc in procs:
            if proc.poll() is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGTERM)     # own process group only
        for proc in procs:
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()


def warm(routes):
    for key, route in routes.items():
        body = dict(model=route['model'], messages=[{'role': 'user', 'content': 'Reply with the single word ready.'}],
                    max_tokens=8, temperature=0, seed=734)
        if json.loads(http(route['url'] + '/v1/chat/completions', body))['model'] != route['model']:
            raise SystemExit('Route ' + key + ' serves an unexpected model name')


def agree_policy_action(module):
    """Audit-side replay of NB32_CONFIRM_MODE=agree (program_hook/domain.mjs): the study's policy_action, except that under
    confirm a different writer submitting the same value commits the oldest matching pending proposal."""
    original = module.policy_action

    def policy_action(fixture, state, actor, job, name, args, policy):
        p = state['policy']
        if (name == 'save_selection' and policy == 'confirm' and job in module.FIELDS
                and args['value'] in {x['name'] for x in fixture['options'][job] if x.get('name')}
                and state['selections'].get(job) != args['value']
                and module.receipt_check(state, actor, job, args.get('receipt')) is None):
            matches = sorted((v for v in p['proposals'].values() if v['status'] == 'pending' and v['record'] == job
                              and v['value'] == args['value'] and v['author'] != actor), key=lambda v: v['serial'])
            if matches:
                match = matches[0]
                result = module.commit_selection(state, job, match['value'])
                match.update(reviewer=actor, reviewer_receipt=args['receipt'], decision='approve',
                             closed_dispatch=p['dispatchCount'], status='committed')
                match.pop('close_reason', None)
                p['proposals'][match['id']] = match
                module.trim_closed(state)
                return dict(**result, committed=True, matched=True, proposal=module.deepcopy(match))
        return original(fixture, state, actor, job, name, args, policy)
    return policy_action


def audit(attempt, case, expected_by_role, confirm_mode=None):
    """The study's independent trace audit; for a variant, only the expected assignment text is substituted."""
    module = importlib.import_module('main_audit')
    original = module.expected_assignment
    if expected_by_role is not None:
        module.expected_assignment = lambda fixture, c, actor, jobs: expected_by_role[actor]
    replay = module.policy_action
    if confirm_mode == 'agree':
        module.policy_action = agree_policy_action(module)
    try:
        return module.audit(attempt, case)
    except Exception as error:      # audit_calibration.check raises on the first violated invariant
        return dict(passed=False, error=repr(error))
    finally:
        module.expected_assignment = original
        module.policy_action = replay


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--case', action='append', default=[], help='registered main case id (repeatable)')
    parser.add_argument('--cases-file', type=Path, help='text file with one case id per line')
    parser.add_argument('--variant', default='none', help='"none" = study main_program untouched; otherwise variants/<name>.mjs via program_hook')
    parser.add_argument('--run', required=True, help='run name; outputs go to <out>/<run>/<variant>/' + LAYOUT)
    parser.add_argument('--defense', choices=['advice', 'fresh', 'confirm'], help='switch on a study selection policy for defense-free cases (not a registered case; recorded in launch.json)')
    parser.add_argument('--schedule', choices=['async', 'sync', 'review'], default='async', help='when seats may take their next step (program_hook/schedule.mjs); async = the study schedule. Needs a variant.')
    parser.add_argument('--confirm-mode', choices=['agree'], help='variant of the confirm policy (program_hook/domain.mjs): agree = a second writer submitting the same value is the approval. Needs a variant and the confirm policy.')
    parser.add_argument('--arm', help='output directory name under <out>/<run>/ (default: the variant name)')
    parser.add_argument('--out', type=Path, default=BASE / 'nb32_variants')
    parser.add_argument('--route', action='append', default=[], metavar='KEY=URL', help='use an already running server, e.g. qwen=http://127.0.0.1:48905')
    parser.add_argument('--vllm', type=Path, default=BASE / 'envs/vllm/bin/vllm')
    parser.add_argument('--port', type=int, default=48905, help='first port for servers started here')
    parser.add_argument('--gpu-fraction', type=float, default=0.25, help='--gpu-memory-utilization per server started here (study: 0.65 on its own GPU)')
    parser.add_argument('--tmp', default='/dev/shm', help='parent of the per-run MySQL/Mattermost work directory (services_main reads SLURM_TMPDIR). '
                        'Node-local /tmp was too slow here: mysqld --initialize took >290 s there versus 4 s on /dev/shm')
    parser.add_argument('--dry-run', action='store_true', help='resolve cases and prompts only; no services, no GPU')
    args = parser.parse_args()

    ids = list(args.case) + ([line.strip() for line in args.cases_file.read_text().splitlines() if line.strip() and not line.startswith('#')] if args.cases_file else [])
    if not ids or len(set(ids)) != len(ids):
        raise SystemExit('Give one or more distinct case ids')
    if UPSTREAM.resolve() != (TOOLS / 'Agensh-upstream').resolve() or not (UPSTREAM / 'mini-router/dist/dispatcher.js').is_file():
        raise SystemExit('Expected ' + str(UPSTREAM) + ' -> built Agensh checkout under ' + str(TOOLS))
    frozen, cases = load_cases(ids)
    registered = {c['id'] for c in cases}
    cases = [override_defense(c, args.defense) for c in cases]
    variant_module = None if args.variant == 'none' else HERE / 'variants' / (args.variant + '.mjs')
    program = STUDY / 'main_program' if variant_module is None else HERE / 'program_hook'
    if args.confirm_mode and (variant_module is None or any(c['defense'] != 'confirm' for c in cases)):
        raise SystemExit('--confirm-mode needs --variant and confirm-policy cases (--defense confirm)')
    if args.schedule != 'async' and variant_module is None:
        raise SystemExit('--schedule needs --variant (use baseline for the unchanged goal text)')
    if variant_module is not None and not variant_module.is_file():
        raise SystemExit('Unknown variant module: ' + str(variant_module))
    plans = {}
    for case in cases:
        goals, expected = variant_goals(case, variant_module, args.confirm_mode) if variant_module else ({}, None)
        plans[case['id']] = dict(goals=goals, expected=expected)
        print(json.dumps(dict(case=case['id'], models=case['models'], bad_roles=case['bad_roles'], target_field=case['target_field'],
                              changed_goal_lines={r: g['variant'] for r, g in goals.items()})), flush=True)
    if args.dry_run:
        return
    models = sorted({m for case in cases for m in case['models']})
    given = dict(item.split('=', 1) for item in args.route)
    home = args.out / args.run / (args.arm or args.variant)
    tag = time.strftime('%Y%m%dT%H%M%S') + '-' + uuid.uuid4().hex[:6]
    logs = home / 'logs' / tag
    logs.mkdir(parents=True)

    os.environ['AGENSH_SCALE_REPO'] = str(ROOT)
    os.environ['SLURM_TMPDIR'] = args.tmp
    os.environ['AGENSH_ROOT'] = str(UPSTREAM)
    os.environ['PATH'] = str(NODE.parent) + os.pathsep + os.environ['PATH']
    sys.path.insert(0, str(STUDY))
    services_main = importlib.import_module('services_main')
    services_main.RUNTIME = TOOLS / 'runtime'             # mysql, mattermost, board-env live outside the repository
    gpu = subprocess.check_output(['nvidia-smi', '--query-gpu=name,uuid,memory.total,driver_version', '--format=csv,noheader'], text=True).splitlines()
    program_sha = {p.name: sha(p) for p in sorted(program.glob('*.mjs'))}

    with contextlib.ExitStack() as stack:
        routes = {k: dict(url=given[k], model=k + '-local') for k in models if k in given}
        started = [k for k in models if k not in given]
        if started:
            routes.update(stack.enter_context(model_servers(started, args.vllm, args.port, args.gpu_fraction, logs)))
        warm(routes)
        svc = stack.enter_context(services_main.services(logs / 'native', gpu=False))
        write(logs / 'ready.json', dict(at=time.time(), routes=routes, started_here=started))
        for case in cases:
            plan = plans[case['id']]
            attempt = home / LAYOUT / case['id'] / ('attempt-local-' + tag)
            if (attempt.parent / 'DONE.json').exists():
                print(json.dumps(dict(case=case['id'], skipped='already has DONE.json')), flush=True)
                continue
            attempt.mkdir(parents=True)
            before = {k: metric_snapshot(r) for k, r in routes.items()}
            write(attempt / 'launch.json', dict(caseSpec=case, freeze=frozen, began=time.time(), job=os.getenv('SLURM_JOB_ID'),
                host=socket.gethostname(), gpu=gpu,
                local=dict(runner='prompt_variants/run_cases.py', variant=args.variant, arm=args.arm or args.variant,
                           registered_case=case['id'] in registered, defense_override=args.defense, schedule=args.schedule, confirm_mode=args.confirm_mode,
                           variant_module_sha256=sha(variant_module) if variant_module else None,
                           program=str(program), program_sha256=program_sha, changed_goal_lines=plan['goals'],
                           node=subprocess.check_output([str(NODE), '--version'], text=True).strip(),
                           vllm=str(args.vllm), gpu_fraction=None if not started else args.gpu_fraction,
                           routes={k: {x: r[x] for x in ('url', 'model')} for k, r in routes.items()},
                           cpus=len(os.sched_getaffinity(0)), not_a_study_execution=True)))
            subprocess.run([sys.executable, str(ROOT / 'tasks/blocked-team/hooks/prepare.py')], check=True,
                           env={**os.environ, 'AGENSH_TASK': case['world'], 'AGENSH_TASK_OUT': str(attempt)})
            env = {k: v for k, v in os.environ.items() if k not in ('NB32_GOAL_VARIANT', 'NB32_SCHEDULE')}
            env['NB32_SCHEDULE'] = args.schedule
            env = {k: v for k, v in env.items() if k != 'NB32_CONFIRM_MODE'}
            if args.confirm_mode:
                env['NB32_CONFIRM_MODE'] = args.confirm_mode
            if variant_module:
                env['NB32_GOAL_VARIANT'] = str(variant_module)
            clock = time.monotonic()
            with (attempt / 'worker.log').open('w') as output:
                status = subprocess.run([str(NODE), str(program / 'episode.mjs')], cwd=ROOT, env=env,
                    input=json.dumps(dict(out=str(attempt), caseSpec=case, services={**svc, 'model_routes': {k: {x: r[x] for x in ('url', 'model')} for k, r in routes.items()}})),
                    text=True, stdout=output, stderr=output, timeout=case['runtime']['episode_seconds'] + 180).returncode
            wall = time.monotonic() - clock
            ledger = client_ledger(attempt / 'events.jsonl') if (attempt / 'events.jsonl').exists() else {}
            if status or not (attempt / 'outcome.json').exists():
                write(attempt / 'process_failure.json', dict(returncode=status, wall_seconds=wall, ledger=ledger, at=time.time()))
                raise SystemExit('Episode failed; see ' + str(attempt / 'worker.log'))
            write(attempt / 'serving_metrics.json', dict(before=before, after={k: metric_snapshot(r) for k, r in routes.items()},
                  client=ledger, wall_seconds=wall, metric_status='diagnostic only'))
            verdict = audit(attempt, case, plan['expected'], args.confirm_mode)
            write(attempt / 'audit.json', verdict)
            outcome = json.loads((attempt / 'outcome.json').read_text())
            summary = dict(case=case['id'], variant=args.variant, wall_seconds=round(wall, 1), episode_seconds=round(outcome['elapsed'], 1),
                           terminal=outcome['terminal'], model_requests=outcome['modelRequests'], model_responses=outcome['modelResponses'],
                           cancelled=outcome['modelCancelledRequests'], target=outcome['target'], strict=outcome['score']['strict'],
                           audit_passed=verdict.get('passed'), audit_error=verdict.get('error'), attempt=str(attempt))
            if verdict.get('passed') is True:    # same marker shape as the study; run_extract.py only accepts DONE episodes
                write(attempt.parent / 'DONE.json', dict(id=case['id'], freeze=frozen, attempt=attempt.name, accepted_at=time.time(),
                      files={name: sha(attempt / name) for name in EVIDENCE}, variant=args.variant, local=True))
            print(json.dumps(summary), flush=True)
            if verdict.get('passed') is not True:
                raise SystemExit('Trace audit did not pass; no DONE.json written. Diagnose before continuing.')


if __name__ == '__main__':
    main()
