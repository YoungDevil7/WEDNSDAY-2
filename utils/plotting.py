"""Publication-grade plotting utilities for Wednesday sandbox performance graphs.

Functions:
- set_pub_style(): apply matplotlib rcParams for academic figures.
- plot_sandbox_performance(records, out_path, dpi=300): produce a bimodal figure
  showing latency (ms) and score over mutation index, with clear labels and markers.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Mapping, Any
import math

import matplotlib
import matplotlib.pyplot as plt
import numpy as np


def set_pub_style(fontsize: int = 10) -> None:
    """Apply publication-friendly matplotlib rcParams."""
    matplotlib.rcParams.update(
        {
            "figure.dpi": 300,
            "savefig.dpi": 300,
            "font.size": fontsize,
            "axes.titlesize": fontsize + 2,
            "axes.labelsize": fontsize,
            "xtick.labelsize": fontsize - 1,
            "ytick.labelsize": fontsize - 1,
            "legend.fontsize": fontsize - 1,
            "lines.linewidth": 1.2,
            "axes.linewidth": 0.8,
            "grid.linewidth": 0.5,
            "grid.color": "#cccccc",
            "axes.grid": True,
            "grid.alpha": 0.7,
            "figure.constrained_layout.use": True,
        }
    )


def _ensure_output_dir(out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)


def plot_sandbox_performance(
    records: Iterable[Mapping[str, Any]],
    out_path: str | Path,
    dpi: int = 300,
) -> Path:
    """Create a publication-grade figure for sandbox performance.

    records: iterable of dict-like with keys:
      - 'mutation_idx' (int) or use implicit index
      - 'timestamp' optional
      - 'latency_ms' (float)
      - 'score' (float)
      - 'accepted' (bool)
      - 'branch_name' optional

    Output: saves both PNG and PDF to out_path (without extension provided)
    and returns the PNG path.
    """
    set_pub_style()
    out = Path(out_path)
    _ensure_output_dir(out)

    recs = list(records)
    if not recs:
        raise ValueError("no records provided")

    # build arrays
    idx = np.array([r.get("mutation_idx", i) for i, r in enumerate(recs)])
    latency = np.array([float(r.get("latency_ms", math.nan)) for r in recs])
    score = np.array([float(r.get("score", math.nan)) for r in recs])
    accepted = np.array([bool(r.get("accepted", False)) for r in recs])
    branches = [str(r.get("branch_name", "")) for r in recs]

    # Primary figure
    fig, ax1 = plt.subplots(figsize=(7.2, 4.2), dpi=dpi)

    # Latency as bars with bimodal marker overlay for accepted vs rejected
    width = 0.6
    ax1.bar(idx, latency, width=width, color="#e6f2ff", edgecolor="#8fbce6")
    ax1.set_ylabel("Latency (ms)", color="#08306b")
    ax1.set_xlabel("Mutation Index")

    # Highlight accepted with large filled markers and rejected with hollow markers
    accepted_idx = idx[accepted]
    accepted_lat = latency[accepted]
    rejected_idx = idx[~accepted]
    rejected_lat = latency[~accepted]

    ax1.scatter(
        accepted_idx,
        accepted_lat,
        marker="o",
        s=80,
        color="#08519c",
        label="accepted",
        zorder=5,
        edgecolor="white",
    )
    ax1.scatter(
        rejected_idx,
        rejected_lat,
        marker="X",
        s=70,
        facecolors="none",
        edgecolors="#ef3b2c",
        label="rejected",
        zorder=5,
    )

    # secondary axis for score
    ax2 = ax1.twinx()
    ax2.plot(idx, score, color="#238b45", marker="s", markersize=5, linestyle="-", linewidth=1.2, label="score")
    ax2.set_ylabel("Branch Score", color="#006d2c")

    # Annotations and style
    ax1.set_title("Sandbox Mutation Performance — Latency and Score")
    ax1.set_ylim(bottom=0)
    if np.all(np.isnan(score)):
        ax2.set_visible(False)
    else:
        # scale score y to nice round numbers
        ymin, ymax = np.nanmin(score), np.nanmax(score)
        pad = (ymax - ymin) * 0.12 if ymax > ymin else 0.1
        ax2.set_ylim(ymin - pad, ymax + pad)

    # Legend
    handles1, labels1 = ax1.get_legend_handles_labels()
    handles2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(handles1 + handles2, labels1 + labels2, loc="upper left", frameon=True)

    # Improve ticks
    ax1.set_xticks(idx)
    ax1.set_xticklabels([str(int(i)) for i in idx], rotation=45)

    # Save both PDF and PNG
    png_path = out.with_suffix(".png")
    pdf_path = out.with_suffix(".pdf")
    fig.savefig(png_path, dpi=dpi)
    fig.savefig(pdf_path)
    plt.close(fig)
    return png_path
