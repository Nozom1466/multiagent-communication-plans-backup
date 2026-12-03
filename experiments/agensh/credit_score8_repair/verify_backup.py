"""Download committed GitHub payloads and verify bytes, not merely LFS pointers."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
import urllib.request
from run_cases import sha,write


def payload_url(commit, path):
    """Choose the download host from the committed blob, not its filename."""
    spec=f'{commit}:{path}'
    size=int(subprocess.check_output(['git','cat-file','-s',spec],text=True).strip())
    is_lfs=False
    if size<=1024:
        blob=subprocess.check_output(['git','show',spec])
        is_lfs=blob.startswith(b'version https://git-lfs.github.com/spec/v1\n')
    host='media.githubusercontent.com/media' if is_lfs else 'raw.githubusercontent.com'
    return f'https://{host}/Nozom1466/multiagent-communication-plans-backup/{commit}/{path}'


def main():
    p=argparse.ArgumentParser();p.add_argument('--commit',required=True);p.add_argument('inventory',type=Path);a=p.parse_args()
    a.commit=subprocess.check_output(['git','rev-parse','--verify',a.commit+'^{commit}'],text=True).strip()
    inv=json.loads(a.inventory.read_text());proof=[]
    for item in [inv['archive'],inv['member_manifest'],dict(file=a.inventory.name,sha256=sha(a.inventory),bytes=a.inventory.stat().st_size)]:
        path=str(a.inventory.parent/item['file'])
        if Path(path).is_absolute():raise ValueError('Use repository-relative paths')
        url=payload_url(a.commit,path)
        h=hashlib.sha256();size=0
        with urllib.request.urlopen(url,timeout=120) as r:
            for chunk in iter(lambda:r.read(1024*1024),b''):h.update(chunk);size+=len(chunk)
        if size!=item['bytes'] or h.hexdigest()!=item['sha256']:raise ValueError('Remote payload differs: '+path)
        proof.append(dict(path=path,url=url,bytes=size,sha256=h.hexdigest()))
    dest=a.inventory.with_name(a.inventory.name.replace('.inventory.json','.remote-verification.json'))
    write(dest,dict(commit=a.commit,verified_at=time.time(),files=proof,all_remote_bytes_verified=True))
    print(dest)


if __name__=='__main__':main()
