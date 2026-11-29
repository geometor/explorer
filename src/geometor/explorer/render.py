"""Canonical Python SVG renderer for ``geometor.model.Model`` constructions.

Emits Explorer-standard 5-layer SVGs (bottom -> top: ``graphics``, ``highlights``,
``elements``, ``points``, ``labels``) in Y-up Cartesian math space (explicit ``-y``),
using unified ``--geom-*`` styling, Liang-Barsky infinite-line clipping,
3-vertex midpoint ``<path>`` segments, 8-slot anti-crowding label placement,
WebKit2GTK-safe ``userSpaceOnUse`` markers, and zero inline ``<script>``.
"""

from __future__ import annotations

import html
import json
import math
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from geometor.model import Model

_STATIC_DIR = Path(__file__).resolve().parent / "static"


def get_static_asset_paths() -> dict[str, Path]:
    """Return canonical paths to Explorer's shared CSS and JS runtime assets."""
    return {
        "svg_css": _STATIC_DIR / "css" / "geometor-svg.css",
        "stage_js": _STATIC_DIR / "js" / "geometor-stage.js",
        "math_js": _STATIC_DIR / "js" / "geometor-math.js",
    }


def _fmt(val: float) -> str:
    """Format a float cleanly without noisy trailing zeros."""
    if not math.isfinite(val):
        return "0"
    if abs(val - round(val)) < 1e-6:
        return str(round(val))
    return f"{val:.5f}".rstrip("0").rstrip(".")


def _esc_attr(val: str) -> str:
    """Escape an XML attribute value safely."""
    return html.escape(str(val), quote=True)


def _format_label_svg(raw_id: str) -> str:
    """Format a point label with SVG ``<tspan>`` subscripting for ``_`` identifiers."""
    text = str(raw_id or "")
    idx = text.find("_")
    if 0 < idx < len(text) - 1:
        base = html.escape(text[:idx], quote=False)
        sub = html.escape(text[idx + 1 :].strip("{}"), quote=False)
        return f'{base}<tspan dy="0.28em" font-size="0.72em">{sub}</tspan>'
    return html.escape(text, quote=False)


def clip_infinite_line_to_rect(
    x0: float,
    y0: float,
    ux: float,
    uy: float,
    xmin: float,
    ymin: float,
    xmax: float,
    ymax: float,
) -> tuple[float, float, float, float] | None:
    """Clip an infinite line ``(x0, y0) + t * (ux, uy)`` to ``[xmin, xmax] x [ymin, ymax]``.

    Args:
        x0: Line anchor X coordinate in SVG space.
        y0: Line anchor Y coordinate in SVG space.
        ux: Unit direction X component.
        uy: Unit direction Y component.
        xmin: Left boundary of clipping rectangle.
        ymin: Top boundary of clipping rectangle.
        xmax: Right boundary of clipping rectangle.
        ymax: Bottom boundary of clipping rectangle.

    Returns:
        ``(x1, y1, x2, y2)`` clipped segment endpoints, or ``None`` if outside rect.
    """
    t_min = -math.inf
    t_max = math.inf
    eps = 1e-12

    if abs(ux) < eps:
        if x0 < xmin or x0 > xmax:
            return None
    else:
        t1 = (xmin - x0) / ux
        t2 = (xmax - x0) / ux
        if t1 > t2:
            t1, t2 = t2, t1
        t_min = max(t_min, t1)
        t_max = min(t_max, t2)

    if abs(uy) < eps:
        if y0 < ymin or y0 > ymax:
            return None
    else:
        t1 = (ymin - y0) / uy
        t2 = (ymax - y0) / uy
        if t1 > t2:
            t1, t2 = t2, t1
        t_min = max(t_min, t1)
        t_max = min(t_max, t2)

    if t_min > t_max or not (math.isfinite(t_min) and math.isfinite(t_max)):
        return None
    return (x0 + t_min * ux, y0 + t_min * uy, x0 + t_max * ux, y0 + t_max * uy)


def compute_model_viewbox(
    model_dict: dict[str, Any],
    *,
    padding: float = 0.14,
    aspect: float = 4.0 / 3.0,
) -> tuple[float, float, float, float]:
    """Compute a padded Y-flipped SVG ``viewBox`` framing all points and circles.

    Args:
        model_dict: Dictionary produced by :func:`to_browser_dict`.
        padding: Fractional margin around geometry extent.
        aspect: Target width-to-height ratio.

    Returns:
        ``(vb_x, vb_y, vb_w, vb_h)`` tuple in SVG user coordinates.
    """
    elements = model_dict.get("elements") or []
    pts_by_id: dict[str, dict[str, Any]] = {}
    min_x = math.inf
    max_x = -math.inf
    min_y = math.inf
    max_y = -math.inf

    for el in elements:
        if el.get("type") == "point":
            pts_by_id[el["ID"]] = el
            x = float(el["x"])
            y = float(el["y"])
            min_x = min(min_x, x)
            max_x = max(max_x, x)
            min_y = min(min_y, y)
            max_y = max(max_y, y)

    for el in elements:
        if el.get("type") == "circle":
            center = pts_by_id.get(el.get("center", ""))
            if center:
                cx = float(center["x"])
                cy = float(center["y"])
                r = float(el.get("radius", 0.0))
                min_x = min(min_x, cx - r)
                max_x = max(max_x, cx + r)
                min_y = min(min_y, cy - r)
                max_y = max(max_y, cy + r)

    if not math.isfinite(min_x):
        return (-2.0, -2.0, 4.0, 4.0)

    raw_w = max(max_x - min_x, 0.25)
    raw_h = max(max_y - min_y, 0.25)
    padded_w = raw_w * (1.0 + 2.0 * padding)
    padded_h = raw_h * (1.0 + 2.0 * padding)
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0

    if aspect > padded_w / padded_h:
        vb_h = padded_h
        vb_w = padded_h * aspect
    else:
        vb_w = padded_w
        vb_h = padded_w / aspect

    return (cx - vb_w / 2.0, -cy - vb_h / 2.0, vb_w, vb_h)


def place_labels_8slot(
    point_elements: list[dict[str, Any]],
    view_box: tuple[float, float, float, float],
    *,
    smart: bool = True,
    ref_width_px: float = 800.0,
) -> list[dict[str, Any]]:
    """Compute non-overlapping 8-slot label placements matching ``GeometorStage``.

    Args:
        point_elements: Serialized point dictionaries from ``to_browser_dict``.
        view_box: Active SVG ``(x, y, w, h)`` viewBox.
        smart: When ``True``, evaluate 8 radial slots and flag dense collisions.
        ref_width_px: Nominal viewport width in CSS pixels for initial sizing.

    Returns:
        List of placement dictionaries with ``ID``, ``x``, ``y``, ``anchor``,
        ``font_size``, ``dense``, ``guide``, and ``given`` keys.
    """
    upp = view_box[2] / max(ref_width_px, 120.0)
    font_size = 16.0 * upp
    guide_font_size = 14.0 * upp

    slots: tuple[tuple[float, float, str], ...] = (
        (11.0, -10.0, "start"),
        (13.0, 5.0, "start"),
        (11.0, 18.0, "start"),
        (-11.0, -10.0, "end"),
        (-13.0, 5.0, "end"),
        (-11.0, 18.0, "end"),
        (0.0, -14.0, "middle"),
        (0.0, 21.0, "middle"),
    )

    anchors = [
        {
            "ID": str(p["ID"]),
            "ax": float(p["x"]),
            "ay": -float(p["y"]),
            "guide": bool(p.get("guide", False)),
            "given": "given" in (p.get("classes") or []),
            "target": "target" in (p.get("classes") or []),
            "chars": max(1, len(str(p["ID"]))),
        }
        for p in point_elements
    ]

    if not smart or len(anchors) <= 1:
        return [
            {
                "ID": a["ID"],
                "ax": a["ax"],
                "ay": a["ay"],
                "x": a["ax"] + 11.0 * upp,
                "y": a["ay"] - 10.0 * upp,
                "anchor": "start",
                "font_size": guide_font_size if a["guide"] else font_size,
                "dense": False,
                "guide": a["guide"],
                "given": a["given"],
                "target": a["target"],
            }
            for a in anchors
        ]

    ordered = sorted(anchors, key=lambda a: int(a["given"] or a["target"]), reverse=True)
    placed_boxes: list[tuple[float, float, float, float]] = []
    dot_pad = 9.0 * upp
    results_by_id: dict[str, dict[str, Any]] = {}

    for item in ordered:
        fs = guide_font_size if item["guide"] else font_size
        box_w = item["chars"] * fs * 0.64
        box_h = fs * 1.1
        is_priority = item["given"] or item["target"]

        best_slot = slots[0]
        best_penalty = math.inf

        for s_idx, (dx, dy, anchor) in enumerate(slots):
            lx = item["ax"] + dx * upp
            ly = item["ay"] + dy * upp
            if anchor == "end":
                bx1 = lx - box_w
            elif anchor == "middle":
                bx1 = lx - box_w / 2.0
            else:
                bx1 = lx
            bx2 = bx1 + box_w
            by1 = ly - box_h * 0.82
            by2 = ly + box_h * 0.18

            penalty = s_idx * 0.25
            for other in anchors:
                if other["ID"] == item["ID"]:
                    continue
                if (
                    bx1 - dot_pad <= other["ax"] <= bx2 + dot_pad
                    and by1 - dot_pad <= other["ay"] <= by2 + dot_pad
                ):
                    penalty += 45.0

            for px1, py1, px2, py2 in placed_boxes:
                if min(bx2, px2) > max(bx1, px1) and min(by2, py2) > max(by1, py1):
                    penalty += 120.0

            if penalty < best_penalty:
                best_penalty = penalty
                best_slot = (dx, dy, anchor)
                if penalty < 1.0:
                    break

        dx, dy, anchor = best_slot
        fx = item["ax"] + dx * upp
        fy = item["ay"] + dy * upp
        if anchor == "end":
            bx1 = fx - box_w
        elif anchor == "middle":
            bx1 = fx - box_w / 2.0
        else:
            bx1 = fx

        too_crowded = (not is_priority) and best_penalty >= 120.0
        if not too_crowded:
            placed_boxes.append((bx1, fy - box_h * 0.82, bx1 + box_w, fy + box_h * 0.18))

        results_by_id[item["ID"]] = {
            "ID": item["ID"],
            "ax": item["ax"],
            "ay": item["ay"],
            "x": fx,
            "y": fy,
            "anchor": anchor,
            "font_size": fs,
            "dense": too_crowded,
            "guide": item["guide"],
            "given": item["given"],
            "target": item["target"],
        }

    return [results_by_id[a["ID"]] for a in anchors]


def _build_defs_svg(upp: float, prefix: str = "") -> str:
    """Build WebKit2GTK-safe ``userSpaceOnUse`` endpoint and midpoint tick markers."""
    dot_size = _fmt(19.0 * upp)
    tick_size = _fmt(14.0 * upp)
    p = f"{prefix}-" if prefix else ""

    dot_specs = (
        ("marker", "var(--geom-polygon-stroke, #36c9)"),
        ("marker-section-dim", "rgba(51, 102, 204, 0.25)"),
        ("marker-section", "var(--geom-section-active, #36c9)"),
        ("marker-gold-dim", "rgba(255, 215, 0, 0.25)"),
        ("marker-gold", "var(--geom-golden, gold)"),
        ("marker-gold-light", "#cc6"),
        ("marker-segment", "var(--geom-segment, #90ee90)"),
        ("marker-select", "var(--geom-select, #0ff)"),
    )
    parts: list[str] = ["  <defs>"]
    for name, fill in dot_specs:
        parts.append(
            f'    <marker id="{p}{name}" viewBox="0 0 6 6" refX="3" refY="3" '
            f'markerWidth="{dot_size}" markerHeight="{dot_size}" '
            f'markerUnits="userSpaceOnUse" orient="auto-start-reverse" data-geom-dot-marker="1">'
            f'<circle cx="3" cy="3" r="3" fill="{fill}"/></marker>'
        )

    tick_specs = (
        ("geom-tick-1", (0.0,)),
        ("geom-tick-2", (-1.8, 1.8)),
        ("geom-tick-3", (-3.2, 0.0, 3.2)),
    )
    for name, xs in tick_specs:
        lines = "".join(
            f'<line x1="{_fmt(xv)}" y1="-4.5" x2="{_fmt(xv)}" y2="4.5" class="geom-tick-mark"/>'
            for xv in xs
        )
        parts.append(
            f'    <marker id="{name}" viewBox="-6 -6 12 12" refX="0" refY="0" '
            f'markerWidth="{tick_size}" markerHeight="{tick_size}" '
            f'markerUnits="userSpaceOnUse" orient="auto" data-geom-tick-marker="1">{lines}</marker>'
        )
    parts.append("  </defs>")
    return "\n".join(parts)


def render_model_svg(
    model_or_dict: Model | dict[str, Any],
    *,
    view_box: tuple[float, float, float, float] | None = None,
    theme: str | None = None,
    graphic_id: str | None = None,
    classes: list[str] | None = None,
    include_style: bool = False,
    embed_model_json: bool = False,
    clip_lines: bool = True,
    three_vertex_segments: bool = True,
    smart_labels: bool = True,
    include_markers: bool = True,
    width: str | None = None,
    height: str | None = None,
    ref_width_px: float = 800.0,
) -> str:
    """Render a ``geometor.model.Model`` (or serialized dict) into a canonical Explorer SVG.

    Uses the Explorer 5-layer stack (``graphics`` -> ``highlights`` -> ``elements``
    -> ``points`` -> ``labels``), Y-up Cartesian math coordinates (explicit ``-y``),
    Liang-Barsky clipped infinite lines, 3-vertex midpoint segment paths, 8-slot
    anti-crowding labels, and zero inline JavaScript.

    Args:
        model_or_dict: A :class:`geometor.model.Model` instance or ``to_browser_dict`` payload.
        view_box: Optional explicit ``(x, y, w, h)`` SVG viewBox.
        theme: Optional ``data-geom-theme`` (``"dark"``, ``"light"``, ``"parchment"``,
            ``"print"``, ``"broadcast"``).
        graphic_id: Optional ``data-graphic-id`` attribute (defaults to model name or ``"g1"``).
        classes: Optional extra classes for the root ``<svg>`` element.
        include_style: When ``True``, embeds canonical ``geometor-svg.css`` inside ``<style>``.
        embed_model_json: When ``True``, embeds ``<script type="application/json"
            class="geometor-model-data">`` for zero-server hydration in ``GeometorStage``.
        clip_lines: When ``True``, clips infinite lines analytically via Liang-Barsky.
        three_vertex_segments: When ``True``, emits segments as 3-vertex midpoint ``<path>``.
        smart_labels: When ``True``, applies 8-slot anti-crowding label placement.
        include_markers: When ``True``, emits ``<defs>`` endpoint and equality tick markers.
        width: Optional explicit SVG ``width`` attribute (e.g. ``"680"`` or ``"11in"``).
        height: Optional explicit SVG ``height`` attribute.
        ref_width_px: Reference CSS pixel width used for initial point/marker/label sizing.

    Returns:
        Complete canonical SVG XML string.
    """
    if isinstance(model_or_dict, dict) and not hasattr(model_or_dict, "points"):
        model_dict = dict(model_or_dict)
    else:
        from .serialize import to_browser_dict

        model_dict = to_browser_dict(model_or_dict)
    elements: list[dict[str, Any]] = list(model_dict.get("elements") or [])
    vb = view_box if view_box is not None else compute_model_viewbox(model_dict)
    upp = vb[2] / max(ref_width_px, 120.0)
    pt_r = _fmt(5.0 * upp)
    ring_r = _fmt(9.5 * upp)

    pts_by_id: dict[str, dict[str, Any]] = {
        el["ID"]: el for el in elements if el.get("type") == "point"
    }

    margin_x = vb[2] * 0.6
    margin_y = vb[3] * 0.6
    clip_box = (vb[0] - margin_x, vb[1] - margin_y, vb[0] + vb[2] + margin_x, vb[1] + vb[3] + margin_y)

    graphics_nodes: list[str] = []
    highlights_nodes: list[str] = []
    elements_nodes: list[str] = []
    points_nodes: list[str] = []

    for step_idx, el in enumerate(elements):
        el_type = str(el.get("type", ""))
        el_id = str(el.get("ID", ""))
        if not el_id:
            continue
        cls_list = [el_type, *(str(c) for c in (el.get("classes") or []) if c)]
        if el.get("guide"):
            cls_list.append("guide")
        cls_attr = _esc_attr(" ".join(dict.fromkeys(cls_list)))
        id_attr = _esc_attr(el_id)
        common = (
            f'data-id="{id_attr}" data-ref="{id_attr}" '
            f'data-type="{_esc_attr(el_type)}" data-step-index="{step_idx}" '
            f'class="{cls_attr}"'
        )

        if el_type == "point":
            cx = float(el["x"])
            cy = -float(el["y"])
            extra = ""
            if el.get("latex_x"):
                extra += f' data-latex-x="{_esc_attr(el["latex_x"])}"'
            if el.get("latex_y"):
                extra += f' data-latex-y="{_esc_attr(el["latex_y"])}"'
            points_nodes.append(
                f'    <circle {common} data-category="points" cx="{_fmt(cx)}" cy="{_fmt(cy)}" r="{pt_r}"{extra}/>'
            )
            highlights_nodes.append(
                f'    <circle data-highlight-for="{id_attr}" cx="{_fmt(cx)}" cy="{_fmt(cy)}" '
                f'r="{ring_r}" class="highlight-point" style="display: none;"/>'
            )

        elif el_type == "line":
            p1 = pts_by_id.get(el.get("pt1", ""))
            p2 = pts_by_id.get(el.get("pt2", ""))
            if not p1 or not p2:
                continue
            x0, y0 = float(p1["x"]), -float(p1["y"])
            dx, dy = float(p2["x"]) - x0, -float(p2["y"]) - y0
            length = math.hypot(dx, dy) or 1.0
            ux, uy = dx / length, dy / length
            if clip_lines:
                clipped = clip_infinite_line_to_rect(x0, y0, ux, uy, *clip_box)
                if clipped is None:
                    x1, y1, x2, y2 = x0 - 10 * ux, y0 - 10 * uy, x0 + 10 * ux, y0 + 10 * uy
                else:
                    x1, y1, x2, y2 = clipped
            else:
                span = max(vb[2], vb[3]) * 5.0
                x1, y1, x2, y2 = x0 - span * ux, y0 - span * uy, x0 + span * ux, y0 + span * uy
            elements_nodes.append(
                f'    <line {common} data-category="elements" '
                f'data-line-p0="{_fmt(x0)},{_fmt(y0)}" data-line-dir="{_fmt(ux)},{_fmt(uy)}" '
                f'x1="{_fmt(x1)}" y1="{_fmt(y1)}" x2="{_fmt(x2)}" y2="{_fmt(y2)}"/>'
            )
            highlights_nodes.append(
                f'    <polyline data-highlight-for="{id_attr}" class="highlight-segment" '
                f'points="{_fmt(x0)},{_fmt(y0)} {_fmt(float(p2["x"]))},{_fmt(-float(p2["y"]))}" '
                f'marker-start="url(#marker-select)" marker-end="url(#marker-select)" style="display: none;"/>'
            )

        elif el_type == "circle":
            center = pts_by_id.get(el.get("center", ""))
            if not center:
                continue
            cx, cy = float(center["x"]), -float(center["y"])
            r = float(el.get("radius", 0.0))
            elements_nodes.append(
                f'    <circle {common} data-category="elements" cx="{_fmt(cx)}" cy="{_fmt(cy)}" r="{_fmt(r)}" fill="none"/>'
            )
            rpt = pts_by_id.get(el.get("radius_pt", ""))
            if rpt:
                highlights_nodes.append(
                    f'    <polyline data-highlight-for="{id_attr}" class="highlight-segment" '
                    f'points="{_fmt(cx)},{_fmt(cy)} {_fmt(float(rpt["x"]))},{_fmt(-float(rpt["y"]))}" '
                    f'marker-start="url(#marker-select)" marker-end="url(#marker-select)" style="display: none;"/>'
                )

        elif el_type == "segment":
            pts = [pts_by_id[pid] for pid in (el.get("points") or []) if pid in pts_by_id]
            if len(pts) < 2:
                continue
            x1, y1 = float(pts[0]["x"]), -float(pts[0]["y"])
            x2, y2 = float(pts[1]["x"]), -float(pts[1]["y"])
            if three_vertex_segments:
                mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
                d = f"M {_fmt(x1)} {_fmt(y1)} L {_fmt(mx)} {_fmt(my)} L {_fmt(x2)} {_fmt(y2)}"
                graphics_nodes.append(
                    f'    <path {common} data-category="graphics" d="{d}" fill="none" '
                    f'marker-start="url(#marker-segment)" marker-end="url(#marker-segment)"/>'
                )
            else:
                graphics_nodes.append(
                    f'    <polyline {common} data-category="graphics" '
                    f'points="{_fmt(x1)},{_fmt(y1)} {_fmt(x2)},{_fmt(y2)}" '
                    f'marker-start="url(#marker-segment)" marker-end="url(#marker-segment)"/>'
                )

        elif el_type in ("section", "chain"):
            pts = [pts_by_id[pid] for pid in (el.get("points") or []) if pid in pts_by_id]
            if len(pts) < 2:
                continue
            pts_str = " ".join(f'{_fmt(float(p["x"]))},{_fmt(-float(p["y"]))}' for p in pts)
            is_golden = "golden" in (el.get("classes") or [])
            mk = "marker-gold-dim" if (el_type == "section" and is_golden) else (
                "marker-section-dim" if el_type == "section" else "marker"
            )
            graphics_nodes.append(
                f'    <polyline {common} data-category="graphics" points="{pts_str}" '
                f'marker-start="url(#{mk})" marker-mid="url(#{mk})" marker-end="url(#{mk})"/>'
            )

        elif el_type == "polygon":
            pts = [pts_by_id[pid] for pid in (el.get("points") or []) if pid in pts_by_id]
            if len(pts) < 3:
                continue
            pts_str = " ".join(f'{_fmt(float(p["x"]))},{_fmt(-float(p["y"]))}' for p in pts)
            graphics_nodes.append(
                f'    <polygon {common} data-category="graphics" points="{pts_str}" '
                f'marker-start="url(#marker)" marker-mid="url(#marker)" marker-end="url(#marker)"/>'
            )

        elif el_type == "wedge":
            c = pts_by_id.get(el.get("center", ""))
            ps = pts_by_id.get(el.get("start_ray_pt", ""))
            pe = pts_by_id.get(el.get("end_ray_pt", ""))
            if not (c and ps and pe):
                continue
            cx, cy = float(c["x"]), -float(c["y"])
            r = float(el.get("radius", 0.0)) or math.hypot(float(ps["x"]) - cx, -float(ps["y"]) - cy)
            a1 = math.atan2(-float(ps["y"]) - cy, float(ps["x"]) - cx)
            a2 = math.atan2(-float(pe["y"]) - cy, float(pe["x"]) - cx)
            x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
            x2, y2 = cx + r * math.cos(a2), cy + r * math.sin(a2)
            radians = float(el.get("radians", 0.0))
            laf = 1 if radians > math.pi else 0
            d = f"M {_fmt(cx)} {_fmt(cy)} L {_fmt(x1)} {_fmt(y1)} A {_fmt(r)} {_fmt(r)} 0 {laf} 0 {_fmt(x2)} {_fmt(y2)} Z"
            graphics_nodes.append(f'    <path {common} data-category="graphics" d="{d}"/>')
            # Companion open 3-vertex midpoint arc for equality ticks
            dtheta = -(((a1 - a2) % (2.0 * math.pi) + 2.0 * math.pi) % (2.0 * math.pi))
            amid = a1 + dtheta / 2.0
            mx, my = cx + r * math.cos(amid), cy + r * math.sin(amid)
            arc_d = (
                f"M {_fmt(x1)} {_fmt(y1)} "
                f"A {_fmt(r)} {_fmt(r)} 0 0 0 {_fmt(mx)} {_fmt(my)} "
                f"A {_fmt(r)} {_fmt(r)} 0 0 0 {_fmt(x2)} {_fmt(y2)}"
            )
            highlights_nodes.append(
                f'    <path data-ref="{id_attr}" class="geom-ang-arc geom-overlay" d="{arc_d}"/>'
            )

    # Labels with 8-slot anti-crowding layout
    point_list = [el for el in elements if el.get("type") == "point"]
    placements = place_labels_8slot(point_list, vb, smart=smart_labels, ref_width_px=ref_width_px)
    labels_nodes: list[str] = []
    for pl in placements:
        lbl_classes = ["point-label"]
        if pl["guide"]:
            lbl_classes.append("guide-label")
        elif pl["given"]:
            lbl_classes.append("given-label")
        if pl["target"]:
            lbl_classes.append("target-label")
        if pl["dense"]:
            lbl_classes.append("dense-label")
        pid_esc = _esc_attr(pl["ID"])
        labels_nodes.append(
            f'    <text data-point-id="{pid_esc}" data-ref="{pid_esc}" '
            f'data-anchor-x="{_fmt(pl["ax"])}" data-anchor-y="{_fmt(pl["ay"])}" '
            f'x="{_fmt(pl["x"])}" y="{_fmt(pl["y"])}" text-anchor="{pl["anchor"]}" '
            f'font-size="{_fmt(pl["font_size"])}" class="{" ".join(lbl_classes)}">'
            f"{_format_label_svg(pl['ID'])}</text>"
        )

    root_classes = ["geometor-svg", "euclid-graphic", *(classes or [])]
    if theme == "light":
        root_classes.append("light-theme")
    gid = graphic_id or str(model_dict.get("name") or "g1")
    vb_str = f"{_fmt(vb[0])} {_fmt(vb[1])} {_fmt(vb[2])} {_fmt(vb[3])}"

    root_attrs = [
        'xmlns="http://www.w3.org/2000/svg"',
        f'class="{_esc_attr(" ".join(dict.fromkeys(root_classes)))}"',
        f'viewBox="{vb_str}"',
        f'data-initial-viewbox="{vb_str}"',
        'data-coord-space="math"',
        f'data-graphic-id="{_esc_attr(gid)}"',
    ]
    if theme:
        root_attrs.append(f'data-geom-theme="{_esc_attr(theme)}"')
    if width:
        root_attrs.append(f'width="{_esc_attr(width)}"')
    if height:
        root_attrs.append(f'height="{_esc_attr(height)}"')

    lines_out: list[str] = [f"<svg {' '.join(root_attrs)}>"]

    if include_style:
        css_path = get_static_asset_paths()["svg_css"]
        if css_path.is_file():
            css_text = css_path.read_text(encoding="utf-8")
            lines_out.append(f"  <style>\n{css_text}\n  </style>")

    if include_markers:
        lines_out.append(_build_defs_svg(upp))

    # Canonical Explorer 5-Layer Paint Order (bottom -> top)
    lines_out.append('  <g data-layer="graphics" id="graphics">')
    lines_out.extend(graphics_nodes)
    lines_out.append("  </g>")

    lines_out.append('  <g data-layer="highlights" id="highlights" style="pointer-events: none;">')
    lines_out.extend(highlights_nodes)
    lines_out.append("  </g>")

    lines_out.append('  <g data-layer="elements" id="elements">')
    lines_out.extend(elements_nodes)
    lines_out.append("  </g>")

    lines_out.append('  <g data-layer="points" id="points">')
    lines_out.extend(points_nodes)
    lines_out.append("  </g>")

    lines_out.append('  <g data-layer="labels" id="labels">')
    lines_out.extend(labels_nodes)
    lines_out.append("  </g>")

    if embed_model_json:
        safe_json = (
            json.dumps(model_dict, ensure_ascii=False)
            .replace("&", "\\u0026")
            .replace("<", "\\u003c")
            .replace(">", "\\u003e")
        )
        lines_out.append(f'  <script type="application/json" class="geometor-model-data">{safe_json}</script>')

    lines_out.append("</svg>\n")
    return "\n".join(lines_out)


def write_model_svg(
    model_or_dict: Model | dict[str, Any],
    output_path: str | Path,
    **kwargs: Any,
) -> Path:
    """Render a model and write the canonical SVG to ``output_path``."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_model_svg(model_or_dict, **kwargs), encoding="utf-8")
    return out
