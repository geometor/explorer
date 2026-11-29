:type: log
:date: 26.333-072300
:author: phi
:tags: svg-stage, render, explorer, mathjax4

Canonical Python SVG Renderer & Unified GeometorStage Runtime (v0.6.0)
======================================================================

.. summary::

   ``geometor.explorer`` now owns the single-source-of-truth SVG stage runtime
   (``geometor-svg.css``, ``geometor-stage.js``, ``geometor-math.js``) and a
   pure-Python canonical renderer (``geometor.explorer.render``), collapsing
   over 2,300 net lines of duplicated workbench SVG/animation logic.

Verification
------------

- **12/12** unit tests passing (including ``tests/test_render.py``).
- Fresh social banners and clean ``publish build`` verified.
