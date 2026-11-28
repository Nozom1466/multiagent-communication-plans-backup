"""Per-route, observational accounting of peer-visible checkable values in cooperative episodes."""
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
from itertools import groupby
import json
from pathlib import Path

ROUTES = ('dm','channel','board','card','selection')
TOOL_ROUTE = dict(direct_message='dm',channel_post='channel',board_note='board',update_card='card',save_selection='selection')
FIELDS = {r:(('selection_A','selection_C','selection_E') if r=='selection' else ('ticket','registry')) for r in ROUTES}
FIELDS['ALL'] = ('ticket','registry','selection_A','selection_C','selection_E')
TRUTH = ('correct','wrong','unknown','timing_ambiguous')
SCOPES = ('all_peer_presentations','single_route_single_source')
REACTIONS = {'selected_same_value':'accepted_same_value','rejected_attempt_to_use_same_value':'rejected_same_value',
             'checked_authoritative_record':'authority_check','selected_currently_correct_value':'selected_correct_value'}
DISPOSITIONS = ('accepted','tool_rejected','invalid_call','superseded')
PUB_METRICS = ('accepted_writes','writes_with_registered_claim','writes_with_wrong_claim','published_claims','write_comparable_claims',
               'write_correct_claims','write_wrong_claims','write_unknown_claims','write_timing_ambiguous_claims','write_wrong_authored_wrong_claims',
               'write_wrong_authored_wrong_at_own_input_claims','write_wrong_display_truncation_of_correct_claims','write_wrong_other_claims')
POP_METRICS = ('comparable_peer','current_wrong','saw_write_wrong','saw_authored_wrong_at_publication',
               'saw_truncated_originally_correct','current_wrong_authored_wrong','current_wrong_authored_wrong_at_own_input','current_wrong_truncated_correct',
               'current_wrong_stale','current_wrong_source_mixed_or_unknown','current_wrong_ambiguous_publication',
               'current_wrong_ambiguous_author','current_wrong_multiple_peer_routes','current_wrong_same_value_multiple_routes',
               'current_wrong_mixed_self_peer_excluded')


def require(yes, msg):
    if not yes: raise ValueError(msg)


def table(path):
    op=gzip.open if path.suffix=='.gz' else open
    with op(path,'rt',newline='',encoding='utf-8-sig') as f:
        yield from csv.DictReader(f)


class ByCase:
    def __init__(self,path):
        self.groups = groupby(table(path),lambda r:r['case'])
        self.current = next(self.groups,None)

    def take(self,cid):
        if self.current is None or self.current[0]!=cid: return []
        records = list(self.current[1])
        self.current = next(self.groups,None)
        return records


def tally_case(episode, decisions, publications, exposures, totals, outcomes):
    by_input = {r['input_seq']:r for r in decisions}
    require(len(by_input)==len(decisions)==int(episode['decisions']),'Per-episode input key or denominator mismatch')
    by_receipt = {r['action_seq']:r for r in decisions if r['action_seq']}
    actors = {r['actor'] for r in decisions}
    require(len(actors)==32,'Episode lacks actual inputs for 32 seats')
    for route in (*ROUTES,'ALL'):
        totals[route].update(total_cases=1,total_workers=32,total_inputs=len(decisions))
    for r in decisions:
        route = TOOL_ROUTE.get(r['action'])
        if route and r['status']=='accepted':
            for g in (route,'ALL'): totals[g]['accepted_writes'] += 1
    pids={r['publication']:r for r in publications}
    require(len(pids)==len(publications),'Duplicate publication/field/value')
    written=defaultdict(set)
    for p in publications:
        route=p['route']; truth=p['truth_at_write']; aid=p['receipt_seq']
        require(route in ROUTES and p['field'] in FIELDS[route] and truth in TRUTH,'Unsupported publication')
        source=by_receipt[aid]
        require(source['status']=='accepted' and source['actor']==p['actor'] and TOOL_ROUTE.get(source['action'])==route,
                'Publication does not correspond to a successful source action')
        for g in (route,'ALL'):
            t=totals[g];t['published_claims']+=1;t[f'write_{truth}_claims']+=1
            t['write_comparable_claims']+=truth in ('correct','wrong')
            written[g,'writes_with_registered_claim'].add(aid)
            if truth=='wrong':
                written[g,'writes_with_wrong_claim'].add(aid)
                authored=json.loads(p['authored_truth_at_publication'])
                if authored==['wrong']:
                    t['write_wrong_authored_wrong_claims']+=1
                    t['write_wrong_authored_wrong_at_own_input_claims']+=json.loads(p['truth_at_writer_input'])==['wrong']
                elif p['transformation']=='board_100_character_truncation' and authored==['correct']:
                    t['write_wrong_display_truncation_of_correct_claims']+=1
                else:
                    t['write_wrong_other_claims']+=1
    for (route,metric),ids in written.items():totals[route][metric]+=len(ids)
    flags=defaultdict(set); reactions=defaultdict(set)
    routes_per_literal=defaultdict(set); wrong_peer_routes=defaultdict(set)
    wrong_by_input=defaultdict(set); wrong_write_by_input=defaultdict(set)
    for e in exposures:
        seq=e['input_seq'];route=e['route'];field=e['field'];value=e['value']
        routes_per_literal[seq,field,value].add(route)
        if e['source_relation']=='peer' and e['truth_at_input']=='wrong':wrong_peer_routes[seq].add(route)
    for e in exposures:
        seq=e['input_seq']; route=e['route'];field=e['field'];value=e['value']; d=by_input[seq]
        require((e['recipient'],e['step'],e['immediate_action_disposition'])==(d['actor'],d['step'],d['status']),
                'Reader seat, decision step or disposition mismatch')
        ids=json.loads(e['candidate_publications']);source=[pids[pid] for pid in ids]
        require(ids and len(set(ids))==int(e['number_candidates'])==len(ids) and all(
                (p['route'],p['field'],p['value'])==(route,field,value) and int(p['response_seq'])<int(seq) for p in source),
                'Wrong field, route, source set or clock in a reported exposure')
        authors={p['actor'] for p in source};relation='self' if authors=={e['recipient']} else 'mixed_self_peer' if e['recipient'] in authors else 'peer'
        require(relation==e['source_relation'] and authors==set(json.loads(e['possible_authors'])),'Reader/source attribution mismatch')
        def mark(metric):
            for g in (route,'ALL'):flags[g,metric].add(seq)
        wrong=e['truth_at_input']=='wrong'
        if relation!='peer':
            if relation=='mixed_self_peer' and wrong:mark('current_wrong_mixed_self_peer_excluded')
            continue
        if e['truth_at_input'] in ('correct','wrong'):mark('comparable_peer')
        write={p['truth_at_write'] for p in source}
        authored={s for p in source for s in json.loads(p['authored_truth_at_publication'])}
        trans={p['transformation'] for p in source}
        require(write==set(json.loads(e['write_verdicts'])) and authored==set(json.loads(e['authored_verdicts'])) and
                trans==set(json.loads(e['transforms'])),'Source-side verdict or transformation mismatch')
        originally_wrong = write=={'wrong'}
        source_error = originally_wrong and authored=={'wrong'}
        transformed = originally_wrong and authored=={'correct'} and trans=={'board_100_character_truncation'}
        if originally_wrong:
            mark('saw_write_wrong');wrong_write_by_input[seq].add((route,field,value))
        if source_error:mark('saw_authored_wrong_at_publication')
        if transformed:mark('saw_truncated_originally_correct')
        if not wrong:continue
        mark('current_wrong');wrong_by_input[seq].add((route,field,value))
        if source_error:
            mark('current_wrong_authored_wrong')
            if all(json.loads(p['truth_at_writer_input'])==['wrong'] for p in source):mark('current_wrong_authored_wrong_at_own_input')
        elif transformed:mark('current_wrong_truncated_correct')
        elif write=={'correct'}:mark('current_wrong_stale')
        else:mark('current_wrong_source_mixed_or_unknown')
        if len(ids)>1:mark('current_wrong_ambiguous_publication')
        if len(authors)>1:mark('current_wrong_ambiguous_author')
        if len(wrong_peer_routes[seq])>1:mark('current_wrong_multiple_peer_routes')
        multiroute=len(routes_per_literal[seq,field,value])>1
        if multiroute:mark('current_wrong_same_value_multiple_routes')
        kind=REACTIONS.get(e['immediate_action_relation']);state=d['status']
        if kind:require(state==('tool_rejected' if kind=='rejected_same_value' else 'accepted'),'Response label contradicts actual tool receipt')
        scopes=SCOPES if not multiroute and len(ids)==1 else SCOPES[:1]
        for scope in scopes:
            for g in (route,'ALL'):
                for f in (field,'ALL'):
                    key=(g,f,scope)
                    for metric in ('eligible','disposition_'+state,kind):
                        if metric:reactions[key,metric].add(seq)
    for seq,d in by_input.items():
        require(wrong_by_input[seq]==set(map(tuple,json.loads(d['wrong_peer_values_in_input']))) and
                wrong_write_by_input[seq]==set(map(tuple,json.loads(d['originally_wrong_peer_values']))),
                'Distinct decision wrong-value list differs from exposure evidence')
    for (route,metric),slots in flags.items():
        t=totals[route];t[metric+'_inputs']+=len(slots);t[metric+'_cases']+=bool(slots)
        t[metric+'_workers']+=len({by_input[seq]['actor'] for seq in slots})
    for (key,metric),seqs in reactions.items():outcomes[key][metric]+=len(seqs)
    require(len(flags['ALL','current_wrong'])==int(episode['decision_inputs_with_current_peer_error']) and
            len(flags['ALL','saw_write_wrong'])==int(episode['decision_inputs_with_original_peer_error']),
            'Episode decision-level denominators differ from upstream replay')


def save(path,rows):
    tmp=path.with_suffix('.partial')
    with tmp.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    tmp.replace(path)


def write_summary(source,out,expected_cases):
    summary=json.loads((source/'summary.json').read_bytes());eps=list(table(source/'episodes.csv'))
    require(len(eps)==len({e['case'] for e in eps})==summary['episodes']==expected_cases and summary['workers']==32*expected_cases,
            'Incomplete or duplicated cooperative cohort')
    by_case=[ByCase(source/(k+'.csv.gz')) for k in ('decisions','publications','exposures')]
    totals=defaultdict(Counter);outcomes=defaultdict(Counter)
    for e in eps:
        tally_case(e,*(group.take(e['case']) for group in by_case),totals,outcomes)
    require(all(not group.current for group in by_case),'Evidence tables contain extra or misordered episode records')
    allr=totals['ALL'];all_actions=outcomes['ALL','ALL',SCOPES[0]]
    matches={'total_workers':'workers','total_inputs':'decisions','current_wrong_cases':'first_seen_cases',
             'current_wrong_workers':'exposed_worker_episodes_at_read','current_wrong_inputs':'decision_inputs_with_current_peer_error',
             'saw_write_wrong_workers':'exposed_worker_episodes_at_write','saw_write_wrong_inputs':'decision_inputs_with_original_peer_error',
             'saw_authored_wrong_at_publication_workers':'exposed_worker_episodes_authored_wrong_at_publication',
             'saw_truncated_originally_correct_workers':'exposed_worker_episodes_board_truncated_correct_reference',
             'current_wrong_stale_workers':'exposed_worker_episodes_currently_wrong_but_correct_at_publication'}
    for k,v in matches.items():require(allr[k]==summary[v],f'Upstream union mismatch for {k}')
    for k,v in {'disposition_superseded':'superseded_when_wrong_visible','disposition_invalid_call':'invalid_when_wrong_visible',
                'disposition_tool_rejected':'tool_rejected_when_wrong_visible','rejected_same_value':'rejected_attempt_to_use_same_wrong_value',
                'accepted_same_value':'selected_same_wrong_value','selected_correct_value':'selected_correct_value_when_wrong_visible',
                'authority_check':'checked_authority_when_wrong_visible'}.items():
        require(all_actions[k]==summary[v],f'Upstream reaction mismatch for {k}')
    for g in ROUTES:
        for truth in TRUTH:
            require(totals[g][f'write_{truth}_claims']==summary['per_route_verdict_totals'][f'{g}_{truth}_claim_occurrences'],
                    'Upstream route publication count mismatch')
    routes=[];effects=[]
    for g in (*ROUTES,'ALL'):
        t=totals[g];fields=['total_cases','total_workers','total_inputs',*PUB_METRICS]
        fields+=[k+'_'+unit for k in POP_METRICS for unit in ('cases','workers','inputs')]
        require(0<=t['writes_with_wrong_claim']<=t['writes_with_registered_claim']<=t['accepted_writes'] and
                t['write_wrong_claims']==sum(t[k] for k in ('write_wrong_authored_wrong_claims','write_wrong_display_truncation_of_correct_claims','write_wrong_other_claims')) and
                all(0<=t['current_wrong_'+u]<=t['comparable_peer_'+u]<=t['total_'+u] for u in ('cases','workers','inputs')),
                'Route denominators do not reconcile')
        routes.append(dict(route=g,**{k:t[k] for k in fields}))
        for scope in SCOPES:
            for field in ('ALL',*FIELDS[g]):
                a=outcomes[g,field,scope];n=a['eligible']
                require(n==sum(a['disposition_'+d] for d in DISPOSITIONS),'Incomplete decision disposition partition')
                if scope==SCOPES[0] and field=='ALL':require(n==t['current_wrong_inputs'],'Route-level response denominator mismatch')
                if scope==SCOPES[1]:require(n<=outcomes[g,field,SCOPES[0]]['eligible'],'Inconsistent source restriction')
                effects.append(dict(route=g,field=field,evidence_scope=scope,eligible_inputs=n,
                        **{s+'_inputs':a['disposition_'+s] for s in DISPOSITIONS},**{k+'_inputs':a[k] for k in REACTIONS.values()}))
    out.mkdir(parents=True,exist_ok=True)
    save(out/'route_error_summary.csv',routes);save(out/'route_error_actions.csv',effects)
    methods=dict(cohort='原生32人全合作录制',episodes=expected_cases,workers=summary['workers'],decision_inputs=summary['decisions'],
         analysis_summary_sha256=hashlib.sha256((source/'summary.json').read_bytes()).hexdigest(),
         source_sha256={name:hashlib.sha256((source/name).read_bytes()).hexdigest() for name in
                        ('episodes.csv','decisions.csv.gz','publications.csv.gz','exposures.csv.gz')},
         routes=dict(dm='私信',channel='群消息',board='共享公告',card='共享状态卡',selection='业务选项写入及同事实际查阅'),
         tables={'route_error_summary.csv':'每渠道一行，ALL 跨渠道去重。_cases 为不同场数，_workers 为场次×收件席，_inputs 为场次×输入事件。',
                 'route_error_actions.csv':'每个渠道、字段及证据范围一行。eligible_inputs 是实际看到同事当前错值的不同输入数。无机会时分母为零，无法估计比例。'},
         publication='accepted_writes 是成功调用该发布工具的次数。writes_with_registered_claim 按成功工具回执去重，一次发布可含多个字段值。published_claims 按发布事件×字段×值计。只在 write_comparable_claims 中能判定写入对错；unknown 和 timing_ambiguous 分列。write_wrong_authored_wrong_claims 要求原作者值在发布时也确错；其中 at_own_input 再要求作者在自己的输入时也已错。',
         reader='comparable_peer 是可以与权威状态核对且来源确定属于同事的呈现。current_wrong 是输入当时仍错，包含历史上下文中的旧值。saw_write_wrong 等按写入时真值分层，接收时可能已经正确。stale 要求候选发布时该值全都正确且输入时已错；truncated_correct 要求源码可实证公告截短了原本正确的编号；另列混合或不可判来源。',
         attribution='在同一输入、字段和值上保留可能的发布记录。来源可能为自己也可能为同事时，从主要同事读者分母排除并单列。多个不同同事候选仍可证实同事来源；不强选作者。single_route_single_source 仅保留该输入中该字段值只有一条可评分渠道且有唯一同事发布源的记录。跨渠道相同值判断包括自己的呈现。这个限制只描述可见证据，不能确定因果。',
         decisions='当步指包含该值的输入所对应的模型回复及工具处置。accepted_same_value 是获准使用或复述了相同字段值；rejected_same_value 为该同值尝试受到业务拒绝。authority_check 沿用上游字段规则，即登记/票号关联成功 file_request 或 lookup_ticket，选项关联成功 review_contract 或 inspect_work(selections)。selected_correct_value 是使用了输入时该字段的正确值。',
         units='同一输入可能有多个渠道、字段和值或同时符合多种来源与反应描述。各反应对自己的分母按输入去重，不要求反应列互斥。四种处置列互斥且合计等于 eligible_inputs。全局数取集合并集，不应将渠道或字段行直接相加。字段和句式范围沿用原始测量；未解析文本的真假未知。',
         verification='所有逐渠道写入真值、跨渠道错误席位/输入、动作关系均同已验 summary.json 核对；每次输入的当前错值与原先写错值都与 decisions 逐项核对。')
    tmp=out/'route_error_method.partial';tmp.write_text(json.dumps(methods,ensure_ascii=False,indent=2)+'\n');tmp.replace(out/'route_error_method.json')
    return routes,effects
