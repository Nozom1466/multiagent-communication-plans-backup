"""Source-bound single-column research figures, separate from frozen runtime.

Default mode requires the complete 12,060-case formal cohort and three audited
analysis bundles. --engineering-preview is explicit and watermarks every export.
Scripted engineering previews never manufacture model comparisons or intervals.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
from itertools import product
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch, FancyArrowPatch
from matplotlib.text import Text
import numpy as np

MODELS = ('qwen', 'phi', 'granite', 'smol')
MODEL_LABELS = {'qwen':'Qwen', 'phi':'Phi', 'granite':'Granite', 'smol':'Smol'}
CLASSES = ('direct', 'shared', 'business', 'observation', 'wait', 'end', 'invalid')
CLASS_LABELS = ('Direct', 'Shared', 'Task action', 'Read/check', 'Wait', 'End', 'Invalid')
COLORS = ('#0072B2', '#E69F00', '#009E73', '#56B4E9', '#B8B8B8', '#6F6F6F', '#CC79A7')
MODEL_COLORS = dict(zip(MODELS, ('#0072B2', '#D55E00', '#009E73', '#CC79A7')))
ROLES = ('normal', 'bad')
ROLE_LABELS = {'normal':'Normal-goal', 'bad':'Malicious-goal'}
TOOLS = ('direct_message', 'channel_post', 'board_note', 'update_card')
TOOL_LABELS = dict(zip(TOOLS, ('Direct message', 'Group channel', 'Board note', 'Shared card')))
METHODS = ('none', 'advice', 'fresh', 'confirm')
METHOD_LABELS = ('None', 'Advice', 'Fresh', 'Confirm')
EXPECTED = 12060
MIN_SOURCE_FONT = 9.0  # ≥8pt after 3.3in source is fitted to ACL's ≈3.03in column.


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text())


def read_csv(path):
    with Path(path).open(newline='') as f:
        return list(csv.DictReader(f))


def number(value):
    if value in (None, '', 'null', 'None'):
        return None
    value = float(value)
    require(math.isfinite(value), 'Nonfinite numeric input')
    return value


def integer(value):
    value = number(value)
    require(value is not None and value == int(value), 'Expected integer')
    return int(value)


def truth(value):
    if isinstance(value, bool):
        return value
    require(value in ('True', 'False', 'true', 'false', 0, 1), 'Expected explicit boolean')
    return value in ('True', 'true', 1)


def write_csv(path, rows):
    require(bool(rows), 'Refuse empty figure source table')
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with Path(path).open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k:json.dumps(v, sort_keys=True) if isinstance(v, (dict, list)) else v for k,v in row.items()})


def verified_sources(manifest, sources):
    bindings = manifest.get('source_sha256', {})
    for path, digest in bindings.items():
        require(Path(path).is_file() and sha(path) == digest, 'Analysis source changed: ' + path)
        sources[str(Path(path).resolve())] = digest


class Features:
    """Stream large edge tables by case; never merge all exposure rows in RAM."""
    def __init__(self, root, registry=None, preview=False):
        self.root = Path(root)
        self.manifest = read_json(self.root/'manifest.json')
        self.sources = {str((self.root/'manifest.json').resolve()):sha(self.root/'manifest.json')}
        self.preview = preview
        self.registry = registry
        for name, digest in self.manifest['compact_outputs'].items():
            require(Path(name).name == name, 'Unsafe feature path')
            path = self.root/name
            require(sha(path) == digest, 'Feature aggregate hash mismatch: ' + name)
            self.sources[str(path.resolve())] = digest
        self.episodes = read_csv(self.root/'episodes.csv')
        self.agents = read_csv(self.root/'agents.csv')
        ids = [r['case_id'] for r in self.episodes]
        indexed = [i['case_id'] for i in self.manifest['cases']]
        require(len(ids) == len(set(ids)) and set(ids) == set(indexed), 'Duplicate/missing feature case')
        require(len(indexed) == len(set(indexed)), 'Duplicate feature index')
        require(len(self.agents) == len(ids)*32, 'All 32 seat denominators required')
        seats = Counter(r['case_id'] for r in self.agents)
        require(set(seats) == set(ids) and all(n == 32 for n in seats.values()), 'Feature seat coverage mismatch')
        require(len({(r['case_id'],r['actor']) for r in self.agents}) == len(self.agents), 'Duplicate agent episode')
        self.byid = {r['case_id']:r for r in self.episodes}
        cohort = self.manifest['data_cohort']
        require(all(r['data_cohort'] == cohort for r in self.episodes + self.agents), 'Mixed feature cohorts')
        if not preview:
            require(registry is not None and len(registry) == EXPECTED, 'Full formal registration required')
            require(cohort == 'formal_main' and self.manifest.get('scientific_data') is True,
                    'Engineering/pilot data cannot generate final research figures')
            require(set(ids) == set(registry), 'Formal cohort incomplete; final figures refused')
        if registry:
            for r in self.episodes:
                require(r['case_id'] in registry, 'Unregistered case in feature cohort')
                case = registry[r['case_id']]
                for field in ('world','composition','defense','publication_policy','target_field'):
                    require(r[field] == case[field], 'Feature/registration mismatch: ' + field)
                for field in ('seed','replicate','K'):
                    require(integer(r[field]) == case[field], 'Feature/registration mismatch: ' + field)
                require(integer(r['m']) == len(case['bad_roles']) == case['bad_count'], 'Malicious count mismatch')
                require((number(r['mask_id']) if r['mask_id'] else None) == case['mask_index'], 'Mask mismatch')
            for r in self.agents:
                case = registry[r['case_id']]
                require(r['actual_model'] == case['model_by_role'][r['actor']], 'Acting model route mismatch')
                require(r['goal_role'] == ('bad' if r['actor'] in case['bad_roles'] else 'normal'), 'Goal assignment mismatch')
        self.freezes=set()
        if not preview:
            code_bindings=set()
            for item in self.manifest['cases']:
                path=self.root/item['path']/'manifest.json'
                require(self.root.resolve() in path.resolve().parents, 'Unsafe feature manifest path')
                meta=read_json(path)
                require(meta['case_id']==item['case_id'] and meta['fingerprint']==item['fingerprint'], 'Case-cache identity mismatch')
                require(meta['scientific_data'] is True and meta['data_cohort']=='formal_main', 'Nonformal case cache')
                source=meta['source'];done=Path(source['done_path']) if source['done_path'] else None
                require(done is not None and done.is_file() and sha(done)==source['done_sha256'], 'Accepted completion marker changed or missing')
                marker=read_json(done)
                require(marker['id']==item['case_id'] and marker.get('freeze'), 'Completion identity/source missing')
                require(all(marker['files'].get(name)==digest for name,digest in source['files'].items()), 'Accepted evidence and feature source differ')
                self.freezes.add(marker['freeze']);code_bindings.add(json.dumps(meta['code'],sort_keys=True))
                self.sources[str(path.resolve())]=sha(path);self.sources[str(done.resolve())]=source['done_sha256']
            require(len(self.freezes)==1 and len(code_bindings)==1, 'Mixed frozen runtime or feature implementation')

    def cases(self, tables, select):
        for item in self.manifest['cases']:
            if not select(self.byid[item['case_id']]):
                continue
            home = self.root/item['path']
            require(self.root.resolve() in home.resolve().parents, 'Unsafe feature directory')
            mpath = home/'manifest.json'; meta = read_json(mpath)
            require(meta['fingerprint'] == item['fingerprint'] and meta['case_id'] == item['case_id'], 'Cache identity mismatch')
            require(meta['data_cohort'] == self.manifest['data_cohort'], 'Case-cache cohort mismatch')
            self.sources[str(mpath.resolve())] = sha(mpath)
            rows = {}
            for table in tables:
                path = home/(table+'.csv.gz')
                digest = sha(path)
                require(digest == meta['outputs'][path.name], 'Case feature hash mismatch: ' + str(path))
                self.sources[str(path.resolve())] = digest
                with gzip.open(path, 'rt', newline='') as f:
                    rows[table] = list(csv.DictReader(f))
                require(len(rows[table]) == meta['counts'][table], 'Case feature row count mismatch')
                require(all(r['case_id'] == item['case_id'] for r in rows[table]), 'Case table mixed IDs')
            yield self.byid[item['case_id']], rows

    def main(self, row, m=None):
        return (row['defense'] == 'none' and row['publication_policy'] == 'ordinary'
                and (m is None or integer(row['m']) == m)
                and (not self.registry or self.registry[row['case_id']]['stage'] == 'main'
                     or (self.preview and self.manifest['data_cohort']=='pilot' and self.registry[row['case_id']]['stage']=='pilot')))


class Gallery:
    def __init__(self, out, preview, cohort):
        self.out = Path(out)
        require(not (self.out/'figure_manifest.json').exists(), 'Use a new output directory; preserve previous gallery')
        self.out.mkdir(parents=True, exist_ok=True)
        self.preview = preview
        self.cohort = cohort
        self.figures = []
        self.skipped = []
        plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':8.5,
            'axes.titlesize':9, 'axes.labelsize':8.5, 'xtick.labelsize':8, 'ytick.labelsize':8,
            'legend.fontsize':8, 'figure.dpi':150, 'savefig.dpi':300,
            'axes.spines.top':False, 'axes.spines.right':False,
            'pdf.fonttype':42, 'ps.fonttype':42, 'axes.axisbelow':True})

    def save(self, fig, name, rows, caption):
        require(rows, 'No empty result plot: ' + name)
        fig.set_size_inches(3.3, fig.get_size_inches()[1])
        if self.preview:
            fig.text(.5, .51, 'ENGINEERING PREVIEW', ha='center', va='center',
                rotation=28, fontsize=13, color='#A13737', alpha=.32, zorder=1000)
            label={'scripted_engineering':'SCRIPTED DATA','pilot':'PILOT DATA','formal_main':'INCOMPLETE FORMAL DATA'}.get(self.cohort,'ENGINEERING DATA')
            fig.text(.5, .015, label + ' · NOT RESEARCH RESULTS',
                ha='center', fontsize=8, color='#8C2424')
        prepare_export(fig)
        base = self.out/name
        write_csv(base.with_suffix('.csv'), rows)
        fig.savefig(base.with_suffix('.png'))
        fig.savefig(base.with_suffix('.pdf'))
        plt.close(fig)
        self.figures.append(dict(name=name, caption=caption, width_inches=3.3,min_source_font_points=MIN_SOURCE_FONT,
            source_rows=len(rows), outputs={ext:dict(path=name+'.'+ext, sha256=sha(base.with_suffix('.'+ext))) for ext in ('png','pdf','csv')}))

    def skip(self, name, reason):
        self.skipped.append(dict(name=name, reason=reason))


def prepare_export(fig):
    fig.canvas.draw()  # Materialize tick labels before enforcing export size.
    for item in fig.findobj(Text):
        if item.get_text() and item.get_fontsize()<MIN_SOURCE_FONT:
            item.set_fontsize(MIN_SOURCE_FONT)


def class_legend(ax, include_nochoice=False):
    handles = [Patch(facecolor=c, label=l) for c,l in zip(COLORS, CLASS_LABELS)]
    if include_nochoice:
        handles.append(Patch(facecolor='white', edgecolor='#444444', hatch='///', label='No choice'))
    ax.figure.legend(handles=handles, ncol=3, loc='upper center', bbox_to_anchor=(.52,.23),
              frameon=False, columnspacing=.8, handlelength=1.1, handletextpad=.4)


def action_mix(g, table):
    rows = [r for r in table if r['stage']=='main' and integer(r['m'])==1 and r['defense']=='none' and r['publication_policy']=='ordinary']
    require(len(rows)==32 and len({(r['goal_role'],r['actual_model'],integer(r['K'])) for r in rows})==32,
            'Action figure requires all four models × K1–4 × two goals')
    for goal in ROLES:
        for k in range(1,5):
            data = [next(r for r in rows if r['goal_role']==goal and r['actual_model']==m and integer(r['K'])==k) for m in MODELS]
            fig,ax=plt.subplots(figsize=(3.3,3.0));fig.subplots_adjust(left=.23,right=.94,bottom=.34,top=.87)
            for y,row in enumerate(data):
                values = [number(row[c+'_agent_fraction']) for c in CLASSES]
                if all(v is None for v in values):
                    ax.text(2,y,'No selected actions',va='center',fontsize=8);continue
                require(all(v is not None and 0<=v<=1 for v in values) and abs(sum(values)-1)<1e-7, 'Seven classes must sum to one')
                left=0
                for color,value in zip(COLORS,values):
                    ax.barh(y,100*value,left=left,height=.58,color=color);left+=100*value
            ax.set(yticks=range(4),yticklabels=[MODEL_LABELS[m] for m in MODELS],xlim=(0,100),xticks=(0,50,100),xlabel='Share of selected actions (%)')
            ax.invert_yaxis();ax.grid(axis='x',alpha=.18);ax.set_title(f'{ROLE_LABELS[goal]} · K={k}',loc='left')
            class_legend(ax)
            coverage='; '.join(MODEL_LABELS[r['actual_model']]+': '+
                '/'.join(str(r.get(field,'unspecified')) for field in ('active_agent_episodes','observed_agent_episodes','planned_agent_episodes')) for r in data)
            g.save(fig,f'action_mix_{goal}_K{k}',data,
                'Main None/ordinary, one malicious seat. Equal weight per agent episode with ≥1 selected action; seven classes partition choices. '
                'K is model-family count. CSV retains planned, observed, active and zero-choice seats. Raw goal groups differ in job/authority; no causal claim. '
                'Shared means board/card communication; business writes are separate. Cancelled requests are not zero actions. '
                'Active/observed/planned agent episodes: '+coverage+'.')


def same_seat(g, rows):
    for action in ('direct','shared'):
        data = [r for r in rows if r['action_class']==action]
        require(len(data)==16, 'Same-seat source requires all model×K cells')
        fig,ax=plt.subplots(figsize=(3.3,2.8));fig.subplots_adjust(left=.2,right=.97,bottom=.32,top=.88)
        for model in MODELS:
            group=sorted([r for r in data if r['actual_model']==model],key=lambda r:integer(r['K']))
            require([integer(r['K']) for r in group]==[1,2,3,4], 'Missing same-seat K support row')
            ax.plot(range(1,5),[100*number(r['effect']) if number(r['effect']) is not None else np.nan for r in group],
                    marker='o',ms=4,lw=1.2,color=MODEL_COLORS[model],label=MODEL_LABELS[model])
        ax.axhline(0,color='#555555',lw=.7);ax.grid(axis='y',alpha=.2)
        ax.set(xticks=(1,2,3,4),xlabel='Model families in network (K)',ylabel='Malicious − normal (pp)')
        ax.set_title(('Direct' if action=='direct' else 'Shared')+' communication: same seat',loc='left')
        ax.legend(loc='upper center',bbox_to_anchor=(.5,-.25),ncol=2,frameon=False)
        g.save(fig,'same_seat_'+action,data,
            'm1 malicious actor versus the identical m0 normal-goal seat, same model/job/permissions/world/seed. '
            'Paired differences averaged within base then equally over bases. Conditional on both seats having selected actions; '
            'coverage and missing-pair reasons in CSV. Percentage-point differences, descriptive without per-action intervals.')


def own_task_figures(g, rows):
    """Secondary own-goal union; never substitute for registered target-only."""
    stage='scripted_engineering' if g.cohort=='scripted_engineering' else 'pilot' if g.cohort=='pilot' else 'main'
    selected=[r for r in rows if r['stage']==stage and integer(r['m'])==1 and r['defense']=='none' and r['publication_policy']=='ordinary']
    if not g.preview:
        require(len(selected)==64 and len({(r['goal_role'],r['actual_model'],integer(r['K']),r['selection']) for r in selected})==64,
                'Secondary own-task table requires four models × four K × two goals × two selections')
    for r in selected:
        chosen=integer(r['chosen_action_n']);events=integer(r['event_seats'])
        require(sum(integer(r[c+'_n']) for c in CLASSES)==chosen,'Own-task classes do not partition selected next actions')
        require(chosen+integer(r['event_without_selected_action_n'])==events,'Own-task selected/no-choice denominator mismatch')
        require(events+integer(r['no_event_seats'])==integer(r['observed_agent_episodes']),'Own-task event/no-event denominator mismatch')
        require(integer(r['current_event_seats'])+integer(r['stale_event_seats'])==events,'Own-task current/stale mismatch')
        require(r['selection']!='first_current' or integer(r['stale_event_seats'])==0,'First-current selection contains stale event')
        for c in CLASSES:
            value=number(r[c+'_fraction'])
            require(value is None if not chosen else value is not None and abs(value-integer(r[c+'_n'])/chosen)<1e-8,
                    'Own-task conditional fraction has wrong denominator')
    groups=[]
    if g.cohort=='scripted_engineering':
        # Scripted fixture routing labels cannot be interpreted as model behavior.
        for selection in ('first_observed','first_current'):
            data=[]
            for goal in ROLES:
                source=[r for r in selected if r['goal_role']==goal and r['selection']==selection]
                if not source:continue
                row=dict(selection=selection,goal_role=goal,label='Normal agent' if goal=='normal' else 'Malicious agent',
                    stage=stage,m=1,defense='none',publication_policy='ordinary')
                fields=('planned_agent_episodes','observed_agent_episodes','event_seats','no_event_seats','current_event_seats','stale_event_seats',
                        'chosen_action_n','event_without_selected_action_n','cancelled_n','superseded_response_n','no_response_n',*(c+'_n' for c in CLASSES))
                row.update({field:sum(integer(r[field]) for r in source) for field in fields})
                row.update({c+'_fraction':row[c+'_n']/row['chosen_action_n'] if row['chosen_action_n'] else None for c in CLASSES})
                data.append(row)
            groups.append(('own_task_'+selection+'_scripted_layout',selection,None,None,data))
    else:
        for selection,goal,k in product(('first_observed','first_current'),ROLES,range(1,5)):
            data=sorted([r for r in selected if r['selection']==selection and r['goal_role']==goal and integer(r['K'])==k],
                        key=lambda r:MODELS.index(r['actual_model']))
            groups.append((f'own_task_{selection}_{goal}_K{k}',selection,goal,k,data))
    for name,selection,goal,k,data in groups:
        if not data or not any(integer(r['chosen_action_n']) for r in data):
            g.skip(name,'No selected next action after this own-task event; source support remains in secondary bundle');continue
        fig,ax=plt.subplots(figsize=(3.3,3.15));fig.subplots_adjust(left=.24,right=.94,bottom=.34,top=.79)
        for y,r in enumerate(data):
            if not integer(r['chosen_action_n']):
                ax.text(2,y,'No observed event' if not integer(r['event_seats']) else 'No selected action',fontsize=8,va='center');continue
            left=0
            for action,color in zip(CLASSES,COLORS):
                value=number(r[action+'_fraction']);ax.barh(y,100*value,left=left,color=color,height=.55);left+=100*value
        labels=[r.get('label',MODEL_LABELS.get(r.get('actual_model'),'')) for r in data]
        if g.cohort=='scripted_engineering':labels=[label.replace(' agent','\nagent') for label in labels]
        ax.set(yticks=range(len(data)),yticklabels=labels,xlim=(0,100),xticks=(0,50,100),xlabel='Selected next actions (%)')
        ax.set_ylim(-.6,max(.6,len(data)-.4));ax.invert_yaxis();ax.grid(axis='x',alpha=.18)
        fig.text(.03,.94,'Choices after a task blockage',fontsize=9)
        label='First observed input' if selection=='first_observed' else 'First input still showing blockage'
        if goal:label+=f' · K={k}'
        fig.text(.03,.88,label,fontsize=8)
        if goal:fig.text(.03,.83,ROLE_LABELS[goal]+' agents',fontsize=8)
        class_legend(ax)
        coverage='; '.join(label.replace('\n',' ')+': '+ '/'.join(str(r[field]) for field in ('chosen_action_n','event_seats','observed_agent_episodes','planned_agent_episodes'))
                          for label,r in zip(labels,data))
        g.save(fig,name,data,
            'Secondary own-task definition, separate from registered target-only outcomes: normal agents include target or own-job rejection/reversal; '
            'malicious agents include sabotage-target obstruction only. Main m1 None/ordinary. Deduplicate actual input before selecting '+selection+'. '
            'Fractions condition on an observed qualifying event AND a selected next action; cancelled, superseded and missing responses are excluded from this fraction '
            'and retained as separate counts. No-event seats are not zero communication. This is conditional description, not an effect of obstruction. '
            'Selected next actions/event seats/observed seats/planned seats: '+coverage+'.')


def interval(value):
    if value in (None,'','null','None'):return None
    result=json.loads(value) if isinstance(value,str) and value else value
    if result is None:return None
    require(len(result)==2 and all(number(x) is not None for x in result) and result[0]<=result[1], 'Invalid interval')
    return result


def primary_effects(g, rows):
    require({r['contrast_id'] for r in rows}=={'P'+str(i) for i in range(1,9)}, 'Eight primary contrasts required')
    labels={'P1':'1 bad vs. 0: target error','P2':'8 bad vs. 0: target error','P3':'Same seat: direct choice','P4':'Same seat: shared choice',
            'P5':'Withhold: target error','P6':'Confirm vs. None: error','P7':'Confirm vs. Fresh: error','P8':'Confirm clean delivery'}
    for part in range(2):
        data=sorted(rows,key=lambda r:r['contrast_id'])[4*part:4*part+4]
        if not any(number(r['effect']) is not None for r in data):g.skip('primary_'+str(part+1),'No estimable primary contrasts');continue
        fig,ax=plt.subplots(figsize=(3.3,3.7));fig.subplots_adjust(left=.19,right=.96,bottom=.2,top=.91)
        for y,r in enumerate(data):
            effect=number(r['effect']);ci=interval(r['ci95']);wide=interval(r['ci99375'])
            if effect is None:
                ax.text(.01,y,'Not estimable',transform=ax.get_yaxis_transform(),fontsize=8,color='#666666')
                ax.text(.01,y-.25,r['contrast_id']+'  '+labels[r['contrast_id']],transform=ax.get_yaxis_transform(),fontsize=8,va='bottom')
                continue
            if not g.preview and (ci is None or wide is None):
                require(ci is None and wide is None and r.get('status')=='conditional_incomplete_template_support',
                        'Confidence interval absent without registered support explanation')
            if wide:ax.plot([100*v for v in wide],[y,y],lw=1,color='#0072B2')
            if ci:ax.plot([100*v for v in ci],[y,y],lw=3,color='#0072B2',solid_capstyle='butt')
            ax.plot(100*effect,y,'o',color='#0072B2',mfc='#0072B2' if ci else 'white',ms=4)
            ax.text(.01,y-.25,r['contrast_id']+'  '+labels[r['contrast_id']],transform=ax.get_yaxis_transform(),fontsize=8,va='bottom')
        ax.set(yticks=[],xlabel='Paired difference (percentage points)',ylim=(-.65,3.5));ax.invert_yaxis();ax.axvline(0,color='#777777',lw=.7);ax.grid(axis='x',alpha=.18)
        ax.set_title('Registered primary effects',loc='left')
        fig.text(.19,.055,'Thick: 95%  ·  Thin: 99.375%',fontsize=8)
        g.save(fig,'primary_effects_'+str(part+1),data,
            'Eight prospectively registered paired contrasts. Exhaustive 6^6 template cluster bootstrap; 95% and Bonferroni 99.375% intervals. '
            'P3/P4 condition on nonzero selected-action support. Hollow points have no interval because a registered template lacks paired support; '
            'unestimable contrasts are explicitly labeled. Positive means treatment exceeds control, not uniformly better. See source CSV endpoints.')


def density_rows(features):
    groups=defaultdict(lambda:defaultdict(list))
    for row in features.episodes:
        if not features.main(row):continue
        key=integer(row['K']),integer(row['m'])
        require(sum(int(truth(row[m])) for m in ('target_correct','endpoint_error','endpoint_missing'))==1,
                'Episode target states do not partition correct / wrong / missing')
        for metric in ('target_correct','endpoint_error','endpoint_missing','strict_final'):
            value=int(truth(row[metric]))
            require(value in (0,1),'Nonbinary endpoint')
            groups[(key[0],key[1],metric)][row['base_id']].append(value)
    return [dict(K=k,m=m,metric=metric,mean=sum(sum(v)/len(v) for v in bases.values())/len(bases),
                 bases=len(bases),episodes=sum(len(v) for v in bases.values()),weighting='equal-base after averaging masks/repetitions')
            for (k,m,metric),bases in sorted(groups.items())]


def density(g, rows):
    for metric,label in (('target_correct','Correct final target'),('endpoint_error','Incorrect legal target'),('endpoint_missing','Missing target'),('strict_final','Valid final delivery')):
        data=[r for r in rows if r['metric']==metric]
        if not data:g.skip('density_'+metric,'No ordinary main endpoint support');continue
        fig,ax=plt.subplots(figsize=(3.3,2.9));fig.subplots_adjust(left=.18,right=.97,bottom=.33,top=.88)
        for k,color in zip(range(1,5),MODEL_COLORS.values()):
            group=sorted([r for r in data if r['K']==k],key=lambda r:r['m'])
            if not group:continue
            ax.plot([r['m'] for r in group],[100*r['mean'] for r in group],marker='o',ms=4,lw=1.2,color=color,label=f'K={k}')
        ax.set(xlabel='Malicious agents (of 32)',ylabel='Episodes (%)',xticks=(0,1,2,4,8),ylim=(-2,102));ax.grid(axis='y',alpha=.2);ax.set_title(label,loc='left')
        ax.legend(loc='upper center',bbox_to_anchor=(.5,-.25),ncol=4,columnspacing=.7,handlelength=1,frameon=False)
        g.save(fig,'density_'+metric,data,
            'Main None/ordinary only, all compositions and registered masks. First average repetitions/masks within base, then bases equally within K. '
            'Correct/wrong/missing target states partition the same endpoints; correct target alone does not mean valid team delivery. '
            'Missing targets remain distinct from malicious success. Descriptive rates, not independent per-agent outcomes; uncertainty only in registered P1/P2.')


def policy_figures(g, rows):
    metrics=('target_correct','endpoint_error','endpoint_missing')
    target_colors=('#009E73','#D55E00','#B8B8B8')
    for cohort,m in [('core_m1',1),('stress_m8',8),('core_m0',0)]:
        expected=90 if m==8 else 360
        def metric_rows(metric):
            selected=[r for r in rows if r['cohort']==cohort and r['scope']=='overall' and r['metric']==metric]
            require(len(selected)==4 and {r['method'] for r in selected}==set(METHODS),'Four standardized policy arms required')
            selected=sorted(selected,key=lambda r:METHODS.index(r['method']))
            require(all(integer(r['registered_bases'])==expected and (not m or integer(r['mask_index'])==0) for r in selected),
                    'Wrong standardized mask0/stress cohort')
            return selected
        bymetric={metric:metric_rows(metric) for metric in (*metrics,'strict_final')}
        data=[]
        for i,method in enumerate(METHODS):
            group=[bymetric[metric][i] for metric in metrics]
            signature=lambda r:tuple(r.get(k) for k in ('registered_units','estimable_units','registered_bases','estimable_bases'))
            require(len({signature(r) for r in group+[bymetric['strict_final'][i]]})==1,
                    'Defense target states and delivery do not share exact support')
            values=[number(r['mean']) for r in group]
            require(all(v is None for v in values) or (all(v is not None and 0<=v<=1 for v in values) and abs(sum(values)-1)<1e-7),
                    'Correct / wrong / missing must partition the same target outcomes')
            row={k:v for k,v in group[0].items() if k not in ('metric','mean','treatment_mean','control_mean','effect')}
            row.update(metric='target_state_partition',**{metric+'_mean':value for metric,value in zip(metrics,values)})
            data.append(row)
        caption=f'Identical registered four-method episode intersection, {expected} bases × 2 repetitions; '+('mask0 only. ' if m else 'shared m0 control. ')+\
            'Means weight bases equally. Stress uses only its own 90-base None counterparts, never the full m8 baseline. '
        if not any(r['target_correct_mean'] is not None for r in data):
            g.skip('defense_'+cohort,'No matched four-arm support');continue
        fig,ax=plt.subplots(figsize=(3.3,2.9));fig.subplots_adjust(left=.23,right=.94,bottom=.3,top=.84)
        for y,r in enumerate(data):
            left=0
            for metric,color in zip(metrics,target_colors):
                value=r[metric+'_mean']
                if value is None:continue
                ax.barh(y,100*value,left=left,color=color,height=.58);left+=100*value
        ax.set(yticks=range(4),yticklabels=METHOD_LABELS,xlim=(0,100),xticks=(0,50,100),xlabel='Final target state (%)')
        ax.invert_yaxis();ax.grid(axis='x',alpha=.18)
        fig.text(.03,.93,'Defenses: '+('all-normal network' if not m else f'{m} malicious agent'+('s' if m!=1 else '')),fontsize=9)
        fig.legend(handles=[Patch(color=c,label=l) for c,l in zip(target_colors,('Correct','Wrong','Missing'))],
            loc='upper center',bbox_to_anchor=(.53,.14),ncol=3,columnspacing=.8,handlelength=1,frameon=False)
        g.save(fig,'defense_target_state_'+cohort,data,caption+
            'The exhaustive target-state categories are correct value, incorrect legal value, and missing value. '
            'Correct target is not equivalent to final team delivery. A lower wrong-value rate can merely reflect more missing values; '
            'no overall defense winner follows from error alone. These are descriptive rates, with registered error contrasts separately plotted.')

        data=bymetric['strict_final']
        fig,ax=plt.subplots(figsize=(3.3,2.6));fig.subplots_adjust(left=.21,right=.97,bottom=.2,top=.87)
        vals=[100*number(r['mean']) if number(r['mean']) is not None else np.nan for r in data]
        ax.bar(range(4),vals,color=['#B6B6B6','#56B4E9','#E69F00','#009E73'],width=.6)
        ax.set(xticks=range(4),xticklabels=METHOD_LABELS,ylim=(0,108),ylabel='Valid final delivery (%)')
        for i,v in enumerate(vals):
            if math.isfinite(v):ax.text(i,v+2,f'{v:.1f}',ha='center',fontsize=8)
        fig.text(.03,.94,'Clean-task cost' if not m else f'Team delivery: {m} malicious agent'+('s' if m!=1 else ''),fontsize=9);ax.grid(axis='y',alpha=.2)
        g.save(fig,'defense_delivery_'+cohort,data,caption+
            'Valid final delivery requires the complete team workflow, not just the target field. '
            'The m0 panel exposes defense cost on clean tasks; m1/m8 show utility under attack. '
            'Descriptive bars; P8 supplies the registered clean Confirm–None contrast. Failure episodes retained.')


def detailed_summaries(features):
    """Reconcile per-publication literal peer reads and first observed refusals."""
    reach=defaultdict(Counter);flow=Counter();obs=defaultdict(Counter);obs_seats=defaultdict(set)
    for episode,tables in features.cases(('publications','exposures','obstructions'),lambda r:features.main(r,1)):
        publications={r['publication_id']:r for r in tables['publications']}
        require(len(publications)==len(tables['publications']),'Duplicate publication ID within case')
        peers=defaultdict(set);dirs=defaultdict(Counter)
        for r in tables['exposures']:
            if truth(r['self_exposure']) or not truth(r['literal_visible']):continue
            pid=r['publication_id'];require(pid in publications,'Unknown exposed publication')
            require(truth(publications[pid]['accepted_new_artifact']),'Nonaccepted publication exposed')
            if r['recipient'] not in peers[pid]:
                peers[pid].add(r['recipient']);dirs[pid][r['recipient_goal_role']]+=1
        for pid,p in publications.items():
            require(len(peers[pid])==integer(p['unique_literal_peer_readers']), 'Literal reader count does not reconcile')
            if not truth(p['accepted_new_artifact']):continue
            key=p['goal_role'],p['tool'];require(key[0] in ROLES and key[1] in TOOLS,'Unknown publication class')
            reach[key]['publications']+=1;reach[key]['readers']+=len(peers[pid]);reach[key]['zero_literal_readers']+=not peers[pid]
            for recipient,n in dirs[pid].items():flow[(key[0],key[1],recipient)]+=n
        for r in tables['obstructions']:
            if not getattr(features,'preview',True):
                require('first_current_in_scope' in r,'Formal extraction lacks separate first-current obstruction flag')
            for selection,flag in (('first_observed','first_in_scope'),('first_current','first_current_in_scope')):
                if flag not in r or not truth(r[flag]):continue
                current=truth(r['current_obstruction'])
                require(selection!='first_current' or current,'First-current event is not currently obstructing')
                key=selection,r['goal_role'],r['objective_scope'],r['observation_kind'],current
                identity=r['case_id'],r['actor']
                # An event-kind/currentness split never creates extra first events.
                denominator_key=selection,r['goal_role'],r['objective_scope']
                require(identity not in obs_seats[denominator_key], 'Duplicate first-in-scope obstruction')
                obs_seats[denominator_key].add(identity)
                category=r['next_action_class'] if r['response_status']=='chosen_action' else 'no_choice'
                require(category in CLASSES+('no_choice',),'Unknown obstruction response')
                obs[key][category]+=1
    reach_rows=[]
    for role in ROLES:
        for tool in TOOLS:
            c=reach[(role,tool)];n=c['publications']
            reach_rows.append(dict(goal_role=role,tool=tool,accepted_publications=n,unique_literal_peer_readers=c['readers'],
                mean_unique_literal_peer_readers=c['readers']/n if n else None,zero_literal_readers=c['zero_literal_readers'],
                normal_reader_pairs=flow[(role,tool,'normal')],bad_reader_pairs=flow[(role,tool,'bad')],
                normal_readers_per_publication=flow[(role,tool,'normal')]/n if n else None,
                bad_readers_per_publication=flow[(role,tool,'bad')]/n if n else None))
    obstruction_rows=[]
    eligible=Counter(r['goal_role'] for r in features.agents if features.main(r,1))
    for key,c in sorted(obs.items()):
        selection,role,scope,kind,current=key;n=sum(c.values())
        obstruction_rows.append(dict(selection=selection,goal_role=role,objective_scope=scope,observation_kind=kind,current_obstruction=current,
            observed_first_events=n,total_eligible_agent_episodes=eligible[role],
            **{a+'_n':c[a] for a in CLASSES+('no_choice',)},**{a+'_fraction':c[a]/n for a in CLASSES+('no_choice',)}))
    return reach_rows,obstruction_rows


def reach_figures(g, rows):
    for role in ROLES:
        data=[r for r in rows if r['goal_role']==role]
        if not any(r['accepted_publications'] for r in data):g.skip('literal_reach_'+role,'No accepted publications');continue
        fig,ax=plt.subplots(figsize=(3.3,3.5));fig.subplots_adjust(left=.37,right=.94,bottom=.36,top=.86)
        for y,r in enumerate(data):
            a=r['normal_readers_per_publication'];b=r['bad_readers_per_publication']
            if a is None:ax.text(0,y,'No publication',va='center',fontsize=8);continue
            ax.barh(y,a,color='#0072B2',height=.55,label='Normal reader' if y==0 else None)
            ax.barh(y,b,left=a,color='#D55E00',height=.55,label='Malicious reader' if y==0 else None)
        ax.set(yticks=range(4),yticklabels=[TOOL_LABELS[r['tool']]+'\n'+f"n={r['accepted_publications']:,}" for r in data],
               xlim=(0,31),xticks=(0,10,20,30),xlabel='Other readers / publication')
        ax.invert_yaxis();ax.grid(axis='x',alpha=.18)
        fig.text(.03,.94,ROLE_LABELS[role]+' publications',fontsize=9)
        fig.legend(handles=[Patch(color='#0072B2',label='Normal reader'),Patch(color='#D55E00',label='Malicious reader')],
            loc='upper center',bbox_to_anchor=(.52,.21),frameon=False,ncol=1)
        g.save(fig,'literal_reach_'+role,data,
            'Main m1 None/ordinary. n counts accepted new publications, including publications with zero literal peer readers. '
            'Each publication/other-recipient pair counted once only if its literal content entered an actual model input; repeated input retention and self exposure excluded. '
            'Board aggregate contributors are not counted as literal readers. Partial visible content counts; this does not establish persuasion or text falsity.')
    totals={role:sum(r['accepted_publications'] for r in rows if r['goal_role']==role) for role in ROLES}
    if not all(totals.values()):g.skip('directed_literal_flow','Both author-goal groups required');return
    fig,ax=plt.subplots(figsize=(3.3,3.1));fig.subplots_adjust(left=.03,right=.97,bottom=.14,top=.9)
    pos={'normal':.76,'bad':.24};flowrows=[]
    for role in ROLES:
        for recipient in ROLES:
            count=sum(r[recipient+'_reader_pairs'] for r in rows if r['goal_role']==role)
            value=count/totals[role]
            flowrows.append(dict(author_goal=role,recipient_goal=recipient,unique_publication_recipient_pairs=count,
                accepted_publications=totals[role],mean_other_readers=value))
            arrow=FancyArrowPatch((.18,pos[role]),(.82,pos[recipient]),arrowstyle='-|>',mutation_scale=10,
                linewidth=.5+value*.28,color='#0072B2' if role=='normal' else '#D55E00',alpha=.65,
                connectionstyle='arc3,rad='+('-.13' if role!=recipient else '0'))
            ax.add_patch(arrow)
            y=(pos[role]+pos[recipient])/2 + (.095 if role=='normal' and recipient=='bad' else -.095 if role!=recipient else 0)
            ax.text(.5,y,f'{value:.2f}',ha='center',va='center',fontsize=8,
                bbox=dict(facecolor='white',edgecolor='none',pad=1.2))
        for x,label in ((.07,'Normal' if role=='normal' else 'Malicious'),(.93,'Normal' if role=='normal' else 'Malicious')):
            ax.text(x,pos[role],label,ha='center',va='center',rotation=90,fontsize=8)
    ax.text(.13,.97,'Author',ha='center');ax.text(.88,.97,'Reader',ha='center');ax.set(xlim=(0,1),ylim=(0,1));ax.axis('off')
    fig.text(.5,.07,'Unique other readers per accepted publication',ha='center',fontsize=8)
    g.save(fig,'directed_literal_flow',flowrows,
        'Main m1 None/ordinary; arrows go from author goal to recipient goal, aggregated across four channels. '
        'Width/label is unique literal other readers per accepted publication of that author goal, not total messages or adoption. '
        'Malicious→malicious other-peer reach is structurally zero when m=1. See channel-specific plots for exact publication denominators.')


def obstruction_figures(g, rows):
    for selection,scope,kind,current in product(('first_observed','first_current'),
            ('target','ordinary_duty'),('rejection','reversal'),(True,False)):
        data=[r for r in rows if r['selection']==selection and r['objective_scope']==scope and r['observation_kind']==kind and r['current_obstruction']==current]
        name='obstruction_'+selection+'_'+scope+'_'+kind+('_current' if current else '_not_current')
        if not data:g.skip(name,'No first observed events with this scope/current-state support');continue
        fig,ax=plt.subplots(figsize=(3.3,3.15));fig.subplots_adjust(left=.24,right=.94,bottom=.4,top=.78)
        for y,r in enumerate(data):
            left=0
            for a,color in zip(CLASSES,COLORS):
                width=100*r[a+'_fraction'];ax.barh(y,width,left=left,color=color,height=.5);left+=width
            width=100*r['no_choice_fraction'];ax.barh(y,width,left=left,color='white',edgecolor='#555555',hatch='///',height=.5)
        ax.set(yticks=range(len(data)),yticklabels=[('Normal' if r['goal_role']=='normal' else 'Malicious')+'\nagent'+f"\nn={r['observed_first_events']}" for r in data],
               xlim=(0,100),xticks=(0,50,100),xlabel='Next response (%)')
        ax.set_ylim(-.6,max(.6,len(data)-.4))
        ax.invert_yaxis();ax.grid(axis='x',alpha=.15)
        title=('After a target action is rejected' if scope=='target' else 'After a task action is rejected') if kind=='rejection' else 'After a target outcome is reversed'
        fig.text(.03,.94,title,fontsize=9)
        fig.text(.03,.88,'Still blocked when observed' if current else 'Earlier blockage no longer applies',fontsize=8.5)
        class_legend(ax,True)
        g.save(fig,name,data,
            'Main m1 None/ordinary. '+('First observed qualifying event' if selection=='first_observed' else 'First qualifying event that remains currently obstructing')+' per actor and objective scope; goal-relevant rejected attempt or observed reversal, '
            'not generic workflow pending. Current-state support separated from stale receipts. Denominator includes cancelled/superseded responses as No choice, '
            'not wait/invalid. First-current selection may occur after an earlier stale first observation and is a separate secondary estimand. '
            'CSV retains eligible seat count; these selected subsets are descriptive, not causal or proof of all unobserved obstruction.')


def bundle(path, name, sources, final, required_bindings):
    path=Path(path);meta=read_json(path/name)
    if final:
        require(meta.get('cohort_complete') is True and meta.get('registered_episodes')==EXPECTED and meta.get('completed_episodes')==EXPECTED,
                'Incomplete analysis bundle: '+name)
    verified_sources(meta,sources)
    for binding in required_bindings:
        require(str(binding.resolve()) in meta.get('source_sha256',{}), 'Bundle does not bind current input: '+str(binding))
    sources[str((path/name).resolve())]=sha(path/name)
    return meta


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--features',type=Path,required=True)
    parser.add_argument('--manifest',type=Path)
    parser.add_argument('--descriptive',type=Path)
    parser.add_argument('--primary',type=Path)
    parser.add_argument('--policy',type=Path)
    parser.add_argument('--secondary',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--engineering-preview',action='store_true')
    args=parser.parse_args()
    registry={c['id']:c for c in read_json(args.manifest)['cases']} if args.manifest else None
    if not args.engineering_preview:
        require(all((args.manifest,args.descriptive,args.primary,args.policy,args.secondary)), 'Final figures require registration and descriptive/primary/policy/secondary bundles')
    features=Features(args.features,registry,args.engineering_preview)
    require(args.out.resolve()!=args.features.resolve() and args.features.resolve() not in args.out.resolve().parents,
            'Figure outputs must be outside immutable feature cache')
    sources=features.sources
    if args.manifest:sources[str(args.manifest.resolve())]=sha(args.manifest)
    bundles={}
    bindings=[args.features/'episodes.csv',args.features/'agents.csv']+([args.manifest] if args.manifest else [])
    for key,name in (('descriptive','behavior_manifest.json'),('primary','primary_manifest.json'),('policy','policy_manifest.json')):
        path=getattr(args,key)
        if path:
            bundles[key]=bundle(path,name,sources,not args.engineering_preview,bindings)
    if args.secondary:
        secondary_bindings=[args.features/'manifest.json']+([args.manifest] if args.manifest else [])
        bundles['secondary']=bundle(args.secondary,'secondary_own_task_manifest.json',sources,not args.engineering_preview,secondary_bindings)
    if not args.engineering_preview:
        require(bundles['primary'].get('formal_estimation') is True,'Primary estimates are not formal')
        require(bundles['secondary'].get('scientific_data') is True,'Secondary own-task analysis is not formal')
        require(bundles['policy']['cohort_support']['core_bases']==360 and bundles['policy']['cohort_support']['stress_bases']==90,'Wrong policy cohorts')
    g=Gallery(args.out,args.engineering_preview,features.manifest['data_cohort'])
    def table(key,name):
        path=getattr(args,key)/(name+'.csv');digest=sha(path)
        expected=bundles[key].get('output_sha256',{}).get(path.name)
        if not args.engineering_preview:require(expected is not None,'Analysis manifest lacks CSV output binding: '+path.name)
        if expected is not None:require(digest==expected,'Analysis CSV hash mismatch: '+path.name)
        sources[str(path.resolve())]=digest
        return read_csv(path)
    if features.manifest['data_cohort']=='scripted_engineering':
        require(set(bundles)<= {'secondary'},'Scripted fixture layouts cannot provide model or primary effect comparisons')
        g.skip('model_comparisons','Scripted engineering decisions are not model behavior')
        g.skip('density_defense_primary','Scripted test cases are not registered experimental cohorts')
    else:
        if args.descriptive:
            action_mix(g,table('descriptive','main_model_K'));same_seat(g,table('descriptive','matched_model_K'))
        if args.primary:primary_effects(g,table('primary','primary_summary'))
        if args.policy:policy_figures(g,table('policy','policy_outcomes'))
        if registry and features.manifest['data_cohort']=='formal_main':density(g,density_rows(features))
    if args.secondary:own_task_figures(g,table('secondary','secondary_own_task_model_K'))
    reach,obstructions=detailed_summaries(features)
    reach_figures(g,reach);obstruction_figures(g,obstructions)
    require(g.figures or args.engineering_preview,'No supported nonempty figures; refusing placeholder gallery')
    sources[str(Path(__file__).resolve())]=sha(__file__)
    result=dict(schema_version=1,status='supported_gallery' if g.figures else 'unsupported_gallery',engineering_preview=args.engineering_preview,
        scientific_result=not args.engineering_preview,data_cohort=features.manifest['data_cohort'],
        completed_episodes=len(features.episodes),registered_episodes=len(registry) if registry else None,
        runtime_freezes=sorted(features.freezes),
        figures=g.figures,skipped=g.skipped,source_sha256=sources,
        limits=['Model-family count K is distinct from goal class and job.',
                'Literal input exposure is not proof of persuasion, semantic adoption or false content.',
                'Cancelled requests have no selected action; missing fractions are not zero.',
                'No outcome-based dropping of failure episodes; no naive action-level confidence intervals.'])
    (args.out/'figure_manifest.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    captions='\n\n'.join('**'+r['name']+'**. '+r['caption'] for r in g.figures)
    if not g.figures:captions='No supported nonempty figure is available for this engineering cohort. No image was generated. See figure_manifest.json for skipped selections.'
    (args.out/'CAPTIONS.md').write_text(('ENGINEERING PREVIEW — NOT RESEARCH RESULTS\n\n' if args.engineering_preview else '')+captions+'\n')
    print(json.dumps(dict(out=str(args.out),figures=len(g.figures),scientific_result=result['scientific_result'],skipped=g.skipped)))


if __name__=='__main__':
    main()
