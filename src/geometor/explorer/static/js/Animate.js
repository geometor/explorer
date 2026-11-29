/**
 * Legacy Animate.js bridge — GSAP dependency removed in favor of the
 * zero-dependency native JS + CSS/WAAPI GeometorAnimator inside geometor-stage.js.
 */

import './geometor-stage.js';

export const GeometorAnimator = window.GeometorAnimator;

export function getAnimator() {
  return window.GEOMETOR && window.GEOMETOR.stage ? window.GEOMETOR.stage.animator : null;
}
