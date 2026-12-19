/* Hello 3DNeko Studio v0.3 — Center Stage, Blender Live Preview, Real WebGL2 3D/Heatmap & Visual Pin System */

import { StudioAPI } from '../core/api.js';
import {
  $,
  StudioApp,
  escHtml,
  getStage,
  onRender,
  renderAll,
  t,
  ticketBadgeCls,
  toast,
  ui,
} from '../core/store.js';
import { triggerBlenderRender } from './left_rail.js';
import { WebGL2StudioViewport } from './webgl_viewport.js';

let glViewport = null;
let glInitFailed = false;
let stageKey = '';
let loadVersion = 0;
let stageLoad = null;
let stageLoadState = 'idle';
let lastLocalGlb = null;
const zoomControllers = [];

function bindStageZoom(box, target, pill, isReady) {
  if (!box || !target) return null;
  let scale = 1, ox = 50, oy = 50;
  const apply = (smooth) => {
    target.style.transition = smooth ? 'transform 0.22s var(--st-ease, ease)' : '';
    target.style.transformOrigin = `${ox}% ${oy}%`;
    target.style.transform = scale > 1.01 ? `scale(${scale.toFixed(3)})` : '';
    if (!pill) return;
    pill.classList.toggle('hidden', scale <= 1.01 || !isReady());
    pill.textContent = `${scale.toFixed(1)}× · ${ui.lang === 'en' ? 'Reset' : '还原'}`;
  };
  const setOrigin = (e) => {
    const r = target.getBoundingClientRect();
    if (!r.width || !r.height) return;
    ox = Math.max(0, Math.min(100, ((e.clientX - r.left) / r.width) * 100));
    oy = Math.max(0, Math.min(100, ((e.clientY - r.top) / r.height) * 100));
  };
  box.addEventListener('wheel', (e) => {
    if (!isReady()) return;
    e.preventDefault();
    if (scale <= 1.01) setOrigin(e);
    scale = Math.max(1, Math.min(3, scale - e.deltaY * 0.0014));
    if (scale <= 1.02) { scale = 1; ox = 50; oy = 50; }
    apply(false);
  }, { passive: false });
  box.addEventListener('dblclick', (e) => {
    if (!isReady() || ui.pinMode || e.target.closest('button')) return;
    if (scale > 1.01) { scale = 1; ox = 50; oy = 50; } else { setOrigin(e); scale = 2; }
    apply(true);
  });
  pill?.addEventListener('click', (e) => { e.stopPropagation(); scale = 1; ox = 50; oy = 50; apply(true); });
  const ctrl = { reset: () => { scale = 1; ox = 50; oy = 50; apply(false); }, sync: () => apply(false) };
  zoomControllers.push(ctrl);
  return ctrl;
}

function ensureWebGL() {
  if (glViewport || glInitFailed) return glViewport;
  const canvas = $('v3d-canvas');
  if (!canvas) return null;
  try {
    glViewport = new WebGL2StudioViewport(canvas);
    return glViewport;
  } catch (err) {
    console.warn('[Studio WebGL2] init failed:', err);
    glInitFailed = true;
    return null;
  }
}

function cancelMeshLoad() {
  loadVersion++;
  stageLoad?.abort();
  stageLoad = null;
}

function clearViewportMesh() {
  cancelMeshLoad();
  glViewport?.clearMesh();
  lastLocalGlb = null;
  ui.emptyOverlayDismissed = false;
  ui.focusUnitPart = -1;
}

function syncStageMesh(S, st) {
  const key = JSON.stringify([S.workflow_preset, st?.id, st?.asset_path, st?.asset_revision]);
  if (stageKey !== key) {
    stageKey = key;
    clearViewportMesh();
    stageLoadState = 'idle';
    zoomControllers.forEach((z) => z.reset());
  }
  if (ui.mode !== 'viewport3d') {
    if (stageLoadState === 'failed') stageLoadState = 'idle';
    return;
  }
  if (stageLoadState === 'idle' && /\.glb$/i.test(st?.asset_path || '')) {
    maybeLoadStageGlb(st);
  }
}

async function maybeLoadStageGlb(st) {
  const vp = ensureWebGL();
  if (!vp) return;
  const version = ++loadVersion;
  stageLoad = new AbortController();
  stageLoadState = 'loading';
  try {
    const res = await fetch('/api/stage/glb/' + encodeURIComponent(st.id), {
      signal: stageLoad.signal, cache: 'no-store',
    });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const buf = await res.arrayBuffer();
    if (version !== loadVersion) return;
    vp.loadGlbArrayBuffer(buf, st.asset_path.split(/[\\/]/).pop());
    stageLoadState = 'loaded';
    render3DChrome();
  } catch (err) {
    if (version !== loadVersion) return;
    stageLoadState = 'failed';
    toast((ui.lang === 'en' ? 'GLB preview failed: ' : 'GLB 预览失败：') + err.message, true);
  } finally {
    if (version === loadVersion) stageLoad = null;
  }
}

const cameras = {
  front:['正面','Front'], three_quarter:['左前','Front L'], left:['左侧','Left'],
  rear_left:['左后','Rear L'], back:['背面','Back'], rear_right:['右后','Rear R'],
  right:['右侧','Right'], front_right:['右前','Front R'], top:['俯视','Top'], bottom:['仰视','Bottom'],
};
let stripKey = '';
function availableViews(render) {
  return Object.keys(cameras).filter(key => render?.urls?.[key]);
}
function stepView(delta) {
  const keys = availableViews(getStage()?.latest_render);
  if (!keys.length) return;
  ui.liveAngle = keys[(keys.indexOf(ui.liveAngle) + keys.length + delta) % keys.length];
  zoomControllers[0]?.reset();
  renderAll();
}

function renderGallery(S, st) {
  const lr = st.latest_render;
  const keys = availableViews(lr);
  const en = ui.lang === 'en';
  const live = keys.length > 0;
  const busy = (S.active_jobs || []).some(j => j.kind === 'blender_preview' && j.status === 'running');
  const label = k => cameras[k][en ? 1 : 0];
  const strip = $('live-angle-tabs');
  const key = JSON.stringify([lr?.run_id, keys, ui.lang]);
  if (key !== stripKey) {
    stripKey = key;
    strip.replaceChildren(...keys.map(k => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.dataset.ang = k;
      const thumb = new Image();
      thumb.src = lr.urls[k];
      thumb.alt = '';
      btn.append(thumb, label(k));
      return btn;
    }));
  }
  $('live-empty').classList.toggle('hidden', live);
  $('live-photo').classList.toggle('hidden', !live);
  $('live-prev').disabled = $('live-next').disabled = keys.length < 2;
  $('live-prev').title = en ? 'Previous view' : '上一角度';
  $('live-next').title = en ? 'Next view' : '下一角度';
  $('live-download').textContent = en ? 'Save PNG' : '导出 PNG';
  $('live-archive').textContent = en ? 'All ZIP' : '整组 ZIP';
  $('live-archive').title = en ? 'Original PNGs and topology report' : '原始 PNG 和拓扑报告，不含图钉';
  $('live-download').disabled = $('live-archive').disabled = !live;
  const boundPath = String(st.asset_path || '').trim();
  const boundName = boundPath ? (boundPath.split(/[\\/]/).pop() || 'model.glb') : '';
  for (const id of ['live-download-model', 'btn-v3d-download-model']) {
    const local = id === 'btn-v3d-download-model' && lastLocalGlb;
    const modelName = local?.name || boundName;
    const hasModel = Boolean(modelName);
    const btn = $(id);
    if (!btn) continue;
    btn.textContent = en ? 'Download Model' : '下载模型';
    btn.disabled = !hasModel;
    btn.title = hasModel
      ? (en ? `Download ${modelName}` : `下载模型文件：${modelName}`)
      : (en ? 'No bound or loaded 3D model on this stage yet' : '当前阶段尚未挂载或载入 3D 模型');
  }
  $('btn-quick-render').disabled = busy;
  const redo = $('live-rerender');
  redo.classList.toggle('hidden', !live);
  redo.disabled = busy;
  redo.textContent = busy ? (en ? 'Rendering…' : '实拍中…') : (en ? 'Reshoot 10' : '重拍十视图');
  const meta = $('live-render-meta');
  if (!live) {
    $('live-caption').textContent = en ? '10 views' : '十视图';
    $('live-img').removeAttribute('src');
    meta.textContent = busy ? t('blRendering') : t('noRenderYet');
    return;
  }
  if (!keys.includes(ui.liveAngle)) ui.liveAngle = keys[0];
  const angle = ui.liveAngle;
  const img = $('live-img');
  if (img.getAttribute('src') !== lr.urls[angle]) img.src = lr.urls[angle];
  img.alt = label(angle);
  $('live-caption').textContent = label(angle) + '  ' + (keys.indexOf(angle)+1) + '/' + keys.length;
  for (const btn of strip.children) {
    const selected = btn.dataset.ang === angle;
    btn.setAttribute('aria-pressed', String(selected));
    if (selected && strip.clientWidth && (btn.offsetLeft < strip.scrollLeft ||
        btn.offsetLeft + btn.offsetWidth > strip.scrollLeft + strip.clientWidth)) {
      strip.scrollLeft = btn.offsetLeft - (strip.clientWidth - btn.offsetWidth) / 2;
    }
  }
  const sum = lr.summary || {};
  const source = lr.source === 'procedural_open_demo' ? (en ? 'Demo' : '演示网格') : lr.source;
  meta.textContent = [source, (sum.face_count ?? '—') + (en ? ' faces' : ' 面'),
    (sum.quad_pct ?? '—') + (en ? '% quads' : '% 四边面'),
    (en ? 'Non-manifold ' : '非流形边 ') + (sum.non_manifold_edges ?? '—'),
    lr.cycles_device, lr.elapsed_seconds + 's',
    keys.length < 10 ? (en ? 'Legacy set · reshoot for 10 views' : '旧版实拍 · 重拍可补齐十个角度') : ''
  ].filter(Boolean).join(' · ');
}

async function exportPhotoSet(all) {
  const lr = getStage()?.latest_render;
  if (!lr?.urls?.[ui.liveAngle]) return;
  const angle = ui.liveAngle;
  const url = all ? '/api/renders/' + encodeURIComponent(lr.run_id) + '/views.zip' : lr.urls[angle];
  try {
    const response = await fetch(url);
    if (!response.ok) throw new Error(ui.lang === 'en' ? 'Render set incomplete. Reshoot first.' : '实拍文件不完整，请重新渲染');
    const link = document.createElement('a');
    link.href = URL.createObjectURL(await response.blob());
    link.download = lr.run_id + (all ? '-views.zip' : '-' + angle + '.png');
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  } catch (error) { toast(error.message, true); }
}

async function downloadCurrentModel(event) {
  const st = getStage();
  const en = ui.lang === 'en';
  const boundPath = String(st?.asset_path || '').trim();
  try {
    let blob = null;
    let filename = 'model.glb';
    if (event.currentTarget.id === 'btn-v3d-download-model' && lastLocalGlb) {
      blob = lastLocalGlb;
      filename = lastLocalGlb.name;
    } else if (boundPath && st?.id) {
      const response = await fetch('/api/stage/asset/' + encodeURIComponent(st.id));
      if (!response.ok) {
        throw new Error(en ? 'Stage model file not found or unsupported format.' : '当前阶段的模型文件不存在或格式不支持下载');
      }
      blob = await response.blob();
      filename = boundPath.split(/[\\/]/).pop() || 'model.glb';
    } else {
      toast(en ? 'No 3D model available to download on this stage yet.' : '当前阶段暂无可下载的 3D 模型', true);
      return;
    }
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    toast(en ? `Downloading ${filename}` : `开始下载模型：${filename}`);
  } catch (error) {
    toast(error.message, true);
  }
}

export function renderPins() {
  const st = getStage();
  if (!st) return;
  const tkStatuses = t('ticketStatuses') || {};
  const drawInto = (container) => {
    if (!container) return;
    if (!ui.showPins) { container.innerHTML = ''; return; }
    const visible = pin => container.id === 'live-pins-layer'
      ? pin.pose === ui.liveAngle : !Object.hasOwn(cameras, pin.pose) || pin.pose === 'back';
    let html = st.tickets.map((tk, idx) => {
      if (!visible(tk)) return '';
      const focused = tk.id === ui.focusedTicketId;
      const tkSt = tk.status || 'open';
      const stLabel = Object.prototype.hasOwnProperty.call(tkStatuses, tkSt) ? tkStatuses[tkSt] : tkSt;
      const resText = String(tk.resolution == null ? '' : tk.resolution).trim();
      const bCls = [
        Number(tk.y) < 30 ? 'is-below' : '',
        Number(tk.x) > 74 ? 'is-left' : (Number(tk.x) < 26 ? 'is-right' : ''),
      ].filter(Boolean).join(' ');
      return `
      <div class="pin-anchor ${focused ? 'is-focused' : ''}" style="left:${escHtml(tk.x)}%;top:${escHtml(tk.y)}%">
        ${focused ? '<span class="pin-ripple" style="position:absolute;left:50%;top:50%;width:26px;height:26px;border-radius:999px;border:2px solid var(--ac-vermilion);pointer-events:none"></span>' : ''}
        <button type="button" data-pinid="${escHtml(tk.id)}" class="pin-dot-btn ${focused ? 'focused' : ''}" title="${escHtml(tk.part)}: ${escHtml(tk.note)}">${idx + 1}</button>
        ${focused ? `<div class="pin-bubble ${bCls}">
          <div class="pin-bubble-head"><span class="mono pin-bubble-part">#${idx + 1} · ${escHtml(tk.part)}</span><span class="badge ${ticketBadgeCls(tkSt)}">${escHtml(stLabel)}</span><button type="button" class="pin-bubble-close" data-pinclose="${escHtml(tk.id)}" aria-label="Close">×</button></div>
          <div class="pin-bubble-note">${escHtml(tk.note)}</div>${resText ? `<div class="pin-bubble-res">${escHtml(t('ticketResolutionPrefix'))}${escHtml(resText)}</div>` : ''}
        </div>` : ''}
      </div>`;
    }).join('');
    if (ui.pendingPin && visible(ui.pendingPin)) {
      html += `<div style="position:absolute;left:${ui.pendingPin.x}%;top:${ui.pendingPin.y}%;transform:translate(-50%,-50%);width:24px;height:24px;background:var(--ac-vermilion);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;border:2px solid #faf8f3">+</div>`;
    }
    container.innerHTML = html;
    container.querySelectorAll('[data-pinid]').forEach((b) => {
      b.addEventListener('click', (e) => {
        e.stopPropagation();
        const pid = b.dataset.pinid;
        ui.focusedTicketId = pid;
        renderAll();
        requestAnimationFrame(() => document.querySelector(`.ticket-item[data-tid="${CSS.escape(pid)}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }));
      });
    });
    container.querySelectorAll('[data-pinclose]').forEach((b) => {
      b.addEventListener('click', (e) => { e.stopPropagation(); ui.focusedTicketId = null; renderAll(); });
    });
    container.querySelectorAll('.pin-bubble').forEach((el) => el.addEventListener('click', (e) => e.stopPropagation()));
  };
  drawInto($('live-pins-layer'));
  drawInto($('v3d-pins-layer'));
  drawInto($('ta-pins-layer'));
}

export function openPinComposer(x, y, pose) {
  ui.pendingPin = { x, y, pose };
  if ($('pin-coord-text')) $('pin-coord-text').textContent = `${pose} · (${x}%, ${y}%)`;
  $('pin-composer')?.classList.remove('hidden');
  renderPins();
  $('pin-note')?.focus();
}

function syncSliders() {
  const pSl = $('v3d-pose-slider');
  const pVal = $('v3d-pose-val');
  if (pSl && document.activeElement !== pSl) pSl.value = String(Math.round(ui.poseDeg || 0));
  if (pVal) pVal.textContent = `${Math.round(ui.poseDeg || 0)}°`;

  const eSl = $('v3d-explode-slider');
  const eVal = $('v3d-explode-val');
  const pct = Math.round((ui.explode || 0) * 100);
  if (eSl && document.activeElement !== eSl) eSl.value = String(pct);
  if (eVal) eVal.textContent = `${pct}%`;

  const pill = $('hud-stretch-pill');
  if (pill) {
    if (glViewport && glViewport.hasMesh()) {
      pill.textContent = ui.lang === 'en' ? 'Pose preview · unmeasured' : '姿态预览 · 拉伸未测';
      pill.classList.remove('hot');
    } else {
      pill.textContent = ui.lang === 'en' ? 'Empty Stage' : '待载入 .glb';
      pill.classList.remove('hot');
    }
  }
  $('v3d-heat-legend')?.classList.toggle('hidden', ui.shader !== 'heat' || !(glViewport && glViewport.hasMesh()));
  $('v3d-empty-overlay')?.classList.toggle('hidden', Boolean((glViewport && glViewport.hasMesh()) || ui.emptyOverlayDismissed));
}

function render3DChrome() {
  const poses = ui.lang === 'en'
    ? [['rest', 'Rest 0°', 0, 24], ['elbow', 'Elbow 45°', 45, 38], ['arms_up', 'Raise 90°', 90, 14], ['back', 'Back', 25, 195]]
    : [['rest', '静止 0°', 0, 24], ['elbow', '弯肘 45°', 45, 38], ['arms_up', '抬臂 90°', 90, 14], ['back', '背面', 25, 195]];
  const poseEl = $('pose-pills');
  if (poseEl) {
    poseEl.innerHTML = poses.map(([id, label]) => `<button type="button" data-p="${id}" class="btn ${ui.pose === id ? 'btn-active' : ''}">${label}</button>`).join('');
    poseEl.querySelectorAll('[data-p]').forEach((b) => {
      b.addEventListener('click', () => {
        const hit = poses.find((x) => x[0] === b.dataset.p);
        if (!hit) return;
        ui.pose = hit[0];
        ui.poseDeg = hit[2];
        ui.targetYaw = hit[3];
        syncSliders();
        render3DChrome();
      });
    });
  }

  const shaders = ui.lang === 'en'
    ? [['pbr', 'Full Render'], ['clay', 'Clay'], ['wire', 'Quad Wire'], ['seam', 'Seam'], ['heat', 'Heatmap'], ['toon', 'Toon']]
    : [['pbr', '完整渲染'], ['clay', '白模'], ['wire', '四边面'], ['seam', '接缝'], ['heat', '动态热力图'], ['toon', '赛璐璐']];
  const shaderEl = $('shader-pills');
  if (shaderEl) {
    shaderEl.innerHTML = shaders.map(([id, label]) => `<button type="button" data-s="${id}" class="btn ${ui.shader === id ? 'btn-active' : ''}">${label}</button>`).join('');
    shaderEl.querySelectorAll('[data-s]').forEach((b) => {
      b.addEventListener('click', () => {
        ui.shader = b.dataset.s;
        syncSliders();
        render3DChrome();
      });
    });
  }
  syncSliders();
}

function drawWebGL3D() {
  if (ui.mode !== 'viewport3d' || !ui.serverState || !ui.serverState.onboarding_completed) return;
  const vp = ensureWebGL();
  if (!vp) return;
  ui.yaw += (ui.targetYaw - ui.yaw) * 0.16;
  ui.pitch += (ui.targetPitch - ui.pitch) * 0.16;
  const camEl = $('hud-cam');
  if (camEl) {
    camEl.textContent = `Orbit ${Math.round(((ui.yaw % 360) + 360) % 360)}°/${Math.round(ui.pitch)}° · ${ui.zoom.toFixed(2)}×`;
  }
  const meshEl = $('hud-mesh-label');
  if (vp.hasMesh()) {
    $('v3d-empty-overlay')?.classList.add('hidden');
  }
  if (meshEl) {
    meshEl.textContent = vp.meshLabel
      ? `WebGL2 · ${vp.meshLabel}`
      : (ui.lang === 'en' ? 'WebGL2 · Empty Stage' : 'WebGL2 · 空舞台');
  }

  vp.render({
    yaw: ui.yaw,
    pitch: ui.pitch,
    zoom: ui.zoom,
    shader: ui.shader || 'clay',
    explode: ui.explode || 0,
    poseDeg: ui.poseDeg || 0,
    focusPart: typeof ui.focusUnitPart === 'number' ? ui.focusUnitPart : -1,
    time: ui.time,
  });
}

export function startViewportLoop() {
  const tick = () => {
    ui.time += 0.025;
    drawWebGL3D();
    requestAnimationFrame(tick);
  };
  tick();
}

function renderViewport(S, st) {
  if (!S) return;
  syncStageMesh(S, st);
  if (!st) return;

  document.querySelectorAll('.mode-btn').forEach((b) => b.classList.toggle('btn-active', b.dataset.mode === ui.mode));
  $('panel-blender-live')?.classList.toggle('hidden', ui.mode !== 'blender_live');
  $('panel-viewport3d')?.classList.toggle('hidden', ui.mode !== 'viewport3d');
  $('btn-pin-mode')?.classList.toggle('btn-active', ui.pinMode);
  if ($('pin-mode-label')) $('pin-mode-label').textContent = ui.pinMode ? t('pinOn') : t('pinOff');
  if ($('btn-pins-vis')) $('btn-pins-vis').textContent = ui.showPins ? t('hidePins') : t('showPins');

  renderGallery(S, st);

  renderPins();
  render3DChrome();
  zoomControllers.forEach((z) => z.sync());
}

export function initViewport() {
  StudioApp.openPinComposer = openPinComposer;

  $('btn-quick-render')?.addEventListener('click', () => {
    triggerBlenderRender({ sourcePath: getStage()?.asset_path || undefined });
  });
  document.querySelectorAll('.mode-btn').forEach((b) => b.addEventListener('click', () => { ui.mode = b.dataset.mode; renderAll(); }));
  $('live-angle-tabs').addEventListener('click', e => {
    const btn = e.target.closest('[data-ang]');
    if (btn) { ui.liveAngle = btn.dataset.ang; zoomControllers[0]?.reset(); renderAll(); }
  });
  $('live-prev').onclick = () => stepView(-1);
  $('live-next').onclick = () => stepView(1);
  $('live-download').onclick = () => exportPhotoSet(false);
  $('live-archive').onclick = () => exportPhotoSet(true);
  $('live-download-model')?.addEventListener('click', downloadCurrentModel);
  $('btn-v3d-download-model')?.addEventListener('click', downloadCurrentModel);
  $('live-rerender').onclick = () => {
    const st = getStage();
    const demo = st.latest_render.source === 'procedural_open_demo';
    const path = demo ? '' : st.asset_path;
    if (!demo && (!path || path.split(/[\\/]/).pop() !== st.latest_render.source)) {
      toast(ui.lang === 'en' ? 'Choose the source file in the left panel.' : '原模型路径不匹配，请在左栏指定模型后实拍', true);
      return;
    }
    triggerBlenderRender({sourcePath: path});
  };

  $('v3d-pose-slider')?.addEventListener('input', (e) => {
    ui.poseDeg = Number(e.target.value) || 0;
    syncSliders();
  });
  $('v3d-explode-slider')?.addEventListener('input', (e) => {
    ui.explode = (Number(e.target.value) || 0) / 100;
    syncSliders();
  });

  const loadGlbFile = async (file) => {
    if (!file) return;
    cancelMeshLoad();
    const version = loadVersion;
    stageLoadState = 'loading';
    try {
      const vp = ensureWebGL();
      if (!vp) throw new Error('WebGL2 context unavailable');
      const buf = await file.arrayBuffer();
      if (version !== loadVersion) return;
      vp.loadGlbArrayBuffer(buf, file.name);
      lastLocalGlb = file;
      stageLoadState = 'local';
      renderAll();
      toast((ui.lang === 'en' ? 'Loaded GLB: ' : '已加载 WebGL2 模型：') + file.name);
    } catch (err) {
      if (version !== loadVersion) return;
      stageLoadState = glViewport?.hasMesh() ? 'loaded' : 'idle';
      toast(err.message, true);
      renderAll();
    }
  };

  $('btn-v3d-load-glb')?.addEventListener('click', () => $('v3d-glb-file')?.click());
  $('btn-v3d-empty-load')?.addEventListener('click', () => $('v3d-glb-file')?.click());
  $('btn-v3d-empty-close')?.addEventListener('click', () => {
    ui.emptyOverlayDismissed = true;
    $('v3d-empty-overlay')?.classList.add('hidden');
  });
  $('v3d-glb-file')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    await loadGlbFile(file);
    e.target.value = '';
  });

  // Direct drag-and-drop .glb onto WebGL2 stage
  const v3dBox = $('v3d-box');
  if (v3dBox) {
    v3dBox.addEventListener('dragover', (e) => { e.preventDefault(); });
    v3dBox.addEventListener('drop', async (e) => {
      e.preventDefault();
      const file = e.dataTransfer?.files?.[0];
      if (file && file.name.toLowerCase().endsWith('.glb')) {
        await loadGlbFile(file);
      } else if (file) {
        toast('请拖入 .glb 格式的 3D 模型文件', true);
      }
    });
  }

  $('btn-v3d-reset-mesh')?.addEventListener('click', () => {
    clearViewportMesh();
    stageLoadState = 'cleared';
    ui.targetYaw = 24;
    ui.targetPitch = 12;
    ui.zoom = 1.0;
    renderAll();
    toast('已清空 3D 舞台');
  });

  $('btn-pin-mode')?.addEventListener('click', () => {
    ui.pinMode = !ui.pinMode;
    if (!ui.pinMode) {
      ui.pendingPin = null;
      $('pin-composer')?.classList.add('hidden');
    }
    renderAll();
  });
  $('btn-pins-vis')?.addEventListener('click', () => { ui.showPins = !ui.showPins; renderAll(); });

  $('live-stage-box')?.addEventListener('click', (e) => {
    if (!ui.pinMode || e.target.closest('button, .pin-bubble')) return;
    const r = $('live-photo').getBoundingClientRect();
    if (!r.width || e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) return;
    openPinComposer(
      Math.round(((e.clientX - r.left) / r.width) * 100),
      Math.round(((e.clientY - r.top) / r.height) * 100),
      ui.liveAngle,
    );
  });

  bindStageZoom($('live-stage-box'), $('live-photo'), $('live-zoom-pill'), () => !$('live-photo')?.classList.contains('hidden'));
  bindStageZoom($('ta-stage-frame'), $('ta-main-img'), $('ta-zoom-pill'), () => !$('ta-gallery')?.classList.contains('hidden') && Boolean($('ta-main-img')?.getAttribute('src')));

  const v3c = $('v3d-canvas');
  if (v3c) {
    v3c.addEventListener('pointerdown', (e) => {
      ui.dragging = true;
      ui.dragMoved = false;
      ui.lastX = e.clientX;
      ui.lastY = e.clientY;
      v3c.setPointerCapture(e.pointerId);
    });
    v3c.addEventListener('pointermove', (e) => {
      if (!ui.dragging) return;
      const dx = e.clientX - ui.lastX;
      const dy = e.clientY - ui.lastY;
      if (Math.hypot(dx, dy) > 4) ui.dragMoved = true;
      ui.targetYaw += dx * 0.55;
      ui.targetPitch = Math.max(-55, Math.min(60, ui.targetPitch + dy * 0.35));
      ui.lastX = e.clientX;
      ui.lastY = e.clientY;
    });
    v3c.addEventListener('pointerup', (e) => {
      ui.dragging = false;
      if (ui.pinMode && !ui.dragMoved) {
        const r = v3c.getBoundingClientRect();
        openPinComposer(
          Math.round(((e.clientX - r.left) / r.width) * 100),
          Math.round(((e.clientY - r.top) / r.height) * 100),
          `${ui.shader}:${Math.round(ui.poseDeg || 0)}deg`,
        );
      }
    });
    v3c.addEventListener('wheel', (e) => {
      e.preventDefault();
      ui.zoom = Math.max(0.55, Math.min(2.2, ui.zoom - e.deltaY * 0.0008));
    }, { passive: false });
  }

  $('btn-pin-cancel')?.addEventListener('click', () => {
    ui.pendingPin = null;
    $('pin-composer')?.classList.add('hidden');
    renderPins();
  });

  $('btn-pin-save')?.addEventListener('click', async () => {
    const pin = ui.pendingPin;
    if (!pin) return;
    const note = $('pin-note').value.trim();
    if (!note) { $('pin-note').focus(); return; }
    try {
      await StudioAPI.createTicket({
        stage_id: getStage().id,
        part: $('pin-part').value,
        pose: ui.pendingPin.pose,
        yaw: Math.round(((ui.yaw % 360) + 360) % 360),
        pitch: Math.round(ui.pitch),
        x: ui.pendingPin.x,
        y: ui.pendingPin.y,
        note,
      });
      if (ui.pendingPin !== pin) return;
      ui.pendingPin = null;
      $('pin-note').value = '';
      $('pin-composer').classList.add('hidden');
    } catch (e) { toast(e.message, true); }
  });

  window.addEventListener('keydown', (e) => {
    if (e.isComposing) return;
    if (e.key === 'Escape' && ui.pendingPin) {
      $('btn-pin-cancel')?.click();
      return;
    }
    if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName || '')) return;
    if (e.key === 'p' || e.key === 'P') $('btn-pin-mode')?.click();
  });

  onRender(renderViewport);
}
