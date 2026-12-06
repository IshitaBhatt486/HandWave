"""Draw the confusion matrix from results/hagrid/summary.json.

    python benchmarks/plot_confusion.py

Each row is one real gesture in percent. Run benchmark_hagrid.py first for new numbers.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

FOLDER = Path(__file__).parent / "results" / "hagrid"


def main():
    confusion = json.loads((FOLDER / "summary.json").read_text(encoding="utf-8"))["confusion"]
    columns, rows = confusion["labels"], confusion["rows"]
    counts = np.array([[row[c] for c in columns] for row in rows.values()], float)
    share = 100 * counts / counts.sum(axis=1, keepdims=True)
    figure, axis = plt.subplots(figsize=(9, 4.8), layout="constrained")
    axis.imshow(np.sqrt(share), cmap="Blues", vmin=0, vmax=10, aspect="auto")  # the root keeps small mistakes visible
    for i, j in np.ndindex(share.shape):
        if counts[i, j]:
            axis.text(j, i, f"{share[i, j]:.1f}%", ha="center", va="center", fontsize=9, color="white" if share[i, j] > 45 else "#191919")
    axis.set_xticks(range(len(columns)), columns, rotation=25, ha="right")
    axis.set_yticks(range(len(rows)), [f"{name} ({int(n)})" for name, n in zip(rows, counts.sum(axis=1))])
    axis.axvline(len(columns) - 2.5, color="white", lw=4)
    axis.set(xlabel="HandWave said", ylabel="The hand showed")
    axis.spines[:].set_visible(False)
    figure.savefig(FOLDER / "confusion.png", dpi=150)
    n = len(rows)
    right, wrong = np.trace(counts[:, :n]), counts[:, :n].sum() - np.trace(counts[:, :n])
    print(f"right {right:.0f}, another gesture {wrong:.0f}, no gesture {counts[:, n].sum():.0f}, no hand {counts[:, n + 1].sum():.0f} of {counts.sum():.0f}")


if __name__ == "__main__":
    main()
