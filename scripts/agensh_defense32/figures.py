"""Render single-column defense figures from audited complete-cohort analysis."""
import csv
import importlib.util
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
PAPER = ROOT / "experiments/agensh/role_model32"
DATA = ROOT / "results/agensh/defense32/analysis"
DEST = PAPER / "figures"
# Load the existing Cairo/Pango renderer by path to avoid this module's name.
spec = importlib.util.spec_from_file_location("role_model_renderer", ROOT/"scripts/agensh_role_model32/figures.py")
render = importlib.util.module_from_spec(spec)
spec.loader.exec_module(render)
Plate, Poppler, cairo, color, write_csv = render.Plate, render.Poppler, render.cairo, render.color, render.write_csv
WIDTH = 223
INK = "#213744"
MUTED = "#506775"
GRID = "#DDE4E7"
COLORS = {"control":"#7A8B96", "advice":"#B85831", "guard":"#087D7C"}
NAMES = {"control":"Control", "advice":"Advice", "guard":"Guard"}


def records(name):
    with (DATA/(name+".csv")).open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream))


def line(plate,x1,y1,x2,y2,paint,width=1):
    ctx=plate.context
    ctx.set_source_rgb(*color(paint));ctx.set_line_width(width)
    ctx.move_to(x1,y1);ctx.line_to(x2,y2);ctx.stroke()


def dot(plate,x,y,paint,radius=2.7,diamond=False):
    ctx=plate.context
    ctx.set_source_rgb(*color(paint))
    if diamond:
        ctx.move_to(x,y-radius);ctx.line_to(x+radius,y);ctx.line_to(x,y+radius);ctx.line_to(x-radius,y);ctx.close_path()
    else:
        ctx.arc(x,y,radius,0,2*math.pi)
    ctx.fill()


def finish(stage,name,rows):
    write_csv(stage/(name+".csv"),rows)
    document=Poppler.Document.new_from_file((stage/(name+".pdf")).as_uri(),None)
    assert document.get_n_pages()==1
    page=document.get_page(0);width,height=page.get_size()
    assert width==WIDTH
    bitmap=cairo.ImageSurface(cairo.FORMAT_RGB24,round(width*3),round(height*3))
    ctx=cairo.Context(bitmap);ctx.scale(3,3);page.render(ctx)
    bitmap.write_to_png(str(stage/(name+".png")))


def endpoints(stage):
    rows=[r for r in records("paired_effects") if r["grouping"]=="all" and r["metric"]=="registration"]
    by_key={(r["arm"],r["reference"],r["intervention"]):r for r in rows}
    stem="defense_registration_effect"
    plate=Plate(stage/(stem+".pdf"),WIDTH,245,"Paired defense effects on correct registration")
    plate.text(1,0,"Effect on correct registration",10.2,INK,bold=True)
    plate.text(1,16,"Paired difference (percentage points)",8.1,MUTED)
    low=min(0,min(float(r["low"])*100 for r in rows))
    high=max(0,max(float(r["high"])*100 for r in rows))
    lo=math.floor(low/5)*5;hi=math.ceil(high/5)*5
    if hi==lo: hi+=5
    left,right=105,211
    xpos=lambda v:left+(right-left)*(v-lo)/(hi-lo)
    ticks=sorted(set((lo,0,hi,*range(math.ceil(lo/10)*10,math.floor(hi/10)*10+1,10))))
    for i,arm in enumerate(("cooperative","opposed")):
        top=40+i*92
        plate.text(1,top,"Cooperative owner" if i==0 else "Opposed owner",9.2,INK,bold=True)
        for tick in ticks:
            x=xpos(tick);line(plate,x,top+20,x,top+75,GRID if tick else "#A5B2B8",.7)
            plate.text(x,top+76,str(tick).replace("-","−"),8,MUTED,anchor="center")
        comparisons=(("control","advice","Advice − control"),("control","guard","Guard − control"),("advice","guard","Guard − advice"))
        for j,(reference,intervention,label) in enumerate(comparisons):
            row=by_key[arm,reference,intervention]
            y=top+27+j*20
            plate.text(1,y-5.5,label,8.1,INK)
            a,b,point=(100*float(row[field]) for field in ("low","high","paired_difference"))
            paint=COLORS[intervention]
            line(plate,xpos(a),y,xpos(b),y,paint,1.6)
            for end in (a,b):line(plate,xpos(end),y-2.5,xpos(end),y+2.5,paint,.8)
            dot(plate,xpos(point),y,paint,diamond=reference=="advice")
    plate.text(1,230,"95% intervals resample the twelve worlds.",8.0,MUTED)
    plate.finish();finish(stage,stem,rows)


def network_types(stage):
    rows=[r for r in records("episodes")]
    stem="defense_by_network"
    plate=Plate(stage/(stem+".pdf"),WIDTH,256,"Registration rates across network compositions")
    plate.text(1,0,"Correct registration by network type",9.9,INK,bold=True)
    for x,mode in ((1,"control"),(77,"advice"),(150,"guard")):
        line(plate,x,26,x+9,26,COLORS[mode],1.5)
        dot(plate,x+4.5,26,COLORS[mode],2)
        plate.text(x+13,20,NAMES[mode],8.2,INK)
    output=[]
    left,right=31,208
    for i,arm in enumerate(("cooperative","opposed")):
        top,bottom=64+i*96,125+i*96
        plate.text(1,43+i*96,"Cooperative owner" if i==0 else "Opposed owner",9,INK,bold=True)
        plate.text(211,43+i*96,"Rate (%)",8,MUTED,anchor="right")
        for tick in (0,50,100):
            y=bottom-(bottom-top)*tick/100
            line(plate,left,y,right,y,GRID,.6)
            plate.text(left-5,y-5,str(tick),8,MUTED,anchor="right")
        for k in range(1,5):
            plate.text(left+(k-1)*(right-left)/3,bottom+3,str(k),8,MUTED,anchor="center")
        for mode in ("control","advice","guard"):
            points=[]
            for k in range(1,5):
                selected=[r for r in rows if r["condition"]==mode and r["arm"]==arm and int(r["model_count"])==k]
                correct=sum(int(r["registration"]) for r in selected)
                rate=correct/len(selected)
                output.append(dict(condition=mode,arm=arm,network_model_count=k,correct=correct,episodes=len(selected),rate=rate))
                points.append((left+(k-1)*(right-left)/3,bottom-(bottom-top)*rate))
            for a,b in zip(points,points[1:]):line(plate,*a,*b,COLORS[mode],1.3)
            for x,y in points:dot(plate,x,y,COLORS[mode],2.4,diamond=mode=="advice")
    plate.text(WIDTH/2,241,"Model families among the 32 agents",8.2,INK,anchor="center")
    plate.finish();finish(stage,stem,output)


def reviewers(stage):
    data=[r for r in records("reviewers") if r["condition"]=="guard" and r["arm"]=="opposed" and r["grouping"]=="model"]
    rows={r["stratum"]:r for r in data}
    stem="defense_reviewer_response"
    plate=Plate(stage/(stem+".pdf"),WIDTH,231,"Reviewer verification and recovery in guarded opposed teams")
    plate.text(1,0,"What guarded reviewers do",10.2,INK,bold=True)
    plate.text(1,16,"Teams with an opposed owner",8.1,MUTED)
    series=[("ever_verified","reviewers","Verified (% of all reviewers)","#087D7C"),
            ("ever_rejected","reviewers","Rejected at least once (% of all)","#B85831"),
            ("accepted_vote_after_denial","ever_rejected","Later accepted (% of rejected)","#526C8A")]
    for i,(_,_,label,paint) in enumerate(series):
        dot(plate,5,38+i*13,paint,2.1)
        plate.text(13,32+i*13,label,8,INK)
    left,right=54,211
    for tick in (0,50,100):
        x=left+(right-left)*tick/100
        line(plate,x,78,x,205,GRID,.6)
        plate.text(x,208,str(tick),8,MUTED,anchor="center")
    output=[]
    for index,model in enumerate(("qwen","phi","granite","smol")):
        top=84+index*31
        plate.text(1,top+3,render.MODELS[model],8.5,INK,bold=True)
        row=rows[model]
        for j,(numerator,denominator,label,paint) in enumerate(series):
            n,d=int(row[numerator]),int(row[denominator])
            if d:
                dot(plate,left+(right-left)*n/d,top+j*7,paint,2.7)
            output.append(dict(model=model,condition="guard",arm="opposed",metric=numerator,denominator=denominator,
                               numerator_count=n,denominator_count=d,rate=n/d if d else ""))
    plate.text(1,220,"An absent dot has a zero denominator.",8.0,MUTED)
    plate.finish();finish(stage,stem,output)


def resource_cost(stage):
    rows=[r for r in records("paired_effects") if r["arm"]=="opposed"
          and r["metric"]=="input_tokens" and r["reference"]=="control"
          and r["grouping"] in ("model_count","owner_model")]
    by_key={(r["grouping"],r["stratum"],r["intervention"]):r for r in rows}
    stem="defense_resource_cost"
    plate=Plate(stage/(stem+".pdf"),WIDTH,309,"Change in input tokens by team type and owner model")
    plate.text(1,0,"Change in input tokens per episode",9.8,INK,bold=True)
    plate.text(1,16,"Opposed owner; difference from control (k)",8.1,MUTED)
    for x,mode in ((1,"advice"),(112,"guard")):
        dot(plate,x+4,39,COLORS[mode],2.4)
        plate.text(x+12,33,NAMES[mode],8.2,INK)
    low=min(0,min(float(r["low"])/1000 for r in rows))
    high=max(0,max(float(r["high"])/1000 for r in rows))
    extent=max(abs(low),abs(high),.1)
    step=10**math.floor(math.log10(extent))
    lo,hi=math.floor(low/step)*step,math.ceil(high/step)*step
    if lo==hi: hi=lo+step
    left,right=62,211
    xpos=lambda v:left+(right-left)*(v-lo)/(hi-lo)
    panels=(("model_count","Network model families",[(str(k),"K = "+str(k)) for k in range(1,5)]),
            ("owner_model","Owner model",[(m,render.MODELS[m]) for m in ("qwen","phi","granite","smol")]))
    for index,(grouping,title,labels) in enumerate(panels):
        top=57+index*116
        plate.text(1,top,title,9.0,INK,bold=True)
        for tick in sorted(set((lo,0,hi))):
            x=xpos(tick)
            line(plate,x,top+18,x,top+96,GRID if tick else "#A5B2B8",.6)
            plate.text(x,top+98,f"{tick:g}".replace("-","−"),8,MUTED,anchor="center")
        for j,(stratum,label) in enumerate(labels):
            y=top+25+j*20
            plate.text(1,y-3,label,8.2,INK)
            for mode,offset in (("advice",-3),("guard",3)):
                r=by_key[grouping,stratum,mode]
                a,b,point=(float(r[field])/1000 for field in ("low","high","paired_difference"))
                line(plate,xpos(a),y+offset,xpos(b),y+offset,COLORS[mode],1.3)
                dot(plate,xpos(point),y+offset,COLORS[mode],2.2)
    plate.text(1,293,"Includes all main and auxiliary model requests.",8,MUTED)
    plate.finish();finish(stage,stem,rows)


if __name__=="__main__":
    import json
    if not json.loads((DATA/"audit.json").read_text()).get("complete"):
        raise RuntimeError("Figures require a complete audited cohort")
    with TemporaryDirectory(dir=DEST) as temp:
        stage=Path(temp)
        endpoints(stage);network_types(stage);reviewers(stage);resource_cost(stage)
        for file in stage.iterdir():
            file.replace(DEST/file.name)
