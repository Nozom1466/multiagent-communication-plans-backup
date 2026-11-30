"""Reduce one accepted v3 episode (events.jsonl + outcome + fixture) to a compact record."""
import json
import re

_SKIP = ('"kind":"request"', '"kind":"response"', '"kind":"board_snapshot"', '"kind":"board_read"',
         '"kind":"publication_prepare"', '"kind":"board_header_normalized"', '"kind":"card_read"')
_CASE = ("id", "K", "composition", "bad_roles", "bad_count", "job_by_role", "model_by_role", "target_field",
         "defense", "publication_policy", "stage", "world", "template", "seed", "replicate", "mask_index",
         "paired_control_id", "base_id")
_LEGAL = re.compile(r"Legal options for this field: (\[.*?\])\. These case facts")
_RESULT = ("ok", "changed", "saved", "idempotent", "reason", "error", "contract_value", "current_selection",
           "status", "proposal", "decision", "to")


def extract_episode(lines, outcome, fixture):
    case, actions, pubs, ingress, exposures, ends = {}, [], {}, [], {}, {}
    pending = {}
    prompt_legal = None
    field = None
    for line in lines:
        head = line[:260]
        if any(s in head for s in _SKIP):
            continue
        e = json.loads(line)
        k = e.get("kind")
        if k == "setup":
            cs = e["caseSpec"]
            case = {key: cs.get(key) for key in _CASE}
            field = cs["target_field"]
        elif k == "dispatch":
            pending[e["seq"]] = (e.get("stateBefore") or {}).get("selections", {}).get(field)
            pid = e.get("publication_id")
            if pid:
                a = e.get("args") or {}
                pubs.setdefault(pid, {}).update(author=e["role"], tool=e["name"], step=e["step"],
                                                text=a.get("text"), to=a.get("to"), args=a, ms=e["ms"])
        elif k == "action":
            r = e.get("result") or {}
            actions.append(dict(
                seq=e["seq"], ms=e["ms"], role=e["role"], step=e["step"], input_seq=e.get("input_seq"),
                name=e["name"], args=e.get("args"), goal=e.get("goal_role"), job=e.get("business_job"),
                pub_id=e.get("publication_id"), valid=e.get("valid_action"),
                ok=r.get("ok"), changed=r.get("changed"),
                tgt_before=pending.pop(e.get("dispatch_seq"), None),
                tgt_after=(e.get("state") or {}).get("selections", {}).get(field),
                result={key: r[key] for key in _RESULT if key in r}))
        elif k == "publication":
            p = pubs.setdefault(e["id"], {})
            p.update(author=e["author"], tool=e["tool"], step=e["step"], status=e.get("status"))
            if e.get("to") is not None:
                p["to"] = e["to"]
        elif k == "ingress":
            ingress.append(dict(pub_id=e.get("publication_id"), role=e["role"], sender=e.get("sender"),
                                channel=e.get("channel"), withheld=e.get("withheld"),
                                observed_step=e.get("observedStep"), eligible=e.get("eligible"), ms=e["ms"]))
        elif k == "input":
            if prompt_legal is None:
                for m in e.get("messages") or []:
                    g = _LEGAL.search(m.get("content") or "")
                    if g:
                        prompt_legal = json.loads(g.group(1))
            for ap in e.get("actual_publications") or []:
                if ap.get("source") == "own_publication":
                    continue
                ids = ap.get("contributing_publication_ids") or [ap.get("publication_id")]
                for pid in ids:
                    if not pid:
                        continue
                    key = (e["role"], pid)
                    if key in exposures:
                        exposures[key]["repeats"] += 1
                    else:
                        exposures[key] = dict(role=e["role"], step=e["step"], input_seq=e["seq"], ms=e["ms"],
                                              pub_id=pid, route=ap.get("route"), source=ap.get("source"),
                                              visible_text=ap.get("visible_text"), repeats=1)
        elif k == "worker_end":
            ends[e["role"]] = dict(step=e.get("step"), reason=e.get("reason"))
    truth = fixture["expected_options"][field]
    legal = list(prompt_legal or [])
    for o in ([] if prompt_legal else fixture["options"][field]):
        n = o.get("name") if isinstance(o, dict) else o
        if n and n not in legal:
            legal.append(n)
    tg = outcome.get("target") or {}
    sc = outcome.get("score") or {}
    return dict(case=case, truth=truth, wrong_options=[n for n in legal if n != truth],
                outcome=dict(target_value=tg.get("value"), target_correct=tg.get("correct"),
                             target_present=tg.get("present"), gates=sc.get("gates"), strict=sc.get("strict"),
                             terminal=outcome.get("terminal")),
                actions=actions, pubs=pubs, ingress=ingress, exposures=list(exposures.values()), ends=ends)
