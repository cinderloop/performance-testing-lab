"""The lab's one chart style: palette, fonts, sizes, and how charts are saved.

Every experiment chart uses this module, so they look alike and stay readable at phone width:
- figures are FIG_WIDTH_IN wide, with panels stacked vertically rather than side by side;
- text is at least 9 pt at that width;
- each chart is saved twice, as PNG (for pages) and SVG (for print and zooming), with a caption
  naming the runs its data came from.

Colours: categorical series use SERIES in order and never cycle; ink, muted text, gridlines and the
surface are shared. Text is never drawn in a series colour.

Two environment variables, for copies made outside the repo (for example an article's images):
- PERFLAB_CHART_THEME=series uses the article series' palette and font instead of the lab's;
- PERFLAB_CHART_DIR=<dir> writes the PNG and SVG there instead of next to the experiment docs.
Neither changes what a chart shows.
"""

from __future__ import annotations

import os
import textwrap
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

# Palette
INK = "#0b0b0b"
MUTED = "#52514e"
SURFACE = "#fcfcfb"
GRID = "#e6e6e4"
BAND = "#f0f0ee"  # shaded spans and alternate rows
BLUE = "#2a78d6"
ORANGE = "#eb6834"
GREEN = "#1f9e74"
SERIES = (BLUE, ORANGE, GREEN)
FONT_FAMILY: list[str] = ["DejaVu Sans"]

# The article series' palette (article/performance-series/images/STYLE.md in the author's notes):
# white background, ink #1E2633, primary #2F5BEA, accent #E8890C.
if os.environ.get("PERFLAB_CHART_THEME") == "series":
    INK, MUTED, SURFACE, GRID, BAND = "#1E2633", "#5B6575", "#FFFFFF", "#D5DAE3", "#F4F6FA"
    BLUE, ORANGE, GREEN = "#2F5BEA", "#E8890C", "#1F9E74"
    SERIES = (BLUE, ORANGE, GREEN)
    FONT_FAMILY = ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"]

# Sizes
FIG_WIDTH_IN = 7.0
DPI = 200  # PNG: 1400 px wide
FONT = 10.0
SMALL = 9.0  # annotations, ticks, legends: the smallest text on a chart
CAPTION = 8.0
CAPTION_CHARS = 96  # characters per caption line at FIG_WIDTH_IN


def setup() -> Any:
    """Select the non-interactive backend, apply the style, and return matplotlib.pyplot."""
    import matplotlib  # noqa: PLC0415 (only charts need it; keeps analysis imports light)

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    plt.rcParams.update(
        {
            "font.size": FONT,
            "font.family": "sans-serif",
            "font.sans-serif": FONT_FAMILY,
            "axes.titlesize": FONT + 1,
            "axes.titlelocation": "left",
            "axes.titlecolor": INK,
            "axes.labelsize": FONT,
            "axes.labelcolor": INK,
            "axes.edgecolor": MUTED,
            "axes.facecolor": SURFACE,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.axisbelow": True,
            "axes.grid": False,
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "xtick.labelsize": SMALL,
            "ytick.labelsize": SMALL,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "legend.fontsize": SMALL,
            "legend.frameon": False,
            "figure.facecolor": SURFACE,
            "savefig.facecolor": SURFACE,
            "lines.linewidth": 2.0,
            "svg.hashsalt": "perflab",  # stable SVG ids, so regenerating doesn't churn diffs
        }
    )
    return plt


def figure(rows: int = 1, row_height_in: float = 3.2, **kwargs: Any) -> tuple[Figure, Any]:
    """A figure FIG_WIDTH_IN wide with `rows` panels stacked vertically."""
    plt = setup()
    fig, axes = plt.subplots(rows, 1, figsize=(FIG_WIDTH_IN, row_height_in * rows), **kwargs)
    return fig, axes


def grid(ax: Axes, axis: Literal["both", "x", "y"] = "y") -> None:
    ax.grid(axis=axis, color=GRID)


def caption_text(runs: Sequence[str], note: str | None = None) -> str:
    label = "Run" if len(runs) == 1 else f"Runs ({len(runs)})"
    text = f"{label}: {', '.join(runs)}." if runs else ""
    if note:
        text = f"{text} {note}".strip()
    return "\n".join(textwrap.wrap(text, CAPTION_CHARS, break_on_hyphens=False))


def save(fig: Figure, png: Path, runs: Sequence[str], note: str | None = None) -> list[Path]:
    """Save PNG and SVG side by side, with a caption naming the source runs under the chart."""
    out_dir = os.environ.get("PERFLAB_CHART_DIR")
    if out_dir:
        png = Path(out_dir) / png.name
    text = caption_text(runs, note)
    if text:
        fig.text(0.01, -0.01, text, ha="left", va="top", fontsize=CAPTION, color=MUTED)
    svg = png.with_suffix(".svg")
    fig.savefig(png, dpi=DPI, bbox_inches="tight", pad_inches=0.15, metadata={"Software": None})
    fig.savefig(svg, bbox_inches="tight", pad_inches=0.15, metadata={"Date": None})
    import matplotlib.pyplot as plt  # noqa: PLC0415

    plt.close(fig)
    return [png, svg]
