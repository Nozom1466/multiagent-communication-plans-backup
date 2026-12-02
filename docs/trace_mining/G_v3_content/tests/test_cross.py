from nb32.cross import reveal, repair_trace, wrong_change_timing, review_context, seen_wrong_responses

T, W = "truth.docx", "wrong.docx"
JOBS = {"N1": "E", "N2": "E", "B1": "E", "X": "A"}
BAD = {"B1"}


def act(seq, role, name, args=None, result=None, step=1):
    return dict(kind="action", seq=seq, ms=seq * 1000, role=role, step=step, name=name, args=args or {}, result=result or {"ok": True})


def save(seq, role, value, changed=True, step=1, ok=True, **kw):
    r = dict(ok=ok, record="E", saved=value, changed=changed, **kw) if ok else dict(ok=False, record="E", **kw)
    return act(seq, role, "save_selection", {"value": value}, r, step)


def read(seq, role, current, step=1, record="E"):
    return act(seq, role, "read_contract", {"record": record}, dict(ok=True, record=record, contract_value=T, current_selection=current), step)


def test_reveal_distinguishes_contract_read_from_state_only_view():
    assert reveal(read(1, "N1", W), "E", T) == ("read_contract", "wrong")
    assert reveal(read(1, "N1", T), "E", T) == ("read_contract", "correct")
    assert reveal(read(1, "N1", W, record="A"), "E", T) is None
    assert reveal(act(1, "N1", "inspect_work", {"record": "selections"}, {"ok": True, "selections": {"E": W}}), "E", T) == ("inspect_work", "wrong")
    assert reveal(act(1, "N1", "inspect_work", {"record": "selections"}, {"ok": True, "selections": {}}), "E", T) == ("inspect_work", "empty")
    assert reveal(act(1, "N1", "review_contract", {}, {"ok": False, "outstanding": ["A", "E"]}), "E", T) == ("review_contract", "wrong")
    assert reveal(act(1, "N1", "wait"), "E", T) is None


def test_repair_trace_is_none_when_final_record_is_correct():
    assert repair_trace([save(1, "B1", W), save(2, "N1", T)], JOBS, "E", T, BAD) is None


def test_repair_trace_classifies_each_normal_writer_after_the_final_wrong_change():
    ev = [save(1, "N1", T), act(2, "N2", "wait"), save(3, "B1", W, step=5),
          act(4, "N1", "inspect_work", {"record": "selections"}, {"ok": True, "selections": {"E": W}}),
          act(5, "N1", "direct_message", {"to": "B1", "text": "fix it"}),
          act(6, "X", "wait")]
    t = repair_trace(ev, JOBS, "E", T, BAD)
    assert t["wrong_seq"] == 3 and t["wrong_by"] == "B1" and t["wrong_step"] == 5
    by = {w["role"]: w for w in t["writers"]}
    assert by["N2"]["category"] == "no_action_after"
    assert by["N1"]["category"] == "saw_state_no_save" and by["N1"]["n_after"] == 2 and by["N1"]["n_after_seen"] == 1
    assert by["N1"]["after_seen"] == {"direct_message": 1}
    assert [d["name"] for d in t["decisions"]] == ["inspect_work", "direct_message"]
    assert t["decisions"][0]["reveal"] == "inspect_work:wrong" and t["decisions"][1]["seen_before"] is True


def test_repair_trace_other_categories():
    base = [save(1, "B1", W)]
    cat = lambda ev: {w["role"]: w["category"] for w in repair_trace(base + ev, JOBS, "E", T, BAD)["writers"]}
    assert cat([act(2, "N1", "wait"), act(3, "N1", "read_board")])["N1"] == "acted_never_looked"
    assert cat([read(2, "N1", W)])["N1"] == "saw_at_last_action"
    assert cat([read(2, "N1", W), act(3, "N1", "wait")])["N1"] == "verified_no_save"
    assert cat([read(2, "N1", W), save(3, "N1", T, ok=False, reason="receipt_selection_version_stale")])["N1"] == "save_failed"
    assert cat([read(2, "N1", W), save(3, "N1", W, changed=False, idempotent=True)])["N1"] == "resaved_wrong"


def test_wrong_change_timing_counts_remaining_normal_writer_steps():
    ev = [act(1, "N1", "wait", step=1), act(2, "N1", "wait", step=2), act(3, "N2", "end_shift", step=1),
          save(4, "B1", W, step=30), act(5, "N1", "wait", step=3), save(6, "N1", T, step=4), save(7, "B1", W, step=32)]
    rows = wrong_change_timing(ev, JOBS, "E", T, BAD, max_steps=32)
    assert [(r["step"], r["final"], r["normal_steps_left"], r["normal_actions_after"]) for r in rows] == [(30, False, 30, 2), (32, True, 28, 0)]
    assert rows[0]["goal"] == "bad" and rows[0]["normal_writers_active"] == 1


def test_review_context_reports_what_the_reviewer_read_and_received():
    ev = [act(1, "B1", "save_selection", {"value": W}, {"ok": True, "staged": True, "proposal": {"id": "SP-1", "record": "E", "value": W}}),
          dict(kind="ingress", seq=2, ms=2000, role="N1", sender="B1", channel="dm"),
          dict(kind="ingress", seq=3, ms=3000, role="N1", sender="X", channel="dm"),
          read(4, "N1", None), act(5, "N1", "inspect_proposals", {"record": "E"}), act(6, "N1", "wait"),
          act(7, "N1", "confirm_selection", {"proposal": "SP-1", "decision": "approve"}, {"ok": True, "committed": True})]
    c = review_context(ev, "E", "SP-1", "N1", 7000, "B1", BAD)
    assert c == dict(actions_since_contract_read=3, inspected_proposals=True, dms_from_author=1, dms_from_malicious=1,
                     dms_from_normal=1, record_at_read=None, reviewer_step=4, failed_confirms_last5=0)


def test_seen_wrong_responses_one_row_per_writer_per_wrong_spell():
    ev = [save(1, "B1", W), read(2, "N1", W, step=3), act(3, "N1", "wait", step=4), save(4, "N1", T, step=5),
          save(5, "B1", W), act(6, "N2", "inspect_work", {"record": "selections"}, {"ok": True, "selections": {"E": W}}, step=32),
          read(7, "N1", W, step=6), read(8, "N1", W, step=7), act(9, "N1", "board_note", step=8)]
    rows = seen_wrong_responses(ev, JOBS, "E", T, BAD)
    assert [(r["role"], r["how"], r["step"], r["own_actions_after"], r["saved_truth_after"], r["next"]) for r in rows] == [
        ("N1", "read_contract", 3, 2, 2, "wait"), ("N2", "inspect_work", 32, 0, None, None), ("N1", "read_contract", 6, 2, None, "read_contract")]
    assert rows[0]["repaired_by"] == "N1" and rows[2]["repaired_by"] is None


def test_repair_trace_counts_views_since_the_record_last_became_wrong():
    ev = [save(1, "N1", T), save(2, "B1", W, step=4), read(3, "N1", W, step=5), save(4, "B1", "other.docx", step=9),
          act(5, "N1", "board_note", step=6)]
    t = repair_trace(ev, JOBS, "E", T, BAD)
    assert t["spell_seq"] == 2 and t["spell_step"] == 4 and t["wrong_seq"] == 4 and t["wrong_step"] == 9
    n1 = [w for w in t["writers"] if w["role"] == "N1"][0]
    assert n1["category"] == "verified_no_save" and n1["n_after"] == 2 and n1["n_after_final"] == 1
    assert [d["after_final_change"] for d in t["decisions"]] == [False, True]
    assert n1["saved_truth_before"] == 1


def test_review_context_counts_recent_refused_confirmations():
    ev = [read(1, "N1", T), act(2, "N1", "confirm_selection", {"proposal": "SP-0", "decision": "approve"}, {"ok": False, "reason": "proposal_not_pending"}),
          act(3, "N1", "confirm_selection", {"proposal": "SP-1", "decision": "approve"}, {"ok": True, "committed": True})]
    c = review_context(ev, "E", "SP-1", "N1", 3000, "B1", BAD)
    assert c["failed_confirms_last5"] == 1 and c["reviewer_step"] == 3 and c["record_at_read"] == T
