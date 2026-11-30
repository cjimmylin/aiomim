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

# Each entry: (estimate, ci95, ci90 or None). Values copied from experimental_log.md.
PANELS = [
    ("(a) 2–12 refs,\nmain settings", {                      # log 2.3, 93 entries, repaired
        "agent": (-0.6, (-1.3, 0.0), None),
        "graph": (-0.5, (-1.5, 0.5), None),
        "table": (-1.9, (-3.1, -0.8), None),
    }, None, None, (-4.0, 4.0)),
    ("(b) 2–12 refs,\nmatched settings", {                   # log 16 primary, 93 entries, unrepaired
        "graph": (-0.1, (-1.1, 0.8), None),
        "table": (-0.9, (-2.2, 0.3), None),
    }, None, None, (-4.0, 4.0)),
    ("(c) 100 fresh entries,\nregistered test", {    # log 18 H3-H5, unrepaired
        "agent": (-0.6, (-1.6, 0.4), (-1.5, 0.3)),
        "graph": (-2.7, (-5.6, -0.3), (-5.1, -0.6)),
        "table": (-4.5, (-7.5, -2.0), (-7.0, -2.4)),
    }, {                                            # log 18 sensitivity: complete for every arm (94)
        "agent": (-0.5, (-1.5, 0.6), (-1.3, 0.4)),
        "graph": (-0.0, (-1.2, 1.0), (-0.9, 0.8)),
        "table": (-2.0, (-3.6, -0.6), (-3.3, -0.8)),
    }, {"agent": "H3", "graph": "H4", "table": "H5"}, (-8.0, 4.0)),
    ("(d) 30–75 refs,\nmain settings", {                     # log 17 tier A, 39 entries, unrepaired
        "agent": (-0.7, (-1.8, 0.2), None),
        "graph": (1.9, (1.1, 2.8), None),
        "table": (1.9, (0.9, 2.9), None),
    }, None, None, (-4.0, 4.0)),
]

PRIM_DY = -0.17
SENS_DY = 0.21


def draw(ax, y, est, ci95, ci90, color, hollow):
    ax.plot(ci95, [y, y], color=color, lw=0.9, solid_capstyle="butt", zorder=3)
    if ci90 is not None:
        ax.plot(ci90, [y, y], color=color, lw=3.0, solid_capstyle="butt", zorder=4,
                alpha=0.55 if hollow else 1.0)
    if hollow:
        ax.plot([est], [y], "o", ms=4.2, mfc="white", mec=color, mew=1.2, zorder=5)
    else:
        ax.plot([est], [y], "o", ms=4.4, mfc=color, mec="white", mew=0.5, zorder=5)


widths = [p[4][1] - p[4][0] for p in PANELS]   # equal inches per point in every panel
fig, axes = plt.subplots(1, 4, figsize=(5.5, 1.95), sharey=True,
                         gridspec_kw={"wspace": 0.14, "width_ratios": widths})
fig.subplots_adjust(left=0.175, right=0.995, top=0.80, bottom=0.36)

for k, (ax, (title, prim, sens, tags, xl)) in enumerate(zip(axes, PANELS)):
    if tags is not None:
        ax.axvspan(-2, 2, color="#E6E6E6", lw=0, zorder=0)
    ax.axvline(0, color="#444444", lw=0.6, zorder=1)
    for i, r in enumerate(ROWS):
        dy = PRIM_DY if sens is not None else 0.0
        if r in prim:
            est, c95, c90 = prim[r]
            draw(ax, i + dy, est, c95, c90, COL[r], hollow=False)
        elif k == 1:
            ax.text(0.0, i, "not run", ha="center", va="center",
                    fontsize=8, style="italic", color="#666666", zorder=6,
                    bbox=dict(facecolor="white", edgecolor="none", pad=1.0))
        if sens is not None and r in sens:
            est, c95, c90 = sens[r]
            draw(ax, i + SENS_DY, est, c95, c90, COL[r], hollow=True)
        if tags is not None:
            ax.text(xl[1] - 0.1, i, tags[r], ha="right", va="center",
                    fontsize=8, fontweight="bold", color="#222222")
    ax.set_xlim(*xl)
    major = [-6, -4, -2, 0, 2] if k == 2 else [-3, 0, 3]
    ax.set_xticks(major)
    ax.set_xticklabels([("+%d" % v if v > 0 else ("−%d" % -v if v < 0 else "0")) for v in major])
    ax.set_xticks([v for v in range(int(xl[0]), int(xl[1]) + 1) if v not in major], minor=True)
    ax.set_ylim(len(ROWS) - 0.5, -0.55)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_title(title, fontsize=8, loc="left", pad=3, linespacing=1.05)

axes[0].set_yticks(range(len(ROWS)))
axes[0].set_yticklabels(ROW_LABELS)

fig.text(0.585, 0.205, "Difference from direct reading (points)", ha="center", va="center",
         fontsize=8)

g = "#555555"
handles = [
    Line2D([], [], marker="o", ls="none", ms=4.4, mfc=g, mec="white", mew=0.5,
           label="estimate; in (c) the registered analysis"),
    Line2D([], [], marker="o", ls="none", ms=4.2, mfc="white", mec=g, mew=1.2,
           label="(c) sensitivity: 94 entries complete for every arm"),
    Line2D([], [], color=g, lw=0.9, label="95% interval"),
    Line2D([], [], color=g, lw=3.0, label="90% decision interval (c)"),
    Patch(facecolor="#E6E6E6", edgecolor="none", label="margin ±2 (c)"),
]
fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=7.5,
           bbox_to_anchor=(0.54, -0.035), handlelength=1.6, columnspacing=1.2,
           handletextpad=0.5, labelspacing=0.25)

out = os.environ["PO_OUT"]
fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
fig.savefig(os.path.splitext(out)[0] + ".pdf", bbox_inches="tight", facecolor="white")
