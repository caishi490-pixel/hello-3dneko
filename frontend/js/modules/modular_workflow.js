/* Hello 3DNeko Studio v0.3 — Acetate Tabs Rail, Modular 7-Step Pipeline & Cross-Feature Hub */

import { StudioAPI } from '../core/api.js';
import {
  $,
  StudioApp,
  escHtml,
  getAgent,
  getStage,
  getStageDisplayTitle,
  onRender,
  onSSE,
  renderAll,
  t,
  toast,
  ui,
} from '../core/store.js';
import { playButtonLift, playKeySound, unlockAudio } from './splash.js';
import { isLeftColumnCollapsed, setLeftColumnCollapsed } from './left_rail.js';
import { effortLabel } from './model_picker.js';

function stretchLabel(unit) {
  return unit.has_stretch && Number.isFinite(unit.stretch)
    ? unit.stretch.toFixed(2) + '×' : (ui.lang === 'en' ? 'Unmeasured' : '未测');
}

function prepareDispatch(text) {
  const input = $('dispatch-note');
  if (!input) return;
  if (input.value.trim() && input.value !== text &&
      !window.confirm(ui.lang === 'en' ? 'Replace the current draft?' : '替换当前附加指令草稿？')) return;
  input.value = text;
  StudioApp.switchRightTab('dispatch');
  input.focus();
  toast(ui.lang === 'en' ? 'Draft ready. Review mode before sending.' : '指令已填入右栏，检查执行模式后再派发');
}

function fireTactileFeedback(el, kind = 'key') {
  try {
    unlockAudio();
    if (kind === 'lift') playButtonLift();
    else playKeySound();
  } catch {
    // Audio optional
  }
  if (el && el.classList) {
    el.classList.remove('is-pulsing');
    void el.offsetWidth;
    el.classList.add('is-pulsing');
    setTimeout(() => el.classList.remove('is-pulsing'), 760);
  }
}

function triggerFolioTransition() {
  const col = document.querySelector('#studio-view .col-left');
  if (!col) return;
  col.classList.remove('is-transitioning');
  void col.offsetWidth;
  col.classList.add('is-transitioning');
}

function mountConicHalo(target) {
  if (!target || target.querySelector(':scope > .st-halo')) return;
  const halo = document.createElement('span');
  halo.className = 'st-halo';
  halo.setAttribute('aria-hidden', 'true');
  const ray = document.createElement('i');
  ray.className = 'st-ray';
  halo.append(ray);
  target.prepend(halo);
}

const STAGE_HUES = [
  'var(--hue-1)',
  'var(--hue-2)',
  'var(--hue-3)',
  'var(--hue-4)',
  'var(--hue-5)',
  'var(--hue-6)',
  'var(--hue-7)',
];

const UNIT_PART_INDEX = {
  u_bodice: 0,
  u_armhole_r: 1,
  u_sleeve_r: 2,
  u_cuff_r: 3,
  u_coat: 0,
  u_obi: 0,
};

let lastPreset = null;
const dispatchDrafts = new Map();
let draftKey;
let lastAutoStage = null;

function routeStageIntoBestView(S, st) {
  if (!S || !st) return;
  if (S.workflow_preset === 'gaussian_van') {
    if (ui.mode === 'nodegraph') return;
    if (st.kind === 'gs_capture') {
      StudioApp.setMode('turnaround2d');
    } else if (st.kind === 'gs_splat' || st.kind === 'gs_extract') {
      StudioApp.setMode('viewport3d');
    } else if (st.kind === 'gs_deliver') {
      StudioApp.setMode('blender_live');
    }
    return;
  }
  if (S.workflow_preset !== 'modular_7' && S.workflow_preset !== 'agent_scratch') return;
  if (ui.mode === 'nodegraph') return;
  if (st.kind === 'concept_2d' || st.kind === 'hidden_structure') {
    StudioApp.setMode('turnaround2d');
  } else if (st.kind === 'unit_split' || st.kind === 'unit_assemble') {
    ui.shader = 'seam';
    ui.explode = st.kind === 'unit_split' ? 0.55 : 0.0;
    ui.poseDeg = 0;
    StudioApp.setMode('viewport3d');
  } else if (st.kind === 'unit_model') {
    ui.shader = 'clay';
    ui.explode = 0.15;
    ui.poseDeg = 45;
    StudioApp.setMode('viewport3d');
  } else if (st.kind === 'dynamic_heatmap' || st.kind === 'local_repair') {
    ui.shader = 'heat';
    ui.explode = 0.0;
    ui.poseDeg = 82;
    StudioApp.setMode('viewport3d');
  }
}

function renderSteppedRail(S) {
  const rail = $('acetate-stage-rail');
  if (!rail || !S || !S.stages) return;
  const stages = Object.values(S.stages);
  const isEn = ui.lang === 'en';
  const presetLabel = S.workflow_preset === 'gaussian_van'
    ? (isEn ? 'VAN · 3DGS' : '老式小面包')
    : (S.workflow_preset === 'agent_scratch' || S.workflow_preset === 'modular_7')
      ? (isEn ? 'AGENT SCRATCH' : '平地起模 7 步')
      : S.workflow_preset === 'lifecycle_5'
        ? (isEn ? 'FULL 5' : '全流程 5 步')
        : (isEn ? 'BLANK CANVAS' : '空白画布');

  const alertUnits = (S.modular_units || []).filter((u) => u.status === 'alert');

  const tabsHtml = stages.map((s, idx) => {
    const hue = STAGE_HUES[idx % STAGE_HUES.length];
    const active = s.id === S.active_stage;
    const hasAlert = (s.tickets && s.tickets.some((tk) => (tk.status || 'open') !== 'resolved'))
      || ((s.kind === 'dynamic_heatmap' || s.kind === 'local_repair') && alertUnits.length > 0);
    const shortTitle = s.label || getStageDisplayTitle(s) || s.short;
    return `
      <button type="button" class="ac-stage-tab ${active ? 'is-active' : ''}" data-ac-stage="${escHtml(s.id)}" style="--tab-hue:${hue}" title="${escHtml(s.title || shortTitle)}">
        <span class="ac-tab-swatch"></span>
        <span class="ac-tab-label">${escHtml(shortTitle)}</span>
        <span class="ac-tab-code">${escHtml(s.short)}</span>
        ${hasAlert ? '<span class="ac-tab-alert" title="存在待处理勘误"></span>' : ''}
      </button>
    `;
  }).join('');

  const leftHidden = isLeftColumnCollapsed();
  rail.innerHTML = `
    <div class="ac-rail-head">
      <span>${escHtml(presetLabel)}</span>
      <span class="mono">${stages.length}</span>
    </div>
    ${tabsHtml}
    <div class="ac-rail-foot">
      <button type="button" id="btn-rail-toggle-left" class="btn ac-rail-foot-btn" aria-pressed="${!leftHidden}" title="${isEn ? 'Toggle Left Panel (Shortcut [)' : '折叠或展开左侧详情面板（快捷键 [）'}">${leftHidden ? (isEn ? 'Expand Panel »' : '展开左侧栏 »') : (isEn ? '« Hide Panel' : '« 折叠左侧栏')}</button>
      <button type="button" id="btn-rail-graph" class="btn ac-rail-foot-btn">${isEn ? 'Node Graph' : '总览节点流'}</button>
      <button type="button" id="btn-rail-webgl" class="btn ac-rail-foot-btn">${isEn ? 'WebGL2 Stage' : 'WebGL2 视口'}</button>
    </div>
  `;

  rail.querySelectorAll('[data-ac-stage]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const sid = btn.dataset.acStage;
      if (!sid) return;
      fireTactileFeedback(btn, 'key');
      triggerFolioTransition();
      await StudioAPI.selectStage(sid);
      const nextSt = ui.serverState?.stages?.[sid];
      if (nextSt) routeStageIntoBestView(ui.serverState, nextSt);
    });
  });

  $('btn-rail-toggle-left')?.addEventListener('click', () => {
    fireTactileFeedback($('btn-rail-toggle-left'), 'key');
    setLeftColumnCollapsed(!isLeftColumnCollapsed());
  });
  $('btn-rail-graph')?.addEventListener('click', () => StudioApp.setMode('nodegraph'));
  $('btn-rail-webgl')?.addEventListener('click', () => StudioApp.setMode('viewport3d'));
}

function renderHandoffBar(S, st) {
  const titleEl = $('ac-folio-stage-title');
  const codeEl = $('ac-folio-stage-code');
  const flowEl = $('ac-handoff-flow');
  if (!titleEl || !codeEl || !flowEl || !st) return;

  const list = Object.values(S.stages || {});
  const idx = list.findIndex((x) => x.id === st.id);
  const prev = idx > 0 ? list[idx - 1] : null;
  const next = idx >= 0 && idx < list.length - 1 ? list[idx + 1] : null;

  titleEl.textContent = getStageDisplayTitle(st) || st.label || st.short;
  codeEl.textContent = st.short || st.id;

  const isEn = ui.lang === 'en';
  const prevTxt = prev ? `${prev.short} ${prev.label || prev.title}` : (isEn ? 'Input' : '源输入');
  const nextTxt = next ? `${next.short} ${next.label || next.title}` : (isEn ? 'Release' : '终验交付');
  flowEl.innerHTML = `
    <span class="ac-handoff-pill">${escHtml(prevTxt)}</span>
    <span>→</span>
    <strong style="color:var(--ac-paper-ink)">${escHtml(st.short)}</strong>
    <span>→</span>
    <span class="ac-handoff-pill">${escHtml(nextTxt)}</span>
  `;
}

function renderModularUnits(S, st) {
  const isModular = S.workflow_preset === 'modular_7' || S.workflow_preset === 'agent_scratch';
  const isGaussian = S.workflow_preset === 'gaussian_van';
  const gaussianCard = $('left-gaussian-card');
  const unitsCard = $('left-modular-units-card');
  const hiddenCard = $('left-hidden-structure-card');
  const repairCard = $('left-local-repair-card');
  const blenderCard = $('left-blender-card');

  gaussianCard?.classList.toggle('hidden', !isGaussian);
  hiddenCard?.classList.toggle('hidden', !isModular || st.kind !== 'hidden_structure');
  unitsCard?.classList.toggle(
    'hidden',
    !isModular || !['unit_split', 'unit_model', 'unit_assemble', 'dynamic_heatmap', 'local_repair'].includes(st.kind),
  );
  repairCard?.classList.toggle('hidden', !isModular || st.kind !== 'local_repair');
  if (blenderCard) {
    const hideBlender = isModular && (st.kind === 'concept_2d' || st.kind === 'hidden_structure');
    blenderCard.classList.toggle('hidden', hideBlender);
  }

  const units = Array.isArray(S.modular_units) ? S.modular_units : [];
  const countEl = $('mod-units-count');
  if (countEl) countEl.textContent = ui.lang === 'en' ? `${units.length} units` : `${units.length} 单元`;

  const listEl = $('ac-units-list');
  if (listEl) {
    if (!units.length) {
      listEl.innerHTML = `<div class="left-empty-hint">${ui.lang === 'en'
        ? 'Empty canvas — add your first minimal modeling unit below or let the Agent decompose from turnaround views.'
        : '当前为空画布 · 在下方添加首个最小建模单元，或让 Agent 从三视图自动拆分。'}</div>`;
    } else {
      // Surface alert units first like a precision errata table
      const ordered = [...units].sort((a, b) => (a.status === 'alert' ? -1 : 0) - (b.status === 'alert' ? -1 : 0));
      listEl.innerHTML = ordered.map((u) => {
        const isAct = u.id === S.active_unit_id;
        const isAlert = u.status === 'alert';
        const stTxt = isAlert ? `${stretchLabel(u)} 勘误` : (u.status === 'passed' ? 'PASS' : u.status.toUpperCase());
        return `
          <div class="ac-unit-row ${isAct ? 'is-active' : ''} ${isAlert ? 'is-alert' : ''}" data-unit-id="${escHtml(u.id)}" role="button" tabindex="0" title="${escHtml(u.note || '')}">
            <div style="min-width:0">
              <div class="ac-unit-name">${escHtml(ui.lang === 'en' ? (u.name_en || u.name) : u.name)}</div>
              <div class="ac-unit-meta mono">${escHtml(String(u.quads || 0))} Q · ${escHtml(String(u.seam_loops || 0))} 环 · ${escHtml(u.anchor || '')}</div>
            </div>
            <span class="ac-unit-st ${isAlert ? 'alert' : 'ok'}">${escHtml(stTxt)}</span>
          </div>
        `;
      }).join('');

      listEl.querySelectorAll('[data-unit-id]').forEach((row) => {
        row.addEventListener('click', async () => {
          const uid = row.dataset.unitId;
          if (!uid) return;
          fireTactileFeedback(row, 'key');
          const idx = Object.prototype.hasOwnProperty.call(UNIT_PART_INDEX, uid) ? UNIT_PART_INDEX[uid] : -1;
          ui.focusUnitPart = ui.focusUnitPart === idx ? -1 : idx;
          await StudioAPI.selectModularUnit(uid);
        });
      });
    }
  }

  // Update M7 summary with currently focused unit
  const activeUnit = units.find((u) => u.id === S.active_unit_id) || units[0];
  const repSum = $('ac-repair-summary');
  if (repSum) {
    repSum.textContent = activeUnit
      ? `当前锁定返修单元：${activeUnit.name}（${activeUnit.anchor} · 峰值 ${stretchLabel(activeUnit)}）。${activeUnit.note || ''}`
      : (ui.lang === 'en'
        ? 'No units locked yet — pin any red stretch zone or add a unit in M3 to run surgical local repair.'
        : '尚未锁定返修单元 · 可先在 M3 添加单元或在 M6 圈注红区，仅局部修补不推倒整模。');
  }
}

function renderErrataStrip(S, st) {
  const strip = $('acetate-errata-strip');
  const txt = $('ac-errata-text');
  const btn = $('btn-ac-errata-jump');
  if (!strip || !txt || !btn || !st) return;

  const isModular = S.workflow_preset === 'modular_7' || S.workflow_preset === 'agent_scratch';
  const openTickets = (st.tickets || []).filter((tk) => (tk.status || 'open') !== 'resolved');
  const alertUnits = (S.modular_units || []).filter((u) => u.status === 'alert');
  const show = openTickets.length > 0 || (isModular && alertUnits.length > 0);
  strip.classList.toggle('hidden', !show);
  if (!show) return;

  if (openTickets.length > 0) {
    txt.textContent = ui.lang === 'en'
      ? `ERRATA · ${openTickets.length} pinned defect(s) open`
      : `勘误签 · ${openTickets.length} 条视觉图钉待局部返修`;
  } else {
    const first = alertUnits[0];
    txt.textContent = ui.lang === 'en'
      ? `ERRATA · ${first.name_en || first.name} (${stretchLabel(first)} stretch)`
      : `勘误签 · ${first.name} (${stretchLabel(first)} 红区)`;
  }

  btn.textContent = isModular
    ? (st.id === 'm7_repair' ? (ui.lang === 'en' ? 'Re-check M6' : '回 M6 复验') : (ui.lang === 'en' ? 'M7 Local Repair →' : 'M7 局部返修 →'))
    : (ui.lang === 'en' ? 'Inspect Pins' : '定位勘误');
}

function renderModularWorkflow(S, st) {
  if (!S || !st) return;

  // Sync 3-Route Pipeline Switcher buttons
  $('btn-preset-classic')?.classList.toggle('btn-active', S.workflow_preset === 'classic_3');
  $('btn-preset-lifecycle')?.classList.toggle('btn-active', S.workflow_preset === 'gaussian_van' || S.workflow_preset === 'lifecycle_5');
  $('btn-preset-modular')?.classList.toggle('btn-active', S.workflow_preset === 'agent_scratch' || S.workflow_preset === 'modular_7');

  // When user switches into gaussian_van or agent_scratch, show its clean Node Graph overview
  const field = $('dispatch-note');
  const currentKey = S.workflow_preset + '/' + st.id;
  if (field && currentKey !== draftKey) {
    if (draftKey) dispatchDrafts.set(draftKey, field.value);
    field.value = dispatchDrafts.get(currentKey) || '';
    draftKey = currentKey;
  }
  const changed = lastPreset !== null && lastPreset !== S.workflow_preset;
  lastPreset = S.workflow_preset;
  if (changed && ui.mode !== "nodegraph") {
    if (S.workflow_preset === 'gaussian_van' || S.workflow_preset === 'agent_scratch' || S.workflow_preset === 'modular_7') {
      StudioApp.setMode('nodegraph');
    }
  }
  lastAutoStage = st.id;

  renderSteppedRail(S);
  renderHandoffBar(S, st);
  renderModularUnits(S, st);
  renderErrataStrip(S, st);
}

export function initModularWorkflow() {
  // Attach PR #32 rotating conic rim-light halo to primary drawer & key CTA buttons
  mountConicHalo($('agent-drawer'));
  mountConicHalo($('btn-dispatch'));

  // Ambient starlight aura glides gently toward whichever workbench column the pointer occupies
  const studio = $('studio-view');
  const bindZone = (sel, zone) => {
    const el = studio?.querySelector(sel);
    el?.addEventListener('pointerenter', () => studio.setAttribute('data-focus-zone', zone));
  };
  bindZone('.ac-stage-rail', 'rail');
  bindZone('.col-left', 'folio');
  bindZone('.col-center', 'stage');
  bindZone('.col-right', 'inspector');

  // Tactile mechanical keycap audio + water-wave ripple on route buttons & agent dock
  ['btn-preset-classic', 'btn-preset-lifecycle', 'btn-preset-modular', 'btn-agent-dock', 'btn-dispatch'].forEach((id) => {
    $(id)?.addEventListener('click', (e) => fireTactileFeedback(e.currentTarget, id === 'btn-dispatch' ? 'lift' : 'key'));
  });

  // Play subtle MX Brown key sound when selecting Agent or Model keycaps inside drawer
  $('agent-drawer')?.addEventListener('click', (e) => {
    const cap = e.target.closest('.agent-card, .model-chip, .effort-tick-btn');
    if (cap) fireTactileFeedback(cap, 'key');
  });

  $('btn-preset-modular')?.addEventListener('click', async () => {
    try {
      await StudioAPI.applyWorkflowPreset('agent_scratch');
      triggerFolioTransition();
      toast(ui.lang === 'en' ? 'Loaded Preset 2: Agent From-Scratch Modular Pipeline' : '已载入预设 2：Agent 平地起模（从零 7 步拼装）');
    } catch (e) {
      toast(t(e.message), true);
    }
  });

  // Preset 1: Vintage Van 3DGS Actions
  $('btn-gs-config')?.addEventListener('click', () => {
    StudioApp.openVanConnectModal?.();
  });

  $('btn-gs-dispatch')?.addEventListener('click', async () => {
    const src = ($('gs-source-path')?.value || '').trim();
    const iters = $('gs-iters')?.value || '15000';
    const extract = $('gs-extract')?.value || '2dgs';
    const st = getStage();
    const note = `[老式小面包 · 3DGS 高斯泼溅 · ${st?.short || 'G3'}] 数据源：${src || '(待挂载本地视频/图像集)'}；训练步数：${iters}；表面提取：${extract}。请重点剔除浮空噪点并修补反光风挡与底盘。`;
    prepareDispatch(note);
  });

  $('btn-gs-preview')?.addEventListener('click', () => {
    StudioApp.setMode('viewport3d');
    $('v3d-glb-file')?.click();
  });

  // Author Easter Egg: click "v0.41 · BY GuanXuanCS" 5 times OR type "neko" anywhere outside inputs
  const spawnStarlightShower = () => {
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches) return;
    const layer = document.createElement('div');
    layer.className = 'st-egg-shower';
    layer.setAttribute('aria-hidden', 'true');
    const glyphs = ['✦', '★', '✧', '🐾', '⋆'];
    for (let i = 0; i < 26; i++) {
      const sp = document.createElement('span');
      sp.className = 'st-egg-spark';
      sp.textContent = glyphs[i % glyphs.length];
      sp.style.left = `${4 + Math.random() * 92}%`;
      sp.style.setProperty('--dur', `${1.6 + Math.random() * 1.4}s`);
      sp.style.setProperty('--dl', `${Math.random() * 0.45}s`);
      sp.style.setProperty('--drift', `${(Math.random() - 0.5) * 90}px`);
      sp.style.fontSize = `${12 + Math.round(Math.random() * 12)}px`;
      layer.append(sp);
    }
    document.body.append(layer);
    setTimeout(() => layer.remove(), 3400);
  };

  const openAuthorEasterEgg = () => {
    fireTactileFeedback($('btn-author-egg'), 'lift');
    spawnStarlightShower();
    let modal = $('st-author-egg-modal');
    if (!modal) {
      modal = document.createElement('div');
      modal.id = 'st-author-egg-modal';
      modal.className = 'st-egg-backdrop';
      modal.innerHTML = `
        <div class="st-egg-card" role="dialog" aria-modal="true" aria-label="GuanXuanCS Secret Card">
          <div class="st-egg-badge mono">★ SECRET EDITION · v0.41 ★</div>
          <h3 class="st-egg-title">Hello 3DNeko Studio · BY GuanXuanCS</h3>
          <p class="st-egg-quote">
            「每一条干净的四边面布线、每一束老式小面包的高斯星尘，都藏着一只认真守在工作台旁的星光小猫。<br/>
            感谢你打开这份空空如也的开源画布——去捏出属于你的世界吧。」
          </p>
          <div class="st-egg-meta mono">Crafted by GuanXuanCS (彩石) · Starlight Neko Edition · MIT + GPL Process Isolation</div>
          <div class="st-egg-actions">
            <button type="button" id="btn-egg-stars" class="st-dr-pill-btn">再撒一把星光 ✦</button>
            <button type="button" id="btn-egg-close" class="btn btn-primary">收进星盒</button>
          </div>
        </div>
      `;
      document.body.append(modal);
      modal.addEventListener('click', (e) => {
        if (e.target === modal) modal.classList.add('hidden');
      });
      modal.querySelector('#btn-egg-close')?.addEventListener('click', () => modal.classList.add('hidden'));
      modal.querySelector('#btn-egg-stars')?.addEventListener('click', () => {
        fireTactileFeedback(modal.querySelector('#btn-egg-stars'), 'key');
        spawnStarlightShower();
      });
    }
    modal.classList.remove('hidden');
  };

  let eggClicks = 0;
  let eggResetTimer = null;
  $('btn-author-egg')?.addEventListener('click', () => {
    eggClicks += 1;
    clearTimeout(eggResetTimer);
    eggResetTimer = setTimeout(() => { eggClicks = 0; }, 2000);
    if (eggClicks >= 3 && eggClicks < 5) {
      $('btn-author-egg')?.classList.add('is-charging');
    }
    if (eggClicks >= 5) {
      eggClicks = 0;
      $('btn-author-egg')?.classList.remove('is-charging');
      openAuthorEasterEgg();
    }
  });

  let keySeq = '';
  document.addEventListener('keydown', (e) => {
    const tag = (e.target?.tagName || '').toUpperCase();
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || e.target?.isContentEditable) return;
    if (e.ctrlKey || e.metaKey || e.altKey || e.key.length !== 1) return;
    keySeq = (keySeq + e.key.toLowerCase()).slice(-6);
    if (keySeq.endsWith('neko') || keySeq.endsWith('gxcs')) {
      keySeq = '';
      openAuthorEasterEgg();
    }
  });

  $('btn-hs-dispatch')?.addEventListener('click', async () => {
    const focus = ($('hs-focus')?.value || '').trim();
    const note = `[M2 GPT ImageGen 补全隐藏结构] 基于 M1 三视图生成被遮挡内层结构打版概念图，重点补全：${focus || '袖窿锚点、腋下菱形插角、内外双层滚边截面'}。`;
    prepareDispatch(note);
  });

  $('btn-hs-next')?.addEventListener('click', async () => {
    if (ui.serverState?.stages?.m3_units) {
      await StudioAPI.selectStage('m3_units');
      ui.shader = 'seam';
      ui.explode = 0.55;
      StudioApp.setMode('viewport3d');
    }
  });

  $('btn-ac-unit-add')?.addEventListener('click', async () => {
    const inp = $('ac-unit-new-name');
    const name = (inp?.value || '').trim();
    if (!name) { toast('请先输入最小建模单元名称', true); return; }
    try {
      await StudioAPI.upsertModularUnit({ name, status: 'pending' });
      inp.value = '';
      toast(`已加入 R0 最小建模单元：${name}`);
    } catch (e) {
      toast(t(e.message), true);
    }
  });

  $('btn-ac-unit-toggle')?.addEventListener('click', async () => {
    const S = ui.serverState;
    const u = (S?.modular_units || []).find((x) => x.id === S.active_unit_id);
    if (!u) return;
    const nextAlert = u.status !== 'alert';
    try {
      await StudioAPI.upsertModularUnit({
        id: u.id,
        status: nextAlert ? 'alert' : 'pending',
      });
      toast(nextAlert ? `已标记「${u.name}」为红区勘误` : `已标记「${u.name}」待复验`);
    } catch (e) {
      toast(t(e.message), true);
    }
  });

  $('btn-ac-unit-webgl')?.addEventListener('click', () => {
    ui.shader = ui.serverState?.active_stage === 'm6_heatmap' ? 'heat' : 'seam';
    StudioApp.setMode('viewport3d');
  });

  $('btn-ac-repair-dispatch')?.addEventListener('click', async () => {
    const S = ui.serverState;
    const u = (S?.modular_units || []).find((x) => x.id === S.active_unit_id) || (S?.modular_units || [])[0];
    if (!u) return toast('请先在 M3 添加建模单元', true);
    const extra = `[M7 局部外科返修] 仅针对目标单元「${u.name}」(${u.anchor || '未指定锚点'}) 按勘误记录局部修复：${u.note || '先定位问题并记录复现姿态'}，严禁整模重拓扑，修完回到 M6 复验热力图。`;
    prepareDispatch(extra);
  });

  $('btn-ac-repair-recheck')?.addEventListener('click', async () => {
    if (ui.serverState?.stages?.m6_heatmap) {
      await StudioAPI.selectStage('m6_heatmap');
      ui.shader = 'heat';
      ui.poseDeg = 85;
      ui.explode = 0;
      StudioApp.setMode('viewport3d');
      toast('已回跳 M6 动态热力图复验闭环');
    }
  });

  $('btn-ac-errata-jump')?.addEventListener('click', async () => {
    const S = ui.serverState;
    if (!S) return;
    if (['modular_7', 'agent_scratch'].includes(S.workflow_preset)) {
      if (S.active_stage === 'm7_repair' && S.stages.m6_heatmap) {
        await StudioAPI.selectStage('m6_heatmap');
        ui.shader = 'heat';
        ui.poseDeg = 85;
        StudioApp.setMode('viewport3d');
        return;
      }
      if (S.stages.m7_repair) {
        await StudioAPI.selectStage('m7_repair');
        const u = (S.modular_units || []).find((x) => x.status === 'alert');
        if ($('dispatch-note') && u && !$('dispatch-note').value.trim()) {
          if (S.active_unit_id !== u.id) await StudioAPI.selectModularUnit(u.id);
          $('dispatch-note').value = `局部返修「${u.name}」：${u.note || '根据实际勘误位置修复并复验。'}`;
        }
        ui.rightTab = 'dispatch';
        renderAll();
      }
    } else {
      ui.rightTab = 'dispatch';
      renderAll();
    }
  });

const MURMUR_MODE_STORAGE = 'hello3dneko.murmurMode'; // 'compact' | 'expanded' | 'minimized'
let murmurMode = 'compact';
let liveMcpNotes = [];

function applyMurmurMode(mode) {
  murmurMode = ['compact', 'expanded', 'minimized'].includes(mode) ? mode : 'compact';
  const dock = $('agent-murmur-dock');
  if (!dock) return;
  dock.classList.toggle('is-expanded', murmurMode === 'expanded');
  dock.classList.toggle('is-minimized', murmurMode === 'minimized');
  const expBtn = $('btn-murmur-expand');
  const minBtn = $('btn-murmur-min');
  const isEn = ui.lang === 'en';
  if (expBtn) expBtn.textContent = murmurMode === 'expanded' ? (isEn ? 'Normal' : '还原') : (isEn ? 'Expand' : '展开');
  if (minBtn) minBtn.textContent = murmurMode === 'minimized' ? (isEn ? 'Show' : '打开') : (isEn ? 'Fold' : '收起');
  const inlineEl = $('murmur-latest-inline');
  if (inlineEl) inlineEl.classList.toggle('hidden', murmurMode !== 'minimized');
  try { localStorage.setItem(MURMUR_MODE_STORAGE, murmurMode); } catch {}
  window.dispatchEvent(new Event('resize'));
  setTimeout(() => window.dispatchEvent(new Event('resize')), 240);
}

function renderAgentMurmurDock(S) {
  const dock = $('agent-murmur-dock');
  const feed = $('murmur-feed');
  if (!dock || !feed || !S) return;
  const isEn = ui.lang === 'en';
  const ag = getAgent();
  const activeModel = (ag && S.active_models && S.active_models[ag.id]) || 'default';
  const activeEffort = (ag && S.active_efforts && S.active_efforts[ag.id]) || '';
  const isInfinite = activeEffort === 'infinite';

  const jobs = Array.isArray(S.jobs) ? S.jobs : [];
  const runningJob = jobs.find((j) => j.status === 'running' || j.status === 'queued');
  const isBusy = Boolean(runningJob);

  const titleEl = $('murmur-title');
  if (titleEl) titleEl.textContent = isEn ? 'Agent Thought Stream' : '模型思考流';

  const tagEl = $('murmur-agent-tag');
  if (tagEl) {
    tagEl.textContent = `${ag ? ag.name : 'Agent'} · ${activeModel} · ${effortLabel(activeEffort)}`;
    tagEl.classList.toggle('is-infinite', isInfinite);
  }

  const pulseEl = $('murmur-pulse');
  if (pulseEl) {
    pulseEl.classList.toggle('is-busy', isBusy);
    pulseEl.classList.toggle('is-infinite', isInfinite);
  }

  const stateEl = $('murmur-state-pill');
  if (stateEl) {
    if (isBusy) {
      const pct = runningJob?.progress?.percent;
      const pctTxt = Number.isFinite(pct) ? ` ${pct}%` : '';
      stateEl.textContent = isInfinite
        ? (isEn ? `∞ Thinking${pctTxt}...` : `∞ 无限思考中${pctTxt}...`)
        : (isEn ? `Thinking${pctTxt}...` : `叽里咕噜中${pctTxt}...`);
      stateEl.className = `st-murmur-state mono is-busy${isInfinite ? ' is-infinite' : ''}`;
    } else {
      stateEl.textContent = isEn ? 'Idle · Ready' : '待命中 · 实时监听';
      stateEl.className = 'st-murmur-state mono';
    }
  }

  // Merge live running job tail + recent SSE MCP events + backend logs (newest first)
  const items = [];
  if (runningJob && Array.isArray(runningJob.log_tail)) {
    for (let i = runningJob.log_tail.length - 1; i >= 0; i--) {
      const line = String(runningJob.log_tail[i] || '').trim();
      if (line) items.push({ ts: 'LIVE', tag: 'THINK', msg: line, fresh: true });
    }
  }
  for (const ev of liveMcpNotes.slice(0, 4)) {
    items.push(ev);
  }
  const logs = Array.isArray(S.logs) ? S.logs : [];
  for (const row of logs.slice(0, 18)) {
    if (!row || !row.msg) continue;
    items.push({ ts: row.ts || '--:--', tag: row.tag || 'LOG', msg: row.msg, fresh: false });
  }

  const limit = murmurMode === 'expanded' ? 18 : 5;
  const shown = items.slice(0, limit);

  const inlineEl = $('murmur-latest-inline');
  if (inlineEl) {
    const first = shown[0];
    inlineEl.textContent = first
      ? `[${first.tag}] ${first.msg}`
      : (isEn ? 'Waiting for model output or MCP tool calls...' : '等待模型推理、握手或 MCP 工具调用...');
  }

  if (!shown.length) {
    feed.innerHTML = `<div class="st-murmur-empty">${isEn
      ? 'Quiet for now — switch models, test handshake, or dispatch a stage to watch live model thoughts & CLI output stream here.'
      : '安静待命中 — 切换模型、发「你好」握手或派发任务后，模型的实时思考与 CLI 输出会在这里滚起来。'}</div>`;
    return;
  }

  feed.innerHTML = shown.map((it, i) => `
    <div class="st-murmur-line${i === 0 ? ' is-latest' : ''}${it.fresh ? ' is-live' : ''}">
      <span class="st-murmur-ts">${escHtml(it.ts)}</span>
      <span class="st-murmur-tag">${escHtml(it.tag)}</span>
      <span class="st-murmur-msg">${escHtml(it.msg)}</span>
    </div>
  `).join('');
}

  onRender((S, st) => {
    renderModularWorkflow(S, st);
    renderAgentMurmurDock(S);
  });

  // Restore saved murmur dock state and bind controls
  try {
    const savedMode = localStorage.getItem(MURMUR_MODE_STORAGE);
    if (savedMode) murmurMode = savedMode;
  } catch {}
  applyMurmurMode(murmurMode);

  $('btn-murmur-expand')?.addEventListener('click', () => {
    fireTactileFeedback($('btn-murmur-expand'), 'key');
    applyMurmurMode(murmurMode === 'expanded' ? 'compact' : 'expanded');
    if (ui.serverState) renderAgentMurmurDock(ui.serverState);
  });
  $('btn-murmur-min')?.addEventListener('click', () => {
    fireTactileFeedback($('btn-murmur-min'), 'key');
    applyMurmurMode(murmurMode === 'minimized' ? 'compact' : 'minimized');
    if (ui.serverState) renderAgentMurmurDock(ui.serverState);
  });
  $('btn-murmur-stream')?.addEventListener('click', () => {
    ui.rightTab = 'stream';
    renderAll();
  });

  onSSE('mcp_activity', (ev) => {
    if (!ev) return;
    const summary = ev.summary || ev.tool || ev.method || 'MCP activity';
    liveMcpNotes.unshift({
      ts: new Date().toLocaleTimeString('en-GB', { hour12: false }),
      tag: 'MCP',
      msg: String(summary),
      fresh: true,
    });
    liveMcpNotes = liveMcpNotes.slice(0, 8);
    if (ui.serverState) renderAgentMurmurDock(ui.serverState);
  });
  onSSE('job', () => {
    if (ui.serverState) renderAgentMurmurDock(ui.serverState);
  });
}
