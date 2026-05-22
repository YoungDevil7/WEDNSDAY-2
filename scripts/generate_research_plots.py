#!/usr/bin/env python3
"""Generate reproducibility plots from the frozen telemetry dataset."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / ".artifacts" / "frozen_telemetry_dataset.csv"
DEFAULT_OUTPUT = ROOT / "plots"


def _ensure_numeric(frame: pd.DataFrame) -> pd.DataFrame:
    for column in ["semantic_ms", "behavioral_ms", "rollback_ms", "total_latency_ms", "accepted"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce").fillna(0.0)
    return frame


def _save_hist(frame: pd.DataFrame, column: str, title: str, out_path: Path, bins: int = 12) -> None:
    plt.figure(figsize=(7, 4))
    frame[column].plot.hist(bins=bins)
    plt.title(title)
    plt.xlabel("ms")
    plt.tight_layout()
    plt.savefig(out_path)
    plt.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate research plots")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="CSV dataset path")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT, help="plot output directory")
    args = parser.parse_args()

    if not args.input.exists():
        raise SystemExit(f"dataset not found: {args.input}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    frame = _ensure_numeric(pd.read_csv(args.input))

    _save_hist(frame, "semantic_ms", "Semantic latency ms", args.output_dir / "semantic_ms.png")
    _save_hist(frame, "behavioral_ms", "Behavioral latency ms", args.output_dir / "behavioral_ms.png")
    _save_hist(frame, "rollback_ms", "Rollback latency ms", args.output_dir / "rollback_ms.png", bins=8)
    _save_hist(frame, "total_latency_ms", "Total latency ms", args.output_dir / "total_latency_ms.png")

    plt.figure(figsize=(6, 4))
    accepted = frame["accepted"].value_counts().sort_index()
    accepted.index = accepted.index.map({0: "rejected", 1: "accepted"})
    accepted.plot.bar(color=["#c62828", "#2e7d32"])
    plt.title("Accepted vs Rejected")
    plt.tight_layout()
    plt.savefig(args.output_dir / "accepted_vs_rejected.png")
    plt.close()

    plt.figure(figsize=(7, 4))
    causes = frame["status"].fillna("UNKNOWN").value_counts().head(10)
    causes.plot.barh(color="#546e7a")
    plt.title("Top outcome states")
    plt.tight_layout()
    plt.savefig(args.output_dir / "outcome_states.png")
    plt.close()

    print(f"Plots written to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())