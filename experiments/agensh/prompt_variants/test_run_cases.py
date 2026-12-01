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
