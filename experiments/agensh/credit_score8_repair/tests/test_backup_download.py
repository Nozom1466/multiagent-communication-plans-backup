"""Both regular Git archives and LFS objects must be downloadable and verified."""
import importlib.util
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
spec=importlib.util.spec_from_file_location('repair_verify_backup',HERE/'verify_backup.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_committed_storage_determines_host(tmp_path,monkeypatch):
    subprocess.run(['git','init','-q',str(tmp_path)],check=True)
    # A compressed file need not be in LFS; an LFS file need not be an archive.
    (tmp_path/'data.tar.zst').write_bytes(b'ordinary archived data'*100)
    (tmp_path/'data.csv').write_text('version https://git-lfs.github.com/spec/v1\n'
                                  'oid sha256:'+'a'*64+'\nsize 12345\n')
    (tmp_path/'inventory.json').write_text('{}')
    subprocess.run(['git','-C',str(tmp_path),'add','.'],check=True)
    subprocess.run(['git','-C',str(tmp_path),'-c','user.name=Test','-c',
                    'user.email=test@example.invalid','commit','-qm','fixture'],check=True)
    monkeypatch.chdir(tmp_path)
    assert module.payload_url('HEAD','data.tar.zst').startswith('https://raw.githubusercontent.com/')
    assert module.payload_url('HEAD','data.csv').startswith('https://media.githubusercontent.com/media/')
    assert module.payload_url('HEAD','inventory.json').startswith('https://raw.githubusercontent.com/')
