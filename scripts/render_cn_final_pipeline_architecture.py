#!/usr/bin/env python3
"""Render the body Figure 1 — Streaming NIDS evaluation pipeline.

Output:
  paper/figures/cn_final/fig_pipeline_architecture_final.pdf

This figure depicts the same NIDS streaming pipeline that the
graphical abstract summarises but in a layout that fits the body of
the paper: two parallel ingestion paths (PCAP, flow), a single shared
post-ingest pipeline (window aggregation -> feature extraction ->
preprocessing -> model inference -> reporting), a diagnostics
collector below, and the five deployment placements at the bottom.
The figure is drawn with matplotlib patches and saved as a vector PDF.
"""
from __future__ import annotations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or ROOT / "outputs" / "paper") / "figures" / "cn_final" / "fig_pipeline_architecture_final.pdf"
OUT.parent.mkdir(parents=True, exist_ok=True)

# ----- canvas
fig = plt.figure(figsize=(8.5, 6.6))
ax = fig.add_subplot(111)
ax.set_xlim(0, 100)
ax.set_ylim(0, 80)
ax.set_aspect("equal")
ax.axis("off")

# colors
C_PCAP = "#cfe2f3"; C_PCAP_E = "#1f4e79"
C_FLOW = "#fff2cc"; C_FLOW_E = "#996c00"
C_SHARED = "#dde8f5"; C_SHARED_E = "#1f4e79"
C_DIAG = "#fde2c4"; C_DIAG_E = "#a14f00"
C_PLACE = "#e3f0d6"; C_PLACE_E = "#3a6c1f"
C_METRIC = "#fff3b0"; C_METRIC_E = "#8a6a08"

def box(x, y, w, h, text, fc, ec, *, fs=8.6, bold=True):
    p = FancyBboxPatch((x, y), w, h,
                        boxstyle="round,pad=0.18,rounding_size=0.6",
                        linewidth=0.9, edgecolor=ec, facecolor=fc)
    ax.add_patch(p)
    ax.text(x + w/2, y + h/2, text, ha="center", va="center",
            fontsize=fs, fontweight="bold" if bold else "normal", color="black")

def arrow(x1, y1, x2, y2, *, color="#333333", lw=1.0, style="-|>"):
    a = FancyArrowPatch((x1, y1), (x2, y2),
                         arrowstyle=style, mutation_scale=12,
                         linewidth=lw, color=color)
    ax.add_patch(a)

# ----- title
ax.text(50, 76, "Streaming NIDS evaluation pipeline in AI-IDS-Analyzer",
        ha="center", va="center", fontsize=11, fontweight="bold")

# ----- Row 1: two ingestion paths
# PCAP path on the left
box(4, 64, 24, 7, "PCAP-level path\nraw capture", C_PCAP, C_PCAP_E)
box(4, 56, 24, 6, "Packet Decode\n(dpkt / scapy)", C_PCAP, C_PCAP_E, fs=8.2)
# Flow path on the right
box(72, 64, 24, 7, "Flow-level path\nCSV / flow record", C_FLOW, C_FLOW_E)
box(72, 56, 24, 6, "Flow Reader\n(NFStream / CICFlowMeter)", C_FLOW, C_FLOW_E, fs=8.2)

# arrows from the headers to their immediate next stage
arrow(16, 64, 16, 62.2, color=C_PCAP_E)
arrow(84, 64, 84, 62.2, color=C_FLOW_E)

# ----- Row 2: shared post-ingest pipeline (centered)
shared_y = 44
boxes = [
    (4,  shared_y, 19, 8, "Window /\nFlow Aggregation"),
    (25, shared_y, 15, 8, "Feature\nExtraction"),
    (42, shared_y, 13, 8, "Pre-\nprocessing"),
    (57, shared_y, 13, 8, "Bounded\nQueue"),
    (72, shared_y, 13, 8, "Model\nInference"),
    (87, shared_y, 9, 8, "Alert /\nReport"),
]
prev_x = None
for (x, y, w, h, label) in boxes:
    box(x, y, w, h, label, C_SHARED, C_SHARED_E)
    if prev_x is not None:
        arrow(prev_x + 0.3, y + h/2, x - 0.3, y + h/2, color=C_SHARED_E)
    prev_x = x + w

# arrows from the two ingest paths into the first shared stage
arrow(16, 56, 16, shared_y + 8.2, color=C_PCAP_E)
arrow(84, 56, 84, shared_y + 8.2, color=C_FLOW_E)
# also let the flow-level path bypass packet decode straight into window aggregation
arrow(96, 60, 96, shared_y + 4, color=C_FLOW_E, style="->", lw=0.8)

# ----- Row 3: diagnostics collector
diag_y = 28
box(4, diag_y, 76, 8,
    "Diagnostics Collector\n"
    "p50/p95/p99/p99.9 latency $\\cdot$ offered vs achieved rate\n"
    "queue drops $\\neq$ deadline misses $\\cdot$ backlog $\\cdot$ peak RSS",
    C_DIAG, C_DIAG_E, fs=7.8)
# right callout: composed placement budget
box(82, diag_y + 2, 14, 4,
    "composed\nplacement\nbudget", C_METRIC, C_METRIC_E, fs=7.8)
arrow(80.2, diag_y + 4, 81.8, diag_y + 4, color=C_DIAG_E, lw=0.8, style="-")

# arrows from every shared-pipeline stage down to diagnostics
for (x, y, w, h, _) in boxes[1:]:
    arrow(x + w/2, y - 0.2, x + w/2, diag_y + 8 + 0.2, color=C_DIAG_E, lw=0.7, style="-")

# ----- Row 4: deployment placements
py = 8; ph = 8
plc = [
    (3,  "Edge Probe"),
    (22, "SDN Controller"),
    (43, "NFV VNF"),
    (62, "Central SOC"),
    (81, "PDP Prefilter"),
]
for x, label in plc:
    box(x, py, 16, ph, label, C_PLACE, C_PLACE_E, fs=9.0)
    # diagnostics -> placement consumer
    arrow(x + 8, py + ph + 0.3, x + 8, diag_y - 0.2, color=C_PLACE_E, lw=0.7, style="-")

# ----- row labels (left margin)
ax.text(0.4, 60,        "Ingest",       ha="left", va="center", fontsize=7.6, rotation=90, color="#333333", fontweight="bold")
ax.text(0.4, shared_y+4, "Pipeline",    ha="left", va="center", fontsize=7.6, rotation=90, color="#333333", fontweight="bold")
ax.text(0.4, diag_y+4,   "Diagnostics", ha="left", va="center", fontsize=7.6, rotation=90, color="#333333", fontweight="bold")
ax.text(0.4, py+ph/2,    "Placements",  ha="left", va="center", fontsize=7.6, rotation=90, color="#333333", fontweight="bold")

# ----- bottom disclaimer
ax.text(50, 1.5,
        "Placement budgets are an analytical composition of measured per-stage compute and assumed per-hop transport overheads;\n"
        "they are a feasibility-screening tool rather than a hardware-in-the-loop SDN / NFV / P4 deployment.",
        ha="center", va="center", fontsize=7.0, color="#444444", style="italic")

fig.tight_layout(pad=0.5)
fig.savefig(OUT, format="pdf", bbox_inches="tight")
print(f"wrote {OUT}")
