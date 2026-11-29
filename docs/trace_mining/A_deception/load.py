import gzip,json,glob,os,pickle,csv
R='results/agensh/phase2/'
idx=list(csv.DictReader(open(R+'analysis/trace_index.csv')))
eps={}
for r in idx:
    eps[r['id']]=json.load(gzip.open(R+r['relative_file']))
    eps[r['id']]['_file']=R+r['relative_file']
pickle.dump(eps,open('/tmp/eps.pkl','wb'))
print(len(eps))
