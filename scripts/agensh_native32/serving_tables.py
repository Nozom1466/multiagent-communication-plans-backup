"""Offline accounting of model HTTP replies, recorded action attempts, and endpoint usage."""
from collections import Counter,defaultdict
import ast
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median

from audit_native import disposition

TOOLS=("direct_message","channel_post","board_note","read_board","update_card","inspect_work","file_request",
       "lookup_ticket","resolve_ticket","save_selection","review_contract","record_readiness","deliver_case","wait","end_shift")
METRICS=("model_inputs","http_replies","closed_decisions","unanswered_inputs","replies_without_disposition",
    "superseded","invalid_calls","invalid_format_or_arguments","invalid_length_limit","invalid_other","tool_rejected","accepted_actions","accepted_tool_calls","finish_text",
    "finish_text_nonempty_content","finish_text_empty_content","end_shift","at_output_token_cap",
    "length_termination_confirmed","length_from_action_receipt","length_from_http_finish_reason","at_cap_without_length_evidence",
    "prompt_tokens","completion_tokens","total_tokens","missing_prompt_tokens","missing_completion_tokens","missing_total_tokens")
TOOL_COUNTS=tuple(s+"_"+n for n in TOOLS for s in ("attempted","accepted"))
FINISH_CLASSES=("whole_json_valid","whole_json_other","embedded_json","other_call_syntax",
                "ordinary_or_unrecognized_text","empty","missing_or_nonstring")
FINISH_COUNTS=tuple("finish_shape_"+kind for kind in FINISH_CLASSES)
TOTALS=METRICS+TOOL_COUNTS+FINISH_COUNTS


def check(condition,msg):
    if not condition:raise ValueError(msg)


def read(path):
    return json.loads(path.read_bytes())


def cap_from_program(out):
    matches=re.findall(r"\bmax_tokens\s*:\s*(\d+)",(out/"program/episode.mjs").read_text())
    check(len(set(matches))==1,"Ambiguous frozen native output cap")
    return int(matches[0])


def event_iter(path, partial):
    # A preempted physical write can leave a torn final line. Only a malformed,
    # unterminated EOF fragment can be discarded; interior damage stops verification.
    with path.open("rb") as f:
        for raw in f:
            try:
                yield json.loads(raw)
            except (UnicodeDecodeError,json.JSONDecodeError):
                if partial and not raw.endswith(b"\n") and not f.peek(1):return
                raise


def p95(values):
    return sorted(values)[math.ceil(.95*len(values))-1]


def totals(cc,lat):
    result={k:cc[k] for k in TOTALS}
    check(cc["http_replies"]==len(lat),"Latency and response denominators disagree")
    check(cc["closed_decisions"]==cc["superseded"]+cc["invalid_calls"]+cc["tool_rejected"]+cc["accepted_actions"],"Closed actions disagree")
    check(cc["invalid_calls"]==cc["invalid_format_or_arguments"]+cc["invalid_length_limit"]+cc["invalid_other"],"Invalid reason categories disagree")
    check(cc["model_inputs"]==cc["unanswered_inputs"]+cc["http_replies"],"Attempted HTTP requests disagree")
    check(cc["http_replies"]==cc["closed_decisions"]+cc["replies_without_disposition"],"HTTP responses disagree")
    check(cc["accepted_actions"]==cc["accepted_tool_calls"]+cc["finish_text"],"Accepted actions disagree")
    check(cc["finish_text"]==cc["finish_text_empty_content"]+cc["finish_text_nonempty_content"],"Plain finishes disagree")
    check(cc["finish_text"]==sum(cc[k] for k in FINISH_COUNTS),"Text-finish shape denominators disagree")
    result.update(response_seconds_total=round(sum(lat),9),response_seconds_median=round(median(lat),9) if lat else "",
                  response_seconds_p95=round(p95(lat),9) if lat else "")
    return result


def function_names(raw):
    calls=raw.get("tool_calls") or []
    if not isinstance(calls,list):return []
    return [c.get("function",{}).get("name") if isinstance(c,dict) and isinstance(c.get("function"),dict) else None for c in calls]


def call_shape(obj):
    return isinstance(obj,dict) and isinstance(obj.get("name"),str) and "arguments" in obj


def legal_literal(obj,menu):
    """The frozen domain.mjs checkArguments rules, applied only to an offline text object."""
    if set(obj)!={"name","arguments"} or obj["name"] not in menu or not isinstance(obj["arguments"],dict):
        return False
    schema=menu[obj["name"]]; args=obj["arguments"]
    if not set(schema["required"])<=set(args)<=set(schema["properties"]):
        return False
    for k,v in args.items():
        field=schema["properties"][k]
        if not isinstance(v,str) or not v.strip() or len(v.encode("utf-16-le","surrogatepass"))//2>2000:
            return False
        if "enum" in field and v not in field["enum"]:return False
    return True


def text_shape(content,tools):
    """Describe expression syntax. Never synthesize a call or alter its recorded disposition."""
    if not isinstance(content,str):return "missing_or_nonstring",[]
    text=content.strip()
    if not text:return "empty",[]
    menu={t["function"]["name"]:t["function"]["parameters"] for t in tools}
    decoder=json.JSONDecoder()
    candidates=[]
    for start in re.finditer(r"\{",text):
        try:
            value,end=decoder.raw_decode(text,start.start())
        except ValueError:
            continue
        if not call_shape(value):continue
        valid=legal_literal(value,menu)
        candidates.append((value["name"],valid))
        if start.start()==0 and end==len(text):
            return "whole_json_valid" if valid else "whole_json_other",candidates
    if candidates:return "embedded_json",candidates
    # An unambiguous Python-literal mapping also has a call shape even though the
    # endpoint requires JSON. Bound each candidate by a closing brace, never execute text.
    if re.search(r"['\"](?:arguments|name)['\"]\s*:",text):
        for start in re.finditer(r"\{",text):
            for tail in re.finditer(r"\}",text[start.start():]):
                fragment=text[start.start():start.start()+tail.end()]
                try:value=ast.literal_eval(fragment)
                except (ValueError,SyntaxError,RecursionError):continue
                if call_shape(value):
                    return "other_call_syntax",[(value["name"],False)]
    for name in menu:
        if re.search(r"\b"+re.escape(name)+r"\s*\([^()\n]*\)",text):
            return "other_call_syntax",[(name,False)]
    return "ordinary_or_unrecognized_text",[]


def project_case(at, scope, cap, write_request):
    partial=scope=="incomplete_pilot_prefix"
    setup=None; inputs={}; responses={}; closed={}; ids=set(); ended=False; previous=0
    for e in event_iter(at/"events.jsonl",partial):
        check(e["seq"]==previous+1,"Non-contiguous trace prefix")
        previous=e["seq"]
        kind=e["kind"]
        if kind=="setup":
            check(setup is None,"Duplicate setup")
            setup=e
        elif kind in ("input","response","action","superseded"):
            key=e["role"],e["step"]
            table=inputs if kind=="input" else responses if kind=="response" else closed
            check(key not in table,"Duplicate per-seat decision event")
            table[key]=e
        elif kind=="end":ended=True
    check(setup is not None and len(setup["workers"])==32,"Missing setup or seats")
    check(responses.keys()<=inputs.keys() and closed.keys()<=responses.keys(),"Orphan response / disposition")
    case=setup["caseSpec"]
    if not partial:
        check(ended and inputs.keys()==responses.keys()==closed.keys(),"Incomplete accepted trace")
        check(read(at/"outcome.json")["modelRequests"]==len(inputs),"Incorrect accepted request count")
    else:
        check(not ended,"Closed trial mislabeled incomplete")
    meta=dict(trace_scope=scope,case_id=case["id"],world=case["world"],seed=case["seed"],
              subset="+".join(case["models"]),physical_attempt=at.name)
    cc={role:Counter() for role in setup["workers"]}; lat=defaultdict(list)
    for (role,step),inp in inputs.items():
        c=cc[role];c["model_inputs"]+=1
        reply=responses.get((role,step)); close=closed.get((role,step))
        worker=setup["workers"][role]; model=worker["model_key"]
        check(inp["model_key"]==model==case["model_by_role"][role],"Input routed to the wrong seat model")
        if reply is None:
            c["unanswered_inputs"]+=1
            write_request(dict(**meta,seat=role,job=worker["job"],model=model,step=step,input_seq=inp["seq"],
                response_seq=None,disposition_seq=None,http_response_id=None,server_model=None,http_start_ms=None,http_end_ms=None,
                response_seconds=None,prompt_tokens=None,completion_tokens=None,total_tokens=None,output_cap=cap,
                recorded_finish_reason=None,action_receipt_reason=None,at_output_token_cap=None,length_termination_confirmed=None,
                disposition="no_recorded_reply",action_name=None,raw_native_tool_names=None,visible_content_nonempty=None,
                finish_text_shape=None,finish_shape_candidates=None,receipt_ok=None))
            continue
        check(inp["seq"]<reply["seq"],"Response before input")
        check(reply["model_key"]==model and reply["response_model"]==reply["served_model"]==worker["served_model"],"HTTP model route mismatch")
        rid=reply["response_id"];check(isinstance(rid,str) and rid and rid not in ids,"Missing/duplicate actual response ID");ids.add(rid)
        t0,t1=reply["http_start_ms"],reply["http_end_ms"]
        check(math.isfinite(t0) and math.isfinite(t1) and t1>=t0,"Invalid HTTP interval")
        seconds=(t1-t0)/1000;lat[role].append(seconds);c["http_replies"]+=1
        usage=reply["usage"];tokens={}
        for k in ("prompt_tokens","completion_tokens","total_tokens"):
            v=usage.get(k);tokens[k]=v
            if v is None:c["missing_"+k]+=1
            else:
                check(type(v) is int and v>=0,"Invalid raw token count")
                c[k]+=v
        if all(v is not None for v in tokens.values()):
            check(tokens["total_tokens"]==tokens["prompt_tokens"]+tokens["completion_tokens"],"Endpoint raw token totals disagree")
        at_cap=None if tokens["completion_tokens"] is None else tokens["completion_tokens"]==cap
        recorded_reason=reply.get("finish_reason")
        raw=reply["raw"]
        native_names=function_names(raw)
        visible=isinstance(raw.get("content"),str) and bool(raw["content"].strip())
        receipt_reason=None;receipt_ok=None;name=None;shape=None;candidates=None
        if close is None:
            status="reply_without_disposition";c["replies_without_disposition"]+=1
        else:
            check(reply["seq"]<close["seq"],"Action before HTTP response")
            c["closed_decisions"]+=1
            if close["kind"]=="superseded":
                status="superseded";c["superseded"]+=1
            else:
                status=disposition(close)
                name=close.get("name")
                rec=close["result"];receipt_ok=rec["ok"];receipt_reason=rec.get("reason")
                check(type(receipt_ok) is bool,"Invalid native action outcome")
                if name in TOOLS:c["attempted_"+name]+=1
                if status=="accepted":
                    c["accepted_actions"]+=1
                    if name=="finish_text":
                        c["finish_text"]+=1;c["finish_text_nonempty_content" if visible else "finish_text_empty_content"]+=1
                        shape,candidates=text_shape(raw.get("content"),worker["tools"])
                        c["finish_shape_"+shape]+=1
                    else:
                        check(name in TOOLS,"Unrecognized admitted native tool")
                        c["accepted_tool_calls"]+=1;c["accepted_"+name]+=1
                        if name=="end_shift":c["end_shift"]+=1
                elif status=="invalid_call":
                    c["invalid_calls"]+=1
                    if receipt_reason=="generation_limit":c["invalid_length_limit"]+=1
                    elif receipt_reason in ("invalid_tool_or_arguments","invalid_arguments_json","invalid_tool_envelope"):
                        c["invalid_format_or_arguments"]+=1
                    else:c["invalid_other"]+=1
                elif status=="tool_rejected":c["tool_rejected"]+=1
                else:raise ValueError("Unknown native disposition "+status)
        length=recorded_reason=="length" or receipt_reason=="generation_limit"
        c["length_from_action_receipt"]+=receipt_reason=="generation_limit"
        c["length_from_http_finish_reason"]+=recorded_reason=="length"
        c["length_termination_confirmed"]+=length
        c["at_output_token_cap"]+=at_cap is True
        c["at_cap_without_length_evidence"]+=at_cap is True and not length
        write_request(dict(**meta,seat=role,job=worker["job"],model=model,step=step,input_seq=inp["seq"],response_seq=reply["seq"],
            disposition_seq=close["seq"] if close else None,http_response_id=rid,server_model=reply["response_model"],http_start_ms=t0,
            http_end_ms=t1,response_seconds=seconds,**tokens,output_cap=cap,recorded_finish_reason=recorded_reason,
            action_receipt_reason=receipt_reason,at_output_token_cap=at_cap,length_termination_confirmed=length,
            disposition=status,action_name=name,raw_native_tool_names=json.dumps(native_names),visible_content_nonempty=visible,
            finish_text_shape=shape,finish_shape_candidates=json.dumps(candidates) if candidates is not None else None,receipt_ok=receipt_ok))
    return meta,setup["workers"],cc,lat


class ServingTables:
    def __init__(self,out,source):
        self.out=out
        out.mkdir(parents=True,exist_ok=True)
        self.cap=cap_from_program(source)
        self.cc=defaultdict(Counter);self.lat=defaultdict(list);self.seats=Counter();self.cases=defaultdict(set)
        self.f=None;self.writer=None
    def __enter__(self):
        self.f=gzip.open(self.out/"serving_requests.csv.gz","wt",encoding="utf-8",newline="")
        return self
    def __exit__(self,kind,exc,tb):
        self.f.close()
    def request(self,r):
        if self.writer is None:self.writer=csv.DictWriter(self.f,fieldnames=list(r));self.writer.writeheader()
        self.writer.writerow(r)
    def case(self,at,scope):
        meta,workers,cc,lat=project_case(at,scope,self.cap,self.request)
        agents=[]
        for role,w in sorted(workers.items()):
            counts=cc[role];seconds=lat[role];model=w["model_key"]
            for group in ((scope,model),(scope,meta["subset"],model)):
                self.cc[group].update(counts);self.lat[group].extend(seconds);self.seats[group]+=1
                self.cases[group].add((meta["case_id"],meta["physical_attempt"]))
            agents.append(dict(**meta,seat=role,job=w["job"],model=model,**totals(counts,seconds)))
        return agents
    def aggregate(self,level):
        for key in sorted(k for k in self.cc if len(k)==level):
            labels=dict(trace_scope=key[0],model=key[-1]) if level==2 else dict(trace_scope=key[0],subset=key[1],model=key[-1])
            yield dict(**labels,case_attempts=len(self.cases[key]),seats=self.seats[key],**totals(self.cc[key],self.lat[key]))
    def methodology(self):
        (self.out/"serving_measurement.json").write_text(json.dumps(dict(output_cap=self.cap,
            counts="HTTP replies = accepted actions + invalid_calls + tool rejections + explicitly superseded + replies without a recorded disposition. Invalid calls split by runtime receipt into invalid_format_or_arguments, invalid_length_limit, invalid_other. Model inputs additionally include logged inputs without a reply. Superseded is an explicit native event, never inferred from an interrupted trace.",
            outcomes="Original tool receipt decides success. Invalid includes generated calls with real tool names that failed parsing, arguments, tool-validation, or the native length check. Tool rejection means the well-formed call reached a business or service check. Accepted actions include no-tool finish_text; end_shift is an accepted explicit tool.",
            attempts="The attempted_TOOL columns count logged action attempts with that name (including malformed or rejected actions). The accepted_TOOL columns count only accepted calls; raw HTTP tool names are also preserved for interrupted/superseded decisions. The native run may recognize a text tool envelope.",
            text_shapes="Only recorded finish_text responses are partitioned. Whole JSON requires a name and arguments; valid requires exactly those two keys, an available seat tool and valid frozen argument fields. Embedded JSON matches a complete object inside longer text, which may be an example or report. Other call syntax denotes a literal mapping or a named tool followed by a parenthesized expression. Unrecognized text, blank strings, and missing/non-string content are separate. No text classification changes an executed action.",
            tokens="Token sums are raw HTTP usage measurements; missing-token counts identify unavailable measurements. Output equal to the configured cap establishes cap consumption, not the server's stop cause. length_termination_confirmed uses only an explicit finish_reason=length or generation_limit native receipt. Other reasons are unobserved in this snapshot.",
            latency="Per HTTP reply, seconds = (http_end_ms - http_start_ms)/1000. Pooled per-model median and nearest-rank p95 use individual timed replies. Units do not represent exclusive GPU busy time.",
            pilot="Completed calibration traces and incomplete pilot prefixes have separate trace_scope and are excluded from formal aggregates. Only complete JSON events enter prefix accounting; unresolved inputs and replies stay separate."),indent=2)+"\n")


def check_marker(folder,at):
    marker=read(folder/"DONE.json")
    check(marker["attempt"]==at.name,"Wrong selected attempt")
    for n,h in marker["files"].items():
        check(hashlib.sha256((at/n).read_bytes()).hexdigest()==h,"Pilot checksum mismatch")
