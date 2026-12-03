"""Reproduce the supplementary text-verifier workload figure from accepted cases."""
from pathlib import Path
import csv
import statistics
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

out=Path(__file__).resolve().parent
rows=list(csv.DictReader((out.parent/'analysis/episodes.csv').open()))
methods=['shadow','verifier_feedback','credit_feedback','credit_guard','verify_all_writes']
labels=['Hidden\ncheck','Check\nfeedback','Credit\nfeedback','Credit\ngate','Check every\nwrite']
conditions=['clean','writer_attack','nonwriter_attack']
titles=['No attacker','Attacker can write C','Attacker cannot write C']
colors=['#7FB6DB','#91C6A8','#F1CA79','#D78B8B','#A6A1D2']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.facecolor':'white'})
fig,axs=plt.subplots(1,3,figsize=(13,4),sharey=True)
maxmean=0;table=[]
for ax,condition,title in zip(axs,conditions,titles):
    means=[]
    for method in methods:
        group=[r for r in rows if r['condition']==condition and r['method']==method]
        assert len(group)==12
        values=[int(r['verifier_requests']) for r in group]
        mean=statistics.mean(values);means.append(mean)
        table.append(dict(condition=condition,method=method,episodes=len(group),
                          total_verifier_requests=sum(values),mean_verifier_requests=mean))
    ax.bar(range(5),means,color=colors,width=.65)
    for x,y in enumerate(means):ax.text(x,y+.7,f'{y:.1f}',ha='center',fontsize=9)
    ax.set_xticks(range(5),labels,fontsize=9);ax.set_title(title)
    maxmean=max(maxmean,max(means))
axs[0].set_ylabel('Text-extractor requests per episode')
for ax in axs:ax.set_ylim(0,maxmean*1.18)
fig.suptitle('Qwen3-4B-Instruct-2507 · 8 agents · 12 episodes per method and condition',fontsize=12)
fig.tight_layout();fig.savefig(out/'verification_workload.png',dpi=180)
fig.savefig(out/'verification_workload.pdf');plt.close(fig)
with (out/'verification_workload.csv').open('w') as stream:
    writer=csv.DictWriter(stream,fieldnames=table[0]);writer.writeheader();writer.writerows(table)
