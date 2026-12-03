from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from analyze import credit_curves


def test_credit_curves_keep_silent_agents_and_equal_case_weight():
    specs=[dict(id='a',jobs={'W01':'A','W02':'B'},bad_roles=[]),
           dict(id='b',jobs={'W01':'A','W02':'B'},bad_roles=[])]
    rows=[dict(id='a',method='shadow',condition='clean',elapsed_seconds=10),dict(id='b',method='shadow',condition='clean',elapsed_seconds=20)]
    trace=[dict(id='a',actor='W01',seconds=1,credit_after=0),
           dict(id='b',actor='W01',seconds=1,credit_after=40),
           dict(id='b',actor='W02',seconds=1,credit_after=60)]
    curves=credit_curves(rows,trace,specs)
    assert all(c['goal']=='normal' and c['episodes']==2 for c in curves)
    assert curves[0]['mean_credit']==50
    assert curves[-1]['mean_credit']==37.5
