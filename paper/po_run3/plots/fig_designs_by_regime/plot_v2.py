import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Liberation Sans", "Arial", "DejaVu Sans"],
    "font.size": 8, "axes.labelsize": 8, "xtick.labelsize": 8, "ytick.labelsize": 8,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "xtick.minor.width": 0.5,
    "xtick.major.size": 2.5, "xtick.minor.size": 1.5,
    "figure.facecolor": "white", "axes.facecolor": "white",
    "pdf.fonttype": 42,
})

COL = {"agent": "#56B4E9", "graph": "#009E73", "table": "#D55E00"}
ROWS = ["agent", "graph", "table"]
ROW_LABELS = ["Agentic curator", "Evidence graph", "Case table first"]

# Each entry: (estimate, ci95, ci90 or None). Values from experimental_log.md.
PANELS = [
    ("(a) 2–12 refs,\nmain settings", {          # log 2.3, 93 entries, repaired
        "agent": (-0.6, (-1.3, 0.0), None),
        "graph": (-0.5, (-1.5, 0.5), None),
        "table": (-1.9, (-3.1, -0.8), None),
    }, None, None),
    ("(b) 2–12 refs,\nmatched settings", {       # log 16 primary, 93 entries, unrepaired
        "graph": (-0.1, (-1.1, 0.8), None),
        "table": (-0.9, (-2.2, 0.3), None),
    }, None, None),
    ("(c) Fresh entries,\nregistered", {             # log 18 hypotheses H3-H5, unrepaired
        "agent": (-0.6, (-1.6, 0.4), (-1.5, 0.3)),
        "graph": (-2.7, (-5.6, -0.3), (-5.1, -0.6)),
        "table": (-4.5, (-7.5, -2.0), (-7.0, -2.4)),
    }, {                                    # log 18 sensitivity: entries complete for every arm (94)
        "agent": (-0.5, (-1.5, 0.6), (-1.3, 0.4)),
        "graph": (-0.0, (-1.2, 1.0), (-0.9, 0.8)),
        "table": (-2.0, (-3.6, -0.6), (-3.3, -0.8)),
    }, {"agent": "H3", "graph": "H4", "table": "H5"}),
    ("(d) 30–75 refs,\nmain settings", {               # log 17 tier A primary, 39 entries, unrepaired
        "agent": (-0.7, (-1.8, 0.2), None),
        "graph": (1.9, (1.1, 2.8), None),
        "table": (1.9, (0.9, 2.9), None),
    }, None, None),
]

XMIN, XMAX = -8.0, 4.0
SENS_DY = 0.30


def draw(ax, y, est, ci95, ci90, color, hollow):
    ax.plot(ci95, [y, y], color=color, lw=0.9, solid_capstyle="butt", zorder=3)
    if ci90 is not None:
        ax.plot(ci90, [y, y], color=color, lw=2.4 if hollow else 3.2,
                solid_capstyle="butt", zorder=4)
    if hollow:
        ax.plot([est], [y], "o", ms=3.6, mfc="white", mec=color, mew=1.0, zorder=5)
    else:
        ax.plot([est], [y], "o", ms=4.0, mfc=color, mec="white", mew=0.5, zorder=5)


fig, axes = plt.subplots(1, 4, figsize=(5.5, 1.45), sharey=True,
                         gridspec_kw={"wspace": 0.22})
fig.subplots_adjust(left=0.185, right=0.995, top=0.74, bottom=0.25)

for k, (ax, (title, prim, sens, tags)) in enumerate(zip(axes, PANELS)):
    if tags is not None:
        ax.axvspan(-2, 2, color="#E6E6E6", lw=0, zorder=0)
    ax.axvline(0, color="#444444", lw=0.6, zorder=1)
    for i, r in enumerate(ROWS):
        if r in prim:
            est, c95, c90 = prim[r]
            draw(ax, i, est, c95, c90, COL[r], hollow=False)
        elif k == 1:
            ax.text(-2.6, i, "not compared", ha="center", va="center",
                    fontsize=8, style="italic", color="#666666", zorder=6,
                    bbox=dict(facecolor="white", edgecolor="none", pad=1.0))
        if sens is not None and r in sens:
            est, c95, c90 = sens[r]
            draw(ax, i + SENS_DY, est, c95, c90, COL[r], hollow=True)
        if tags is not None:
            ax.text(XMAX - 0.15, i + SENS_DY / 2, tags[r], ha="right", va="center",
                    fontsize=8, color="#222222")
    ax.set_xlim(XMIN, XMAX)
    ax.set_xticks([-6, -3, 0, 3])
    ax.set_xticklabels(["−6", "−3", "0", "+3"])
    ax.set_xticks([-8, -7, -5, -4, -2, -1, 1, 2, 4], minor=True)
    ax.set_ylim(len(ROWS) - 0.45, -0.55)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_title(title, fontsize=8, loc="left", pad=3, linespacing=1.05)

axes[0].set_yticks(range(len(ROWS)))
axes[0].set_yticklabels(ROW_LABELS)

fig.text(0.59, 0.03, "Difference from direct reading (points)", ha="center", va="center",
         fontsize=8)

out = os.environ["PO_OUT"]
fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
fig.savefig(os.path.splitext(out)[0] + ".pdf", bbox_inches="tight", facecolor="white")
