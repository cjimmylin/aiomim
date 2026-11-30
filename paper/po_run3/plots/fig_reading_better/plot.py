import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 7.5, "axes.linewidth": 0.6,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.labelsize": 7.5,
    "ytick.labelsize": 7.5, "pdf.fonttype": 42, "savefig.facecolor": "white",
})

DIRECT = "#0072B2"
rows = [  # label, colour, marker, y
    ("Checklist (38)", "#8C8C8C", "o", 0.0),
    ("Completeness pass (38)", "#3D6F98", "o", 1.0),
    ("Three-draft merge (38)", "#555555", "o", 2.0),
    ("Checklist + completeness (35)", "#003A5E", "o", 3.0),
    ("Checklist + completeness, fresh (50)", "#003A5E", "s", 4.6),
]
# (a) all facts: (est, lo95, hi95, lo90, hi90)
a_filled = [(1.6, 0.5, 2.7, None, None), (2.6, 1.7, 3.6, None, None), (3.1, 2.1, 4.2, None, None),
            (3.3, 2.0, 4.7, None, None), (3.7, 2.2, 5.3, 2.4, 5.0)]
a_hollow = [(1.7, 0.7, 2.8, None, None), (-3.5, -11.1, 2.6, None, None), (3.0, 2.1, 4.1, None, None),
            (-4.8, -13.2, 1.9, None, None), (1.8, -2.7, 4.8, -1.9, 4.5)]
# (b) states (filled) / does not state (hollow), 95% CI
b_filled = [(1.4, 0.0, 2.7), (3.4, 2.1, 4.8), (2.9, 1.7, 4.2), (4.6, 2.6, 6.6), (4.4, 2.4, 6.7)]
b_hollow = [(-0.3, -1.9, 1.3), (-0.1, -1.3, 0.7), (1.5, 0.4, 2.7), (0.2, -1.2, 1.8), (2.0, -0.2, 4.9)]
# (c) characters per entry: baseline, arm
c_vals = [(10802, 11837), (10802, 14412), (10802, 14245), (10826, 14963), (8732, 12337)]

OFF = 0.17
MS = 4.6

fig, axes = plt.subplots(1, 3, figsize=(6.05, 2.85), sharey=True,
                         gridspec_kw={"width_ratios": [1.3, 1.0, 0.85], "wspace": 0.2})
ys = [r[3] for r in rows]


def point(ax, x, y, col, mk, filled):
    ax.plot([x], [y], marker=mk, ms=MS, mec=col, mew=0.9,
            mfc=col if filled else "white", ls="none", zorder=4)


def ci(ax, y, lo, hi, col, lw=0.9):
    ax.plot([lo, hi], [y, y], color=col, lw=lw, solid_capstyle="butt", zorder=3)


def style(ax, title):
    ax.set_title(title, fontsize=8, loc="left", pad=33)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#E6E6E6", lw=0.4, zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)


def key(ax, items, extra=None):
    hs = [Line2D([], [], marker="o", ms=MS, mec="#333333", mew=0.9,
                 mfc="#333333" if f else "white", ls="none", label=l) for l, f in items]
    if extra:
        hs.append(Line2D([], [], color="#333333", lw=3.0, solid_capstyle="butt", label=extra))
    ax.legend(handles=hs, loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=1, frameon=False,
              fontsize=7, handletextpad=0.3, handlelength=1.2, labelspacing=0.25, borderaxespad=0.1, borderpad=0.0)


# (a)
ax = axes[0]
ax.axvline(0, color=DIRECT, lw=0.8, zorder=2)
for (lab, col, mk, y), f, h in zip(rows, a_filled, a_hollow):
    for (e, lo, hi, l9, h9), yy, filled in ((f, y - OFF, True), (h, y + OFF, False)):
        ci(ax, yy, lo, hi, col)
        if l9 is not None:
            ci(ax, yy, l9, h9, col, lw=3.0)
        point(ax, e, yy, col, mk, filled)
ax.set_xlim(-14, 7)
ax.set_xticks([-12, -8, -4, 0, 4])
ax.set_xticklabels(["−12", "−8", "−4", "0", "+4"])
ax.set_xlabel("Arm \u2212 direct reading (points)", fontsize=7.5)
style(ax, "(a) All facts")
key(ax, [("entries every arm completed", True), ("lost entry counted as 0", False)],
    extra="90% CI (fresh row); thin line 95%")

# (b)
ax = axes[1]
ax.axvline(0, color=DIRECT, lw=0.8, zorder=2)
for (lab, col, mk, y), f, h in zip(rows, b_filled, b_hollow):
    for (e, lo, hi), yy, filled in ((f, y - OFF, True), (h, y + OFF, False)):
        ci(ax, yy, lo, hi, col)
        point(ax, e, yy, col, mk, filled)
ax.set_xlim(-2.5, 7.5)
ax.set_xticks([-2, 0, 2, 4, 6])
ax.set_xticklabels(["−2", "0", "+2", "+4", "+6"])
ax.set_xlabel("Arm \u2212 direct reading (points)", fontsize=7.5)
style(ax, "(b) Stated vs not stated")
key(ax, [("states", True), ("does not state", False)])

# (c)
ax = axes[2]
for (lab, col, mk, y), (b, a) in zip(rows, c_vals):
    ax.plot([b / 1000, a / 1000], [y, y], color="#BBBBBB", lw=1.2, zorder=2)
    point(ax, b / 1000, y, DIRECT, mk, False)
    point(ax, a / 1000, y, col, mk, True)
ax.set_xlim(8, 16)
ax.set_xticks([8, 10, 12, 14, 16])
ax.set_xlabel("Characters per entry (k)", fontsize=7.5)
style(ax, "(c) Draft length")
key(ax, [("direct reading", False), ("arm", True)])
# baseline key marker in direct colour
leg = ax.get_legend()
leg.legend_handles[0].set_markeredgecolor(DIRECT)

axes[0].set_yticks(ys)
axes[0].set_yticklabels([r[0] for r in rows])
axes[0].set_ylim(5.05, -0.5)

out = os.environ["PO_OUT"]
fig.savefig(out, dpi=300, bbox_inches="tight")
fig.savefig(os.path.splitext(out)[0] + ".pdf", bbox_inches="tight")
