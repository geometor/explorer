"""Web-based interface and canonical SVG renderer for GEOMETOR models.

The :mod:`geometor.explorer` package provides:

- **Canonical Renderer** (:mod:`~geometor.explorer.render`): Pure-Python
  ``Model -> SVG`` renderer using Explorer's 5-layer stack, unified ``--geom-*``
  tokens, Liang-Barsky infinite-line clipping, 3-vertex midpoint paths, and
  8-slot anti-crowding labels.
- **Serialization** (:mod:`~geometor.explorer.serialize`): Converts exact
  SymPy models into browser-ready JSON payloads.
- **Interactive Workbench** (:mod:`~geometor.explorer.app`): Flask server built
  on the reusable ``GeometorStage`` engine and MathJax v4.
"""

from __future__ import annotations

from typing import Any

from .render import get_static_asset_paths, render_model_svg, write_model_svg

__version__ = "0.6.0"


def __getattr__(name: str) -> Any:
    if name == "to_browser_dict":
        from .serialize import to_browser_dict

        return to_browser_dict
    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)


__all__ = [
    "__version__",
    "get_static_asset_paths",
    "render_model_svg",
    "to_browser_dict",
    "write_model_svg",
]
