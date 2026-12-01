import csv, gzip, json, collections
csv.field_size_limit(10**9)
T='/data/user_data/demiw/capstone_md/nb32_content/out/tables/'
X='/data/user_data/demiw/capstone_md/nb32_content/out/extract/'
def load(name, main_only=True):
    rows=list(csv.DictReader(open(T+name+'.csv')))
    return [r for r in rows if r['main']=='1'] if main_only and 'main' in rows[0] else rows
def rec(ep): return json.load(gzip.open(X+ep+'.json.gz','rt'))
def base(r): return (r['world'],r['seed'],r['composition'])
def pct(a,b): return f"{a}/{b} ({100*a/b:.1f}%)" if b else f"{a}/0"
