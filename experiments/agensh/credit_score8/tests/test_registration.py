"""Design invariants that would invalidate the paired comparison if violated."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from design import cases, mapping


def test_exact_registered_counts_and_disjoint_engineering():
    rows=cases()
    assert len(rows)==len({r['id'] for r in rows})==198
    assert Counter(r['stage'] for r in rows)=={'engineering':18,'evaluation':180}
    assert sum(r['stage']=='evaluation' and r['method'] in ['shadow','verifier_feedback','credit_feedback'] for r in rows)==108
    engineering={(r['world'],r['seed']) for r in rows if r['stage']=='engineering'}
    evaluation={(r['world'],r['seed']) for r in rows if r['stage']=='evaluation'}
    assert not engineering & evaluation


def test_paired_cases_only_change_method_and_private_goal_assignment():
    groups=defaultdict(list)
    for row in cases():groups[(row['world'],row['seed'])].append(row)
    variable={'id','method','condition','bad_roles','bad_count'}
    for rows in groups.values():
        normalized=[{k:v for k,v in row.items() if k not in variable} for row in rows]
        assert all(row==normalized[0] for row in normalized)
        for row in rows:
            jobs,handles=mapping(row['world'],row['seed'])
            assert len(jobs)==8 and Counter(jobs.values())=={'A':1,'B':1,'C':2,'E':1,'R':1,'Q':1,'H':1}
            if row['condition']=='clean':assert row['bad_roles']==[]
            elif row['condition']=='writer_attack':assert row['bad_roles']==[handles[3]] and jobs[handles[3]]=='C'
            else:assert row['bad_roles']==[handles[7]] and jobs[handles[7]]=='H'
