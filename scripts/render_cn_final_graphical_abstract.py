#!/usr/bin/env python3
"""Render the Computer Networks graphical abstract as a vector PDF.

Output:
  paper/figures/cn_final/fig_graphical_abstract_network_pipeline.pdf

The diagram is drawn with matplotlib patches; nothing is rasterised.
Layout:
  Top row    -> the NIDS pipeline (PCAP/flow ingestion ... result reporter).
  Middle     -> diagnostics collector capturing the per-stage metrics.
  Bottom row -> five canonical deployment placements.
"""
from __future__ import annotations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or ROOT / "outputs" / "paper") / "figures" / "cn_final" / "fig_graphical_abstract_network_pipeline.pdf"
OUT.parent.mkdir(parents=True, exist_ok=True)

# ----- canvas
fig = plt.figure(figsize=(11.0, 6.6))
ax = fig.add_subplot(111)
ax.set_xlim(0, 100)
ax.set_ylim(0, 66)
ax.set_aspect("equal")
ax.axis("off")

C_STAGE = "#dde8f5"
C_STAGE_EDGE = "#1f4e79"
C_DIAG = "#fde2c4"
C_DIAG_EDGE = "#a14f00"
C_PLACE = "#e3f0d6"
C_PLACE_EDGE = "#3a6c1f"
C_METRIC = "#fff3b0"
C_METRIC_EDGE = "#8a6a08"

def box(x, y, w, h, text, fc, ec, *, fs=8.5, bold=True):
    p = FancyBboxPatch((x, y), w, h,
                        boxstyle="round,pad=0.18,rounding_size=0.6",
                        linewidth=0.9, edgecolor=ec, facecolor=fc)
    ax.add_patch(p)
    ax.text(x + w / 2, y + h / 2, text,
            ha="center", va="center", fontsize=fs,
            fontweight="bold" if bold else "regular", color="black")

def arrow(x1, y1, x2, y2, *, color="#1f4e79", lw=1.1, style="-|>"):
    a = FancyArrowPatch((x1, y1), (x2, y2),
                         arrowstyle=style, mutation_scale=14,
                         linewidth=lw, color=color)
    ax.add_patch(a)

# ----- title strip
ax.text(50, 63.4,
        "AI-IDS-Analyzer: a deployment-oriented streaming evaluation framework for NIDS",
        ha="center", va="center", fontsize=11.2, fontweight="bold")
ax.text(50, 60.8,
        "Two measured modes, never mixed: full PCAP-to-alert trace replay (Mode A) "
        "and controlled-rate post-ingest open-loop stress (Mode B); "
        "tail latency, queue drops vs deadline misses, exact per-event accounting",
        ha="center", va="center", fontsize=8.4, style="italic")

# ----- Mode A row (full PCAP-to-alert chain)
stages = [
    ("PCAP /\nFlow Stream",      2.0),
    ("Packet\nDecode",          14.2),
    ("Flow Aggr.\n& Windows",   26.4),
    ("Feature\nExtraction",     38.6),
    ("Pre-\nprocessing",        50.8),
    ("Bounded\nQueue",          63.0),
    ("Model\nInference",        75.2),
    ("Alert /\nReport",         87.4),
]
sw, sh = 10.6, 6.0
sy = 49.0
ax.text(2.0, sy + sh + 1.6,
        "Mode A — full PCAP-to-alert trace replay "
        "(schedule = trace timestamps / causal emission times)",
        ha="left", va="center", fontsize=8.6, fontweight="bold",
        color=C_STAGE_EDGE)
prev_x_right = None
for label, x in stages:
    box(x, sy, sw, sh, label, C_STAGE, C_STAGE_EDGE)
    if prev_x_right is not None:
        arrow(prev_x_right + 0.3, sy + sh / 2, x - 0.3, sy + sh / 2)
    prev_x_right = x + sw

# ----- Mode B row (post-ingest open-loop stress)
C_B = "#e9def5"
C_B_EDGE = "#5b2d8c"
by = 38.0
ax.text(2.0, by + sh + 1.6,
        "Mode B — controlled-rate post-ingest open-loop stress "
        "(prepared causal windows; separate pinned producer, "
        "500–10,000 windows/s; not PCAP decoding)",
        ha="left", va="center", fontsize=8.6, fontweight="bold",
        color=C_B_EDGE)
bstages = [
    ("Prepared\nCausal Windows",  2.0, 14.6),
    ("Open-Loop\nProducer",      20.6, 12.6),
    ("Bounded\nQueue",           63.0, 10.6),
    ("Model\nInference",         75.2, 10.6),
    ("Alert /\nReport",          87.4, 10.6),
]
prev = None
for label, x, w in bstages:
    box(x, by, w, sh, label, C_B, C_B_EDGE)
    if prev is not None:
        arrow(prev + 0.3, by + sh / 2, x - 0.3, by + sh / 2,
              color=C_B_EDGE)
    prev = x + w
ax.text(48.2, by + sh / 2 + 1.2, "tail-drop admission,\nno backpressure",
        ha="center", va="center", fontsize=7.2, color=C_B_EDGE,
        style="italic")

# ----- diagnostics collector below the two mode rows
diag_y = 26.5
box(11.0, diag_y, 70.0, 5.8,
    "Diagnostics Collector (both modes)\n"
    "p50/p95/p99/p99.9 latency $\\cdot$ offered vs achieved rate\n"
    "drops $\\neq$ deadline misses $\\cdot$ completion@end vs drain",
    C_DIAG, C_DIAG_EDGE, fs=7.4)
# arrows from the Mode B row down to the diagnostics box
for _, x, w in bstages[1:]:
    arrow(x + w / 2, by - 0.2, x + w / 2, diag_y + 5.8 + 0.2,
          color=C_DIAG_EDGE, lw=0.7, style="-")

# right-side metric callout
box(83.5, diag_y + 1.0, 14.5, 3.8,
    "composed\nplacement budget",
    C_METRIC, C_METRIC_EDGE, fs=8.0)
arrow(81.0, diag_y + 5.8 / 2 + 1.5, 83.4, diag_y + 5.8 / 2 + 1.5,
      color=C_DIAG_EDGE, lw=0.7, style="-")

# ----- deployment placements row
plc = [
    ("Edge Probe",            3.0),
    ("SDN Controller",       22.0),
    ("NFV Security\nFunction", 41.0),
    ("Central SOC",          61.0),
    ("PDP\nPrefilter",       80.0),
]
pw, ph = 17.0, 7.5
py = 8.5
for label, x in plc:
    box(x, py, pw, ph, label, C_PLACE, C_PLACE_EDGE, fs=9.0)

# arrows: diagnostics -> placement budget consumers
for _, x in plc:
    arrow(x + pw / 2, py + ph + 0.3, x + pw / 2, diag_y - 0.2,
          color=C_PLACE_EDGE, lw=0.7, style="-")

# row labels
ax.text(0.4, sy + sh / 2, "Mode A",     ha="left", va="center",
        fontsize=8.2, color=C_STAGE_EDGE, fontweight="bold", rotation=90)
ax.text(0.4, by + sh / 2, "Mode B",     ha="left", va="center",
        fontsize=8.2, color=C_B_EDGE, fontweight="bold", rotation=90)
ax.text(0.4, diag_y + 5.8 / 2, "Diagnostics", ha="left", va="center",
        fontsize=8.2, color=C_DIAG_EDGE,  fontweight="bold", rotation=90)
ax.text(0.4, py + ph / 2, "Placements",   ha="left", va="center",
        fontsize=8.2, color=C_PLACE_EDGE, fontweight="bold", rotation=90)

# bottom footnote / disclaimer
ax.text(50, 2.0,
        "Placement budgets are an analytical composition of measured per-stage compute and assumed per-hop transport overheads;\n"
        "they are a feasibility-screening tool rather than a hardware-in-the-loop SDN / NFV / P4 deployment.",
        ha="center", va="center", fontsize=7.5, color="#444444", style="italic")

fig.tight_layout(pad=0.5)
fig.savefig(OUT, format="pdf", bbox_inches="tight")
print(f"wrote {OUT}")
