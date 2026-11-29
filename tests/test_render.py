"""Tests for Explorer's canonical Python SVG renderer, assets, MathJax v4 template, and exact CLI."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import sympy as sp
from geometor.explorer.app import app, new_model, process_cli_command

from geometor.explorer import get_static_asset_paths, render_model_svg, write_model_svg
from geometor.model import Model


def _sample_vesica_model() -> Model:
    model = Model("vesica")
    a = model.set_point(0, 0, classes=["given"])
    b = model.set_point(1, 0, classes=["given"])
    model.construct_line(a, b)
    model.construct_circle(a, b)
    model.construct_circle(b, a)
    c = next(p for p in model.points if p.y != 0)
    model.set_segment(a, b)
    model.set_polygon([a, b, c])
    return model


def test_render_model_svg_wedge_section_and_labels() -> None:
    model = _sample_vesica_model()
    a, b = model.points[0], model.points[1]
    c = next(p for p in model.points if p.y > 0)
    model.set_wedge(a, b, b, c)
    svg_text = render_model_svg(model, theme="print", include_style=False)
    root = ET.fromstring(svg_text)
    assert root.attrib["data-geom-theme"] == "print"
    wedges = [el for el in root.iter() if el.tag.endswith("path") and "wedge" in el.attrib.get("class", "")]
    arcs = [el for el in root.iter() if el.tag.endswith("path") and "geom-ang-arc" in el.attrib.get("class", "")]
    labels = [el for el in root.iter() if el.tag.endswith("text") and "point-label" in el.attrib.get("class", "")]
    assert len(wedges) == 1
    assert len(arcs) == 1
    assert len(labels) == len(model.points)


def test_render_model_svg_canonical_explorer_layers_and_zero_inline_script() -> None:
    model = _sample_vesica_model()
    svg_text = render_model_svg(model, theme="dark", include_style=False, embed_model_json=True)

    root = ET.fromstring(svg_text)
    assert root.tag.endswith("svg")
    assert "geometor-svg" in root.attrib["class"]
    assert "euclid-graphic" in root.attrib["class"]
    assert root.attrib["data-coord-space"] == "math"
    assert root.attrib["data-geom-theme"] == "dark"

    # Canonical Explorer 5-layer paint order (bottom -> top)
    layers = [
        g.attrib["data-layer"]
        for g in root
        if g.tag.endswith("g") and "data-layer" in g.attrib
    ]
    assert layers == ["graphics", "highlights", "elements", "points", "labels"]

    # Segments use 3-vertex midpoint <path>, infinite lines carry Liang-Barsky metadata
    paths = [el for el in root.iter() if el.tag.endswith("path") and "segment" in el.attrib.get("class", "")]
    assert len(paths) == 1
    assert paths[0].attrib["d"].count("L") == 2

    lines = [el for el in root.iter() if el.tag.endswith("line") and "line" in el.attrib.get("class", "")]
    assert len(lines) == 1
    assert "data-line-p0" in lines[0].attrib
    assert "data-line-dir" in lines[0].attrib

    # No executable JS <script>; only optional application/json payload
    scripts = [el for el in root.iter() if el.tag.endswith("script")]
    assert len(scripts) == 1
    assert scripts[0].attrib.get("type") == "application/json"


def test_write_model_svg_and_static_assets(tmp_path: Path) -> None:
    assets = get_static_asset_paths()
    assert assets["svg_css"].is_file()
    assert assets["stage_js"].is_file()
    assert assets["math_js"].is_file()

    out = write_model_svg(_sample_vesica_model(), tmp_path / "vesica.svg", include_style=True)
    text = out.read_text(encoding="utf-8")
    assert "--geom-fg" in text
    assert "geom-tick-1" in text
    assert ET.fromstring(text).tag.endswith("svg")


def test_index_uses_mathjax_v4_and_no_katex_or_gsap() -> None:
    app.config["TESTING"] = True
    with app.test_client() as client:
        new_model()
        html_out = client.get("/").data.decode("utf-8")
    assert "mathjax@4/tex-mml-chtml.js" in html_out
    assert "geometor-math.js" in html_out
    assert "geometor-stage.js" in html_out
    assert "geometor-svg.css" in html_out
    assert "katex" not in html_out.lower()
    assert "gsap" not in html_out.lower()


def test_cli_point_preserves_exact_symbolic_coordinates() -> None:
    model = Model("cli_exact")
    res = process_cli_command(model, "P = 1/2, sqrt(3)/2")
    assert res["success"] is True
    pt = model.get_element_by_ID("P")
    assert pt is not None
    assert pt.x == sp.Rational(1, 2)
    assert pt.y == sp.sqrt(3) / 2
