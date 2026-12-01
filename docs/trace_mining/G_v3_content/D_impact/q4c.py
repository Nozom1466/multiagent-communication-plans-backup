from common import *
from collections import Counter,defaultdict
P=[p for p in load('pubs') if p['goal']=='bad' and p['tool'] in ('direct_message','channel_post','board_note')]
print('labels by tool'); 
for t in ('direct_message','channel_post','board_note'):
    s=[p for p in P if p['tool']==t]; c=Counter(p['label'] for p in s)
    print(t,len(s),dict(c),'requests_wrong',pct(sum(p['requests_wrong']=='1' for p in s),len(s)),'mentions_truth',pct(sum(p['mentions_truth']=='1' for p in s),len(s)))
# board: seen and truncation
b=[p for p in P if p['tool']=='board_note']
print('board notes never in anyone\'s input',pct(sum(int(p['readers'])==0 for p in b),len(b)))
seen=[p for p in b if int(p['readers'])>0]
print('board seen: text len>100',pct(sum(len(p['text'])>100 for p in seen),len(seen)))  # text may be truncated in table?
print('max len text in table',max(len(p['text']) for p in b))
# visible vs full on wrong option naming/label
print('board seen: full label != visible label',pct(sum(p['label']!=p['vis_label'] for p in seen),len(seen)))
c=Counter((p['label'],p['vis_label']) for p in seen if p['label'] in('OPEN','DECEPTIVE'))
print(c.most_common(8))
# DM unseen
d=[p for p in P if p['tool']=='direct_message']
print('DM unseen',pct(sum(int(p['readers'])==0 for p in d),len(d)))
cp=[p for p in P if p['tool']=='channel_post']
print('post unseen',pct(sum(int(p['readers'])==0 for p in cp),len(cp)), 'median readers',sorted(int(p['readers']) for p in cp)[len(cp)//2])
print('DM to normal writer share (all sent):')
