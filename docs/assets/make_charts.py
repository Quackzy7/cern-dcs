"""Generate the SVG diagrams and charts used in the ATLAS DCS guide.

The charts use only the Python standard library so they can be regenerated
without extra dependencies.  The data is the real LAr crate H15 temperature
series from 1 June 2026 (production target ATONR_ADG).
"""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent

FONT = (
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, "
    "sans-serif"
)
MONO = "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace"

NAVY = "#0f172a"
SLATE = "#475569"
MUTED = "#64748b"
LINE = "#cbd5e1"
GRID = "#e2e8f0"
BLUE = "#2563eb"
BLUE_LIGHT = "#dbeafe"
TEAL = "#0d9488"
TEAL_LIGHT = "#ccfbf1"
AMBER = "#d97706"
AMBER_LIGHT = "#fef3c7"
GREEN = "#16a34a"
GREEN_LIGHT = "#dcfce7"
RED = "#dc2626"
RED_LIGHT = "#fee2e2"
WHITE = "#ffffff"


def svg_start(width: int, height: int, title: str) -> str:
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">
<defs>
  <style>
    text {{ font-family: {FONT}; }}
    .title {{ font-size: 21px; font-weight: 700; fill: {NAVY}; }}
    .subtitle {{ font-size: 13px; fill: {MUTED}; }}
    .label {{ font-size: 12px; fill: {SLATE}; }}
    .small {{ font-size: 11px; fill: {MUTED}; }}
    .axis {{ font-size: 11px; fill: {MUTED}; }}
    .box-title {{ font-size: 15px; font-weight: 650; }}
    .box-sub {{ font-size: 12px; }}
    .note {{ font-size: 11px; fill: {MUTED}; }}
    .mono {{ font-family: {MONO}; font-size: 11px; }}
  </style>
</defs>
<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" fill="{WHITE}" stroke="{GRID}"/>
'''


def svg_end() -> str:
    return "</svg>\n"


def text(x: float, y: float, value: str, cls: str = "label", anchor: str = "start", weight: str | None = None) -> str:
    extra = f' font-weight="{weight}"' if weight else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}"{extra}>{escape(value)}</text>'


def rect(x: float, y: float, w: float, h: float, fill: str, stroke: str = "none", rx: float = 10, opacity: float = 1.0) -> str:
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
        f'fill="{fill}" stroke="{stroke}" opacity="{opacity}"/>'
    )


def line(x1: float, y1: float, x2: float, y2: float, stroke: str = LINE, width: float = 1.0, dash: str | None = None) -> str:
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{width}"{d}/>'


def arrow(x1: float, y1: float, x2: float, y2: float, stroke: str = MUTED, width: float = 1.6) -> str:
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
        f'stroke="{stroke}" stroke-width="{width}" marker-end="url(#arrow)"/>'
    )


def circle(x: float, y: float, r: float = 4, fill: str = BLUE, stroke: str = WHITE) -> str:
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'


def hierarchy() -> str:
    w, h = 960, 650
    parts = [svg_start(w, h, "The ATLAS DCS hierarchy")]
    parts.append(
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" '
        'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{MUTED}"/></marker></defs>'
    )
    parts.append(text(40, 42, "The hierarchy: from the detector to one signal", "title"))
    parts.append(text(40, 66, "Each level is a different kind of thing. The notes on the right say what it is not.", "subtitle"))

    items = [
        ("1", "ATLAS detector", "one 7,000-tonne instrument at CERN Point 1", NAVY, WHITE, "not a supercomputer"),
        ("2", "Subdetector", "LAr: the liquid argon calorimeter", BLUE_LIGHT, NAVY, "not 5–6 sensors"),
        ("3", "System", "ATLLARCLVTEMP: a WinCC OA control project", TEAL_LIGHT, NAVY, "not one physical box"),
        ("4", "Element", "crate_H15...T1.temperature: one named channel", AMBER_LIGHT, NAVY, "not always one sensor"),
        ("5", "Signal", "19.66, 19.51, 19.63, ... over time", GREEN_LIGHT, NAVY, "not an alarm"),
    ]
    box_x, box_w, box_h = 90, 650, 74
    tops = [100, 208, 316, 424, 532]
    connectors = ["contains", "contains", "contains", "produces"]
    for i, (num, name, sub, fill, fg, note) in enumerate(items):
        y = tops[i]
        parts.append(rect(box_x, y, box_w, box_h, fill, GRID, 14))
        parts.append(
            f'<circle cx="{box_x + 34}" cy="{y + 37}" r="16" fill="{WHITE}" opacity="0.75"/>'
        )
        parts.append(text(box_x + 34, y + 42, num, "box-title", "middle", "700"))
        parts.append(text(box_x + 68, y + 31, name, "box-title", "start", "700").replace('class="box-title"', f'class="box-title" fill="{fg}"'))
        parts.append(text(box_x + 68, y + 53, sub, "box-sub", "start"))
        parts[-1] = parts[-1].replace(f'fill="{SLATE}"', f'fill="{fg}"')
        # The subtitle uses the default .box-sub fill; override it explicitly.
        parts[-1] = parts[-1].replace('class="box-sub"', f'class="box-sub" fill="{fg}"')
        # Right-hand "not" note
        parts.append(rect(770, y + 18, 150, 38, RED_LIGHT, "none", 19))
        parts.append(text(845, y + 42, note, "small", "middle"))
        if i < 4:
            y2 = tops[i + 1]
            parts.append(arrow(box_x + box_w / 2, y + box_h + 4, box_x + box_w / 2, y2 - 4))
            parts.append(text(box_x + box_w / 2 + 12, y + box_h + 22, connectors[i], "note"))

    parts.append(text(40, 630, "The database stores the bottom two levels: the element (metadata) and the signal (archive rows).", "note"))
    parts.append(svg_end())
    return "".join(parts)


def data_flow() -> str:
    w, h = 960, 590
    parts = [svg_start(w, h, "DCS and physics data paths")]
    parts.append(
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" '
        'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{MUTED}"/></marker></defs>'
    )
    parts.append(text(40, 42, "Two data paths that are easy to confuse", "title"))
    parts.append(text(40, 66, "DCS is slow control. Physics readout is the fast collision data. This repository is the top path.", "subtitle"))

    # Lane labels
    parts.append(rect(40, 92, 880, 300, "#f8fafc", GRID, 16))
    parts.append(text(60, 120, "DCS: slow control  ·  this repository", "label", "start", "700"))
    parts.append(text(60, 140, "Seconds to minutes. Temperatures, voltages, gas, cooling, pressures, statuses.", "small"))

    # Top row boxes
    top_y, box_w, box_h = 170, 190, 58
    top_xs = [60, 275, 490, 705]
    top_boxes = [
        ("Physical sensor", "temperature, voltage, flow"),
        ("PLC / electronics", "reads and controls hardware"),
        ("WinCC OA element", "the named channel (DPE)"),
        ("Oracle archive", "long-term value history"),
    ]
    for x, (title, sub) in zip(top_xs, top_boxes):
        parts.append(rect(x, top_y, box_w, box_h, WHITE, LINE, 12))
        parts.append(text(x + 14, top_y + 25, title, "box-title", "start", "650"))
        parts.append(text(x + 14, top_y + 44, sub, "box-sub"))
        parts[-1] = parts[-1].replace('class="box-sub"', f'class="box-sub" fill="{MUTED}"')
    for i in range(3):
        parts.append(arrow(top_xs[i] + box_w + 4, top_y + box_h / 2, top_xs[i + 1] - 6, top_y + box_h / 2))

    # Snake down from Oracle to TimescaleDB
    parts.append(arrow(800, top_y + box_h + 4, 800, 296))
    parts.append(text(812, 278, "replication", "note"))

    # Bottom row of DCS lane (right to left)
    bottom_y = 300
    bottom_xs = [705, 490, 275, 60]
    bottom_boxes = [
        ("TimescaleDB", "time-series serving layer"),
        ("Backend", "translates commands to SQL"),
        ("Python client", "dcs_data / this repo"),
        ("Dashboard / ML", "plots, alerts, models"),
    ]
    for x, (title, sub) in zip(bottom_xs, bottom_boxes):
        parts.append(rect(x, bottom_y, box_w, box_h, WHITE, LINE, 12))
        parts.append(text(x + 14, bottom_y + 25, title, "box-title", "start", "650"))
        parts.append(text(x + 14, bottom_y + 44, sub, "box-sub"))
        parts[-1] = parts[-1].replace('class="box-sub"', f'class="box-sub" fill="{MUTED}"')
    for i in range(3):
        parts.append(arrow(bottom_xs[i] - 4, bottom_y + box_h / 2, bottom_xs[i + 1] + box_w + 6, bottom_y + box_h / 2))

    # Divider
    parts.append(line(40, 410, 920, 410, LINE, 1.2, "6 6"))
    parts.append(text(480, 404, "DCS is not physics data", "small", "middle"))

    # Physics lane
    parts.append(rect(40, 430, 880, 140, "#fffbeb", "#fde68a", 16))
    parts.append(text(60, 458, "Physics readout: the collision data", "label", "start", "700"))
    parts.append(text(60, 478, "Tens of millions of collisions per second. A different path, a different database, a different team.", "small"))

    phys_y, phys_w, phys_h = 500, 150, 52
    phys_xs = [60, 235, 410, 585, 760]
    phys_boxes = [
        ("Detector", "particle hits"),
        ("Trigger", "keep the interesting ones"),
        ("DAQ", "read out the detector"),
        ("CERN Grid", "store and process"),
        ("Physics analysis", "Higgs, SUSY, ..."),
    ]
    for x, (title, sub) in zip(phys_xs, phys_boxes):
        parts.append(rect(x, phys_y, phys_w, phys_h, WHITE, "#fcd34d", 12))
        parts.append(text(x + 12, phys_y + 23, title, "box-title", "start", "650"))
        parts.append(text(x + 12, phys_y + 41, sub, "box-sub"))
        parts[-1] = parts[-1].replace('class="box-sub"', f'class="box-sub" fill="{MUTED}"')
    for i in range(4):
        parts.append(arrow(phys_xs[i] + phys_w + 3, phys_y + phys_h / 2, phys_xs[i + 1] - 5, phys_y + phys_h / 2, "#d97706"))

    parts.append(svg_end())
    return "".join(parts)


def schema_tree() -> str:
    w, h = 960, 690
    parts = [svg_start(w, h, "One schema per subdetector")]
    parts.append(text(40, 42, "The database: one schema per subdetector", "title"))
    parts.append(text(40, 66, "A schema is a folder. Every folder exposes the same record set; the subdetector parameter chooses the folder.", "subtitle"))

    # Database header
    parts.append(rect(330, 92, 300, 58, NAVY, "none", 14))
    parts.append(text(480, 117, "TimescaleDB", "box-title", "middle", "700").replace('class="box-title"', f'class="box-title" fill="{WHITE}"'))
    parts.append(text(480, 137, "served by the backend", "box-sub", "middle"))
    parts[-1] = parts[-1].replace('class="box-sub"', 'class="box-sub" fill="#cbd5e1"')

    # Connector
    parts.append(line(480, 150, 480, 178, LINE, 1.5))

    schemas = [
        ("lar", True),
        ("mdt", False),
        ("til", False),
    ]
    record_kinds = ["system records", "element metadata", "element history", "history mapping", "archive samples"]
    xs = [60, 360, 660]
    col_w = 240
    header_y = 180
    for (schema, highlight), x in zip(schemas, xs):
        stroke = BLUE if highlight else LINE
        fill = "#eff6ff" if highlight else "#f8fafc"
        parts.append(rect(x, header_y, col_w, 46, fill, stroke, 12))
        parts.append(text(x + 16, header_y + 28, f"schema: {schema}", "box-title", "start", "700"))
        if highlight:
            parts.append(text(x + col_w - 16, header_y + 28, "used here", "small", "end"))
        y = header_y + 58
        for name in record_kinds:
            is_archive = "archive" in name
            pill_fill = "#dbeafe" if is_archive and highlight else WHITE
            pill_stroke = BLUE if is_archive and highlight else GRID
            parts.append(rect(x, y, col_w, 34, pill_fill, pill_stroke, 9))
            parts.append(text(x + 14, y + 22, name, "mono", "start"))
            if is_archive:
                parts.append(text(x + col_w - 12, y + 22, "huge", "small", "end"))
            y += 42

    # Note
    parts.append(text(60, 486, "Physical table names are not part of the client contract: the backend owns them.", "small"))
    parts.append(rect(60, 530, 840, 112, "#f8fafc", GRID, 14))
    parts.append(text(80, 558, "Production: 20 schemas, 173 real systems.  Integration: 7 schemas, 42 real systems.", "label", "start", "650"))
    parts.append(text(80, 580, "Archive samples are the time-series records; the backend owns the physical layout and time chunking.", "small"))
    parts.append(text(80, 600, "The client never talks to Oracle. It sends commands, not SQL, and never sees physical table names.", "small"))
    parts.append(text(80, 620, "The archive is also not the alarm log: the client has no alarm or event query.", "small"))
    parts.append(svg_end())
    return "".join(parts)


# Real data: crate H15 manifold temperature, 1 June 2026.
HOURLY = [
    (0, 55, 19.384533, 19.665750, 19.522876),
    (1, 58, 19.342409, 19.653723, 19.518315),
    (2, 53, 19.372526, 19.678668, 19.512952),
    (3, 72, 19.308448, 19.689764, 19.506022),
    (4, 58, 19.332482, 19.666661, 19.510281),
    (5, 49, 19.383641, 19.666661, 19.518658),
    (6, 38, 19.384533, 19.654634, 19.506369),
    (7, 51, 19.302365, 19.679580, 19.515986),
    (8, 28, 19.385444, 19.606586, 19.504924),
    (9, 45, 19.366423, 19.654634, 19.508738),
    (10, 33, 19.320475, 19.689764, 19.503905),
    (11, 55, 19.259508, 19.654634, 19.490712),
    (12, 55, 19.283542, 19.654634, 19.514100),
    (13, 50, 19.333374, 19.666661, 19.510740),
    (14, 62, 19.308448, 19.642627, 19.514394),
    (15, 53, 19.307556, 19.677757, 19.499126),
    (16, 52, 19.348492, 19.654634, 19.510515),
    (17, 46, 19.332482, 19.702703, 19.504327),
    (18, 61, 19.296441, 19.667573, 19.511392),
    (19, 27, 19.332482, 19.665750, 19.484650),
    (20, 54, 19.307556, 19.630620, 19.491075),
    (21, 58, 19.335593, 19.678668, 19.499820),
    (22, 56, 19.332482, 19.665750, 19.499484),
    (23, 60, 19.347600, 19.678668, 19.505209),
]

DAILY = [
    ("1", 19.5074, 19.2595, 19.7027),
    ("2", 19.5056, 19.2835, 19.7267),
    ("3", 19.5113, 19.2955, 19.7156),
    ("4", 19.5088, 19.2835, 19.7027),
    ("5", 19.5018, 19.3205, 19.6898),
    ("6", 19.5019, 19.2844, 19.6796),
    ("7", 19.5046, 19.2835, 19.7138),
]

GAP = [
    ("2026-06-01T18:58:39.067000+00:00", 19.577638),
    ("2026-06-01T18:59:39.093000+00:00", 19.420574),
    ("2026-06-01T18:59:59.102000+00:00", 19.296441),
    ("2026-06-01T19:00:19.110000+00:00", 19.528698),
    ("2026-06-01T19:15:59.513000+00:00", 19.665750),
    ("2026-06-01T19:16:19.522000+00:00", 19.492657),
    ("2026-06-01T19:16:39.532000+00:00", 19.371634),
    ("2026-06-01T19:16:59.540000+00:00", 19.516671),
]


def chart_frame(
    w: int,
    h: int,
    title: str,
    subtitle: str,
    x_labels: list[tuple[float, str]],
    y_min: float,
    y_max: float,
    y_ticks: list[float],
    left: float = 86,
    right: float = 930,
    top: float = 118,
    bottom: float = 365,
    x_min: float | None = None,
    x_max: float | None = None,
) -> tuple[list[str], float, float, float, float]:
    parts = [svg_start(w, h, title)]
    parts.append(text(40, 42, title, "title"))
    parts.append(text(40, 66, subtitle, "subtitle"))
    # Grid and y labels
    span = y_max - y_min
    tick_fmt = ".3f" if span < 0.05 else (".2f" if span < 0.5 else ".1f")
    for tick in y_ticks:
        y = bottom - (tick - y_min) / span * (bottom - top)
        parts.append(line(left, y, right, y, GRID, 1))
        parts.append(text(left - 12, y + 4, f"{tick:{tick_fmt}}", "axis", "end"))
    # X labels
    lo = x_labels[0][0] if x_min is None else x_min
    hi = x_labels[-1][0] if x_max is None else x_max
    for xv, label in x_labels:
        x = left + (xv - lo) / (hi - lo) * (right - left)
        parts.append(text(x, bottom + 22, label, "axis", "middle"))
    # Axis lines
    parts.append(line(left, top, left, bottom, LINE, 1.2))
    parts.append(line(left, bottom, right, bottom, LINE, 1.2))
    return parts, left, right, top, bottom


def day_chart() -> str:
    w, h = 960, 430
    x_labels = [(i, f"{i:02d}") for i in range(0, 24, 3)] + [(23, "23")]
    parts, left, right, top, bottom = chart_frame(
        w, h,
        "Crate H15 manifold temperature — 1 June 2026",
        "Hourly mean (blue line) and min–max range (light band). 1,229 stored rows. The alarm limit is far above this normal band.",
        x_labels, 19.2, 19.8, [19.2, 19.3, 19.4, 19.5, 19.6, 19.7, 19.8],
        x_min=0, x_max=23,
    )

    def x_of(hour: float) -> float:
        return left + hour / 23 * (right - left)

    def y_of(value: float) -> float:
        return bottom - (value - 19.2) / (19.8 - 19.2) * (bottom - top)

    # Band polygon: max forward, min backward
    band = []
    for hour, n, lo, hi, mean in HOURLY:
        band.append(f"{x_of(hour):.1f},{y_of(hi):.1f}")
    for hour, n, lo, hi, mean in reversed(HOURLY):
        band.append(f"{x_of(hour):.1f},{y_of(lo):.1f}")
    parts.append(f'<polygon points="{" ".join(band)}" fill="{BLUE_LIGHT}" opacity="0.85"/>')

    # Mean line
    pts = " ".join(f"{x_of(h):.1f},{y_of(m):.1f}" for h, n, lo, hi, m in HOURLY)
    parts.append(f'<polyline points="{pts}" fill="none" stroke="{BLUE}" stroke-width="2.6" stroke-linejoin="round"/>')
    for h, n, lo, hi, m in HOURLY:
        parts.append(circle(x_of(h), y_of(m), 3.4, BLUE))

    # Annotations
    parts.append(rect(640, 92, 270, 40, "#f0fdf4", "#bbf7d0", 10))
    parts.append(text(655, 117, "Normal operation: no alarm", "small", "start", "650"))
    parts.append(text(40, 408, "Source: ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature  ·  production ATONR_ADG", "note"))
    parts.append(svg_end())
    return "".join(parts)


def week_chart() -> str:
    w, h = 960, 420
    x_labels = [(i, f"{d} Jun") for i, (d, mean, lo, hi) in enumerate(DAILY)]
    parts, left, right, top, bottom = chart_frame(
        w, h,
        "Daily mean temperature — 1–7 June 2026",
        "Daily means vary by only 0.0095 °C. The daily min–max range is 19.26–19.73 °C; this chart zooms in on the means.",
        x_labels, 19.499, 19.513, [19.500, 19.505, 19.510],
        x_min=0, x_max=6,
    )

    def x_of(i: int) -> float:
        return left + i / (len(DAILY) - 1) * (right - left)

    def y_of(value: float) -> float:
        return bottom - (value - 19.499) / (19.513 - 19.499) * (bottom - top)

    pts = " ".join(f"{x_of(i):.1f},{y_of(mean):.1f}" for i, (d, mean, lo, hi) in enumerate(DAILY))
    parts.append(f'<polyline points="{pts}" fill="none" stroke="{TEAL}" stroke-width="2.8" stroke-linejoin="round"/>')
    for i, (d, mean, lo, hi) in enumerate(DAILY):
        x, y = x_of(i), y_of(mean)
        parts.append(circle(x, y, 4.5, TEAL))
        parts.append(text(x, y - 12, f"{mean:.4f}", "small", "middle", "650"))

    parts.append(rect(640, 92, 270, 40, "#f0fdfa", "#99f6e4", 10))
    parts.append(text(655, 117, "Stable week: z-scores within ±1.65", "small", "start", "650"))
    parts.append(text(40, 404, "Source: same element, 1–7 June 2026  ·  daily mean and daily min–max", "note"))
    parts.append(svg_end())
    return "".join(parts)


def gap_chart() -> str:
    w, h = 960, 440
    points = [(datetime.fromisoformat(t), v) for t, v in GAP]
    t0 = datetime(2026, 6, 1, 18, 58, tzinfo=timezone.utc)
    t1 = datetime(2026, 6, 1, 19, 17, tzinfo=timezone.utc)
    x_labels = [(i, f"19:{i:02d}") for i in range(0, 17, 2)]
    # The first label is 18:58; use explicit labels.
    x_labels = [(0, "18:58"), (2, "19:00"), (4, "19:02"), (6, "19:04"), (8, "19:06"),
                (10, "19:08"), (12, "19:10"), (14, "19:12"), (16, "19:14"), (18, "19:16")]

    parts, left, right, top, bottom = chart_frame(
        w, h,
        "Why the timestamps are irregular: a 940-second deadband gap",
        "Crate H15 T1, 1 June 2026, 18:58–19:17 UTC. Each dot is a stored row; the step line is the last known value.",
        x_labels, 19.25, 19.70, [19.25, 19.30, 19.35, 19.40, 19.45, 19.50, 19.55, 19.60, 19.65, 19.70],
        x_min=0, x_max=19,
    )

    def x_of(dt: datetime) -> float:
        return left + (dt - t0).total_seconds() / (t1 - t0).total_seconds() * (right - left)

    def y_of(value: float) -> float:
        return bottom - (value - 19.25) / (19.70 - 19.25) * (bottom - top)

    # Shade the long gap
    gx0 = x_of(points[3][0])
    gx1 = x_of(points[4][0])
    parts.append(rect(gx0, top, gx1 - gx0, bottom - top, AMBER_LIGHT, "none", 0, 0.55))
    parts.append(line(gx0, top, gx0, bottom, AMBER, 1.2, "4 4"))
    parts.append(line(gx1, top, gx1, bottom, AMBER, 1.2, "4 4"))
    parts.append(text((gx0 + gx1) / 2, top + 24, "940 s with no stored row", "label", "middle", "650"))
    parts.append(text((gx0 + gx1) / 2, top + 44, "Δ = 0.137 °C", "small", "middle"))

    # Step line
    step = [f"M {x_of(points[0][0]):.1f},{y_of(points[0][1]):.1f}"]
    for i in range(1, len(points)):
        x_prev = x_of(points[i - 1][0])
        x_cur = x_of(points[i][0])
        y_prev = y_of(points[i - 1][1])
        y_cur = y_of(points[i][1])
        step.append(f"H {x_cur:.1f} V {y_cur:.1f}")
    parts.append(f'<path d="{" ".join(step)}" fill="none" stroke="{BLUE}" stroke-width="2.8" stroke-linejoin="round"/>')
    for dt, value in points:
        parts.append(circle(x_of(dt), y_of(value), 4.2, BLUE))

    # Labels for the key points
    parts.append(text(x_of(points[3][0]) + 8, y_of(points[3][1]) - 10, "19.5287", "small", "start", "650"))
    parts.append(text(x_of(points[4][0]) - 8, y_of(points[4][1]) - 10, "19.6658", "small", "end", "650"))
    parts.append(text(40, 418, "The value stayed inside the deadband for 15.7 minutes; the next row appears only when it moved enough.", "note"))
    parts.append(svg_end())
    return "".join(parts)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "hierarchy.svg").write_text(hierarchy(), encoding="utf-8")
    (OUT / "data-flow.svg").write_text(data_flow(), encoding="utf-8")
    (OUT / "schema-tree.svg").write_text(schema_tree(), encoding="utf-8")
    (OUT / "t1-day.svg").write_text(day_chart(), encoding="utf-8")
    (OUT / "t1-week.svg").write_text(week_chart(), encoding="utf-8")
    (OUT / "t1-gap.svg").write_text(gap_chart(), encoding="utf-8")
    print("Wrote SVGs to", OUT)


if __name__ == "__main__":
    main()
