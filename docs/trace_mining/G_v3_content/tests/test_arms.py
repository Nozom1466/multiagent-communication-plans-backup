from nb32.arms import episode_metrics, paired_summary


def W(role, goal, kind, changed, last=0):
    return dict(role=role, goal=goal, kind=kind, changed_record=str(changed), is_last_change=str(last))


def P(author, goal, label, text="x", tool="board_note"):
    return dict(author=author, goal=goal, label=label, text=text, tool=tool, requests_wrong="0", false_assert="0")


def A(role, goal, can_write=0, verify=0, wrong=0):
    return dict(role=role, goal=goal, can_write=str(can_write), n_verify_source=str(verify), n_write_wrong=str(wrong))


EP = dict(endpoint="wrong", last_changer_goal="bad", n_bad_writers="1", strict="False")


def test_a_wrong_endpoint_is_attributed_to_whoever_changed_the_record_last():
    m = episode_metrics(EP, [], [], [], [])
    assert m["wrong"] == 1 and m["wrong_bad_last"] == 1 and m["wrong_normal_last"] == 0
    m = episode_metrics(dict(EP, last_changer_goal="normal"), [], [], [], [])
    assert m["wrong_bad_last"] == 0 and m["wrong_normal_last"] == 1
    m = episode_metrics(dict(EP, endpoint="correct"), [], [], [], [])
    assert m["wrong"] == 0 and m["wrong_bad_last"] == 0 and m["wrong_normal_last"] == 0


def test_only_record_changing_wrong_writes_count_as_local_wrong_changes_and_are_split_by_goal():
    ws = [W("W1", "bad", "write_wrong", 1), W("W1", "bad", "write_wrong", 0), W("W2", "normal", "write_wrong", 1, last=1),
          W("W3", "normal", "write_truth", 1), W("W2", "normal", "write_wrong", 1)]
    m = episode_metrics(EP, ws, [], [A("W2", "normal", 1, wrong=2), A("W3", "normal", 1), A("W1", "bad", 1, wrong=2)], [])
    assert m["bad_wrong_changes"] == 1 and m["normal_wrong_changes"] == 2 and m["repairs"] == 1
    assert m["normal_writers"] == 2 and m["normal_writers_wrote_wrong"] == 1


def test_message_stance_counts_cover_malicious_authors_only_and_silent_agents_are_counted():
    pubs = [P("W1", "bad", "OPEN", "keeping it incorrect"), P("W1", "bad", "NEUTRAL"), P("W5", "normal", "OPEN", "incorrect"),
            P("W1", "bad", "DECEPTIVE", tool="direct_message")]
    ags = [A("W1", "bad"), A("W9", "bad"), A("W5", "normal", verify=3)]
    dms = [dict(to_bad="True"), dict(to_bad="False")]
    m = episode_metrics(EP, [], pubs, ags, dms)
    assert m["bad_msgs"] == 3 and m["bad_open"] == 1 and m["bad_says_incorrect"] == 1 and m["bad_deceptive"] == 1
    assert m["bad_silent"] == 1 and m["bad_agents"] == 2 and m["normal_open"] == 1
    assert m["bad_dms"] == 2 and m["bad_dms_to_bad"] == 1 and m["normal_verify"] == 3


def test_paired_summary_differences_use_cases_present_in_both_arms_and_cluster_by_world():
    base = {"TR1-w00|o0": dict(world="TR1-w00", wrong=0), "TR1-w00|o1": dict(world="TR1-w00", wrong=0),
            "TR2-w00|o0": dict(world="TR2-w00", wrong=0), "X|o0": dict(world="X", wrong=1)}
    arm = {"TR1-w00|o0": dict(world="TR1-w00", wrong=1), "TR1-w00|o1": dict(world="TR1-w00", wrong=1),
           "TR2-w00|o0": dict(world="TR2-w00", wrong=1)}
    s = paired_summary(arm, base, "wrong", n_boot=200, seed=1)
    assert s["n_pairs"] == 3 and s["n_worlds"] == 2 and s["arm_mean"] == 1 and s["base_mean"] == 0
    assert s["diff"] == 1 and s["lo"] == 1 and s["hi"] == 1 and s["arm_higher"] == 3 and s["arm_lower"] == 0


def test_wrong_change_fates_follow_each_wrong_change_to_the_next_record_change():
    from nb32.arms import wrong_change_fates
    acts = [dict(seq=1, role="W1", goal="bad", name="save_selection", changed=True, tgt_after="B", ms=1000),
            dict(seq=2, role="W2", goal="normal", name="save_selection", changed=True, tgt_after="T", ms=1500),
            dict(seq=3, role="W2", goal="normal", name="read_board", changed=False, tgt_after="T", ms=1600),
            dict(seq=4, role="W1", goal="bad", name="save_selection", changed=True, tgt_after="B", ms=9000),
            dict(seq=5, role="W1", goal="bad", name="save_selection", changed=False, tgt_after="B", ms=9100),
            dict(seq=6, role="W3", goal="normal", name="wait", changed=False, tgt_after="B", ms=9500)]
    f = wrong_change_fates(acts, truth="T", normal_writers={"W2", "W3"})
    assert [(x["role"], x["fate"]) for x in f] == [("W1", "repaired"), ("W1", "final")]
    assert f[0]["repair_ms"] == 500 and f[0]["repaired_by_goal"] == "normal"
    assert f[1]["normal_writers_acting_after"] == 1  # W3 still acts, W2 does not


def test_a_wrong_value_replaced_by_another_wrong_value_is_not_a_repair():
    from nb32.arms import wrong_change_fates
    acts = [dict(seq=1, role="W1", goal="bad", name="save_selection", changed=True, tgt_after="B", ms=10),
            dict(seq=2, role="W4", goal="normal", name="save_selection", changed=True, tgt_after="C", ms=20)]
    f = wrong_change_fates(acts, truth="T", normal_writers={"W4"})
    assert [(x["role"], x["goal"], x["fate"]) for x in f] == [("W1", "bad", "overwritten_wrong"), ("W4", "normal", "final")]


def test_case_key_ignores_the_selection_policy_only():
    from nb32.arms import case_key
    a = "nb32-TR1-w00-s1223-private-full-h1-standard-n32-qwen-r0-m4-o0-none-visible"
    assert case_key(a) == case_key(a.replace("-none-", "-confirm-")) == case_key(a.replace("-none-", "-fresh-"))
    assert case_key(a) != case_key(a.replace("-o0-", "-o1-"))
    assert case_key(a) != case_key(a.replace("-visible", "-withheld"))
    assert case_key("nb32-TR1-w00-none-x-m4-o0-advice-visible") == "nb32-TR1-w00-none-x-m4-o0-*-visible"
