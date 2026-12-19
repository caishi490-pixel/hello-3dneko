/* Hello 3DNeko Studio — Right Rail Module (Telemetry, Tickets, Dispatch, Approval Gate & Log Stream) */

import { StudioAPI } from '../core/api.js';
import {
  $,
  StudioApp,
  badgeCls,
  escHtml,
  getAgent,
  getStage,
  onRender,
  renderAll,
  t,
  ticketBadgeCls,
  toast,
  ui,
} from '../core/store.js';

const METRIC_GLOSSARY_MAP = {
  'Mesh Faces': 'Quad Topology',
  'Quad Ratio': 'Quad Topology',
  'Non-Manifold': 'Non-Manifold',
  'Render Engine': 'Path Tracing',
  'Texel Density': 'Texel Density',
};

function renderRightRail(S, st) {
  if (!S || !st) return;
  const ag = getAgent();
  const activeModel = (S.active_models && ag && S.active_models[ag.id]) || '';
  const statusNames = t('statusNames');

  // Tabs active state
  document.querySelectorAll('.tab').forEach((b) => b.classList.toggle('active', b.dataset.rtab === ui.rightTab));
  $('rpanel-dispatch')?.classList.toggle('hidden', ui.rightTab !== 'dispatch');
  $('rpanel-gate')?.classList.toggle('hidden', ui.rightTab !== 'gate');
  $('rpanel-stream')?.classList.toggle('hidden', ui.rightTab !== 'stream');
  $('rpanel-glossary')?.classList.toggle('hidden', ui.rightTab !== 'glossary');

  // Stage status badge & telemetry metrics grid
  const sbadge = $('stage-status-badge');
  if (sbadge) {
    sbadge.textContent = statusNames[st.status] || st.status_text;
    sbadge.className = `badge ${badgeCls(st.status)}`;
  }

  const metricsEl = $('metrics-grid');
  if (metricsEl) {
    metricsEl.innerHTML = st.metrics.map((m) => `
      <div class="metric-cell">
        <div class="between" style="gap:4px">
          <div class="metric-label">${escHtml(m.label)}</div>
          ${METRIC_GLOSSARY_MAP[m.label] ? `<button type="button" data-mglos="${escHtml(METRIC_GLOSSARY_MAP[m.label])}" class="btn" style="padding:0 5px;font-size:10px;line-height:1.4" title="查看术语说明">?</button>` : ''}
        </div>
        <div class="metric-val mono ${[null, undefined, '', '-', '—', 'Pending'].includes(m.val) ? '' : (m.ok ? 'ok-text' : 'err-text')}">${escHtml(m.val)}</div>
        <div class="metric-ref mono">${escHtml(m.ref)}</div>
      </div>
    `).join('');
    metricsEl.querySelectorAll('[data-mglos]').forEach((b) => {
      b.addEventListener('click', () => StudioApp.openGlossary?.(b.dataset.mglos || ''));
    });
  }

  // Visual pin tickets list
  const tkStatuses = t('ticketStatuses');
  $('tickets-count').textContent = `${st.tickets.length}`;
  const ticketsEl = $('tickets-list');
  if (ticketsEl) {
    ticketsEl.innerHTML = st.tickets.length
      ? st.tickets.map((tk) => {
          const tkSt = tk.status || 'open';
          const stLabel = (tkStatuses && Object.prototype.hasOwnProperty.call(tkStatuses, tkSt)) ? tkStatuses[tkSt] : tkSt;
          const resText = String(tk.resolution == null ? '' : tk.resolution).trim();
          const doneStyle = tkSt === 'resolved' ? ';opacity:0.78' : '';
          return `
          <div class="ticket-item ${tk.id === ui.focusedTicketId ? 'focused' : ''}" data-tid="${escHtml(tk.id)}">
            <div class="between">
              <label class="row" style="cursor:pointer;min-width:0">
                <input type="checkbox" data-tchk="${escHtml(tk.id)}" ${tk.checked ? 'checked' : ''} />
                <span class="mono" style="font-size:12px;font-weight:600;overflow:hidden;text-overflow:ellipsis">${escHtml(tk.id)} · ${escHtml(tk.part)}</span>
                <span class="badge ${ticketBadgeCls(tkSt)}" style="font-size:11px;padding:1px 6px">${escHtml(stLabel)}</span>
              </label>
              <div class="row" style="gap:6px">
                <button type="button" data-tfoc="${escHtml(tk.id)}" class="btn" style="padding:2px 7px">${t('locate')}</button>
                <button type="button" data-tdel="${escHtml(tk.id)}" class="btn" style="padding:2px 7px">${t('del')}</button>
              </div>
            </div>
            <div style="font-size:12px;color:var(--fg)${doneStyle}">${escHtml(tk.note)}</div>
            ${resText ? `<div style="font-size:11px;color:var(--success);margin-top:2px">${escHtml(t('ticketResolutionPrefix'))}${escHtml(resText)}</div>` : ''}
            <div class="mono muted-text" style="font-size:12px${doneStyle}">${escHtml(tk.pose)} · (${escHtml(tk.x)}%, ${escHtml(tk.y)}%)</div>
          </div>
        `;
        }).join('')
      : `<div style="font-size:12px;color:var(--fg-secondary);padding:10px;border:1px dashed var(--border);border-radius:8px">${t('noTickets')}</div>`;

    ticketsEl.querySelectorAll('[data-tchk]').forEach((cb) => {
      cb.addEventListener('change', () => StudioAPI.updateTicket(st.id, cb.dataset.tchk, { checked: cb.checked }));
    });
    const focusTicket = (id) => {
      const tk = st.tickets.find((x) => x.id === id);
      if (!tk) return;
      ui.focusedTicketId = tk.id;
      ui.showPins = true;
      ui.targetYaw = tk.yaw || 0;
      ui.targetPitch = tk.pitch || 10;
      if (Object.hasOwn(st.latest_render?.urls || {}, tk.pose)) {
        ui.liveAngle = tk.pose;
        ui.mode = 'blender_live';
      }
      renderAll();
    };
    ticketsEl.querySelectorAll('[data-tfoc]').forEach((b) => {
      b.addEventListener('click', () => focusTicket(b.dataset.tfoc));
    });
    ticketsEl.querySelectorAll('[data-tid]').forEach((card) => {
      card.addEventListener('click', (e) => {
        if (e.target.closest('button, input, label, a')) return;
        focusTicket(card.dataset.tid);
      });
    });
    ticketsEl.querySelectorAll('[data-tdel]').forEach((b) => {
      b.addEventListener('click', () => StudioAPI.deleteTicket(st.id, b.dataset.tdel));
    });
  }

  // Running job pill & cancel button
  const jobs = S.active_jobs || [];
  const running = jobs.find((j) => j.can_cancel) || jobs.find((j) => j.status === 'running');
  const cancelBtn = $('btn-cancel-job');
  const runPill = $('running-job-pill');
  if (running) {
    const isCancelling = running.source === 'pipeline_action' && running.progress?.phase === 'cancelling';
    cancelBtn?.classList.toggle('hidden', isCancelling || !running.can_cancel);
    if (cancelBtn) {
      cancelBtn.dataset.jid = running.id;
      cancelBtn.disabled = isCancelling;
    }
    runPill?.classList.remove('hidden');
    if (runPill) runPill.textContent = running.id;
  } else {
    cancelBtn?.classList.add('hidden');
    if (cancelBtn) cancelBtn.disabled = false;
    runPill?.classList.add('hidden');
  }

  // Dispatch button label
  const mTag = activeModel ? ` [${activeModel}]` : '';
  if ($('dispatch-btn-label') && ag) {
    $('dispatch-btn-label').textContent = `${t('dispatchPrefix')} ${ag.name}${mTag}`;
  }

  // Approval gate checklist
  const allOk = !st.approval_blocker && st.gate_checks.length > 0 && st.gate_checks.every((g) => g.ok);
  const approve = $('btn-gate-approve');
  if (approve) {
    approve.disabled = Boolean(st.approval_blocker);
    approve.title = st.approval_blocker || '';
  }
  const gtag = $('gate-tag');
  if (gtag) {
    gtag.textContent = st.approval_blocker || (allOk ? t('gateReady') : t('gatePending'));
    gtag.className = `badge ${allOk ? 'badge-ok' : 'badge-warn'}`;
  }
  const gateListEl = $('gate-list');
  if (gateListEl) {
    gateListEl.innerHTML = st.gate_checks.map((g, idx) => `
      <label class="ticket-item" style="flex-direction:row;align-items:flex-start;cursor:pointer">
        <input type="checkbox" data-gidx="${idx}" ${g.ok ? 'checked' : ''} style="margin-top:3px" />
        <span style="font-size:12px;color:var(--fg)">${escHtml(g.text)}</span>
      </label>
    `).join('');
    gateListEl.querySelectorAll('[data-gidx]').forEach((cb) => {
      cb.addEventListener('change', () => StudioAPI.updateGate({ stage_id: st.id, check_index: Number(cb.dataset.gidx), check_val: cb.checked }));
    });
  }

  // Live SSE system log stream
  $('stream-count').textContent = S.logs.length ? `(${S.logs.length})` : '';
  $('stream-list').innerHTML = S.logs.map((row) => `
    <div class="log-item">
      <div class="between muted-text" style="margin-bottom:2px"><span>[${escHtml(row.tag)}]</span><span>${escHtml(row.ts)}</span></div>
      <div style="color:var(--fg)">${escHtml(row.msg)}</div>
    </div>
  `).join('');
}

export function initRightRail() {
  document.querySelectorAll('.tab').forEach((b) => b.addEventListener('click', () => { ui.rightTab = b.dataset.rtab; renderAll(); }));

  $('btn-dispatch')?.addEventListener('click', async () => {
    const mode = document.querySelector('input[name="dmode"]:checked')?.value || 'dry_run';
    try {
      const res = await StudioAPI.dispatchToAgent({
        stage_id: getStage().id,
        agent_id: getAgent().id,
        instruction: $('dispatch-note').value.trim(),
        mode,
      });
      ui.rightTab = 'stream';
      renderAll();
      if (res.error) toast(res.error, true);
      else toast(`${res.job.status}`);
    } catch (e) { toast(e.message, true); }
  });

  $('btn-copy-pack')?.addEventListener('click', async () => {
    try {
      const res = await StudioAPI.dispatchToAgent({
        stage_id: getStage().id,
        agent_id: 'manual_pack',
        instruction: $('dispatch-note').value.trim(),
        mode: 'dry_run',
      });
      await navigator.clipboard.writeText(res.prompt || '');
      $('copy-ic-slot').innerHTML = '<svg class="ic ic-sm ic-check ok-text" viewBox="0 0 24 24"><path d="M20 6 9 17l-5-5"/></svg>';
      $('copy-label').textContent = t('copied');
      setTimeout(() => {
        $('copy-ic-slot').innerHTML = '<svg class="ic ic-sm ic-copy" viewBox="0 0 24 24"><rect class="cf" width="14" height="14" x="8" y="8" rx="2"/><path class="cb" d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>';
        $('copy-label').textContent = t('copyPack');
      }, 1800);
    } catch (e) { toast(e.message, true); }
  });

  $('btn-cancel-job')?.addEventListener('click', async () => {
    const btn = $('btn-cancel-job');
    const jid = btn?.dataset.jid;
    if (!jid || btn.disabled) return;
    btn.disabled = true;
    try {
      const response = await StudioAPI.cancelJob(jid);
      if (!response.cancel_requested && response.cancelled === false) {
        toast(ui.lang === 'en' ? 'This job can no longer be cancelled.' : '该任务已结束或无法中止', true);
        btn.disabled = false;
      }
    } catch (e) {
      toast(t(e.message), true);
      btn.disabled = false;
    }
  });

  $('btn-gate-approve')?.addEventListener('click', () => StudioAPI.updateGate({ stage_id: getStage().id, decision: 'approve' }).catch(err => toast(err.message, true)));
  $('btn-gate-reject')?.addEventListener('click', () => StudioAPI.updateGate({ stage_id: getStage().id, decision: 'reject' }));
  $('btn-gate-rollback')?.addEventListener('click', () => StudioAPI.updateGate({ stage_id: getStage().id, decision: 'rollback' }));

  onRender(renderRightRail);
}
