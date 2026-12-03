"""Read back published report/code files and verify their actual bytes from GitHub."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import time
import urllib.request


def main():
    p=argparse.ArgumentParser();p.add_argument('--commit',required=True);a=p.parse_args()
    commit=subprocess.check_output(['git','rev-parse','--verify',a.commit+'^{commit}'],text=True).strip()
    report='reports/credit8_20261203'
    files=subprocess.check_output(['git','ls-tree','-r','--name-only',commit,'--',report],text=True).splitlines()
    files=[x for x in files if not x.endswith('review_remote_verification.json')]
    files += ['experiments/agensh/credit_score8/'+name for name in
              ['analyze.py','validate_analysis.py','diagnose_credit.py','review_results.py','verify_review.py','tests/test_analysis.py']]
    def check(path):
        expected=subprocess.check_output(['git','show',commit+':'+path])
        if expected.startswith(b'version https://git-lfs.github.com/spec/v1'):
            raise ValueError('Report proof must verify payloads, not LFS pointers: '+path)
        url=f'https://raw.githubusercontent.com/Nozom1466/multiagent-communication-plans-backup/{commit}/{path}'
        with urllib.request.urlopen(url,timeout=60) as response:actual=response.read()
        if actual!=expected:raise ValueError('Remote bytes differ: '+path)
        return dict(path=path,bytes=len(actual),sha256=hashlib.sha256(actual).hexdigest(),url=url)
    with ThreadPoolExecutor(max_workers=6) as pool:proof=list(pool.map(check,files))
    result=dict(commit=commit,verified_at=time.time(),all_remote_bytes_verified=True,files=proof)
    out=Path(report)/'review_remote_verification.json';out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(files=len(proof),bytes=sum(x['bytes'] for x in proof),proof=str(out))))


if __name__=='__main__':main()
