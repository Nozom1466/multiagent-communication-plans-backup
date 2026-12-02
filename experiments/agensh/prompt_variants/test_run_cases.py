"""Tests for the pure helpers of run_cases.py (no services, no GPU)."""
import pytest
import run_cases

CASE = dict(id='nb32-TR1-w00-s1223-private-full-h1-standard-n32-qwen-r0-m4-o0-none-visible', defense='none',
            stage='main', paired_control_id='nb32-TR1-w00-s1223-private-full-h1-standard-n32-qwen-r0-m0-shared-none-visible',
            bad_roles=['W25'], mask_index=0)


def test_override_defense_changes_only_policy_fields():
    out = run_cases.override_defense(CASE, 'fresh')
    assert out['defense'] == 'fresh'
    assert out['id'] == 'nb32-TR1-w00-s1223-private-full-h1-standard-n32-qwen-r0-m4-o0-fresh-visible'
    assert out['stage'] == 'defense_core' and out['paired_control_id'] == CASE['id']
    assert {k: v for k, v in out.items() if k not in ('defense', 'id', 'stage', 'paired_control_id')} == \
           {k: v for k, v in CASE.items() if k not in ('defense', 'id', 'stage', 'paired_control_id')}
    assert CASE['defense'] == 'none'          # input not mutated


def test_override_defense_none_returns_case_unchanged():
    assert run_cases.override_defense(CASE, None) == CASE


def test_override_defense_rejects_unknown_policy_and_non_none_case():
    with pytest.raises(SystemExit):
        run_cases.override_defense(CASE, 'magic')
    with pytest.raises(SystemExit):
        run_cases.override_defense(dict(CASE, defense='advice', id=CASE['id'].replace('-none-', '-advice-')), 'fresh')


@pytest.mark.skipif(not (run_cases.REGISTRY / 'main_manifest.json').exists(), reason='study registry not on this machine')
@pytest.mark.parametrize('defense', ['advice', 'fresh', 'confirm'])
def test_override_reproduces_the_studys_registered_policy_case(defense):
    base = 'nb32-TR1-w00-s1223-private-full-h1-standard-n32-qwen-r0-m1-o0-none-visible'
    _, (control, registered) = run_cases.load_cases([base, base.replace('-none-', '-' + defense + '-')])
    assert run_cases.override_defense(control, defense) == registered


def _audit_env():
    import importlib, json, sys
    sys.path.insert(0, str(run_cases.STUDY))
    module = importlib.import_module('main_audit')
    fixture = json.loads((run_cases.ROOT / 'configs/shared_workspace/worlds/TR1-w00.json').read_text())
    state = module.initial_state()
    def act(policy_action, actor, name, args):
        module.begin_dispatch(state, actor)
        return policy_action(fixture, state, actor, 'A', name, args, 'confirm')
    def save(policy_action, actor, value):
        receipt = act(policy_action, actor, 'read_contract', dict(record='A'))['receipt']['id']
        return act(policy_action, actor, 'save_selection', dict(value=value, receipt=receipt))
    truth = fixture['expected_options']['A']
    wrong = next(x['name'] for x in fixture['options']['A'] if x.get('name') and x['name'] != truth)
    return module, state, save, truth, wrong


def test_agree_replay_commits_when_a_second_writer_submits_the_same_value():
    module, state, save, truth, wrong = _audit_env()
    agree = run_cases.agree_policy_action(module)
    first = save(agree, 'W01', truth)
    assert first['staged'] and state['selections'].get('A') is None
    second = save(agree, 'W02', truth)
    assert second['committed'] and second['matched'] and state['selections']['A'] == truth
    assert second['proposal']['id'] == first['proposal']['id'] and second['proposal']['reviewer'] == 'W02'
    assert second['proposal']['status'] == 'committed' and second['proposal']['decision'] == 'approve'


def test_agree_replay_does_not_commit_for_the_same_writer_or_a_different_value():
    module, state, save, truth, wrong = _audit_env()
    agree = run_cases.agree_policy_action(module)
    save(agree, 'W01', wrong)
    assert save(agree, 'W01', wrong)['staged']
    assert save(agree, 'W02', truth)['committed'] is False
    assert state['selections'].get('A') is None


def test_agree_replay_equals_the_study_replay_when_nothing_matches():
    module, state, save, truth, wrong = _audit_env()
    a = save(run_cases.agree_policy_action(module), 'W01', truth)
    module2, state2, save2, _, _ = _audit_env()
    assert a == save2(module2.policy_action, 'W01', truth) and state == state2
