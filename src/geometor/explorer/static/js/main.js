import { modal } from './modal.js';
import {
  GeometorStage,
  GeometorMath,
  fitConstruction,
  exportSVG,
  exportAnimatedSVG,
} from './svg.js';
import { initGroupsView, initGroupsEventListeners } from './groups.js';
import { initResizer } from './resizer.js';
import { CLI } from './cli.js';

window.GEOMETOR = window.GEOMETOR || {};
const MathHelper = GeometorMath || window.GeometorMath;

document.addEventListener('DOMContentLoaded', () => {
  modal.init();
  initResizer();
  initGroupsEventListeners();

  GEOMETOR.tables = {
    points: document.querySelector('#points-table tbody'),
    structures: document.querySelector('#structures-table tbody'),
    graphics: document.querySelector('#graphics-table tbody'),
    chrono: document.querySelector('#chrono-table tbody'),
  };
  GEOMETOR.hoverCard = document.getElementById('hover-card');
  GEOMETOR.selectedPoints = [];
  GEOMETOR.modelData = {};
  GEOMETOR.isPositionedByTable = false;

  const statusFilename = document.getElementById('status-filename');
  const statusSelected = document.getElementById('status-selected');
  const statusMessage = document.getElementById('status-message');
  let stageRoot = document.getElementById('stage-root');
  if (!stageRoot) {
    const mainEl = document.querySelector('main');
    if (mainEl) {
      const legacySvg = mainEl.querySelector('#drawing');
      if (legacySvg) legacySvg.remove();
      stageRoot = document.createElement('div');
      stageRoot.id = 'stage-root';
      stageRoot.className = 'geometor-stage';
      stageRoot.style.width = '100%';
      stageRoot.style.height = '100%';
      mainEl.appendChild(stageRoot);
    }
  }
  if (!document.querySelector('link[href*="geometor-svg.css"]')) {
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = '/static/css/geometor-svg.css';
    document.head.appendChild(link);
  }

  let currentFilename = '';
  let isDirty = false;
  let animationEnabled = false;
  let ancestorsOnHover = false;

  const StageCtor = GeometorStage || window.GeometorStage;
  const stage = new StageCtor(stageRoot, {
    useLegacyIds: true,
    preserveAspectRatio: 'xMidYMid slice',
    smartLabels: true,
    animationMode: 'instant',
    stepDurationMs: 500,
    onHover: (id, elementData) => {
      GEOMETOR.isPositionedByTable = false;
      syncTableRowHover(id, true);
      if (elementData) {
        GEOMETOR.updateHoverCard(elementData);
      }
    },
    onHoverEnd: (id) => {
      syncTableRowHover(id, false);
      GEOMETOR.hoverCard.style.display = 'none';
    },
    onPointClick: (id) => {
      toggleSelection(id);
    },
  });

  GEOMETOR.stage = stage;
  GEOMETOR.svg = stage.svg;
  GEOMETOR.graphicsContainer = stage.layers.graphics;
  GEOMETOR.highlightsContainer = stage.layers.highlights;
  GEOMETOR.elementsContainer = stage.layers.elements;
  GEOMETOR.pointsContainer = stage.layers.points;
  GEOMETOR.labelsContainer = stage.layers.labels;

  function updateStatus(message, isError = false) {
    statusMessage.textContent = message;
    statusMessage.classList.toggle('error', isError);
  }

  function updateFilenameDisplay() {
    statusFilename.textContent = currentFilename || 'Unsaved Model';
  }

  function showHourglassCursor() {
    document.body.style.cursor = 'wait';
    stage.svg.style.cursor = 'wait';
  }

  function hideHourglassCursor() {
    document.body.style.cursor = 'default';
    stage.svg.style.cursor = 'default';
  }

  function syncTableRowHover(id, hoverState) {
    const action = hoverState ? 'add' : 'remove';
    const escId = CSS.escape(id);
    Object.values(GEOMETOR.tables).forEach((tbody) => {
      const row = tbody.querySelector(`tr[data-id="${escId}"]`);
      if (row) row.classList[action]('row-hover');
    });
  }

  GEOMETOR.setElementHover = function (id, hoverState) {
    stage.setElementHover(id, hoverState);
    syncTableRowHover(id, hoverState);
  };

  function getDisplayColor(el) {
    const svgEl = stage.elById.get(el.ID);
    if (!svgEl) return '';
    if (el.type === 'point') {
      return window.getComputedStyle(svgEl).getPropertyValue('fill');
    }
    if (svgEl.classList.contains('golden')) return 'gold';
    const stroke = window.getComputedStyle(svgEl).getPropertyValue('stroke');
    if (stroke && stroke !== 'none') return stroke;
    return window.getComputedStyle(svgEl).getPropertyValue('fill');
  }

  function formatInlineMath(latex) {
    return MathHelper ? MathHelper.formatTexInline(latex) : `\\(${latex || ''}\\)`;
  }

  function renderModel(data, skipAnimation = false) {
    const oldGoldenIds = (GEOMETOR.modelData.elements || [])
      .filter((el) => el.type === 'section' && el.classes.includes('golden'))
      .map((el) => el.ID)
      .sort();

    GEOMETOR.modelData = data;
    stage.loadModel(data, { animateToStart: animationEnabled && !skipAnimation });

    GEOMETOR.tables.points.innerHTML = '';
    GEOMETOR.tables.structures.innerHTML = '';
    GEOMETOR.tables.graphics.innerHTML = '';
    GEOMETOR.tables.chrono.innerHTML = '';

    (data.elements || []).forEach((el) => {
      if (el.type === 'point') {
        addPointToTable(el);
      } else if (['line', 'circle', 'polynomial'].includes(el.type)) {
        addStructureToTable(el);
      } else {
        addGraphicToTable(el);
      }
      addChronologicalRow(el);
    });

    document.getElementById('points-count').textContent = GEOMETOR.tables.points.rows.length;
    document.getElementById('structures-count').textContent = GEOMETOR.tables.structures.rows.length;
    document.getElementById('graphics-count').textContent = GEOMETOR.tables.graphics.rows.length;

    syncSelectionUI();

    if (MathHelper) {
      MathHelper.typesetMath([GEOMETOR.tables.points]);
    }

    const newGoldenIds = (data.elements || [])
      .filter((el) => el.type === 'section' && el.classes.includes('golden'))
      .map((el) => el.ID)
      .sort();

    if (JSON.stringify(oldGoldenIds) !== JSON.stringify(newGoldenIds)) {
      initGroupsView();
    }

    if (animationEnabled && !skipAnimation) {
      stage.animator.setStep(0, { animate: false, silentHighlight: true });
    } else if (!animationEnabled) {
      stage.animator.toEnd();
    }
  }

  function addPointToTable(el) {
    const row = GEOMETOR.tables.points.insertRow();
    row.dataset.id = el.ID;
    const idCell = row.insertCell();
    const xCell = row.insertCell();
    const yCell = row.insertCell();
    const classCell = row.insertCell();
    const guideCell = row.insertCell();
    const actionCell = row.insertCell();

    idCell.textContent = el.ID;
    idCell.style.color = getDisplayColor(el);
    xCell.innerHTML = formatInlineMath(el.latex_x);
    xCell.title = `${el.x.toFixed(4)} — click formula to zoom`;
    yCell.innerHTML = formatInlineMath(el.latex_y);
    yCell.title = `${el.y.toFixed(4)} — click formula to zoom`;
    classCell.textContent = el.classes.join(', ');
    guideCell.textContent = el.guide ? '✓' : '';
    actionCell.innerHTML = `<button class="edit-btn" data-id="${el.ID}"><span class="material-icons">edit</span></button><button class="delete-btn" data-id="${el.ID}"><span class="material-icons">delete</span></button>`;
  }

  function addStructureToTable(el) {
    const row = GEOMETOR.tables.structures.insertRow();
    row.dataset.id = el.ID;
    const idCell = row.insertCell();
    const classCell = row.insertCell();
    const guideCell = row.insertCell();
    const actionCell = row.insertCell();

    idCell.textContent = el.ID;
    idCell.style.color = getDisplayColor(el);
    classCell.textContent = el.classes.join(', ');
    guideCell.textContent = el.guide ? '✓' : '';
    actionCell.innerHTML = `<button class="edit-btn" data-id="${el.ID}"><span class="material-icons">edit</span></button><button class="delete-btn" data-id="${el.ID}"><span class="material-icons">delete</span></button>`;
  }

  function addGraphicToTable(el) {
    const row = GEOMETOR.tables.graphics.insertRow();
    row.dataset.id = el.ID;
    const idCell = row.insertCell();
    const classCell = row.insertCell();
    const actionCell = row.insertCell();

    idCell.textContent = el.ID;
    idCell.style.color = getDisplayColor(el);
    classCell.textContent = el.classes.join(', ');
    actionCell.innerHTML = `<button class="edit-btn" data-id="${el.ID}"><span class="material-icons">edit</span></button><button class="delete-btn" data-id="${el.ID}"><span class="material-icons">delete</span></button>`;
  }

  function addChronologicalRow(el) {
    const row = GEOMETOR.tables.chrono.insertRow();
    row.dataset.id = el.ID;
    const isGiven = el.classes && el.classes.includes('given');
    const idCell = row.insertCell();
    const classCell = row.insertCell();
    const guideCell = row.insertCell();
    const actionCell = row.insertCell();

    idCell.textContent = el.ID;
    idCell.style.color = getDisplayColor(el);
    classCell.textContent = el.classes.join(', ');
    guideCell.textContent = el.guide ? '✓' : '';
    if (el.type !== 'point' && !isGiven) {
      actionCell.innerHTML = `<button class="edit-btn" data-id="${el.ID}"><span class="material-icons">edit</span></button><button class="delete-btn" data-id="${el.ID}"><span class="material-icons">delete</span></button>`;
    }
  }

  /* -----------------------------------------------------------------------
     Selection & Construction Tools
     ----------------------------------------------------------------------- */
  const lineBtn = document.getElementById('line-btn');
  const circleBtn = document.getElementById('circle-btn');
  const pbBtn = document.getElementById('pb-btn');
  const abBtn = document.getElementById('ab-btn');
  const segmentBtn = document.getElementById('segment-btn');
  const sectionBtn = document.getElementById('section-btn');
  const polygonBtn = document.getElementById('polygon-btn');
  const pointBtn = document.getElementById('point-btn');
  const polynomialBtn = document.getElementById('polynomial-btn');

  function updateConstructionButtons() {
    const n = GEOMETOR.selectedPoints.length;
    lineBtn.disabled = n !== 2;
    circleBtn.disabled = n !== 2;
    pbBtn.disabled = n !== 2;
    abBtn.disabled = n !== 3;
    segmentBtn.disabled = n !== 2;
    sectionBtn.disabled = n !== 3;
    polygonBtn.disabled = n < 2;

    [lineBtn, circleBtn, pbBtn, abBtn, segmentBtn, sectionBtn, polygonBtn].forEach((btn) => {
      btn.classList.toggle('btn-enabled', !btn.disabled);
    });
  }

  function updateSelectedPointsDisplay() {
    statusSelected.textContent = `Selected: ${GEOMETOR.selectedPoints.join(', ')}`;
  }

  function syncSelectionUI() {
    stage.setSelectedPoints(GEOMETOR.selectedPoints);
    const sel = new Set(GEOMETOR.selectedPoints);
    [GEOMETOR.tables.points, GEOMETOR.tables.chrono].forEach((tbody) => {
      tbody.querySelectorAll('tr[data-id]').forEach((row) => {
        row.classList.toggle('highlight', sel.has(row.dataset.id));
      });
    });
    updateConstructionButtons();
    updateSelectedPointsDisplay();
  }

  function toggleSelection(id) {
    const idx = GEOMETOR.selectedPoints.indexOf(id);
    if (idx > -1) GEOMETOR.selectedPoints.splice(idx, 1);
    else GEOMETOR.selectedPoints.push(id);
    syncSelectionUI();
  }

  function clearSelection() {
    GEOMETOR.selectedPoints = [];
    syncSelectionUI();
  }

  // Allow clicking MathJax equations inside Points table to zoom without toggling row selection
  GEOMETOR.tables.points.addEventListener('click', (event) => {
    if (event.target.closest('mjx-container, button')) return;
    const row = event.target.closest('tr');
    if (row && row.dataset.id) toggleSelection(row.dataset.id);
  });

  GEOMETOR.tables.chrono.addEventListener('click', (event) => {
    if (event.target.closest('button')) return;
    const row = event.target.closest('tr');
    if (row && row.dataset.id) {
      const elData = stage.dataById.get(row.dataset.id);
      if (elData && elData.type === 'point') toggleSelection(row.dataset.id);
    }
  });

  function postConstruct(endpoint, payload, statusLabel) {
    showHourglassCursor();
    updateStatus(statusLabel);
    fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
      .then((resp) => {
        if (!resp.ok) {
          return resp.json().then((err) => {
            throw new Error(err.message || 'Construction error');
          });
        }
        return resp.json();
      })
      .then((data) => {
        renderModel(data);
        clearSelection();
        isDirty = true;
        updateStatus('Ready');
      })
      .catch((err) => updateStatus(err.message, true))
      .finally(() => hideHourglassCursor());
  }

  lineBtn.addEventListener('click', () => {
    if (GEOMETOR.selectedPoints.length === 2) {
      const [pt1, pt2] = GEOMETOR.selectedPoints;
      postConstruct('/api/construct/line', { pt1, pt2 }, 'Constructing line...');
    }
  });

  circleBtn.addEventListener('click', () => {
    if (GEOMETOR.selectedPoints.length === 2) {
      const [pt1, pt2] = GEOMETOR.selectedPoints;
      postConstruct('/api/construct/circle', { pt1, pt2 }, 'Constructing circle...');
    }
  });

  pbBtn.addEventListener('click', () => {
    if (GEOMETOR.selectedPoints.length === 2) {
      const [pt1, pt2] = GEOMETOR.selectedPoints;
      postConstruct('/api/construct/perpendicular_bisector', { pt1, pt2 }, 'Constructing perpendicular bisector...');
    }
  });

  abBtn.addEventListener('click', () => {
    if (GEOMETOR.selectedPoints.length === 3) {
      const [pt1, vertex, pt3] = GEOMETOR.selectedPoints;
      postConstruct('/api/construct/angle_bisector', { pt1, vertex, pt3 }, 'Constructing angle bisector...');
    }
  });

  segmentBtn.addEventListener('click', () => {
    if (GEOMETOR.selectedPoints.length === 2) {
      postConstruct('/api/set/segment', { points: GEOMETOR.selectedPoints }, 'Setting segment...');
    }
  });

  sectionBtn.addEventListener('click', () => {
    if (GEOMETOR.selectedPoints.length === 3) {
      postConstruct('/api/set/section', { points: GEOMETOR.selectedPoints }, 'Setting section...');
    }
  });

  polygonBtn.addEventListener('click', () => {
    if (GEOMETOR.selectedPoints.length >= 2) {
      postConstruct('/api/set/polygon', { points: GEOMETOR.selectedPoints }, 'Setting polygon...');
    }
  });

  pointBtn.addEventListener('click', () => {
    const content = `
      <form>
        <label for="x">X Coordinate:</label>
        <input type="text" id="x" name="x" value="0" required>
        <label for="y">Y Coordinate:</label>
        <input type="text" id="y" name="y" value="0" required>
        <button type="submit">Add Point</button>
      </form>
    `;
    modal.show('Add Point', content, (data) => {
      postConstruct('/api/construct/point', { x: data.x, y: data.y }, 'Constructing point...');
    });
  });

  polynomialBtn.addEventListener('click', () => {
    const content = `
      <form>
        <label for="coeffs">Coefficients (comma-separated):</label>
        <input type="text" id="coeffs" name="coeffs" value="1, -1, -1" required>
        <button type="submit">Add Polynomial</button>
      </form>
    `;
    modal.show('Add Polynomial', content, (data) => {
      postConstruct('/api/construct/polynomial', { coeffs: data.coeffs }, 'Constructing polynomial...');
    });
  });

  /* -----------------------------------------------------------------------
     Transient MathJax v4 Hover Preview Card (Unpinned, pointer-events: none)
     ----------------------------------------------------------------------- */
  GEOMETOR.updateHoverCard = function (element) {
    if (!element) {
      GEOMETOR.hoverCard.style.display = 'none';
      return;
    }

    let content = `<p><span class="ID">${element.ID}</span> ${element.type}`;
    if (element.classes && element.classes.length > 0) {
      content += ` <span class="classes">(${element.classes.join(', ')})</span>`;
    }
    content += '</p>';

    if (element.type === 'point') {
      content += '<hr><table><tbody>';
      content += `<tr><td>x</td><td class="latex">${formatInlineMath(element.latex_x)}</td><td class="decimal">${element.x.toFixed(4)}</td></tr>`;
      content += `<tr><td>y</td><td class="latex">${formatInlineMath(element.latex_y)}</td><td class="decimal">${element.y.toFixed(4)}</td></tr>`;
      if (element.parents && element.parents.length > 0) {
        content += `<tr><td>str</td><td colspan="2">${element.parents.join('<br>')}</td></tr>`;
      }
      content += '</tbody></table>';
    } else if (element.type === 'line' || element.type === 'circle') {
      content += '<hr><table><tbody>';
      if (element.type === 'circle') {
        content += `<tr><td>ctr</td><td colspan="2">${element.center}</td></tr>`;
        content += `<tr><td>h</td><td class="latex">${formatInlineMath(element.latex_h)}</td><td class="decimal">${element.decimal_h}</td></tr>`;
        content += `<tr><td>k</td><td class="latex">${formatInlineMath(element.latex_k)}</td><td class="decimal">${element.decimal_k}</td></tr>`;
        content += `<tr><td>r</td><td class="latex">${formatInlineMath(element.latex_radius)}</td><td class="decimal">${element.decimal_radius}</td></tr>`;
      }
      if (element.type === 'line') {
        content += `<tr><td>len</td><td class="latex">${formatInlineMath(element.latex_length)}</td><td class="decimal">${element.decimal_length}</td></tr>`;
      }
      content += `<tr><td>eq</td><td colspan="2">${formatInlineMath(element.latex_equation)}</td></tr>`;
      if (element.latex_coefficients) {
        content += `<tr><td>coef</td><td colspan="2">${formatInlineMath(element.latex_coefficients.join(', '))}</td></tr>`;
      }
      if (element.parents && element.parents.length > 0) {
        content += `<tr><td>pts</td><td colspan="2">${element.parents.join(', ')}</td></tr>`;
      }
      content += '</tbody></table>';
    } else if (element.type === 'segment') {
      content += `<hr><span>${formatInlineMath(`l = ${element.latex_length}`)}</span> <span class="decimal">(${element.decimal_length})</span>`;
    } else if (element.type === 'section') {
      content += '<hr><table><tbody>';
      for (let i = 0; i < element.parents.length - 1; i++) {
        content += `<tr><td>${element.parents[i]} ${element.parents[i + 1]}</td><td class="latex">${formatInlineMath(element.latex_lengths[i])}</td><td class="decimal">${element.decimal_lengths[i]}</td></tr>`;
      }
      content += `<tr><td>ratio</td><td class="latex-ratio">${formatInlineMath(element.latex_ratio)}</td><td class="decimal">${element.decimal_ratio}</td></tr>`;
      content += '</tbody></table>';
    } else if (element.type === 'wedge') {
      content += `<hr><span>${formatInlineMath(`r = ${element.latex_radius}`)}</span> <span class="decimal">(${element.decimal_radius})</span><br>`;
      content += `<span>${formatInlineMath(`\\theta = ${element.latex_radians}`)}</span> <span class="decimal">(${element.degrees})</span>`;
    } else if (element.type === 'polygon') {
      content += '<hr><table><thead><tr><th>Seg</th><th>Sym</th><th>Dec</th></tr></thead><tbody>';
      for (let i = 0; i < element.parents.length; i++) {
        const p1 = element.parents[i];
        const p2 = element.parents[(i + 1) % element.parents.length];
        content += `<tr><td>${p1} ${p2}</td><td class="latex">${formatInlineMath(element.latex_lengths[i])}</td><td class="decimal">${element.decimal_lengths[i]}</td></tr>`;
      }
      content += '</tbody></table>';
      content += '<table><thead><tr><th>Vert</th><th>Alg</th><th>Deg</th><th>Spread</th></tr></thead><tbody>';
      for (const p of element.parents) {
        content += `<tr><td>${p}</td><td class="latex-angle">${formatInlineMath(element.latex_angles[p] || '')}</td><td class="decimal">${element.degree_angles[p] || ''}</td><td class="latex-spread">${formatInlineMath(element.spreads[p] || '')}</td></tr>`;
      }
      content += '</tbody></table>';
      content += `<span>${formatInlineMath(`\\text{Area} = ${element.latex_area}`)}</span> <span class="decimal">(${element.decimal_area})</span>`;
    } else if (element.type === 'polynomial') {
      content += `<hr><span>${formatInlineMath(element.latex_equation)}</span>`;
    }

    GEOMETOR.hoverCard.innerHTML = content;
    const idSpan = GEOMETOR.hoverCard.querySelector('.ID');
    if (idSpan) {
      idSpan.style.color = getDisplayColor(element);
      idSpan.style.fontWeight = 'bold';
    }
    GEOMETOR.hoverCard.style.display = 'block';
    if (MathHelper) {
      MathHelper.typesetMath([GEOMETOR.hoverCard]);
    }
  };

  function transformPoint(svg, x, y) {
    const pt = svg.createSVGPoint();
    pt.x = x;
    pt.y = y;
    const ctm = svg.getScreenCTM();
    return ctm ? pt.matrixTransform(ctm) : null;
  }

  Object.values(GEOMETOR.tables).forEach((tableBody) => {
    tableBody.addEventListener('mouseover', (event) => {
      const row = event.target.closest('tr');
      if (!row || !row.dataset.id) return;
      const id = row.dataset.id;
      GEOMETOR.setElementHover(id, true);
      const elData = stage.dataById.get(id);
      const svgEl = stage.elById.get(id);
      if (elData && svgEl) {
        GEOMETOR.updateHoverCard(elData);
        GEOMETOR.isPositionedByTable = true;
        let screenPoint = null;
        if (elData.type === 'point') {
          screenPoint = transformPoint(stage.svg, elData.x, -elData.y);
        } else if (elData.type === 'line') {
          const p1 = stage.dataById.get(elData.pt1);
          const p2 = stage.dataById.get(elData.pt2);
          if (p1 && p2) {
            screenPoint = transformPoint(stage.svg, Math.max(p1.x, p2.x), -Math.min(p1.y, p2.y));
          }
        } else if (elData.type === 'circle') {
          const c = stage.dataById.get(elData.center);
          if (c) {
            screenPoint = transformPoint(stage.svg, c.x + elData.radius * 0.8, -(c.y - elData.radius * 0.8));
          }
        }
        if (screenPoint) {
          GEOMETOR.hoverCard.style.left = `${screenPoint.x + 15}px`;
          GEOMETOR.hoverCard.style.top = `${screenPoint.y + 15}px`;
        } else {
          const rect = svgEl.getBoundingClientRect();
          GEOMETOR.hoverCard.style.left = `${rect.right + 10}px`;
          GEOMETOR.hoverCard.style.top = `${rect.top}px`;
        }
      }
    });

    tableBody.addEventListener('mouseout', (event) => {
      const row = event.target.closest('tr');
      if (row && row.dataset.id) {
        GEOMETOR.setElementHover(row.dataset.id, false);
      }
      GEOMETOR.hoverCard.style.display = 'none';
    });

    tableBody.addEventListener('click', (event) => {
      const button = event.target.closest('button');
      if (!button || !button.dataset.id) return;
      const id = button.dataset.id;

      if (button.classList.contains('delete-btn')) {
        showHourglassCursor();
        fetch(`/api/model/dependents?ID=${encodeURIComponent(id)}`)
          .then((r) => r.json())
          .then((dependents) => {
            let msg = `Are you sure you want to delete ${id}?`;
            if (dependents.length > 0) {
              msg += `\n\nThe following elements will also be deleted: ${dependents.join(', ')}`;
            }
            if (confirm(msg)) {
              postConstruct('/api/model/delete', { ID: id }, 'Deleting element...');
            } else {
              hideHourglassCursor();
            }
          })
          .catch(() => hideHourglassCursor());
      } else if (button.classList.contains('edit-btn')) {
        const el = stage.dataById.get(id);
        if (!el) return;
        const content = `
          <form>
            <label for="classes">Classes:</label>
            <input type="text" id="classes" name="classes" value="${el.classes.join(', ')}">
            <label for="guide">Guide:</label>
            <input type="checkbox" id="guide" name="guide" ${el.guide ? 'checked' : ''}>
            <button type="submit">Save</button>
          </form>
        `;
        modal.show(`Edit Element ${id}`, content, (data) => {
          postConstruct(
            '/api/model/edit',
            { ID: id, classes: data.classes, guide: data.guide === 'on' },
            'Editing element...'
          );
        });
      }
    });
  });

  document.addEventListener('mousemove', (event) => {
    if (GEOMETOR.hoverCard.style.display === 'block' && !GEOMETOR.isPositionedByTable) {
      GEOMETOR.hoverCard.style.left = `${event.clientX + 15}px`;
      GEOMETOR.hoverCard.style.top = `${event.clientY + 15}px`;
    }
  });

  /* -----------------------------------------------------------------------
     CLI, Export, Settings, View Tabs & File Manager
     ----------------------------------------------------------------------- */
  GEOMETOR.cli = new CLI((data) => {
    renderModel(data);
    isDirty = true;
  });

  const exportBtn = document.getElementById('export-svg-btn');
  if (exportBtn) {
    exportBtn.addEventListener('click', () => {
      const exportModal = document.getElementById('export-modal');
      const closeBtn = exportModal.querySelector('.close-btn');
      const form = document.getElementById('export-form');
      const printOptions = document.getElementById('print-options');
      const outputRadios = form.querySelectorAll('input[name="output"]');
      const handleOutputChange = () => {
        const selected = form.querySelector('input[name="output"]:checked').value;
        printOptions.style.display = selected === 'print' ? 'block' : 'none';
      };
      outputRadios.forEach((r) => r.addEventListener('change', handleOutputChange));
      handleOutputChange();
      exportModal.style.display = 'block';
      closeBtn.onclick = () => {
        exportModal.style.display = 'none';
      };
      form.onsubmit = (e) => {
        e.preventDefault();
        const fd = new FormData(form);
        exportSVG({
          format: fd.get('format'),
          output: fd.get('output'),
          theme: fd.get('theme') || undefined,
          sheet_size: fd.get('sheet_size'),
        });
        exportModal.style.display = 'none';
      };
    });
  }

  const exportAnimBtn = document.getElementById('export-anim-btn');
  if (exportAnimBtn) {
    exportAnimBtn.addEventListener('click', () => exportAnimatedSVG());
  }

  const settingsBtn = document.getElementById('settings-btn');
  const settingsModal = document.getElementById('settings-modal');
  const themeToggle = document.getElementById('theme-toggle');
  const ancestorsToggle = document.getElementById('ancestors-toggle');
  const analysisToggle = document.getElementById('analysis-toggle');
  const ancestorsBtn = document.getElementById('ancestors-btn');
  const labelsToggle = document.getElementById('labels-toggle');
  const labelsBtn = document.getElementById('labels-btn');

  settingsBtn.addEventListener('click', () => {
    settingsModal.style.display = 'block';
  });
  settingsModal.querySelector('.close-btn').addEventListener('click', () => {
    settingsModal.style.display = 'none';
  });
  window.addEventListener('click', (e) => {
    if (e.target === settingsModal) settingsModal.style.display = 'none';
  });

  function applyTheme(isLight) {
    stage.setTheme(isLight ? 'light' : 'dark');
    themeToggle.checked = isLight;
    localStorage.setItem('svg-theme', isLight ? 'light' : 'dark');
  }
  themeToggle.addEventListener('change', () => applyTheme(themeToggle.checked));
  applyTheme(localStorage.getItem('svg-theme') === 'light');

  function applyAncestors(enabled) {
    ancestorsOnHover = Boolean(enabled);
    stage.setAncestorsOnHover(ancestorsOnHover);
    ancestorsToggle.checked = ancestorsOnHover;
    ancestorsBtn.classList.toggle('active', ancestorsOnHover);
  }
  ancestorsToggle.addEventListener('change', () => applyAncestors(ancestorsToggle.checked));
  ancestorsBtn.addEventListener('click', () => applyAncestors(!ancestorsOnHover));

  function applyPointLabelsState(showLabels) {
    stage.setLabelsVisible(showLabels);
    if (labelsToggle) labelsToggle.checked = showLabels;
    if (labelsBtn) labelsBtn.classList.toggle('active', showLabels);
    localStorage.setItem('show-point-labels', String(showLabels));
  }
  const savedShowLabels = localStorage.getItem('show-point-labels');
  applyPointLabelsState(savedShowLabels === null ? false : savedShowLabels === 'true');
  if (labelsToggle) labelsToggle.addEventListener('change', () => applyPointLabelsState(labelsToggle.checked));
  if (labelsBtn) {
    labelsBtn.addEventListener('click', () => {
      applyPointLabelsState(stage.svg.classList.contains('hide-labels'));
    });
  }

  const hoverToggles = {
    points: 'hover-points',
    lines: 'hover-lines',
    circles: 'hover-circles',
    sections: 'hover-sections',
    polygons: 'hover-polygons',
  };
  Object.entries(hoverToggles).forEach(([cat, elId]) => {
    const toggle = document.getElementById(elId);
    if (!toggle) return;
    toggle.addEventListener('change', () => {
      stage.setCategoryHidden(cat, toggle.checked);
      localStorage.setItem(`hover-only-${cat}`, toggle.checked);
    });
    if (localStorage.getItem(`hover-only-${cat}`) === 'true') {
      toggle.checked = true;
      stage.setCategoryHidden(cat, true);
    }
  });

  analysisToggle.addEventListener('click', () => {
    fetch('/api/analysis/toggle', { method: 'POST' })
      .then((r) => r.json())
      .then((d) => analysisToggle.classList.toggle('active', Boolean(d.analysis_enabled)));
  });

  const viewTabs = [
    ['chrono-view-btn', 'chronological-view'],
    ['category-view-btn', 'category-view'],
    ['groups-view-btn', 'groups-view'],
  ];
  viewTabs.forEach(([btnId, panelId]) => {
    document.getElementById(btnId).addEventListener('click', () => {
      viewTabs.forEach(([b, p]) => {
        document.getElementById(b).classList.toggle('active', b === btnId);
        document.getElementById(p).style.display = p === panelId ? 'flex' : 'none';
      });
    });
  });

  document.querySelectorAll('.collapse-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const section = btn.closest('.collapsible-section');
      section.classList.toggle('collapsed');
      const isCol = section.classList.contains('collapsed');
      btn.querySelector('.material-icons').textContent = isCol ? 'expand_more' : 'expand_less';
      section.querySelector('.table-container').style.display = isCol ? 'none' : '';
    });
  });

  // File Manager
  const newBtn = document.getElementById('new-btn');
  const openBtn = document.getElementById('open-btn');
  const saveBtn = document.getElementById('save-btn');
  const saveAsBtn = document.getElementById('save-as-btn');
  const fileInput = document.getElementById('file-input');
  const newModelModal = document.getElementById('new-model-modal');

  newBtn.addEventListener('click', () => {
    if (!isDirty || confirm('Start a new construction? Unsaved changes will be lost.')) {
      newModelModal.style.display = 'block';
    }
  });
  newModelModal.querySelector('.close-btn').addEventListener('click', () => {
    newModelModal.style.display = 'none';
  });

  function createNewModel(template) {
    newModelModal.style.display = 'none';
    showHourglassCursor();
    updateStatus('Creating new model...');
    fetch('/api/model/new', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ template }),
    })
      .then((r) => r.json())
      .then((data) => {
        renderModel(data);
        clearSelection();
        currentFilename = 'untitled.json';
        updateFilenameDisplay();
        isDirty = false;
      })
      .finally(() => {
        hideHourglassCursor();
        updateStatus('Ready');
      });
  }
  document.getElementById('new-blank-btn').addEventListener('click', () => createNewModel('blank'));
  document.getElementById('new-default-btn').addEventListener('click', () => createNewModel('default'));
  document.getElementById('new-equidistant-btn').addEventListener('click', () => createNewModel('equidistant'));

  openBtn.addEventListener('click', () => fileInput.click());
  fileInput.addEventListener('change', (ev) => {
    const file = ev.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      showHourglassCursor();
      updateStatus('Loading file...');
      fetch('/api/model/load', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: e.target.result }),
      })
        .then((r) => r.json())
        .then((data) => {
          if (data.success === false) {
            updateStatus(`Error loading file: ${data.message}`, true);
          } else {
            renderModel(data);
            clearSelection();
            currentFilename = file.name;
            updateFilenameDisplay();
            isDirty = false;
            updateStatus('Ready');
          }
        })
        .finally(() => hideHourglassCursor());
    };
    reader.readAsText(file);
    ev.target.value = null;
  });

  function save(filename) {
    showHourglassCursor();
    updateStatus('Saving file...');
    fetch('/api/model/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filename }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (data.success) {
          currentFilename = filename;
          updateFilenameDisplay();
          isDirty = false;
          updateStatus('File saved successfully.');
        } else {
          updateStatus(`Error saving file: ${data.message}`, true);
        }
      })
      .finally(() => hideHourglassCursor());
  }

  function saveAs() {
    const filename = prompt('Enter filename:', currentFilename || 'construction.json');
    if (filename) save(filename);
  }
  saveBtn.addEventListener('click', () => {
    if (currentFilename && currentFilename !== 'untitled.json') save(currentFilename);
    else saveAs();
  });
  saveAsBtn.addEventListener('click', saveAs);

  /* -----------------------------------------------------------------------
     Native Zero-Dependency Step Animator Controls
     ----------------------------------------------------------------------- */
  const playPauseBtn = document.getElementById('play-pause-btn');
  const animModeBtn = document.getElementById('anim-mode-btn');
  const timelineSlider = document.getElementById('timeline-slider');
  const timelineContainer = document.getElementById('timeline-container');
  const animationBtn = document.getElementById('animation-btn');

  stage.animator.onUpdate(({ progress, isPlaying }) => {
    timelineSlider.value = String(Math.round(progress * 100));
    playPauseBtn.innerHTML = `<span class="material-icons">${isPlaying ? 'pause' : 'play_arrow'}</span>`;
  });

  playPauseBtn.addEventListener('click', () => stage.animator.togglePlay());
  timelineSlider.addEventListener('input', () => stage.animator.seekProgress(Number(timelineSlider.value) / 100));
  document.getElementById('start-btn').addEventListener('click', () => stage.animator.toStart());
  document.getElementById('step-back-btn').addEventListener('click', () => stage.animator.stepBackward());
  document.getElementById('step-fwd-btn').addEventListener('click', () => stage.animator.stepForward());
  document.getElementById('end-btn').addEventListener('click', () => stage.animator.toEnd());

  if (animModeBtn) {
    animModeBtn.addEventListener('click', () => {
      const next = stage.animator.mode === 'instant' ? 'draw' : 'instant';
      stage.animator.mode = next;
      animModeBtn.textContent = next === 'draw' ? 'Draw' : 'Instant';
      animModeBtn.classList.toggle('active', next === 'draw');
    });
  }

  if (animationBtn) {
    animationBtn.addEventListener('click', () => {
      animationEnabled = !animationEnabled;
      timelineContainer.style.display = animationEnabled ? 'flex' : 'none';
      animationBtn.classList.toggle('active', animationEnabled);
      if (animationEnabled) {
        stage.animator.toStart();
      } else {
        stage.animator.toEnd();
      }
    });
  }

  /* -----------------------------------------------------------------------
     Global Keyboard Shortcuts
     ----------------------------------------------------------------------- */
  document.addEventListener('keydown', (event) => {
    if (event.target.matches('input, textarea, select')) return;

    const key = event.key;
    if (key.toLowerCase() === 'v') {
      document.body.classList.toggle('zen-mode');
      if (GEOMETOR.cli) {
        const isZen = document.body.classList.contains('zen-mode');
        GEOMETOR.cli.log(`Zen Mode: ${isZen ? 'ON' : 'OFF'}`, 'info');
      }
      return;
    }

    let btn = null;
    switch (key) {
      case 'l':
        btn = lineBtn;
        break;
      case 'c':
        btn = circleBtn;
        break;
      case 'p':
        btn = pointBtn;
        break;
      case 'P':
        btn = polynomialBtn;
        break;
      case 's':
        btn = segmentBtn;
        break;
      case 'S':
        btn = sectionBtn;
        break;
      case 'y':
        btn = polygonBtn;
        break;
      case 'f':
        fitConstruction();
        break;
      case 'L':
        if (labelsBtn) labelsBtn.click();
        break;
      case 'ArrowUp':
        stage.animator.toStart();
        break;
      case 'ArrowDown':
        stage.animator.toEnd();
        break;
      case 'ArrowLeft':
        stage.animator.stepBackward();
        break;
      case 'ArrowRight':
        stage.animator.stepForward();
        break;
    }
    if (btn && !btn.disabled) btn.click();
  });

  // Initial model fetch
  showHourglassCursor();
  updateStatus('Loading model...');
  fetch('/api/model')
    .then((r) => r.json())
    .then((data) => renderModel(data))
    .finally(() => {
      hideHourglassCursor();
      updateFilenameDisplay();
      updateSelectedPointsDisplay();
      updateStatus('Ready');
    });
});
