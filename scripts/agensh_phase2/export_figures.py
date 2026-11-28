"""Export the four labeled scientific figures as high-resolution PNGs from the paper PDF."""
from pathlib import Path
import re
import pymupdf

ROOT=Path(__file__).resolve().parents[2]
DOC=ROOT/"experiments/agensh/phase2"
NAMES={1:"01-blocked-choice",2:"02-masked-decision",3:"03-team-outcome",4:"04-first-exposure"}


def export(pdf, dest):
    dest.mkdir(parents=True,exist_ok=True)
    found=set()
    with pymupdf.open(pdf) as doc:
        for page in doc:
            heads=[];legends=[]
            for block in page.get_text("blocks"):
                words="".join(block[4].split())
                m=re.match(r"图([1234])",words)
                if m:heads.append((int(m.group(1)),block[1]))
                if words.startswith("横轴为"): legends.append(block[3])
            for num,start in heads:
                end=next((v for v in legends if v>start),None)
                if end is None:continue
                clip=pymupdf.Rect(47,start-8,page.rect.width-47,end+10)
                page.get_pixmap(dpi=200,alpha=False,clip=clip).save(dest/(NAMES[num]+".png"))
                found.add(num)
    if found!=set(NAMES):raise RuntimeError(f"Missing charts {set(NAMES)-found}")


if __name__=="__main__":
    export(DOC/"report.pdf",DOC/"figures")
