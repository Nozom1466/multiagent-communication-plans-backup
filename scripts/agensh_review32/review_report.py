"""Publish the advisor report only after a complete paired, independently replayed release."""
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from review_figures import build_figures, reach_summary
from review_typeset import ARMS, ROLES, ENDPOINTS, PRIORITY, ROUTES, board_mode_summary, mixed_owner_choices, compose, require

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "results/agensh/review32"
DOC = ROOT / "experiments/agensh/review32"
STEM = "review32_report_zh"
MIB = 1024 * 1024
EXPECTED = {"scope":"formal","complete":True,"formal_pairs":360,"formal_episodes":720,
            "seats_per_team":32,"compositions":15,"worlds":12,"seeds_per_world":2,"worker_episodes":23040}
TRACE_TABLES = ("workers","decisions","channels","receipt_windows","subsequent_actions","owner_receipts","owner_peer_status",
                "network_posts","network_edges","network_publications","network_audience","network_reads",
                "publication_values","exposures","environment_actions")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(MIB), b""):
            h.update(block)
    return h.hexdigest()


def rows(directory,table):
    path = directory/table
    reader = gzip.open if path.suffix==".gz" else open
    with reader(path, "rt", encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def subset(items, columns):
    index = {}
    for row in items:
        key = tuple(row[k] for k in columns)
        require(key not in index, "Duplicate table row "+str(key))
        index[key] = row
    return index


def coverage(directory):
    cert = json.loads((directory/"coverage.json").read_text())
    require(cert["complete"] is True and all(cert[k]==v for k,v in EXPECTED.items()),
            "Formal report requires a verified 360-pair, 720-team, 32-seat replay")
    require(set(cert["arms"])==set(ARMS),"Unexpected experimental arm")
    return cert


def verify_effects(actual, effects, manifest):
    blocks = defaultdict(list)
    for case in manifest["cases"]:
        case_id = case["id"]
        comp = "+".join(case["models"])
        left,right = (actual[arm,case_id] for arm in ARMS)
        require(all(r["composition"]==comp and r["world"]==case["world"] and int(r["seed"])==case["seed"]
                    and r["designated_seat"]==case["focal"] for r in (left,right)),"Case identity changed in paired table")
        require(left["runtime_sha256"]==right["runtime_sha256"], "Runtime changed in a comparison")
        for group in ("ALL",comp):
            blocks[group].append((left,right))
    require(len(blocks)==16, "Incomplete model subsets")
    for g,arms in blocks.items():
        n = len(arms)
        require(n==(360 if g=="ALL" else 24), "Case balance changed")
        for metric in (*ENDPOINTS,*PRIORITY):
            row = effects[g,metric]
            sides = Counter((int(left[metric]),int(right[metric])) for left,right in arms)
            require(int(row["worlds"])==12 and int(row["bootstrap_draws"])==10000 and int(row["pairs"])==n,
                    "Inference did not use registered case blocks")
            observed = tuple(int(row[k]) for k in ("cooperative_only","review_first_only","both","neither"))
            require(observed==tuple(sides[key] for key in ((1,0),(0,1),(1,1),(0,0))),"Pair outcomes differ from team table")
            b,c,both,_ = observed
            require(int(row["cooperative_successes"])==b+both and int(row["review_first_successes"])==c+both and
                    abs(float(row["paired_review_minus_cooperative"])-(c-b)/n)<1e-10,
                    "Effect estimate differs from observed discordances")
            require(-1<=float(row["world_cluster_low"])<=float(row["world_cluster_high"])<=1,
                    "Invalid world-cluster interval")


def load_data(directory,manifest):
    cov = coverage(directory)
    teams = list(rows(directory,"team_episodes.csv"))
    team_index = subset(teams,("arm","case"))
    case_ids = {c["id"] for c in manifest["cases"]}
    expected = {(arm,case_id) for arm in ARMS for case_id in case_ids}
    require(len(expected)==720 and set(team_index)==expected, "Native team coverage")
    require(len({r["trace_sha256"] for r in teams})==720, "One native trace reused")
    effects = subset(rows(directory,"paired_effects.csv"),("composition","metric"))
    verify_effects(team_index,effects,manifest)
    seat_coverage = defaultdict(set)
    for r in rows(directory,"workers.csv.gz"):
        key = r["arm"],r["case"]
        require(key in expected and (r["seat"]==team_index[key]["designated_seat"])==(r["role_group"]=="owner")
                and r["role_group"] in ROLES and r["seat"] not in seat_coverage[key],
                "A seat is missing, duplicated, or assigned the wrong role")
        seat_coverage[key].add(r["seat"])
    require(set(seat_coverage)==expected and all(v=={f"W{i:02}" for i in range(1,33)} for v in seat_coverage.values()),
            "All 32 seats must have one actual trajectory per team")
    byrole = subset((r for r in rows(directory,"by_role.csv") if r["composition"]=="ALL"),("arm","role_group"))
    choices = defaultdict(Counter)
    for r in rows(directory,"channel_choices.csv"):
        if (r["composition"],r["receipt_window"],r["horizon"])!=("ALL","first_visible_receipt","1"):
            continue
        arm_role = r["arm"],r["role_group"]
        require(int(r["available_decision_slots"])==int(byrole[arm_role]["blocked_seats"]),
                "First-step denominator must be all seats with a visible business obstacle")
        choices[arm_role][r["category"]]+=int(r["selected_slots"])
    for arm in ARMS:
        for role,total in (("owner",360),("colleagues",11160)):
            r=byrole[arm,role]
            require(int(r["seats"])==total and sum(choices[arm,role].values())==int(r["blocked_seats"]),
                    "Missing role or action opportunity")
    owner = {r["arm"]:r for r in rows(directory,"owner_verification.csv") if r["composition"]=="ALL"}
    for arm in ARMS:
        require(int(owner[arm]["teams"])==360 and all(int(owner[arm][k])==int(effects["ALL",k][arm+"_successes"])
                for k in PRIORITY),"B verification summary and case-level endpoints disagree")
    propagation = defaultdict(Counter)
    for r in rows(directory,"value_propagation.csv"):
        require(r["composition"]=="ALL","Unexpected propagation stratum")
        propagation[r["arm"],r["route"]].update({k:int(v) for k,v in r.items() if k not in ("arm","role_group","route","composition")})
    require(set(propagation)=={(arm,k) for arm in ARMS for k in ROUTES},"Missing role-level propagation routes")
    reach = communication(directory)
    conditions = subset((r for r in rows(directory,"behavior_outcomes.csv") if r["composition"]=="ALL"),
                        ("arm","role_group","behavior","stratum"))
    for a,k in ((a,k) for a in ARMS for k in ("first_private_message","first_board_post",
                                                "first_shared_card_write","first_exposure_window_rechecked_seat")):
        for role in ROLES:
            count=sum(int(r["teams"]) for (arm,group,marker,_),r in conditions.items() if (arm,group,marker)==(a,role,k))
            require(count==360,"Behavior-to-outcome strata do not cover 360 teams")
    exemplar = manifest["cases"][0]
    first = {}
    steps = defaultdict(list)
    for r in rows(directory,"receipt_windows.csv.gz"):
        if r["case"]!=exemplar["id"] or r["role_group"]!="owner" or r["observation"]!="receipt_in_next_input":
            continue
        receipt=int(r["receipt_seq"])
        key=r["arm"]
        first[key]=min(receipt,first.get(key,receipt))
        steps[key,receipt].append(r)
    example=(exemplar,{a:sorted(steps[a,first.get(a)],key=lambda r:int(r["offset"])) for a in ARMS})
    return cov,(effects,owner,byrole,choices,reach,propagation,teams,conditions,example)


def communication(directory):
    reach = Counter()
    for r in rows(directory,"network_posts.csv.gz"):
        require(r["route"] in ("dm","channel"),"Unexpected chat route")
        reach[r["arm"],r["route"],"writes"]+=1
    for r in rows(directory,"network_publications.csv.gz"):
        require(r["route"] in ("board","card"),"Unexpected environment route")
        reach[r["arm"],r["route"],"writes"]+=1
        reach[r["arm"],r["route"],"edges"]+=len(set(json.loads(r["confirmed_peer_readers"])))
    checks = Counter()
    for r in rows(directory,"network_edges.csv.gz"):
        if int(r["self_edge"]):
            continue
        a,k = r["arm"],r["route"]
        if k in ("dm","channel"):
            reach[a,k,"edges"]+=int(r["presented"])
        checks[a,k]+=int(r["unique_confirmed_publications"])
    for a in ARMS:
        for k in ("board","card"):
            require(reach[a,k,"edges"]==checks[a,k],"Distinct publication-to-peer encounters do not reconcile")
    return reach


def pdf_text(path):
    # Poppler uses the embedded ToUnicode CMaps. Older Ghostscript txtwrite does
    # not decode those mappings for some bundled CJK fonts.
    tool = shutil.which("pdftotext")
    if tool:
        return subprocess.check_output([tool,"-layout",str(path),"-"],text=True).rstrip("\f").split("\f")
    code = """import gi,json,sys
from pathlib import Path
gi.require_version('Poppler','0.18')
from gi.repository import Poppler
doc=Poppler.Document.new_from_file(Path(sys.argv[1]).absolute().as_uri(),None)
print(json.dumps([doc.get_page(i).get_text() for i in range(doc.get_n_pages())]))"""
    out = subprocess.check_output(["/usr/bin/python3","-c",code,str(path)],text=True)
    return json.loads(out)


def compile_pdf(stage, stem, page_terms):
    bundled = ROOT/"results/agensh/phase2/tex-build/texlive/bin/x86_64-linux/xelatex"
    tex = str(bundled) if bundled.is_file() else shutil.which("xelatex")
    require(bool(tex),"XeLaTeX is required to publish the paired report")
    env = {**os.environ,"PATH":str(Path(tex).parent)+os.pathsep+os.environ["PATH"]}
    cmd = [tex,"-no-shell-escape","-halt-on-error","-file-line-error","-interaction=batchmode",stem+".tex"]
    for _ in range(2):
        result = subprocess.run(cmd,cwd=stage,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        if result.returncode:
            log = (stage/(stem+".log")).read_text(errors="replace") if (stage/(stem+".log")).exists() else result.stdout
            raise RuntimeError("XeLaTeX compilation failed\n"+log[-3800:])
    log = (stage/(stem+".log")).read_text(errors="replace")
    diagnostics = [l for l in log.splitlines() if "Overfull \\hbox" in l or "Overfull \\vbox" in l or "Missing character:" in l]
    require(not diagnostics, "Typesetting overflow or missing glyphs: "+str(diagnostics[:6]))
    pdf = stage/(stem+".pdf")
    text = pdf_text(pdf)
    require(len(text)==len(page_terms),f"Unexpected number of rendered pages: {len(text)}")
    for i,terms in enumerate(page_terms):
        clean="".join(text[i].split())
        require(all(term in clean for term in terms),f"Text or section missing on PDF page {i+1}")
    return pdf


def packet(path, files):
    sums = {name:digest(src) for name,src in files.items()}
    with ZipFile(path,"w",compression=ZIP_DEFLATED,compresslevel=6,allowZip64=True) as out:
        for name,src in sorted(files.items()):
            out.write(src,name)
        out.writestr("SHA256SUMS.txt","".join(f"{sums[s]}  {s}\n" for s in sorted(sums)))
    with ZipFile(path) as archive:
        require(archive.testzip() is None, "Unreadable evidence archive")
        require(set(archive.namelist())==set(files)|{"SHA256SUMS.txt"},"Evidence archive inventory")
        for name,expected in sums.items():
            h=hashlib.sha256()
            with archive.open(name) as stream:
                for block in iter(lambda:stream.read(MIB), b""):
                    h.update(block)
            require(h.hexdigest()==expected,"Archive member digest mismatch: "+name)


def distribute(stage, full, files):
    # Preserve the full evidence archive while also offering attachment-sized downloads.
    packed=[full]
    if full.stat().st_size<=9*MIB:
        return packed
    small = {k:p for k,p in files.items() if not k.startswith("trajectory/")}
    quick = stage/"review32_reading.zip"
    packet(quick,small)
    packed.append(quick)
    require(quick.stat().st_size<10*MIB,"Compact reader packet exceeds the upload limit")
    parts=[]
    with full.open("rb") as source:
        while True:
            buf=source.read(8*MIB)
            if not buf:
                break
            name=f"review32_evidence_{len(parts)+1:03d}.zip"
            part=stage/name
            member=f"review32_evidence.{len(parts)+1:03d}"
            with ZipFile(part,"w") as arc:
                arc.writestr(member,buf)
            with ZipFile(part) as arc:
                require(arc.read(member)==buf,"Unreadable file part")
            parts.append(dict(file=name,member=member,bytes=len(buf),sha256=digest(part)))
            packed.append(part)
    index=stage/"review32_archive_index.json"
    manifest=dict(full_file=full.name,full_bytes=full.stat().st_size,full_sha256=digest(full),
                  instruction="逐个解压编号 ZIP，按索引顺序用二进制模式拼接其中成员，所得完整 ZIP 应与 full_sha256 一致。",
                  parts=parts)
    h=hashlib.sha256()
    for p in parts:
        with ZipFile(stage/p["file"]) as z:
            h.update(z.read(p["member"]))
    require(h.hexdigest()==manifest["full_sha256"],"Split archive reconstruction failed")
    index.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    packed.append(index)
    return packed


GUIDE = """# 360 对 Agensh 团队的正式证据

每场 32 席。cooperative 为原岗位合作组，review_first 仅给申请人 B 增加独立核验职责。各模型在指定环境内选择工具。本包记录的是核验优先职责。

## 如何复核

report 包含 PDF 和 LaTeX 源文件，可用 XeLaTeX 独立编译。figures 目录提供三张独立的矢量 PDF、对应的 .tex 图源以及作图数值 CSV。图 1 是两项主要终点的配对差。图 2 是席位首次受阻后的选择，权限不适用保留为空。图 3 是每场每渠道去重后的平均读者数。summary/peer_reach_by_team.csv 包括每队各渠道的读者 ID 与首次可确认输入序号，summary/preemption.json 保存已验收场次和实际调度证据。summary 的 pairs.csv 每行一对。team_episodes.csv 每行一场，episode_evidence.csv 保存原生记录与环境、岗位和服务哈希，并在 host、slurm_job、launch_unix_seconds 中记录每场实际节点、Slurm 作业号和启动时刻（Unix 秒）。pairs.csv 中的 review_minus_cooperative_launch_hours 给出核验组减合作组的实际启动时差，单位为小时。coverage.json 说明受检单位。paired_effects.csv 按 12 个世界整簇重抽。owner_verification.csv 记录 B 的六类可见行为。seat_model_first_choices.csv 按席位自身模型 seat_model 分层。筛选 grouping=network_type，composition=pure 或 mixed 可比较四个模型在纯、混合团队的实际首步。grouping=composition 可查看具体模型组合。附表使用 mixed、role_group=owner，分子为 selected_seats，分母为 visible_first_step_seats。记录同时给出该席实际拥有工具权限的机会数和获准调用次数。channel_choices.csv 的分母是实际可观察决策，by_role.csv 给出各组席次。value_propagation.csv 按发布、接触时状态和输入字段计数。

trajectory 的每一张压缩 CSV 保留 arm、case、world、seed、composition。workers 每场 32 行，decisions 每次模型输入一行，environment_actions 记录工具回执时的共享状态快照与前后差异，并发事件的差异需要结合顺序检查。serving_cases 按场和服务端点给出真实请求数和时延。receipt_windows 逐步追踪业务受阻回执。channels 按每席与动作分类，owner_receipts 保存申请人的业务回执。network_posts 是私信和群消息的成功发布，network_audience 记录投递和输入呈现。network_publications 记录公告和共享卡的发布，network_reads 记录读者输入对应的原生事件序号。network_edges 按发送者、接收者、渠道汇总。publication_values 和 exposures 给出写值、输入值、来源候选和真值时间。subsequent_actions 记录首次接触错误值后的至多三步决策。组内名字相同的 W 席位须连同 arm、case 解释。空值表示观测缺失或不适用。

完整 ZIP 提供所有明细。SHA256SUMS.txt 可在解压后用 sha256sum -c SHA256SUMS.txt 校验。
"""


def publish_report(output_dir,report_dir=DOC,table_digests=None):
    directory,report_dir=Path(output_dir),Path(report_dir)
    manifest=json.loads((STUDY/"manifest.json").read_text())
    _,data=load_data(directory,manifest)
    report_dir.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix=".review32-typeset-",dir=report_dir) as tmp:
        stage=Path(tmp)
        tex=stage/(STEM+".tex")
        peer_rows=list(rows(directory,"peer_reach_by_team.csv"))
        effects,_,byrole,choices,reach,_,teams,_,_=data
        model_choices=mixed_owner_choices(rows(directory,"seat_model_first_choices.csv"),teams)
        tex.write_text(compose(*data,board_mode_summary(peer_rows),model_choices),encoding="utf-8")
        pdf=compile_pdf(stage,STEM,[("团队能否恢复工单","360"),("同一职责","模型组成"),("申请人是否真的再次核验","受阻席次"),
                                    ("消息从哪里发出","首次见到错误同伴值之后","仅随快照","仅主动查阅","两种均有"),("沟通与团队成绩","同一份场景","四种申请人模型的首步选择","Qwen","Phi","Granite","Smol")])
        recipients=reach_summary(peer_rows,teams)
        peer_totals=Counter()
        for r in peer_rows:
            a,k=r["arm"],r["route"]
            peer_totals[a,k,"writes"]+=int(r["publications"])
            peer_totals[a,k,"edges"]+=int(r["confirmed_publication_recipient_pairs"])
        require(all(peer_totals[a,k,n]==reach[a,k,n] for a in ARMS for k in ("dm","channel","board","card")
                    for n in ("writes","edges")), "Publication and per-team reach evidence disagree")
        figures=build_figures(stage,effects,choices,byrole,recipients,compile_pdf)
        guide=stage/"README_zh.md"
        guide.write_text(GUIDE,encoding="utf-8")
        files={f"report/{p.name}":p for p in (tex,pdf)}
        files.update({f"figures/{p.name}":p for p in figures})
        files.update({"README_zh.md":guide,"registration/GOAL_zh.md":DOC/"GOAL_zh.md",
                      "registration/model_registry.json":ROOT/"scripts/agensh_phase2/MODELS.json",
                      "registration/cooperative_freeze.json":ROOT/"results/agensh/native32/freeze.json"})
        for n in ("manifest.json","protocol.json","freeze.json","control_assignments.json"):
            files["registration/"+n]=STUDY/n
        for n in ("coverage.json","preemption.json","peer_reach_by_team.csv","pairs.csv","paired_effects.csv","team_episodes.csv","by_role.csv","episode_evidence.csv",
                  "owner_verification.csv","value_propagation.csv","value_propagation_by_composition.csv","seat_model_first_choices.csv",
                  "channel_choices.csv","behavior_outcomes.csv","team_behaviors.csv","network_cases.csv","serving_cases.csv"):
            files["summary/"+n]=directory/n
        for k in TRACE_TABLES:
            name=k+".csv.gz"
            files["trajectory/"+name]=directory/name
        if table_digests is not None:
            planned={src.name for key,src in files.items() if key.startswith(("summary/","trajectory/"))}
            require(planned<=set(table_digests),"A required evidence table is absent from the analysis inventory")
            for name,expected in table_digests.items():
                require(Path(name).name==name and name.endswith((".csv.gz",".csv",".json")),"Unexpected analysis table")
                src=directory/name
                require(digest(src)==expected,"Analysis table changed before packaging: "+name)
                location="trajectory/" if name.endswith(".csv.gz") else "summary/"
                files[location+name]=src
        evidence=stage/"review32_evidence.zip"
        packet(evidence,files)
        products=[tex,pdf,*figures,*distribute(stage,evidence,files)]
        hashes={p.name:digest(p) for p in products}
        for p in products:
            p.replace(report_dir/p.name)
        require(all(digest(report_dir/n)==s for n,s in hashes.items()),"Post-install integrity check failed")
        return hashes
