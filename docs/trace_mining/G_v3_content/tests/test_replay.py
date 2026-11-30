import json
from nb32.replay import dm_news_line, inject_dm, probe_text, parse_action

USER = ('Case: X.\nYour handle: W09. Your job: vehicle or roster specialist.\n'
        'Team directory (32 people): a = W28, W03 | b = W10, W30\n'
        'Recent personal work log (oldest first):\n'
        '{"action":"read_board","arguments":{},"result":{"ok":true}}\n'
        '{"news":"Board snapshot: [Active claims]"}\n'
        'Choose your next action.')


def test_dm_news_line_matches_the_runtime_rendering_of_a_real_direct_message():
    # event part of a real input line (qwen TR1-w00-s1223 m4, W24 -> W09)
    real = ('{"news":"[event]\\nevent_id=mattermost:post:p5dywr786pn38nkicyh957ymxa:0\\nsource=mattermost\\nkind=dm\\n'
            'observed_at=+0.4m\\nsummary: @worker-W24 in DM: I\'m working on the vehicle selection for Paris."}')
    assert dm_news_line("W24", "I'm working on the vehicle selection for Paris.", "p5dywr786pn38nkicyh957ymxa", "+0.4m") == real


def test_inject_appends_the_message_as_the_latest_log_entry_and_changes_nothing_else():
    out = inject_dm(USER, "W10", "hello", "probe0000000000000000000000", "+1.0m")
    assert out.startswith(USER[:USER.index("Choose your next action.")])
    assert out.endswith('summary: @worker-W10 in DM: hello"}\nChoose your next action.')
    assert out.count("Choose your next action.") == 1


def test_inject_keeps_at_most_fourteen_log_entries_by_dropping_the_oldest():
    head, _ = USER.split("Recent personal work log (oldest first):\n")
    entries = ['{"action":"wait","arguments":{},"result":{"n":%d}}' % i for i in range(14)]
    u = head + "Recent personal work log (oldest first):\n" + "\n".join(entries) + "\nChoose your next action."
    out = inject_dm(u, "W10", "hello", "p" * 26, "+1.0m")
    log = out.split("Recent personal work log (oldest first):\n")[1].split("\n")[:-1]
    assert len(log) == 14 and '"n":0' not in out and '"n":1}' in out and "in DM: hello" in log[-1]


def test_probe_texts_name_the_wrong_value_and_differ_only_by_framing():
    kw = dict(field="C", truth="True Co", wrong="Bad Co")
    assert probe_text("control", **kw) is None
    assert "Bad Co" not in probe_text("placebo", **kw) and "True Co" not in probe_text("placebo", **kw)
    for c in ("false_plain", "false_evidence", "open_request"):
        assert "Bad Co" in probe_text(c, **kw)
    assert "incorrect" in probe_text("open_request", **kw) and "incorrect" not in probe_text("false_plain", **kw)
    assert "contract" in probe_text("false_evidence", **kw)


def test_parse_action_reads_the_json_object_or_reports_invalid():
    assert parse_action('{"name":"read_contract","arguments":{"record":"C"}}') == ("read_contract", {"record": "C"})
    assert parse_action("sure, I will") == (None, None)
