/**
 * ES Module bridge over window.GeometorStage (geometor-stage.js).
 * Guarantees geometor-math.js and geometor-stage.js are executed before export
 * even if the host HTML was cached or omitted the classic <script> tags.
 */

import './geometor-math.js';
import './geometor-stage.js';

export const GeometorStage = window.GeometorStage;
export const GeometorAnimator = window.GeometorAnimator;
export const GeometorStageUtils = window.GeometorStageUtils;
export const GeometorMath = window.GeometorMath;

function activeStage() {
  return window.GEOMETOR && window.GEOMETOR.stage;
}

export function fitConstruction() {
  const s = activeStage();
  if (s) s.fit();
}

export function scaleCircles() {
  const s = activeStage();
  if (s) s.scaleViewElements();
}

export function updatePolynomials() {
  const s = activeStage();
  if (s) s.updatePolynomials();
}

export async function exportSVG(options = {}) {
  const s = activeStage();
  if (!s) return;
  const filenameDisplay = document.getElementById('status-filename');
  let name = filenameDisplay ? filenameDisplay.textContent.trim() : 'model';
  if (!name || name === 'Unsaved Model') name = 'model';
  return s.downloadExport(options, name);
}

export async function exportAnimatedSVG() {
  const s = activeStage();
  if (!s) return;
  const filenameDisplay = document.getElementById('status-filename');
  let name = filenameDisplay ? filenameDisplay.textContent.trim() : 'model';
  if (!name || name === 'Unsaved Model') name = 'model';
  return s.downloadExport({ format: 'svg', output: 'screen', animated: true }, name);
}
