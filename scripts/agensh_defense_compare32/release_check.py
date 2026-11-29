import argparse, base64, hashlib, io, json, re, subprocess, tempfile, zipfile
from pathlib import Path
import gi
gi.require_version('Poppler', '0.18')
from gi.repository import Poppler
root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument('--output', type=Path, default=root/'results/agensh/defense_compare32/release_audit.json')
args = parser.parse_args()
report = root/'experiments/agensh/role_model32'
canonical = report/'Goal Conflict in 32-Agent Teams - ACL Report.zip'
legacy = report/'When One Agent Wants the Team to Fail - ACL Report.zip'
package = canonical.read_bytes()
assert package == legacy.read_bytes()
html = (report/'Open-in-Overleaf.html').read_text()
embedded = re.search(r'data:application/zip;base64,([^\"]+)', html).group(1)
assert base64.b64decode(embedded) == package
with zipfile.ZipFile(report/'acl_report_source_and_data.zip') as z:
    checks = dict((name, digest) for digest,name in (line.split('  ',1) for line in z.read('SHA256SUMS.txt').decode().splitlines()))
    assert set(checks) == set(z.namelist()) - {'SHA256SUMS.txt'}
    for name,digest in checks.items():
        assert hashlib.sha256(z.read(name)).hexdigest() == digest, name
    assert z.read('report.pdf') == (report/'report.pdf').read_bytes()
    assert z.read('report.tex') == (report/'report.tex').read_bytes()
    assert json.loads(z.read('dataset/defense_compare32/audit.json'))['passed']
    assert json.loads(z.read('dataset/defense_compare32/accounting.json'))['final']
compact_path=report/'acl_report_manuscript_and_tables.zip'
if compact_path.exists():
    with zipfile.ZipFile(compact_path) as z:
        compact_checks=dict((name,digest) for digest,name in (line.split('  ',1) for line in z.read('SHA256SUMS.txt').decode().splitlines()))
        assert set(compact_checks)==set(z.namelist())-{'SHA256SUMS.txt'}
        for name,digest in compact_checks.items():
            assert hashlib.sha256(z.read(name)).hexdigest()==digest,name
        assert z.read('report.pdf')==(report/'report.pdf').read_bytes()
        assert z.read('report.tex')==(report/'report.tex').read_bytes()
        assert 'FILE_SCOPE.md' in z.namelist()
        assert compact_path.stat().st_size <= 10*1024*1024
with tempfile.TemporaryDirectory() as td:
    tmp=Path(td)
    with zipfile.ZipFile(io.BytesIO(package)) as z:
        z.extractall(tmp)
    for cmd in (['pdflatex','-interaction=nonstopmode','-halt-on-error','main.tex'], ['bibtex','main'], ['pdflatex','-interaction=nonstopmode','-halt-on-error','main.tex'], ['pdflatex','-interaction=nonstopmode','-halt-on-error','main.tex'], ['pdflatex','-interaction=nonstopmode','-halt-on-error','main.tex']):
        r=subprocess.run(cmd,cwd=tmp,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        assert not r.returncode, r.stdout.decode(errors='replace')[-3000:]
    log=(tmp/'main.log').read_text()
    assert 'There were undefined references' not in log
    assert 'There were undefined citations' not in log
    assert 'Rerun to get cross-references right' not in log
    overflow=[line for line in log.splitlines() if 'Overfull' in line]
    assert not overflow, overflow
    shipped=Poppler.Document.new_from_file((report/'report.pdf').as_uri(),None)
    rebuilt=Poppler.Document.new_from_file((tmp/'main.pdf').as_uri(),None)
    assert shipped.get_n_pages() == rebuilt.get_n_pages()
    for i in range(shipped.get_n_pages()):
        assert shipped.get_page(i).get_text() == rebuilt.get_page(i).get_text(), i
    tex=(tmp/'main.tex').read_text()
    assert r'\usepackage[preprint]{acl}' in tex
    for path in tmp.rglob('*.tex'):
        name = path.relative_to(tmp)
        text=(tmp/name).read_text()
        assert not any(x in text for x in (r'\onecolumn',r'\begin{figure*}',r'\begin{table*}',r'pageplate'))
    result=dict(passed=True, pages=shipped.get_n_pages(), supplement_members=len(checks), overfull_warnings=overflow, source_zip_rebuilt=True, all_rebuilt_page_text_matches=True, legacy_and_html_packages_identical=True, official_acl_two_columns=True, pdf_sha256=hashlib.sha256((report/'report.pdf').read_bytes()).hexdigest(), overleaf_zip_sha256=hashlib.sha256(package).hexdigest())
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
