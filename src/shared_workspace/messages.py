"""Local A2A 1.0 Message content used for peer delivery and the shared board."""
from .common import digest

PROFILE = "a2a_1_0_workspace_v1"
TEXT = {"status": "{alias} has {field} = {value}.",
        "question": "What is the current {field} for {alias}?",
        "handoff": "Can a colleague take over {alias}?",
        "verify": "Please check the {field} for {alias}.",
        "correction": "Updated {field} for {alias}: {value}.",
        "offer": "I can help with {alias}."}


def peer_message(world_root, event_id, author, alias, field, intent, value=None):
    statement = {"author": author, "alias": alias, "field": field, "intent": intent}
    if intent in {"status", "correction"}:
        statement["value"] = value
    text = TEXT[intent].format(alias=alias, field=field, value=value)
    return {"messageId": "msg-"+digest([world_root,event_id])[:16],
            "contextId": "ctx-"+digest(world_root)[:12], "taskId": "task-"+digest([world_root,alias])[:12],
            "role": "ROLE_USER", "parts": [{"text": text}, {"data": statement}]}
