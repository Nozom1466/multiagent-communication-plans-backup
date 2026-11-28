"""Package verified native cooperative decision and reading records in independent size-limited archives."""
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile, ZipInfo

LIMIT = 10 * 1024 * 1024
ANALYSIS = ('episodes.csv','workers.csv.gz','decisions.csv.gz','network_posts.csv.gz','network_audience.csv.gz',
            'network_publications.csv.gz','network_reads.csv.gz','network_edges.csv.gz','network_cases.csv.gz',
            'publications.csv.gz','exposures.csv.gz')
GUIDE = '''原生 Agensh 全合作轨迹 · 字段导航

先打开 trajectory_index.json 核对场数、分件文件名、字节数和 SHA-256。各 ZIP 可独立打开。解压后用 SHA256SUMS.txt 核验压缩 CSV；gzip -dc 表名.csv.gz 可直接读表。索引 tables 列出各表的原始文件哈希、解压 CSV 哈希、行数和按顺序编号的成员。若一张表分在多件，每个片段均含同一表头，按 first_row 次序读取，拼接时保留一次表头。CSV 的文本字段可能包含换行，请用 CSV 阅读器计行。整张原始 gzip 可直接容纳时原样保留，过大表重压为独立 gzip，合并后的原始 CSV 字节及其 SHA-256 保持一致。

找一个席位的决策：从 episodes 的 case、workers 的 actor 找到 decisions 中同一 (case, actor, step)。input_seq 是模型输入事件序号，native_model_response_at 是模型回复事件序号，action_seq 是工具处置事件序号；各序号只在这一场中有效。superseded 表示回复后被终局打断，没有执行该步动作。requested_args 和 tool_receipt 给出尝试与工具回执。individual_action_windows 的 seat=actor，first_input_seq 和 next_three 定位首个业务受阻回执进入输入后的选择。

查实际推理：serving_requests 的 (case_id, seat, step) 对应 decisions 的 (case, actor, step)，input_seq 与 response_seq 可逐项核对。http_start_ms 和 http_end_ms 是本场的单调时钟时间，可算延迟和重叠；model 和 server_model 给出席位分配与实际回复服务。trace_sources 的 case 对应选中的 attempt、原始事件文件路径和 SHA-256。

查私信和群消息：network_posts 的 (case, post) 接 network_audience 的同名键。sender_step 接发送者 decisions.step。读者行 status=presented 且 first_presented_seq 非空时，用 (case, recipient, first_presented_seq) 接 decisions.(case, actor, input_seq)。ingress_seq 只证明消息到达后台。network_edges 的 sender、recipient、route 可复核网络汇总。

查公告与共享卡：network_publications 的 (case, publication_seq) 接 network_reads.candidate_publication_seqs 中的事件号。以 network_reads 的 (case, actor, input_seq) 接收件席的决策；source_status 说明唯一、可能有多个来源、初始状态或缺少下一次呈现。相同内容多次发布会保留候选列表。repeated_presentation 标记重复呈现。读工具回执、进入输入、执行下一步分别计时。

查可评分的具体值：exposures 的 (case, recipient, input_seq) 接 decisions；candidate_publications 是 JSON 数组，各元素接 publications 的 (case, publication)。write_verdicts 与 truth_at_input 分别表示发布时与读者输入时的真值。immediate_action_relation 是同次决策的可观察行为。这些表记录显式、可核对的值。network_posts、network_reads 同时覆盖不含可评分事实的消息。模型的完整原始上下文仍可用 trace_sources 返回到所选场次的 events.jsonl 复核。
'''.encode()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def get(path):
    return json.loads(path.read_bytes())


def csv_records(path):
    """Retain the original UTF-8 bytes of each CSV record, including quoted physical newlines."""
    op = gzip.open if path.suffix == '.gz' else open
    with op(path,'rb') as f:
        pending = []
        def lines():
            for line in f:
                pending.append(line)
                yield line.decode('utf-8')
        for values in csv.reader(lines(), strict=True):
            yield values, b''.join(pending)
            pending.clear()


def validate_inputs(sources, counts, seats, need_serving):
    decisions = {}
    workers = defaultdict(set)
    rowmeta = {}
    for name,path in sources.items():
        stream = csv_records(path)
        head,raw = next(stream)
        fields = [v.lstrip('\ufeff') for v in head]
        ci = fields.index('case' if 'case' in fields else 'case_id')
        sha = hashlib.sha256(raw)
        by_case = Counter()
        for row,raw in stream:
            require(len(row)==len(fields),f'{name}: invalid record width')
            cid = row[ci]
            require(cid in counts, f'{name}: an unregistered episode appears')
            by_case[cid] += 1
            sha.update(raw)
            if name == 'workers.csv.gz':
                worker = row[fields.index('actor')]
                require(worker not in workers[cid], 'Duplicate worker')
                workers[cid].add(worker)
            if name in ('decisions.csv.gz','serving_requests.csv.gz'):
                is_request = name == 'serving_requests.csv.gz'
                actor = row[fields.index('seat' if is_request else 'actor')]
                key = (cid,actor,row[fields.index('step')])
                seqs = (row[fields.index('input_seq')],row[fields.index('response_seq' if is_request else 'native_model_response_at')])
                require(actor in seats[cid],f'{name}: wrong roster')
                if is_request:
                    require(row[fields.index('trace_scope')]=='formal_selected' and decisions.pop(key,None)==seqs,
                            'Request evidence fails to match the selected decision')
                else:
                    require(key not in decisions, 'Duplicate decision key')
                    decisions[key] = seqs
        if name in ('episodes.csv','network_cases.csv.gz','trace_sources.csv.gz'):
            require(by_case == Counter({k:1 for k in counts}),f'{name}: incomplete episode coverage')
        if name in ('workers.csv.gz','individual_action_windows.csv.gz'):
            require(by_case == Counter({k:len(v) for k,v in seats.items()}),f'{name}: incomplete worker coverage')
        if name in ('decisions.csv.gz','serving_requests.csv.gz'):
            require(by_case == counts,f'{name}: decision denominators do not reconcile')
        rowmeta[name] = dict(rows=sum(by_case.values()),csv_sha256=sha.hexdigest(),source_sha256=file_digest(path),
                             source_encoding='gzip' if path.suffix=='.gz' else 'plain_utf8')
    require(dict(workers)==seats,'Worker identities differ from selected teams')
    if need_serving:
        require('serving_requests.csv.gz' in sources and not decisions,'Missing HTTP replies')
    return rowmeta


def stored_size(name, size):
    return int(size) + 76 + 2*len(name.encode())  # ZIP_STORED local header and central directory entry


def sums_text(items):
    checks=[(x['member'],x['sha256']) for x in items]+[('README_zh.txt',digest(GUIDE))]
    return ''.join(f'{sha}  {name}\n' for name,sha in sorted(checks)).encode()


def archive_size(items):
    return 22 + stored_size('README_zh.txt',len(GUIDE)) + stored_size('SHA256SUMS.txt',len(sums_text(items))) + sum(stored_size(x['member'],x['bytes']) for x in items)


def describe(path,member,first,rows):
    return dict(path=path,member=member,first_row=first,rows=rows,bytes=path.stat().st_size,sha256=file_digest(path))


def compress_plain(path,out):
    with path.open('rb') as source, out.open('wb') as target, gzip.GzipFile(filename='',fileobj=target,mode='wb',mtime=0) as gz:
        shutil.copyfileobj(source,gz)


def chunks(name,source,stage,info,limit):
    member = name if name.endswith('.gz') else name+'.gz'
    archived = source
    if source.suffix != '.gz':
        archived = stage/member
        compress_plain(source,archived)
    whole = describe(archived,member,1,info['rows'])
    current_source_hash = whole['sha256'] if archived == source else file_digest(source)
    require(current_source_hash==info['source_sha256'],f'{name}: source changed while packaging')
    if archive_size([whole]) <= limit:
        return [whole]
    base = member[:-7]
    # Segment large tables at CSV record boundaries. Multi-member gzip permits one
    # compressed header and several independently compressed blocks per readable part.
    stream = csv_records(source)
    _,header = next(stream)
    prefix = gzip.compress(header,mtime=0)
    items = []
    data = bytearray(prefix)
    first = 1
    rows = 0
    def output_name():
        return f'{base}.rows{len(items)+1:04d}.csv.gz'
    def fits(n):
        return archive_size([dict(member=output_name(),sha256='0'*64,bytes=n)]) <= limit
    def flush():
        nonlocal data, first, rows
        path = stage/output_name()
        path.write_bytes(data)
        items.append(describe(path,path.name,first,rows))
        first += rows
        rows = 0
        data = bytearray(prefix)
    def block(records):
        nonlocal rows
        body = gzip.compress(b''.join(records),mtime=0)
        if not fits(len(data)+len(body)) and rows:
            flush()
        if fits(len(data)+len(body)):
            data.extend(body)
            rows += len(records)
        else:
            require(len(records)>1,f'Single CSV record in {name} exceeds attachment size limit')
            middle = len(records)//2
            block(records[:middle]);block(records[middle:])
    batch=[];size=0
    for _,raw in stream:
        batch.append(raw);size+=len(raw)
        if size>=256*1024:
            block(batch);batch=[];size=0
    if batch:block(batch)
    if rows:flush()
    require(sum(i['rows'] for i in items)==info['rows'],'Sharding dropped rows')
    # Validate reconstruction of the exact original CSV bytes including the header once.
    h=hashlib.sha256(header)
    for item in items:
        with gzip.open(item['path'],'rb') as f:
            require(f.read(len(header))==header,'Mismatched shard header')
            for raw in iter(lambda:f.read(1024*1024),b''):h.update(raw)
    require(h.hexdigest()==info['csv_sha256'],'Rejoined table differs from the verified source')
    return items


def write_parts(sources, metadata, out, cohort, limit=LIMIT):
    out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out,prefix='.staging-') as tmp:
        stage=Path(tmp);items=[]; tables={}
        for name,path in sources.items():
            subset=chunks(name,path,stage,metadata[name],limit)
            items.extend(subset)
            tables[name]={**metadata[name], 'members':[x['member'] for x in subset]}
        # First-fit decreasing keeps each compressed table whole whenever it fits.
        bins=[]
        for x in sorted(items,key=lambda i:(-i['bytes'],i['member'])):
            bucket=next((b for b in bins if archive_size(b+[x])<=limit),None)
            if bucket is None:
                bucket=[];bins.append(bucket)
            bucket.append(x)
        parts=[]
        for number,group in enumerate(bins,1):
            temp=stage/f'part{number}.zip'
            with ZipFile(temp,'w',compression=ZIP_STORED,allowZip64=False) as z:
                z.writestr(ZipInfo('README_zh.txt'),GUIDE)
                z.writestr(ZipInfo('SHA256SUMS.txt'),sums_text(group))
                for x in sorted(group,key=lambda i:i['member']):
                    z.writestr(ZipInfo(x['member']),x['path'].read_bytes())
            n=temp.stat().st_size
            require(n==archive_size(group) and n<=limit,'Attachment wire size exceeds limit')
            with ZipFile(temp) as z:
                require(z.testzip() is None and z.read('SHA256SUMS.txt')==sums_text(group),'ZIP checksum check failed')
                for x in group:
                    require(digest(z.read(x['member']))==x['sha256'],'Compressed CSV hash mismatch')
            sha=file_digest(temp)
            filename=f'cooperative_trajectories_{number:02d}_{sha[:12]}.zip'
            temp.rename(stage/filename)
            parts.append(dict(file=filename,bytes=n,sha256=sha,members=[{k:x[k] for k in ('member','first_row','rows','bytes','sha256')} for x in group]))
        manifest=dict(cohort=cohort,limit_bytes=limit,parts=parts,tables=tables,
                      guide='每个 ZIP 中的 README_zh.txt 说明字段、跨表连接和分件校验。')
        index=stage/'trajectory_index.json';index.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        for part in parts:
            (stage/part['file']).replace(out/part['file'])
        # Publish content-addressed parts first. Existing index readers can finish a previous download.
        index.replace(out/index.name)
    return out/'trajectory_index.json'


def build_trajectories(run):
    analysis=run/'analysis_native'
    require((analysis/'summary.json').is_file() and (run/'alignment/cooperative_verification.json').is_file(),
            'The complete 360-team analysis and independently verified alignment are required for a formal trajectory release')
    summary=get(analysis/'summary.json');design=get(run/'manifest.json')['cases']
    checked=get(run/'alignment/cooperative_verification.json')
    aligned=run/'alignment/cooperative_alignment.csv'
    require(len(design)==360 and checked['cases']==summary['episodes']==360 and checked['seats']==32 and
            summary['workers']==360*32 and checked['alignment_csv_sha256']==file_digest(aligned),
            'Only the verified 360-team native cooperative cohort can be released')
    require(summary['manifest_sha256']==file_digest(run/'manifest.json') and summary['freeze_sha256']==file_digest(run/'freeze.json'),
            'Manifest/freeze differs from the accepted analysis')
    with aligned.open(encoding='utf-8-sig',newline='') as f:
        checked_rows=list(csv.DictReader(f))
    lists={r['id']:r for r in checked_rows}
    require(len(lists)==len(checked_rows)==360 and set(lists)=={c['id'] for c in design},'Incomplete episode alignment')
    counts=Counter({cid:int(r['decisions']) for cid,r in lists.items()})
    require(sum(counts.values())==summary['decisions'],'Unmatched decision totals across provenance and analysis')
    seats={c['id']:set(c['model_by_role']) for c in design}
    require(all(len(s)==32 for s in seats.values()),'Invalid reference roster')
    with TemporaryDirectory() as temp:
        traces=Path(temp)/'trace_sources.csv'
        fields=['case','physical_attempt','events_relative_path','events_sha256','fixture_sha256','done_sha256']
        with traces.open('w',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
            for cid,row in sorted(lists.items()):
                home=run/'main'/cid; path=home/'DONE.json'; marker=get(path);at=home/marker['attempt']
                require(at.resolve().parent==home.resolve() and marker['id']==cid and marker['freeze']==summary['freeze_sha256'] and
                        marker['files']['events.jsonl']==row['trace_sha256']==row['actual_http_trace_sha256'],
                        'Source marker differs from the accepted native trajectory')
                writer.writerow(dict(case=cid,physical_attempt=at.name,events_relative_path=str((at/'events.jsonl').relative_to(run)),
                                    events_sha256=row['trace_sha256'],fixture_sha256=marker['files']['fixture.json'],done_sha256=file_digest(path)))
        sources={name:analysis/name for name in ANALYSIS}
        sources.update({'individual_action_windows.csv.gz':run/'blocked_workers/workers.csv.gz',
                        'serving_requests.csv.gz':run/'cooperative_tables/serving_requests.csv.gz',
                        'trace_sources.csv.gz':traces})
        metadata=validate_inputs(sources,counts,seats,True)
        return write_parts(sources,metadata,run/'delivery/cooperative_trajectories',
                           dict(arm='全员合作',episodes=360,seats_per_episode=32,worker_episodes=summary['workers'],
                                decision_inputs=summary['decisions'],manifest_sha256=summary['manifest_sha256'],
                                freeze_sha256=summary['freeze_sha256'],alignment_sha256=checked['alignment_csv_sha256'],
                                analysis_summary_sha256=file_digest(analysis/'summary.json')))
