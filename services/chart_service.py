"""Dependency-free SVG charts for the Reports tab (FR-20)."""
from markupsafe import Markup, escape

PALETTE = ["#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#76b7b2", "#b07aa1", "#edc948"]
W, H, PAD_L, PAD_B, PAD_T = 640, 260, 44, 36, 16


def _frame(inner, title):
    return Markup(
        f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{escape(title)}" '
        f'class="chart" xmlns="http://www.w3.org/2000/svg">{inner}</svg>')


def _axes(max_value):
    top = max(max_value, 1)
    parts = [f'<line x1="{PAD_L}" y1="{H - PAD_B}" x2="{W - 8}" y2="{H - PAD_B}" stroke="#888"/>',
             f'<line x1="{PAD_L}" y1="{PAD_T}" x2="{PAD_L}" y2="{H - PAD_B}" stroke="#888"/>']
    for i in range(0, 5):
        value = top * i / 4
        y = H - PAD_B - (H - PAD_B - PAD_T) * i / 4
        parts.append(f'<text x="{PAD_L - 6}" y="{y + 4:.0f}" text-anchor="end" '
                     f'font-size="10" fill="#555">{value:g}</text>')
        parts.append(f'<line x1="{PAD_L}" y1="{y:.0f}" x2="{W - 8}" y2="{y:.0f}" '
                     f'stroke="#e5e5e5"/>')
    return "".join(parts), top


def bar_chart(labels, values, title):
    axes, top = _axes(max(values) if values else 0)
    slot = (W - PAD_L - 8) / max(len(values), 1)
    bars = []
    for i, (label, value) in enumerate(zip(labels, values)):
        height = (H - PAD_B - PAD_T) * value / top
        x = PAD_L + i * slot + slot * 0.15
        bars.append(
            f'<rect x="{x:.1f}" y="{H - PAD_B - height:.1f}" width="{slot * 0.7:.1f}" '
            f'height="{height:.1f}" fill="{PALETTE[0]}"><title>{escape(label)}: {value}</title></rect>'
            f'<text x="{x + slot * 0.35:.1f}" y="{H - PAD_B + 14}" text-anchor="middle" '
            f'font-size="10" fill="#333">{escape(label)}</text>')
    return _frame(axes + "".join(bars), title)


def stacked_area_chart(labels, series, title):
    """series: {name: [values...]} stacked in dict order (cumulative flow)."""
    n = len(labels)
    totals = [sum(s[i] for s in series.values()) for i in range(n)]
    axes, top = _axes(max(totals) if totals else 0)
    step = (W - PAD_L - 8) / max(n - 1, 1)

    def y_of(v):
        return H - PAD_B - (H - PAD_B - PAD_T) * v / top

    layers, base = [], [0] * n
    for idx, (name, values) in enumerate(series.items()):
        upper = [base[i] + values[i] for i in range(n)]
        top_pts = [f"{PAD_L + i * step:.1f},{y_of(upper[i]):.1f}" for i in range(n)]
        bottom_pts = [f"{PAD_L + i * step:.1f},{y_of(base[i]):.1f}" for i in reversed(range(n))]
        layers.append(f'<polygon points="{" ".join(top_pts + bottom_pts)}" '
                      f'fill="{PALETTE[idx % len(PALETTE)]}" opacity="0.85">'
                      f'<title>{escape(name)}</title></polygon>')
        base = upper
    ticks = "".join(
        f'<text x="{PAD_L + i * step:.1f}" y="{H - PAD_B + 14}" text-anchor="middle" '
        f'font-size="9" fill="#333">{escape(labels[i])}</text>'
        for i in range(0, n, max(n // 7, 1)))
    legend = "".join(
        f'<rect x="{PAD_L + i * 105}" y="2" width="10" height="10" fill="{PALETTE[i % len(PALETTE)]}"/>'
        f'<text x="{PAD_L + i * 105 + 14}" y="11" font-size="10" fill="#333">{escape(name)}</text>'
        for i, name in enumerate(series))
    return _frame(axes + "".join(layers) + ticks + legend, title)
