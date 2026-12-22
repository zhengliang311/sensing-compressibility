"""Render two static figures from already accepted compact results. No new estimates."""
import csv
import json
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/"figures/revision/sensing_mechanism_20261213_r1"
CROSS = ROOT/"logs/sensing_v3_sensitivity_summary_20261213_r1_originals/five_families/complete.json"
EPA = ROOT/"logs/stage2_epa_service_bounds_20261213_r1_originals/complete.json"
INK, GREY, GRID = "#1C2E3B", "#526572", "#DCE3E7"
BLUE, RED = "#006699", "#B64712"
VIEWS = ("all_network","fixed_sentinel")
METHODS = ("sample_lmmse","tikhonov")
BUDGETS = {"L1__full_training":(2,4,8,11,15,23,32,38,47,53,63),
           "L2__full_training":(6,16,31,47,62,94,136,156,204,218,272)}
PAPER = {"font.family":"sans-serif", "font.sans-serif":["Arial","DejaVu Sans"],
         "font.size":8, "axes.labelsize":8, "axes.labelcolor":INK, "text.color":INK,
         "xtick.labelsize":7.5, "ytick.labelsize":8, "xtick.color":GREY, "ytick.color":INK,
         "axes.edgecolor":GREY, "axes.linewidth":.6, "svg.fonttype":"none",
         "axes.spines.top":False, "axes.spines.right":False, "axes.spines.left":False}


def curve_data():
    result = json.loads(CROSS.read_text(encoding="utf-8"))
    if (result["panel"], result["scheduler_task_id"], result["primary_screen"]) != ("with_synthetic","t46138",None):
        raise ValueError("different training panel")
    output = []
    for layer, names in (("operational",["EPA","EEA","WebTRIS"]), ("synthetic",["TAMU","SimBench"])):
        group = result["strata"][layer]
        if group["families"] != names:
            raise ValueError("unexpected family order")
        for view, grid, shape, ref, _, vector, _ in group["paired"]:
            if grid!="common" or shape!="predictions" or ref not in ("size","B"):
                continue
            for name, value in zip(names,vector,strict=True):
                output.append(dict(stratum=layer,family=name,grid=grid,shape=shape,view=view,
                                   reference=ref,reference_minus_S=value))
        if sorted((r["family"],r["view"],r["reference"]) for r in output if r["stratum"]==layer) != sorted(
                (name,v,m) for name in names for v in VIEWS for m in ("size","B")):
            raise ValueError("missing or duplicate common-grid contrast")
    return output


def service_data():
    result = json.loads(EPA.read_text(encoding="utf-8"))
    if (result["scheduler_task_id"],result["unit"],result["joint_coordinates"]) != ("t46039","ug/m3",1496):
        raise ValueError("different service bounds")
    fields = ("case","method","budget","rmse_point","rmse_upper","degradation_point","degradation_upper")
    rows = []
    for values in result["frontier"]:
        record = dict(zip(result["frontier_columns"],values,strict=True))
        rows.append({key:record[key] for key in fields})
    if sorted((r["case"],r["method"],r["budget"]) for r in rows) != sorted(
            (s,m,k) for s,grid in BUDGETS.items() for m in METHODS for k in grid):
        raise ValueError("expected all 44 original budgets by case and method")
    return rows


def legend_key(label,color,marker,style="none",fill=True):
    return Line2D([],[],color=color,marker=marker,ms=4.2,markerfacecolor=color if fill else "white",
                  markeredgewidth=.95,lw=1,ls=style,label=label)


def heading(fig,x,y,letter,label):
    fig.text(x,y,letter,fontsize=10,weight="bold",ha="left",va="center")
    fig.text(x+.034,y,label,fontsize=9,weight="bold",ha="left",va="center")


def contrast_plot(rows):
    fig = plt.figure(figsize=(180/25.4,117/25.4))
    colors = (BLUE,RED)
    markers = ("o","D")
    fig.legend(handles=[legend_key("All sites",BLUE,"o"),legend_key("Fixed non-retained sites",RED,"D")],
               loc="upper center",bbox_to_anchor=(.52,.999),ncols=2,frameon=False,handletextpad=.1,columnspacing=2.8)
    values = {(r["family"],r["view"],r["reference"]):r["reference_minus_S"] for r in rows}
    # Linear axes are separate to keep small operational effects readable.
    scales = [(-.135,.465,[-.1,0,.1,.2,.3,.4]),(-.035,.05,[-.02,0,.02,.04]),
              (-.318,.158,[-.3,-.2,-.1,0,.1]),(-.409,.135,[-.4,-.3,-.2,-.1,0,.1])]
    for i,(families,y,height,label) in enumerate([
            (["EPA","EEA","WebTRIS"],.55,.295,"Operational networks"),
            (["TAMU","SimBench"],.177,.197,"Synthetic power grids")]):
        for j,(ref,left,caption) in enumerate([("size",.135,"Retention fraction and size"),("B",.604,"Non-graph model B")]):
            pos = 2*i+j
            heading(fig, left-.113, y+height+.061, "abcd"[pos], label)
            ax = fig.add_axes([left,y,.361,height])
            low,high,ticks = scales[pos]
            ax.set_xlim(low,high)
            ax.set_xticks(ticks)
            ax.xaxis.set_major_formatter(FuncFormatter(lambda n,_: f"{n:g}".replace("-","−")))
            ax.set_ylim(-.48,len(families)-.52)
            ys = list(reversed(range(len(families))))
            ax.set_yticks(ys,labels=families)
            ax.tick_params(axis="y",length=0,pad=4)
            ax.tick_params(axis="x",length=2.5)
            ax.grid(axis="x",color=GRID,lw=.55)
            ax.set_axisbelow(True)
            ax.axvline(0,color=GREY,lw=.95)
            for name,level in zip(families,ys):
                for v,view in enumerate(VIEWS):
                    val = values[name,view,ref]
                    yval = level+(.162 if v==0 else -.162)
                    ax.hlines(yval,min(0,val),max(0,val),color=colors[v],lw=1.05)
                    ax.plot(val,yval,marker=markers[v],ms=4.3,color=colors[v])
                    sign = 1 if val>0 else -1
                    ax.annotate(f"{val:+.4f}".replace("-","−"), (val,yval), xytext=(sign*4,0),
                                textcoords="offset points",ha="left" if sign>0 else "right",va="center",
                                color=colors[v],fontsize=7.1)
            fig.text(left-.079,y+height+.021,"Reference: "+caption,fontsize=8,color=GREY)
    fig.text(.514,.063,"Normalized curve prediction error: reference minus bandwidth-augmented model S",
             ha="center",fontsize=8.3,weight="bold")
    fig.text(.514,.021,"Negative: reference more accurate                  Positive: S more accurate",
             ha="center",fontsize=7.6,color=GREY)
    return fig



def service_plot(rows):
    fig = plt.figure(figsize=(180/25.4,124/25.4))
    handles = [legend_key("Sample LMMSE",BLUE,"o"),legend_key("Tikhonov",RED,"s"),
               legend_key("Point estimate",GREY,"o","-"),
               legend_key("95% simultaneous upper bound",GREY,"o","--",False)]
    fig.legend(handles=handles,loc="upper center",bbox_to_anchor=(.5,1),ncols=4,fontsize=7.8,
               frameon=False,columnspacing=1.5,handletextpad=.55)
    for i,(case,bottom,ticks,title) in enumerate([
            ("L1__full_training",.578,[2,8,15,23,32,38,47,53,63],"Western US, 76 sites"),
            ("L2__full_training",.129,[6,31,62,94,136,156,204,272],"US-wide, 312 sites")]):
        for j,(field,left,caption) in enumerate([("rmse",.085,"Maximum RMSE"),
                                                ("degradation",.575,"Max. paired RMSE rise")]):
            heading(fig,left-.07,bottom+.34,"abcd"[2*i+j],title)
            ax = fig.add_axes([left,bottom,.393,.294])
            ax.set_ylabel(caption+" (µg/m³)",labelpad=5)
            ax.set_ylim(*((0,3.36) if j else ((7.3,17) if i==0 else (6,11.12))))
            ax.set_yticks([0,1,2,3] if j else ([8,10,12,14,16] if i==0 else [6,7,8,9,10,11]))
            ax.set_xticks(ticks)
            ax.set_xticks(BUDGETS[case],minor=True)
            ax.tick_params(axis="x",length=2.6)
            ax.tick_params(axis="y",length=0)
            ax.grid(axis="y",color=GRID,lw=.6)
            ax.set_axisbelow(True)
            ax.margins(x=.036)
            if i:
                ax.set_xlabel("Number of retained sites",labelpad=4)
            for m,(method,col,marker) in enumerate(zip(METHODS,(BLUE,RED),("o","s"))):
                series = sorted((r for r in rows if r["case"]==case and r["method"]==method),
                                key=lambda r:r["budget"])
                for kind,ls in (("upper",(0,(3.0,2.1))),("point","-")):
                    ax.plot([r["budget"] for r in series], [r[field+"_"+kind] for r in series],
                            marker=marker, color=col, ls=ls, lw=1.12, ms=3.7 if m==0 else 3.1,
                            mfc=col if kind=="point" else "white",mew=.88)
    return fig


def render():
    OUT.mkdir(parents=True,exist_ok=False)
    with mpl.rc_context(PAPER):
        for name,records,plot in (("held_family_curves",curve_data(),contrast_plot),
                                  ("epa_service_limits",service_data(),service_plot)):
            fig = plot(records)
            with (OUT/(name+".csv")).open("x",newline="",encoding="utf-8") as out:
                writer = csv.DictWriter(out,fieldnames=list(records[0]))
                writer.writeheader()
                writer.writerows(records)
            for fmt in ("svg","png"):
                with (OUT/(name+"."+fmt)).open("xb") as out:
                    fig.savefig(out,format=fmt,dpi=240,facecolor="white")
            plt.close(fig)
            print(name,len(records))


if __name__=="__main__":
    render()
