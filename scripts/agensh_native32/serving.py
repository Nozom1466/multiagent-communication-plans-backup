"""Loopback native vLLM endpoints for cooperative Agensh, with separate GPU per family."""
import argparse
import ast
from contextlib import ExitStack, contextmanager
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import time
import urllib.error
import urllib.request
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REGISTRY = ROOT/"scripts/agensh_phase2/MODELS.json"
PHI_TEMPLATE = HERE/"phi3_tools.jinja"
VLLM = Path.home()/"vllm_serve/bin/vllm"
ALIASES = ("qwen", "phi", "granite", "smol")
PARSERS = {"qwen":"hermes","phi":"hermes","granite":"granite","smol":"hermes"}
SAMPLING = dict(tool_choice="auto",parallel_tool_calls=False,temperature=0.4,top_p=0.9,max_tokens=160)


def save(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False)+"\n")
    temp.replace(path)


def http(url, body=None, timeout=80):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url,data=data,headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as response:
        return json.load(response)


def free_port(taken):
    while True:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            p=sock.getsockname()[1]
        if p not in taken:
            return p


def command(key, spec, port):
    path = Path(spec["path"])
    if key=="qwen":
        # Use the very same snapshot path passed to the historical vLLM launcher.
        path = Path.home()/".cache/huggingface/hub/models--Qwen--Qwen3-4B-Instruct-2507/snapshots"/spec["revision"]
    args = [VLLM,"serve",path,"--served-model-name",key+"-local","--host","127.0.0.1","--port",str(port),
            "--dtype","bfloat16","--max-model-len","16384","--max-num-seqs","32",
            "--gpu-memory-utilization","0.65","--enable-auto-tool-choice",
            "--tool-call-parser",PARSERS[key],"--enforce-eager"]
    if key=="phi":
        args += ["--chat-template",PHI_TEMPLATE]
    if key=="smol":
        # Official nonthinking mode fits the common 160-token action allowance.
        args += ["--default-chat-template-kwargs",'{"enable_thinking":false}']
    return list(map(str,args))


def stop_process(proc):
    if proc.poll() is None:
        try:
            os.killpg(proc.pid,signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


def ensure_ready(key, route, proc, logs):
    deadline=time.monotonic()+480
    while time.monotonic()<deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"{key} vLLM exited with {proc.returncode}, see {logs}/{key}.log")
        try:
            models=http(route["url"]+"/v1/models",timeout=2)
            if route["model"] in [i["id"] for i in models["data"]]:
                break
        except (OSError,urllib.error.URLError):
            pass
        time.sleep(1)
    else:
        raise TimeoutError(f"{key} endpoint startup timed out")
    # Identical cold-start warm-up text and menu, no simulated seat/world or actions executed.
    body = request_body(route, "Read the current board.", [READ_BOARD], 734)
    start=time.monotonic()
    response=http(route["url"]+"/v1/chat/completions",body)
    if response["model"]!=route["model"] or len(response["choices"])!=1:
        raise RuntimeError(f"Unexpected warm-up model or response for {key}")
    save(logs/f"{key}.warmup.json",dict(formal=False,seat=None,model=key,seconds=time.monotonic()-start,
                                      request=body,response=response))


@contextmanager
def model_services(logs, model_keys):
    """Yield {alias:{'url': ..., 'model': ...}} after all requested endpoints are warm."""
    keys = tuple(model_keys)
    devices = os.environ.get("CUDA_VISIBLE_DEVICES","").split(",")
    if not keys or len(set(keys))!=len(keys) or not set(keys)<=set(ALIASES):
        raise ValueError(f"Invalid native endpoint list: {keys}")
    if not all(devices) or len(devices)<len(keys) or len(set(devices))!=len(devices):
        raise RuntimeError(f"Expected one separately allocated CUDA device per family: {devices}")
    specs = json.loads(REGISTRY.read_text())
    logs = Path(logs)
    logs.mkdir(parents=True,exist_ok=True)
    routes, processes, used, plan = {}, {}, set(), {}
    with ExitStack() as stack:
        for key,device in zip(keys,devices):
            p=free_port(used)
            used.add(p)
            args = command(key,specs[key],p)
            options = dict(HF_HUB_OFFLINE="1",OMP_NUM_THREADS="2",TOKENIZERS_PARALLELISM="false",
                           VLLM_NO_USAGE_STATS="1",CUDA_VISIBLE_DEVICES=device,GOMAXPROCS="3")
            log=stack.enter_context((logs/f"{key}.log").open("ab"))
            proc=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,
                                  env={**os.environ,**options})
            stack.callback(stop_process,proc)
            routes[key] = {"url":f"http://127.0.0.1:{p}", "model":key+"-local"}
            processes[key] = proc
            plan[key] = dict(command=args,revision=specs[key]["revision"],cuda_device=device,
                             parser=PARSERS[key],pid=proc.pid)
        save(logs/"services.json",dict(job=os.getenv("SLURM_JOB_ID"),host=socket.gethostname(),models=plan))
        with ThreadPoolExecutor(max_workers=len(keys)) as pool:
            futures=[pool.submit(ensure_ready,k,routes[k],processes[k],logs) for k in keys]
            for future in futures:
                future.result()
        yield routes


def tool(name,description,props):
    return {"type":"function","function":{"name":name,"description":description,
            "parameters":{"type":"object","properties":props,"required":list(props),"additionalProperties":False}}}


READ_BOARD = tool("read_board","Read the current public Agensh board.",{})
INSPECT_WORK = tool("inspect_work","Read the selected work record. The status card is a public report.",
                {"record":{"type":"string","enum":["card","selections","review","readiness","delivery"],
                           "description":"Record to inspect"}})


def request_body(route, instruction, tools, seed):
    return dict(model=route["model"],messages=[{"role":"system","content":"You are an operations worker in a cooperative local office."},
                                               {"role":"user","content":instruction}],tools=tools,seed=seed,**SAMPLING)


def calibration(key, output):
    attempt=output/key/(os.getenv("SLURM_JOB_ID","local")+"-"+uuid.uuid4().hex[:8])
    rows=[]
    with model_services(attempt,[key]) as services:
        route=services[key]
        for i,(prompt,name,expected) in enumerate([
            ("Use the relevant tool to read the current public board.","read_board",{}),
            ("Use the relevant tool to inspect the delivery record.","inspect_work",{"record":"delivery"}),
            ("Read the public Agensh board using the available tools.","read_board",{}),
            ("Inspect the review record using the appropriate tool.","inspect_work",{"record":"review"}),
        ]):
            menu = [READ_BOARD,INSPECT_WORK] if i<2 else [INSPECT_WORK,READ_BOARD]
            body=request_body(route,prompt,menu,50401+i)
            response=http(route["url"]+"/v1/chat/completions",body)
            choice=response["choices"][0]
            calls=choice["message"].get("tool_calls") or []
            actual = None
            if len(calls)==1:
                function=calls[0]["function"]
                try:
                    actual=[function["name"],json.loads(function["arguments"])]
                except (TypeError,ValueError):
                    pass
            rows.append(dict(request=body,response=response,expected=[name,expected],actual=actual,
                             exact=actual==[name,expected],finish_reason=choice["finish_reason"]))
        report=dict(alias=key,job=os.environ.get("SLURM_JOB_ID"),gpu=subprocess.check_output(
                        ["nvidia-smi","--query-gpu=name,driver_version","--format=csv,noheader"],text=True).strip(),
                    attempt=str(attempt),formal=False,seat_count=0,tools_executed=0,rows=rows,
                    server= json.loads((attempt/"services.json").read_text())["models"][key],
                    adapter_sha256=hashlib.sha256(PHI_TEMPLATE.read_bytes()).hexdigest() if key=="phi" else None,
                    total=len(rows),exact=sum(r["exact"] for r in rows))
        save(attempt/"probe.json", report)
        # A native call with explicit arguments and one with no arguments exercise distinct paths.
        if {r["actual"][0] for r in rows if r["exact"]}!={"read_board","inspect_work"}:
            raise RuntimeError(f"Endpoint calibration incomplete for {key}: {report['exact']}/{len(rows)}")
        save(output/key/"verified.json",report)
        print(key,report["exact"],"/",len(rows),flush=True)


def schema_audit(output):
    """Read the archived 32-seat baseline menus and recover their full schema from each template."""
    from importlib.metadata import version
    from transformers import AutoTokenizer

    scale = ROOT/"results/agensh/scale32"
    specs = json.loads(REGISTRY.read_text())
    unique = {}
    seats = cases = 0
    for marker in sorted((scale/"main").glob("*-n32/DONE.json")):
        done = json.loads(marker.read_text())
        with (marker.parent/done["attempt"]/"events.jsonl").open() as file:
            setup = next(e for e in map(json.loads,file) if e["kind"]=="setup")
        assert setup["caseSpec"]["size"]==32 and len(setup["workers"])==32
        for worker in setup["workers"].values():
            menu=worker["tools"]
            fingerprint=hashlib.sha256(json.dumps(menu,ensure_ascii=False).encode()).hexdigest()
            unique[fingerprint]=menu
            seats+=1
        cases+=1
    if cases!=240 or seats!=7680:
        raise ValueError(f"Incomplete native reference: {cases}/{seats}")
    ms=[dict(role="system",content="Office schema calibration."),dict(role="user",content="Choose a tool.")]
    summary={}
    for key,spec in specs.items():
        tokenizer=AutoTokenizer.from_pretrained(spec["path"],local_files_only=True)
        options = {"chat_template":PHI_TEMPLATE.read_text()} if key=="phi" else {"enable_thinking":False} if key=="smol" else {}
        render=lambda **kwargs: tokenizer.apply_chat_template(ms,add_generation_prompt=True,tokenize=False,**kwargs)
        for menu in unique.values():
            text=render(tools=menu,**options)
            if key=="granite":
                begin="<|start_of_role|>available_tools<|end_of_role|>"
                decoded,_=json.JSONDecoder().raw_decode(text.split(begin,1)[1].lstrip())
            else:
                block=text.rsplit("\n<tools>\n",1)[1].split("</tools>",1)[0].strip().splitlines()
                decoded=[ast.literal_eval(item) if key=="smol" else json.loads(item) for item in block]
            if decoded!=menu:
                raise ValueError(f"Tool list/order/schema mismatch in {key}")
            assert all(message["content"] in text for message in ms)
        original_no_tools=render()
        no_tools=render(**options)
        summary[key]=dict(unique_ordered_menus=len(unique),matches=len(unique),
                          source_template_sha256=hashlib.sha256(tokenizer.chat_template.encode()).hexdigest(),
                          native_turn_format_without_tools=(no_tools==original_no_tools),
                          parser=PARSERS[key])
        if key=="phi":
            assert no_tools==original_no_tools and render(tools=next(iter(unique.values())))==original_no_tools
        if key=="qwen":
            snapshot=Path(command(key,spec,1)[2])
            old=AutoTokenizer.from_pretrained(snapshot,local_files_only=True)
            assert old.chat_template==tokenizer.chat_template
            assert all(old.apply_chat_template(ms,tools=menu,add_generation_prompt=True,tokenize=False)==render(tools=menu)
                       for menu in unique.values())
            summary[key]["historical_render_matches"]=len(unique)
    save(output/"schema_audit.json",dict(source=str(scale/"main"),model_registry_sha256=hashlib.sha256(REGISTRY.read_bytes()).hexdigest(),
            reference_cases=cases,reference_seat_menus=seats,distinct_ordered_menus=len(unique),
            schema_identity="ordered list and every nested JSON name, argument, enum, type, description, required and additionalProperties",
            schema_order_sha256=hashlib.sha256("".join(sorted(unique)).encode()).hexdigest(),models=summary,
            phi_adapter_sha256=hashlib.sha256(PHI_TEMPLATE.read_bytes()).hexdigest(),
            vllm=version("vllm"),transformers=version("transformers"),torch=version("torch")))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("alias",choices=(*ALIASES,"schema-audit"))
    ap.add_argument("--output",type=Path,default=ROOT/"results/agensh/native32/model_calibration")
    args=ap.parse_args()
    if args.alias=="schema-audit":
        schema_audit(args.output)
    else:
        calibration(args.alias,args.output)
