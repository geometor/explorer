# GEOMETOR • `explorer` (`geometor/explorer`)

Single source of truth for **geometric SVG rendering, styling, and interactive browser inspection** across GEOMETOR and PHOTON Platform (`publish`, `studio`, `clerk`).

## Canonical Rendering & Browser Standards

- **Canonical Python Renderer (`render.py`)**: Export exact `geometor.model.Model` constructions via `render_model_svg` / `write_model_svg` — never write ad-hoc per-repo SVG string emitters.
- **Canonical 5-Layer Paint Order (bottom → top)**: `[data-layer="graphics"]` → `[data-layer="highlights"]` → `[data-layer="elements"]` → `[data-layer="points"]` → `[data-layer="labels"]`.
- **Dual-Mode `GeometorStage` (`static/js/geometor-stage.js`)**:
  - `data-coord-space="math"`: Cartesian Y-up (`-y`), Liang-Barsky clipped infinite lines, 3-vertex midpoint `<path>` segments, 8-slot anti-crowding labels, `non-scaling-stroke`.
  - `data-coord-space="pixel"`: Calibrated archival `.euclid-graphic` plates sharing pan/zoom, toolbar, fullscreen, ticks, and hover highlight states.
- **Unified CSS & MathJax v4**: All themes (`dark`, `light`, `parchment`, `print`, `broadcast`) derive from `static/css/geometor-svg.css` (`--geom-*` tokens). Never embed inline `<script>` inside `.svg` files (only optional `application/json` payloads). Use MathJax v4 click-to-zoom (`static/js/geometor-math.js`) everywhere — never KaTeX or `mathjax3_config`.

## Key Modules (`src/geometor/explorer/`)

- `render.py`: Authoritative symbolic `Model` → canonical 5-layer SVG serializer (`render_model_svg`, `write_model_svg`).
- `app.py` & `serialize.py`: Flask + SSE interactive workstation and frontend model serialization.
- `static/js/geometor-stage.js`, `geometor-math.js`, `main.js`, `cli.js`, `groups.js`: Shared stage controller, MathJax v4 setup, UI, and CLI panel.
- `static/css/geometor-svg.css` & `style.css`: Unified geometric CSS tokens and workstation stylesheet.

## Verification Gates (Offline Sandbox)

```bash
uv run --no-sync pytest
ruff check src tests
publish build
```
