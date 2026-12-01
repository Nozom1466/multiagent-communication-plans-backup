"""Shared loaders for the C_contagion analysis. Read-only on tables/extract/raw."""
import csv, gzip, json, collections
csv.field_size_limit(10**9)
OUT = '/data/user_data/demiw/capstone_md/nb32_content/out/'
T = OUT + 'tables/'
X = OUT + 'extract/'

def rows(name, main=True):
    with open(T + name) as f:
        for r in csv.DictReader(f):
            if (not main) or r['main'] == '1':
                yield r

def extract(ep):
    return json.load(gzip.open(X + ep + '.json.gz'))

def raw_events(path, seqs):
    """Return {seq: event} for the wanted seq numbers (scan stops after max)."""
    want = set(seqs); got = {}
    mx = max(want) if want else 0
    with open(path) as f:
        for l in f:
            if not l.startswith('{"seq":'):
                continue
            s = int(l[7:l.index(',', 7)])
            if s in want:
                got[s] = json.loads(l)
                if len(got) == len(want):
                    break
            if s > mx:
                break
    return got

def user_text(inp):
    for m in inp['messages']:
        if m['role'] == 'user':
            return m['content']
    return ''
