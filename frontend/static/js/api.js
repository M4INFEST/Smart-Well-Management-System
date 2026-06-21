/* ═══════════════════════════════════════════════════════════
   Smart Well System — Core JS (api.js)
   All pages include this file. It provides:
   - api() — universal fetch wrapper
   - UI helpers (badge, spinner, toast)
   - Chart.js factory functions
   - Active nav link highlighting
   ═══════════════════════════════════════════════════════════ */

/* ── API Wrapper ────────────────────────────────────────── */
async function api(endpoint, options = {}) {
  try {
    const res = await fetch(endpoint, {
      headers: { 'Content-Type': 'application/json' },
      ...options
    });
    
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        if (body && body.error) msg = body.error;
        else if (body && body.detail) msg = body.detail;
      } catch (parseError) {
        // Fallback to generic status if body is not JSON
      }
      throw new Error(msg);
    }
    
    return await res.json();
  } catch (e) {
    console.error('API error:', endpoint, e.message);
    // Rethrow to allow callers to handle specific error messages
    throw e;
  }
}

async function apiGet(endpoint) {
  return api(endpoint);
}

async function apiPost(endpoint, body) {
  return api(endpoint, {
    method: 'POST',
    body: JSON.stringify(body)
  });
}

// Add convenience methods to api object
api.get = apiGet;
api.post = apiPost;

/* ── DOM Helpers ────────────────────────────────────────── */
const $ = id => document.getElementById(id);
const $$ = sel => document.querySelectorAll(sel);

function setText(id, text) {
  const el = $(id);
  if (el) el.textContent = text ?? '—';
}

function setHTML(id, html) {
  const el = $(id);
  if (el) el.innerHTML = html;
}

function showSpinner(id) {
  const el = $(id);
  if (el) el.innerHTML = `<div class="loading-overlay"><div class="spinner"></div><span>Loading…</span></div>`;
}

function badgeHtml(text, type) {
  // type: good | warning | critical | info | moderate | low
  return `<span class="badge badge-${type}">${text}</span>`;
}

function statusBadge(status) {
  const map = {
    'Sufficient':   'good',
    'At Risk':      'warning',
    'Insufficient': 'critical',
    'good':         'good',
    'moderate':     'moderate',
    'low':          'warning',
    'critical':     'critical',
    'online':       'good',
    'warning':      'warning',
    'offline':      'critical',
    'High':         'critical',
    'Moderate':     'warning',
    'Low':          'good'
  };
  return badgeHtml(status, map[status] || 'info');
}

/* ── Toast Notifications ───────────────────────────────── */
function toast(message, type = 'info', duration = 3500) {
  const colours = { info: '#1A5276', success: '#1E8449', warning: '#B7770D', error: '#A93226' };
  const t = document.createElement('div');
  t.style.cssText = `
    position:fixed; bottom:24px; right:24px; z-index:9999;
    background:${colours[type]}; color:white;
    padding:12px 20px; border-radius:8px; font-size:13px;
    box-shadow:0 4px 16px rgba(0,0,0,0.2);
    animation: slideUp 0.3s ease;
    max-width: 320px; line-height:1.4;
  `;
  t.textContent = message;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), duration);
}

/* ── Progress Bar ───────────────────────────────────────── */
function progressBar(pct, colour = '') {
  const cls = colour ? `progress-bar-fill ${colour}` : 'progress-bar-fill';
  const safe = Math.min(100, Math.max(0, pct));
  return `
    <div class="progress-bar-wrap">
      <div class="${cls}" style="width:${safe}%"></div>
    </div>`;
}

/* ── Active Nav ─────────────────────────────────────────── */
function setActiveNav() {
  const path = window.location.pathname;
  $$('.sidebar a').forEach(a => {
    a.classList.toggle('active', a.getAttribute('href') === path);
  });
}

/* ── Tabs ───────────────────────────────────────────────── */
function initTabs(containerId) {
  const container = $(containerId);
  if (!container) return;
  container.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      container.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      container.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
      btn.classList.add('active');
      const pane = container.querySelector(`#${btn.dataset.tab}`);
      if (pane) pane.classList.add('active');
    });
  });
  // activate first tab
  const first = container.querySelector('.tab-btn');
  if (first) first.click();
}

/* ── Number formatting ───────────────────────────────────── */
function fmt(n, decimals = 2) {
  if (n == null || isNaN(n)) return '—';
  return Number(n).toFixed(decimals);
}

function fmtK(n) {
  if (n >= 1000000) return (n/1000000).toFixed(1) + 'M';
  if (n >= 1000)    return (n/1000).toFixed(1) + 'K';
  return String(Math.round(n));
}

/* ── Chart.js Wrappers ──────────────────────────────────── */
const CHART_BLUE   = '#1A5276';
const CHART_BLUE2  = '#2E86C1';
const CHART_GREEN  = '#1E8449';
const CHART_GREEN2 = '#27AE60';
const CHART_AMBER  = '#F39C12';
const CHART_RED    = '#E74C3C';
const CHART_PURPLE = '#8E44AD';

function lineChart(canvasId, labels, datasets, options = {}) {
  const ctx = $(canvasId);
  if (!ctx) return null;
  if (ctx._chart) ctx._chart.destroy();
  const chart = new Chart(ctx, {
    type: 'line',
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: datasets.length > 1 }, tooltip: { mode: 'index' } },
      scales: {
        x: { ticks: { maxTicksLimit: 8, font: { size: 11 } }, grid: { display: false } },
        y: { ticks: { font: { size: 11 } }, grid: { color: '#F0F0F0' } }
      },
      elements: { point: { radius: 2 }, line: { tension: 0.3 } },
      ...options
    }
  });
  ctx._chart = chart;
  return chart;
}

function barChart(canvasId, labels, datasets, options = {}) {
  const ctx = $(canvasId);
  if (!ctx) return null;
  if (ctx._chart) ctx._chart.destroy();
  const chart = new Chart(ctx, {
    type: 'bar',
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { font: { size: 11 } }, grid: { display: false } },
        y: { ticks: { font: { size: 11 } }, grid: { color: '#F0F0F0' } }
      },
      ...options
    }
  });
  ctx._chart = chart;
  return chart;
}

function radarChart(canvasId, labels, datasets) {
  const ctx = $(canvasId);
  if (!ctx) return null;
  if (ctx._chart) ctx._chart.destroy();
  const chart = new Chart(ctx, {
    type: 'radar',
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: 'bottom', labels: { font: { size: 11 } } } },
      scales: { r: { min: 0, max: 100, ticks: { font: { size: 10 } } } }
    }
  });
  ctx._chart = chart;
  return chart;
}

function doughnutChart(canvasId, labels, data, colours) {
  const ctx = $(canvasId);
  if (!ctx) return null;
  if (ctx._chart) ctx._chart.destroy();
  const chart = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels,
      datasets: [{ data, backgroundColor: colours, borderWidth: 2, borderColor: '#fff' }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: 'bottom', labels: { font: { size: 11 } } } },
      cutout: '65%'
    }
  });
  ctx._chart = chart;
  return chart;
}

/* ── Well Gauge SVG ──────────────────────────────────────── */
function drawWellGauge(canvasId, pct, label) {
  const el = $(canvasId);
  if (!el) return;
  const colour = pct > 60 ? '#27AE60' : pct > 30 ? '#F39C12' : '#E74C3C';
  const angle  = Math.PI * (1 - pct / 100);  // 0% → π, 100% → 0
  const x2 = 80 + 60 * Math.cos(angle);
  const y2 = 80 - 60 * Math.sin(angle);
  el.innerHTML = `
    <svg viewBox="0 0 160 100" xmlns="http://www.w3.org/2000/svg">
      <path d="M20 80 A60 60 0 0 1 140 80" fill="none" stroke="#EBF0F1" stroke-width="14" stroke-linecap="round"/>
      <path d="M20 80 A60 60 0 0 1 ${x2.toFixed(1)} ${y2.toFixed(1)}"
            fill="none" stroke="${colour}" stroke-width="14" stroke-linecap="round"/>
      <text x="80" y="75" text-anchor="middle" fill="${colour}" font-size="20" font-weight="700">${Math.round(pct)}%</text>
      <text x="80" y="91" text-anchor="middle" fill="#888" font-size="10">${label}</text>
    </svg>`;
}

/* ── Live-update helper ──────────────────────────────────── */
function liveUpdate(fn, intervalMs = 10000) {
  fn();
  return setInterval(fn, intervalMs);
}

/* ── Init on load ───────────────────────────────────────── */
document.addEventListener('DOMContentLoaded', () => {
  setActiveNav();
  // Add slide-up keyframe
  if (!document.querySelector('#toast-style')) {
    const s = document.createElement('style');
    s.id = 'toast-style';
    s.textContent = '@keyframes slideUp{from{opacity:0;transform:translateY(20px)}to{opacity:1;transform:translateY(0)}}';
    document.head.appendChild(s);
  }
});
