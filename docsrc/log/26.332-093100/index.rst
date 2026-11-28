:type: log
:date: 26.332-093100
:author: phi

Explorer v0.5.7 — WebKit2GTK Sections, Solid Back Rings, and Point Labels
=========================================================================

Resolved WebKit2GTK rendering issues in ``geometor.explorer`` and harmonized point label presentation with ``ETC`` and ``Levels``:

- **WebKit2GTK Marker & Hover Fixes**: Replaced ``strokeWidth`` / ``context-stroke`` SVG markers with explicit ``userSpaceOnUse`` markers scaled in ``scaleCircles()`` and switched hover-only hiding from ``visibility: hidden`` to ``opacity: 0``.
- **Solid 3px Back-Ring Highlights**: Rendered hovered point and section vertex rings as explicit SVG ``<circle class="highlight-point">`` elements in ``<g id="highlights">`` so golden sections, regular sections, segments, and points always show crisp 3px solid back rings even with ``hide-sections`` active.
- **Toggleable Point Labels**: Added Settings toggle, left-sidebar ``label`` button, and ``L`` shortcut with hover-reveal when off, matching ``ETC`` / ``Levels`` monospace halo typography and zoom/resize-invariant scaling.
