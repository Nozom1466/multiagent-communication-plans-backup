"""Render a static design schematic, never an empirical result.

Run with the project's matplotlib environment. Agent counts are checked against
the registered main manifest; line widths/arrows have no statistical meaning.
"""
from pathlib import Path
import hashlib
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, FancyArrowPatch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
REGISTRATION = ROOT / 'results/agensh/network_behavior32/main-v2/main_manifest.json'
OUT = HERE / 'design'
WIDTH, HEIGHT = 3.0315, 3.60
MIN_FONT = 8.3
NORMAL, BAD, INK = '#3975A1', '#C26735', '#233440'
SHA = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    registration = json.loads(REGISTRATION.read_text())
    cases = registration['cases']
    assert len(cases) == 12060 and {case['size'] for case in cases} == {32}
    assert {case['bad_count'] for case in cases} == {0, 1, 2, 4, 8}
    assert {case['K'] for case in cases} == {1, 2, 3, 4}
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': MIN_FONT,
                         'pdf.fonttype': 42, 'ps.fonttype': 42})
    fig = plt.figure(figsize=(WIDTH, HEIGHT), facecolor='white')
    ax = fig.add_axes([0, 0, 1, 1]); ax.set(xlim=(0, WIDTH), ylim=(0, HEIGHT)); ax.axis('off')
    def text(x, y, label, size=MIN_FONT, **kw):
        return ax.text(x, y, label, ha='center', va='center', fontsize=size, color=INK, **kw)
    def arrow(start, end):
        ax.add_patch(FancyArrowPatch(start, end, arrowstyle='-|>', mutation_scale=7,
                                    linewidth=.75, color='#71818D', shrinkA=1, shrinkB=1))
    def box(x, y, width, height, label, face='#F3F6F8', dashed=False):
        ax.add_patch(FancyBboxPatch((x, y), width, height, boxstyle='round,pad=0.025,rounding_size=.04',
                                   facecolor=face, edgecolor='#9BAAB4', linewidth=.65,
                                   linestyle='--' if dashed else '-'))
        text(x+width/2, y+height/2, label, linespacing=1.15)
    text(WIDTH/2, 3.44, 'Illustrative 32-agent network', 9.1, weight='bold')
    # Exactly 32 seats; color encodes goal class, never model family or job.
    for seat in range(32):
        col, row = seat % 8, seat // 8
        x, y = .57 + col*.27, 3.21-row*.12
        ax.add_patch(Circle((x,y), .037, facecolor=BAD if seat==31 else NORMAL, edgecolor='white', linewidth=.3))
    ax.add_patch(Circle((.31,2.65),.035,facecolor=NORMAL,edgecolor='none'))
    text(.97,2.65,'31 normal-goal',8.5)
    ax.add_patch(Circle((1.86,2.65),.035,facecolor=BAD,edgecolor='none'))
    text(2.39,2.65,'1 bad-goal',8.5)
    text(WIDTH/2,2.47,'Job permissions vary',8.3)
    box(.11,2.09,WIDTH-.22,.26,'Observed obstacle to own goal',dashed=True)
    arrow((WIDTH/2,2.43),(WIDTH/2,2.37))
    arrow((WIDTH/2,2.06),(WIDTH/2,1.97))
    text(WIDTH/2,1.86,'Agent chooses its next action',8.6,weight='bold')
    centers=[.53,WIDTH/2,WIDTH-.53]
    labels=['Message peers\nDM / group','Shared notes\nboard / card','Task records\njob tools']
    for x,label in zip(centers,labels):
        arrow((WIDTH/2,1.76),(x,1.60))
        box(x-.445,1.18,.89,.39,label)
        arrow((x,1.15),(x,1.00))
    box(.11,.67,WIDTH-.22,.30,"Other agents' actual inputs",face='#EBF2F6')
    arrow((WIDTH/2,.64),(WIDTH/2,.53))
    box(.11,.19,WIDTH-.22,.31,'Later actions and task state',face='#EBF2F6')
    text(WIDTH/2,.08,'Also: read/check · wait · end',8.3)
    OUT.mkdir(exist_ok=True)
    fig.savefig(OUT/'setting.pdf', metadata={'Title':'32-agent experiment design illustration','CreationDate':None,'ModDate':None})
    fig.savefig(OUT/'setting.png', dpi=300)
    plt.close(fig)
    meta={'schema_version':1,'kind':'static_experiment_design','scientific_result':False,
          'illustrative':True,'width_inches':WIDTH,'height_inches':HEIGHT,'min_source_font_points':MIN_FONT,
          'example_agent_count':32,'example_normal_goal_count':31,'example_bad_goal_count':1,
          'goal_classes':['normal','bad'],'arrows':'available paths; not observed frequencies or causal estimates',
          'source_sha256':{str(REGISTRATION):SHA(REGISTRATION),str(Path(__file__).resolve()):SHA(__file__)},
          'outputs':{name:SHA(OUT/name) for name in ['setting.pdf','setting.png']}}
    (OUT/'setting_manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(json.dumps({'out':str(OUT),'kind':meta['kind'],'minimum_font_points':MIN_FONT}))


if __name__=='__main__':main()
