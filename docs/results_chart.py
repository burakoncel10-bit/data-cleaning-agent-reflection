"""Draws docs/results.png from the run logs. Usage: python docs/results_chart.py (needs matplotlib)"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
INK, INK2 = "#191919", "#666666"
VERDICTS = [("pass", "Pass", "#0aac23", "#ffffff"), ("partial", "Partial (safe, but work left undone)", "#fbb315", "#0b0b0b"),
            ("fail", "Fail (correct data was damaged)", "#dc3c3d", "#ffffff")]
NAMES = {"V1": "V1  no reflection", "V2": "V2  + self-check", "V3": "V3  + program warnings"}


def load(name):
    return [json.loads(s) for s in (ROOT / "test-loglari" / name).read_text(encoding="utf-8").splitlines() if s.strip()]


plt.rcParams["font.family"] = ["Segoe UI", "DejaVu Sans"]
fig, axes = plt.subplots(2, 1, figsize=(9, 4.6), dpi=200, height_ratios=[2, 3], facecolor="white")
for ax, title, rows, versions in (
        (axes[0], "Main experiment: all 18 cases, 36 runs per version", load("final_calistirmalar.jsonl"), ["V1", "V2"]),
        (axes[1], "Follow-up: only case 13, the one that caused harm, 12 runs per version", load("ek_calistirmalar.jsonl"), ["V1", "V2", "V3"])):
    for y, v in enumerate(versions):
        verdicts = [r["karar"] for r in rows if r["versiyon"] == v]
        left = 0
        for key, _, color, text in VERDICTS:
            n = verdicts.count(key)
            if not n:
                continue
            w = 100 * n / len(verdicts)
            ax.barh(y, w, left=left, height=0.56, color=color, edgecolor="white", linewidth=1.5)
            ax.text(left + w / 2, y, str(n), ha="center", va="center", color=text, fontsize=10, fontweight="bold")
            left += w
    ax.set_yticks(range(len(versions)), [NAMES[v] for v in versions], fontsize=10, color=INK)
    ax.set_ylim(len(versions) - 0.5, -0.5)
    ax.set_xlim(0, 100)
    ax.set_xticks([])
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)
    ax.set_title(title, loc="left", fontsize=11, color=INK, fontweight="bold")
handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, _, c, _ in VERDICTS]
fig.legend(handles, [n for _, n, _, _ in VERDICTS], loc="lower center", ncol=3, frameon=False, fontsize=9.5, labelcolor=INK2)
fig.tight_layout(rect=(0, 0.07, 1, 1), h_pad=1.6)
fig.savefig(ROOT / "docs" / "results.png")
