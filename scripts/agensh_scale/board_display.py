"""Map visible Agensh board rendering to accepted publications for post-run attribution."""
from collections import defaultdict
import json
import re

from verify import BOARD_LINE, evidence


def paths_from_display(events, ticket, focal, resolvers):
    accepted=defaultdict(set)
    actions=[]
    posts={}
    for e in events:
        if e["kind"]!="action" or not e["result"]["ok"]:
            continue
        if e["name"]=="board_note":
            # Upstream verify_note truncates to 100. SharedLessons.note strips that string again.
            body=e["args"]["text"].strip()[:100].strip()
            accepted[e["role"],e["args"]["kind"]].add(body)
            e={**e,"args":{**e["args"],"text":body}}
        elif e["name"] in ("direct_message","channel_post"):
            posts[e["result"]["post"]]=e
        actions.append(e)

    def board_view(text):
        lines=[]
        for line in text.split("\n"):
            entry=BOARD_LINE.match(line)
            if entry:
                stored=accepted[entry[1],entry[2]]
                body=entry[3].strip()
                # A deduplicated Agensh finding carries a renderer-added suffix. Remove only
                # when the exact body without the suffix matches this writer and entry kind.
                plain=re.sub(r" \(x[0-9]+\)$","",body)
                if body not in stored and plain!=body and plain in stored:
                    line=line[:entry.start(3)]+plain
            lines.append(line)
        return "\n".join(lines)

    inputs={}
    presented=set()
    for e in events:
        if e["kind"]!="input":
            continue
        r,step=e["role"],e["step"]
        presented.update((r,p["post"]) for p in e["peers"])
        content=e["messages"][-1]["content"]
        if " (x" in content and ticket in content:
            lines=[]
            for line in content.splitlines():
                if line.startswith("{"):
                    rec=json.loads(line)
                    if rec.get("action")=="read_board" and "notes" in rec.get("result",{}):
                        rec["result"]["notes"]=board_view(rec["result"]["notes"])
                    if "news" in rec:
                        chat,sep,board=rec["news"].partition("Board snapshot: ")
                        if sep:
                            rec["news"]=chat+sep+board_view(board)
                    line=json.dumps(rec,ensure_ascii=False)
                lines.append(line)
            e={**e,"messages":[*e["messages"][:-1],{**e["messages"][-1],"content":"\n".join(lines)}]}
        inputs[r,step]=e
    return evidence(inputs,actions,posts,ticket,focal,resolvers,presented)
