"""fig_memory_by_era: memory-only control vs direct reading by creation era of the entry (Appendix D).
Data: experimental_log.md Sec. 2.11 (main set, entry means by era band), Sec. 18 'Memory-only control
by creation-era band' (fresh entries of Study C, 20 per band) and Sec. 10 (entries created in 2026).
Print size: 0.8 of text width, 4.4 x 3.3 in (4:3); include with width=0.8\\textwidth."""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

FS, FS_SMALL = 8, 7.5
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Liberation Sans", "Arial", "DejaVu Sans"],
    "font.size": FS, "axes.labelsize": FS, "axes.titlesize": FS,
    "xtick.labelsize": FS_SMALL, "ytick.labelsize": FS_SMALL, "legend.fontsize": FS_SMALL,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "xtick.major.size": 2.5, "ytick.major.size": 2.5, "xtick.major.pad": 2.0, "ytick.major.pad": 1.5,
    "pdf.fonttype": 42,
})

band_ticks = ["classic\n1xxxxx–\n5xxxxx", "600000–\n609999", "610000–\n615999",
              "616000–\n619999", "620000\nonward"]
new_tick = "created\n2026\nn = 20"

# Sec. 2.11, main set (n = 18, 19, 20, 19, 17)
main_facts_mem = [14.5, 24.1, 17.5, 12.6, 5.7]
main_facts_dir = [34.9, 53.9, 51.2, 51.4, 53.5]
main_gene_mem = [88.9, 94.7, 100.0, 89.5, 41.2]
main_gene_dir = [87.0, 100.0, 100.0, 100.0, 100.0]
# Sec. 18, fresh entries of Study C (20 per band)
fresh_facts_mem = [22.1, 24.2, 22.6, 18.9, 2.4]
fresh_facts_dir = [50.4, 43.9, 52.8, 45.2, 58.0]
# Sec. 10, entries created in 2026 (20 of 30 compared): (memory, direct)
new_facts = (7.0, 52.2)
new_gene = (30.0, 100.0)

C_DIR, C_MEM = "#0072B2", "#000000"
x = list(range(5))
x_new = 5.7
D = 0.07  # horizontal dodge so coinciding points stay visible; not a data value
LW, MS = 1.1, 4.0

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(4.4, 3.3), sharex=True, layout="constrained")
fig.get_layout_engine().set(w_pad=0.02, h_pad=0.03, hspace=0.05)

def shift(d):
    return [v + d for v in x]

# top: facts conveyed; dodge main vs fresh
for vals, c in ((main_facts_dir, C_DIR), (main_facts_mem, C_MEM)):
    ax1.plot(shift(-D), vals, "-o", color=c, lw=LW, ms=MS, zorder=4, clip_on=False)
for vals, c in ((fresh_facts_dir, C_DIR), (fresh_facts_mem, C_MEM)):
    ax1.plot(shift(+D), vals, "--s", color=c, lw=LW, ms=MS - 0.4, zorder=3, clip_on=False,
             dashes=(3.2, 1.8))
ax1.plot([x_new], [new_facts[1]], "D", mfc="white", mec=C_DIR, mew=1.1, ms=MS, zorder=4, clip_on=False)
ax1.plot([x_new], [new_facts[0]], "D", mfc="white", mec=C_MEM, mew=1.1, ms=MS, zorder=4, clip_on=False)

# bottom: causal gene F1, main set and 2026 only; dodge direct vs memory
ax2.plot(shift(-D), main_gene_dir, "-o", color=C_DIR, lw=LW, ms=MS, zorder=3, clip_on=False)
ax2.plot(shift(+D), main_gene_mem, "-o", color=C_MEM, lw=LW, ms=MS, zorder=4, clip_on=False)
ax2.plot([x_new - D], [new_gene[1]], "D", mfc="white", mec=C_DIR, mew=1.1, ms=MS, zorder=3, clip_on=False)
ax2.plot([x_new + D], [new_gene[0]], "D", mfc="white", mec=C_MEM, mew=1.1, ms=MS, zorder=4, clip_on=False)

for ax, title in ((ax1, "OMIM facts conveyed (%), mean over entries"),
                  (ax2, "Causal gene F1 (%), main set and 2026 entries")):
    ax.axvline((4 + x_new) / 2, color="0.6", lw=0.6, ls=":", zorder=1)
    ax.set_xlim(-0.4, x_new + 0.4)
    ax.set_ylim(0, 105)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_title(title, loc="left", pad=3)
    ax.grid(axis="y", color="0.9", lw=0.5)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

# direct labels for the strategies
ax1.text(2.6, 61, "Direct reading", color=C_DIR, ha="left", va="bottom")
ax1.text(3.5, 27, "Memory only", color=C_MEM, ha="center", va="bottom")
ax2.text(0.3, 70, "Direct reading", color=C_DIR, ha="left", va="center")
ax2.text(3.85, 41.2, "Memory only", color=C_MEM, ha="right", va="center")

# legend: line style only
grey = "0.35"
handles = [Line2D([], [], color=grey, ls="-", marker="o", lw=LW, ms=MS),
           Line2D([], [], color=grey, ls="--", marker="s", lw=LW, ms=MS - 0.4, dashes=(3.2, 1.8))]
ax1.legend(handles, ["Main set (n = 17–20 per band)", "Fresh entries, Study C (n = 20 per band)"],
           loc="upper left", bbox_to_anchor=(0.0, 1.04), frameon=False, handlelength=2.6,
           borderaxespad=0.1, labelspacing=0.3)

ax2.set_xticks(x + [x_new])
ax2.set_xticklabels(band_ticks + [new_tick])
ax2.set_xlabel("Creation era of the entry (MIM-number range)")
fig.align_ylabels((ax1, ax2))

out = os.environ["PO_OUT"]
fig.savefig(out, dpi=300, facecolor="white", bbox_inches="tight", pad_inches=0.02)
root, ext = os.path.splitext(out)
if ext.lower() != ".pdf":
    fig.savefig(root + ".pdf", facecolor="white", bbox_inches="tight", pad_inches=0.02)
