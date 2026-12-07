/* Library overview / semantic map. Self-contained; talks only to this app's own API. */
'use strict';

const $ = (selector) => document.querySelector(selector);
const HANDOFF_KEY = 'paper-roulette.selected-key';
const ROW_HEIGHT = 46;
const PALETTE = ['#456b4a', '#b0793a', '#5b7fa6', '#9a5d76', '#7d9a4a', '#8a6bb0', '#a8674a', '#4f8f84',
  '#c0a13c', '#6b7b8f', '#a05a5a', '#5f9b63', '#8f7ba8', '#b8873f', '#4d6f9c', '#7a8a3f'];

const state = {
  token: '', settings: {}, points: [], clusters: [], collections: [], lookup: new Map(), unmapped: [],
  selected: null, hovered: null,
  query: '', collection: '', cluster: '', year: '', onlyUnmapped: false,
  colorMode: 'cluster', view: null, dirty: true, filtered: [],
  // The material the map covers. Empty means the whole library.
  corpusId: '', corpusName: '', corpusSources: [],
};
const canvas = $('#canvas');
const ctx = canvas.getContext('2d');
let dpr = 1, size = { w: 0, h: 0 };

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}

function notice(message) {
  const box = $('#notice');
  if (!message) { box.hidden = true; box.textContent = ''; return; }
  box.hidden = false;
  box.textContent = message;
}

function clusterColor(id) { return PALETTE[((id % PALETTE.length) + PALETTE.length) % PALETTE.length]; }
// -1 is not a partition: it is everything the density clustering declined to
// group. Calling it "分区 0" would read as a topic that happens to be huge.
function clusterLabel(id) { return id < 0 ? '未归类（噪声）' : `分区 ${id + 1}`; }
// One name for a partition, everywhere.
//
// The legend showed the AI's theme name while the paper list and the
// detail panel showed 「分区 1」 — the same partition under two names, so
// a reader could not tell they were the same thing.
function clusterName(id) {
  if (id < 0) return '未归类（噪声）';
  const cluster = (state.clusters || []).find(c => Number(c.id) === Number(id));
  const profile = cluster && cluster.profile;
  if (profile && profile.topic_label) return profile.topic_label;
  return clusterLabel(id);
}
// The partition and the theme name together, where both are wanted.
function clusterFullName(id) {
  if (id < 0) return '未归类（噪声）';
  const cluster = (state.clusters || []).find(c => Number(c.id) === Number(id));
  const profile = cluster && cluster.profile;
  if (profile && profile.topic_label) {
    return `分区 ${id + 1} · ${profile.topic_label}`;
  }
  return clusterLabel(id);
}

function hashColor(text) {
  let hash = 0;
  for (let i = 0; i < text.length; i += 1) hash = (hash * 31 + text.charCodeAt(i)) % 100000;
  return PALETTE[hash % PALETTE.length];
}

function lerpColor(a, b, t) {
  const parse = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const [r1, g1, b1] = parse(a), [r2, g2, b2] = parse(b);
  const mix = (x, y) => Math.round(x + (y - x) * t);
  return `rgb(${mix(r1, r2)},${mix(g1, g2)},${mix(b1, b2)})`;
}

function yearRange() {
  const years = state.points.map((p) => p.year).filter((y) => Number.isFinite(y));
  if (!years.length) return [0, 1];
  return [Math.min(...years), Math.max(...years)];
}

function spreadRange() {
  const values = state.points.map((p) => Number(p.spread)).filter((v) => Number.isFinite(v));
  return values.length ? [Math.min(...values), Math.max(...values)] : [0, 1];
}

function colorOf(point) {
  const mode = state.colorMode;
  if (mode === 'collection') return point.collections.length ? hashColor(point.collections[0]) : '#b9c2ae';
  if (mode === 'year') {
    const [low, high] = yearRange();
    if (!Number.isFinite(point.year)) return '#c3c9ba';
    return lerpColor('#d6e99d', '#2f4c38', high > low ? (point.year - low) / (high - low) : 0.5);
  }
  if (mode === 'spread') {
    const [low, high] = spreadRange();
    if (!Number.isFinite(point.spread)) return '#c3c9ba';
    return lerpColor('#dbe7c2', '#7a4a3a', high > low ? (point.spread - low) / (high - low) : 0.5);
  }
  if (mode === 'centroid') {
    // Already normalised to [0,1] against the library's own range, and
    // computed in the original vector space, not from the picture.
    return lerpColor('#dbe7c2', '#7a4a3a', Number.isFinite(point.centroidRelative) ? point.centroidRelative : 0);
  }
  return clusterColor(point.cluster);
}

function radiusOf(point) { return Number.isFinite(point.centroidRelative) ? point.centroidRelative : 0; }

/* ---------------------------------------------------------------- data load */

async function api(path, options) {
  const response = await fetch(path, Object.assign({ headers: { 'X-Paper-Token': state.token } }, options || {}));
  let data = null;
  try { data = await response.json(); } catch { throw new Error('服务器没有返回有效数据（HTTP ' + response.status + '）。'); }
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '请求失败（HTTP ' + response.status + '）。');
  return data;
}

function enrich(payload) {
  state.settings = payload.settings || {};
  state.clusters = payload.clusters || [];
  const points = payload.points || [];
  state.points = points;
  state.lookup = new Map(points.map((p) => [p.key, p]));
  state.stats = payload.stats || {};
  state.warnings = payload.warnings || [];
  state.collections = [...new Set(points.flatMap((p) => p.collections))].sort();
  return payload;
}

async function load(refresh) {
  const k = Number($('#k-select').value || state.settings.default_k || 8);
  const method = $('#method-select') ? $('#method-select').value : 'umap';
  const clusterMode = $('#cluster-mode') ? $('#cluster-mode').value : 'kmeans';
  const neighbors = $('#neighbors-select') ? Number($('#neighbors-select').value || 30) : 30;
  const query = new URLSearchParams({ k: String(k), method, cluster_mode: clusterMode,
                                     neighbors: String(neighbors) });
  // The material the map covers. Without it the map is always the whole
  // library, whatever the user chose.
  if (state.corpusId) query.set('corpus_id', state.corpusId);
  if (refresh) query.set('refresh', 'true');
  const payload = await api('/api/map?' + query.toString());
  const settings = payload.settings || state.settings;
  enrich(payload);
  state.settings = Object.assign({}, settings, state.settings);
  buildKSelect();
  fillFilters();
  renderQuality();
  renderLegend();
  applyFilters();
  fitView();
  state.dirty = true;
  draw();
}

/* ------------------------------------------------------------------- canvas */

function fitView() {
  if (!size.w || !size.h || !state.points.length) return;
  // Scale from the 97th percentile spread so a couple of outliers do not shrink everything.
  const spread = (values) => {
    const ordered = values.map(Math.abs).sort((a, b) => a - b);
    return ordered[Math.min(ordered.length - 1, Math.floor(ordered.length * 0.97))] || 1;
  };
  const spanX = Math.max(0.02, spread(state.points.map((p) => p.x)));
  const spanY = Math.max(0.02, spread(state.points.map((p) => p.y)));
  const scale = Math.min(size.w / (2.2 * spanX), size.h / (2.2 * spanY));
  state.view = { scale, tx: size.w / 2, ty: size.h / 2 };
}

function resize() {
  const rect = $('#viewport').getBoundingClientRect();
  const before = { w: size.w, h: size.h };
  dpr = window.devicePixelRatio || 1;
  size = { w: Math.max(1, Math.round(rect.width)), h: Math.max(1, Math.round(rect.height)) };
  canvas.width = Math.round(size.w * dpr);
  canvas.height = Math.round(size.h * dpr);
  canvas.style.width = size.w + 'px';
  canvas.style.height = size.h + 'px';
  // A view fitted to a canvas that no longer exists is not a view worth
  // keeping. Small changes keep it, so a gentle window resize does not
  // throw away where the reader had scrolled to.
  const shifted = before.w && before.h &&
    (Math.abs(size.w - before.w) / before.w > 0.25 ||
     Math.abs(size.h - before.h) / before.h > 0.25);
  if (!state.view || shifted) fitView();
  state.dirty = true;
  draw();
}

function toScreen(point) {
  const view = state.view || { scale: 1, tx: size.w / 2, ty: size.h / 2 };
  return [view.tx + point.x * view.scale, view.ty - point.y * view.scale];
}

function dotRadius() {
  const count = state.points.length || 1;
  return Math.max(2.4, Math.min(6, 90 / Math.sqrt(count)));
}

function draw() {
  if (!state.dirty) return;
  state.dirty = false;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, size.w, size.h);
  const view = state.view;
  if (!view || !state.points.length) return;
  const step = Math.max(1, Math.round(state.points.length / 4000));
  const base = dotRadius();
  const hovered = state.hovered, selected = state.selected;
  for (let i = 0; i < state.points.length; i += step) {
    const point = state.points[i];
    const [x, y] = toScreen(point);
    if (x < -20 || y < -20 || x > size.w + 20 || y > size.h + 20) continue;
    const isHot = point === hovered || point === selected;
    ctx.beginPath();
    ctx.arc(x, y, isHot ? base + 2 : base, 0, Math.PI * 2);
    ctx.fillStyle = colorOf(point);
    ctx.globalAlpha = hovered && !isHot ? 0.45 : 0.86;
    ctx.fill();
    ctx.globalAlpha = 1;
    if (isHot) {
      ctx.lineWidth = 1.6;
      ctx.strokeStyle = point === selected ? '#263d36' : '#ffffff';
      ctx.stroke();
    }
  }
  for (const point of [hovered, selected]) {
    if (!point) continue;
    const [x, y] = toScreen(point);
    ctx.font = '500 11.5px Georgia, "Noto Serif SC", serif';
    ctx.fillStyle = '#263d36';
    ctx.textAlign = 'center';
    const label = (point.title || point.key).slice(0, 46);
    ctx.fillText(label, x, y - dotRadius() - 7);
  }
  drawLegendColors();
}

function hit(x, y) {
  if (!state.view) return null;
  const threshold = Math.max(9, dotRadius() + 5);
  let best = null, bestDistance = threshold * threshold;
  for (const point of state.points) {
    const [px, py] = toScreen(point);
    const distance = (px - x) * (px - x) + (py - y) * (py - y);
    if (distance <= bestDistance) { best = point; bestDistance = distance; }
  }
  return best;
}

/* ---------------------------------------------------------------- rendering */

function buildKSelect() {
  const select = $('#k-select');
  const max = state.settings.max_k || 32;
  if (select.options.length !== max - 1) {
    select.innerHTML = '';
    for (let k = 2; k <= max; k += 1) {
      const option = document.createElement('option');
      option.value = String(k);
      option.textContent = String(k);
      select.appendChild(option);
    }
  }
  const current = state.stats.k || state.settings.default_k || 8;
  select.value = String(current);
}

function fillFilters() {
  const collection = $('#filter-collection');
  collection.innerHTML = '<option value="">全部合集</option>' +
    state.collections.map((name) => `<option value="${esc(name)}">${esc(name)}</option>`).join('');
  const years = [...new Set(state.points.map((p) => p.year).filter((y) => Number.isFinite(y)))].sort((a, b) => b - a);
  $('#filter-year').innerHTML = '<option value="">全部年份</option>' + years.map((y) => `<option value="${y}">${y}</option>`).join('');
  $('#filter-cluster').innerHTML = '<option value="">全部分区</option>' +
    state.clusters.map((c) => `<option value="${c.id}">${clusterFullName(c.id)}</option>`).join('');
}

function show(value) {
  if (Number.isFinite(value) && value > 0) return (value * 100).toFixed(1) + '%';
  return '未知';
}

function metricRow(label, value, hint) {
  const shown = Number.isFinite(value) ? value.toFixed(3) : '—';
  return `<div class="metric"><span class="metric-name">${esc(label)}</span>` +
    `<span class="metric-value">${esc(shown)}</span>` +
    `<span class="metric-hint">${esc(hint)}</span></div>`;
}

function renderQuality() {
  const stats = state.stats || {};
  const metrics = stats.metrics || {};
  const method = stats.method || 'umap';
  const methodName = { umap: 'UMAP', mds: '经典 MDS', pca: 'PCA' }[method] || method;
  const clusterName = { hdbscan: 'HDBSCAN', kmeans: 'K-means', agglomerative: '层次聚类' }[stats.cluster_mode]
    || stats.cluster_mode || '—';

  // The eigenvalue share is an auxiliary number; the fidelity metrics below are
  // what actually says whether this picture can be trusted.
  const trust = metrics.trustworthiness;
  const headline = Number.isFinite(trust) ? trust.toFixed(3) : (show(stats.explained_total));
  const headlineLabel = Number.isFinite(trust)
    ? '的邻域保真度（trustworthiness@10）'
    : '的正特征值份额（邻域保真度不可用）';
  $('#explained-share').textContent = headline;
  $('#explained-label').textContent = headlineLabel;

  const scope = `图上有 ${stats.mapped ?? state.points.length} 篇，文库共 ${stats.library_total ?? '—'} 篇，` +
    `${stats.items ?? state.points.length} 篇参与投影、${stats.chunks ?? '—'} 个文本块` +
    `${stats.missing ? '，' + stats.missing + ' 篇缺向量未上图' : ''}。`;
  const params = `投影 ${methodName}${method === 'umap' ? `（n_neighbors=${stats.neighbors ?? '—'}）` : ''}` +
    ` · 分区 ${clusterName}${stats.cluster_mode === 'hdbscan' && stats.noise ? `（${stats.noise} 篇噪声）` : ''}`;
  $('#explained-note').textContent = `${params}。${scope}`;

  const recall = metrics.neighborhood_recall;
  const rank = metrics.distance_rank_correlation;
  const stability = metrics.stability || {};
  // Honest label: a deterministic projection has no seed stability to report,
  // and showing a blank tile would read as "not measured".
  const stabilityValue = stability.checked ? stability.agreement : null;
  const stabilityHint = stability.checked ? (stability.note || '换随机种子后主要距离结构是否保持（1 为完全一致）')
    : (stability.applicable === false
        ? (stability.note || '确定性方法，换种子不改变结果，该指标不适用')
        : (stability.note || '未能计算'));
  const stabilityName = stability.checked ? '稳定性' : (stability.applicable === false ? '稳定性 · 不适用' : '稳定性');
  $('#quality-metrics').innerHTML = [
    metricRow('trustworthiness@10', trust, '越高表示投影越少制造原空间里不存在的近邻'),
    metricRow('邻域召回', recall, '原空间的重要近邻有多少在图上仍然靠近（不含点自身）'),
    metricRow('距离秩相关', rank, '原空间与图上的距离排序一致程度（Spearman）'),
    metricRow(stabilityName, stabilityValue, stabilityHint),
  ].join('');

  $('#scope-pill').textContent = `文库 ${stats.library_total ?? '—'} 篇 · 图上 ${stats.mapped ?? state.points.length} 篇 · ${methodName}`;

  // The axis labels and the eyebrow describe whichever projection is on screen.
  const eyebrow = { umap: 'UMAP ON COSINE GEOMETRY', mds: 'CLASSICAL MDS ON COSINE DISTANCE',
                    pca: 'PCA ON L2-NORMALISED VECTORS' }[method];
  const eyebrowNode = $('#method-eyebrow');
  if (eyebrowNode) eyebrowNode.textContent = eyebrow || 'DIMENSIONALITY REDUCTION';
  const axisTag = { umap: 'UMAP', mds: 'MDS', pca: 'PC' }[method] || '维度';
  const axisX = $('#axis-x'), axisY = $('#axis-y');
  if (axisX) axisX.textContent = method === 'pca' ? 'PC 1 →' : `${axisTag} 维度 1 →`;
  if (axisY) axisY.textContent = method === 'pca' ? 'PC 2 →' : `${axisTag} 维度 2 →`;
  $('#timing').textContent = Number.isFinite(stats.seconds) ? `投影耗时 ${stats.seconds}s · 种子 ${stats.seed}` : '';
  // The warnings go into the diagnostics panel rather than into the
  // global notice. They describe the projection, not a mistake the reader
  // made, and a red banner above the map says the wrong thing.
  const warnings = state.warnings || [];
  const holder = document.getElementById('quality-warnings');
  if (holder) {
    holder.innerHTML = warnings.length
      ? '<ul class="quality-warnings">'
        + warnings.map(w => `<li>${esc(w)}</li>`).join('') + '</ul>'
      : '';
  }
  // The count goes on the summary rather than opening the panel: opening
  // it shortens the canvas, and the view was already fitted to the taller
  // one — which left the points piled at the bottom of an empty map.
  const panel = document.getElementById('quality-panel');
  const summary = panel ? panel.querySelector('summary') : null;
  if (summary) {
    summary.textContent = warnings.length
      ? `计算详情与提示 · ${warnings.length} 条`
      : '计算详情与提示';
  }
}

function chooseCorpusForMap(){
  if(!window.openCorpusPicker){ notice('材料选择器没有加载。'); return; }
  window.openCorpusPicker({
    sources: state.corpusSources||[],
    name: state.corpusName||'',
    onConfirm:result=>{
      const corpus=result.corpus;
      if(!corpus){ state.corpusId=''; state.corpusName=''; state.corpusSources=[]; }
      else{
        state.corpusId=corpus.corpus_id;
        state.corpusName=corpus.name;
        state.corpusSources=[{source_type:'corpus',source_id:corpus.corpus_id,label:corpus.name}];
      }
      const label=document.getElementById('corpus-label');
      if(label) label.textContent=state.corpusName||'全库';
      load(false);
    },
  });
}

function legendColors() {
  if (state.colorMode === 'collection') {
    const counts = new Map();
    for (const point of state.points) for (const name of point.collections) counts.set(name, (counts.get(name) || 0) + 1);
    return [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 24)
      .map(([name, size]) => ({ color: hashColor(name), name, size, sample: '' }));
  }
  if (state.colorMode === 'year') {
    const [low, high] = yearRange();
    return [0, 0.5, 1].map((t) => ({ color: lerpColor('#d6e99d', '#2f4c38', t), name: t === 0 ? `早年 ${low}` : t === 1 ? `近年 ${high}` : '中间年份', size: '', sample: '' }));
  }
  if (state.colorMode === 'centroid') {
    return [{ color: lerpColor('#dbe7c2', '#7a4a3a', 0), name: '靠近全库平均方向', size: '',
              sample: '与全库平均方向的余弦距离小＝主题更居中' },
      { color: lerpColor('#dbe7c2', '#7a4a3a', 1), name: '远离全库平均方向', size: '',
        sample: '余弦距离大＝主题更偏、更独立（在原始 1024 维空间上算，不是从图上算）' }];
  }
  if (state.colorMode === 'spread') {
    return [{ color: lerpColor('#dbe7c2', '#7a4a3a', 0), name: '主题集中', size: '', sample: '内部文本块彼此接近＝论文聚焦单一主题' },
      { color: lerpColor('#dbe7c2', '#7a4a3a', 1), name: '跨主题', size: '', sample: '内部文本块彼此分散＝论文横跨多个主题' }];
  }
  return state.clusters.map((cluster) => {
    const profile = cluster.profile || {};
    // The name is what the user reads; the sample titles are what backs it
    // up. When the model named the partition, the name leads and the
    // summary sits underneath it.
    return {
      color: clusterColor(cluster.id),
      name: profile.topic_label || clusterLabel(cluster.id),
      size: cluster.size,
      sample: profile.summary || (cluster.sample_titles || []).join(' · '),
      keywords: profile.keywords || [],
      coherence: typeof profile.coherence === 'number' ? profile.coherence : null,
      uncertainty: profile.uncertainty || '',
      evidence_level: profile.evidence_level || '',
      edited: !!profile.edited_by_user,
      clusterId: cluster.id,
    };
  });
}

function renderLegend() {
  const rows = legendColors();
  $('#cluster-count').textContent = state.colorMode === 'cluster' ? `${state.clusters.length} 个分区` : '着色说明';
  const active = state.cluster === '' ? null : Number(state.cluster);
  $('#legend').innerHTML = rows.map((row) => {
    const pressed = row.clusterId !== undefined && active === Number(row.clusterId);
    return `<div class="legend-row${row.name && row.keywords && row.keywords.length ? ' named' : ''}${row.clusterId !== undefined ? ' clickable' : ''}${pressed ? ' active' : ''}"${row.clusterId !== undefined ? ` data-row-cluster="${row.clusterId}" role="button" tabindex="0" aria-pressed="${pressed}"` : ''}>
      <span class="swatch" style="background:${row.color}"></span>
      <span class="name"${row.clusterId !== undefined ? ` data-cluster="${row.clusterId}" title="双击可以改名字"` : ''}>${esc(row.name)}</span>
      ${row.size !== '' ? `<span class="size">${row.size} 篇</span>` : ''}
      <span class="sample">${esc(row.sample)}</span>
      ${row.keywords && row.keywords.length ? `<span class="keywords">${row.keywords.map((word) => `<span class="keyword">${esc(word)}</span>`).join('')}</span>` : ''}
      ${row.coherence !== null && row.coherence !== undefined ? `<span class="coherence" title="这是模型对分区内部一致性的估计，不是由数据算出的聚类质量指标">AI 估计的一致性 ${row.coherence.toFixed(2)}</span>` : ''}
      ${row.uncertainty ? `<span class="coherence" title="模型对这个命名的把握程度">把握：${esc(row.uncertainty)}</span>` : ''}
      ${row.evidence_level ? `<span class="coherence" title="这个命名所依据的证据强度">证据：${esc(row.evidence_level)}</span>` : ''}
    </div>`;
  }).join('') || '<p class="muted">没有可显示的分区。</p>';
  bindLegendRows();
}

// One click filters to a partition; a second click clears it. The action is
// deferred so that a double-click — which renames the partition — does not
// first toggle the filter twice.
let legendClickTimer = null;
function bindLegendRows() {
  document.querySelectorAll('.legend-row[data-row-cluster]').forEach((row) => {
    const choose = () => {
      const id = String(row.dataset.rowCluster);
      state.cluster = state.cluster === id ? '' : id;
      const select = document.getElementById('filter-cluster');
      if (select) select.value = state.cluster;
      applyFilters();
      renderLegend();
    };
    row.onclick = () => {
      if (legendClickTimer) { clearTimeout(legendClickTimer); legendClickTimer = null; return; }
      legendClickTimer = setTimeout(() => { legendClickTimer = null; choose(); }, 220);
    };
    row.onkeydown = (event) => {
      if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); choose(); }
    };
  });
}

function drawLegendColors() { /* legend is DOM-based; nothing to paint on the canvas */ }

/* The name is a suggestion the model made; the user is the author. Double
 * clicking it turns the line into an input. The edit goes to the server,
 * which stores it under the partition's own key, so a refresh of the map
 * does not take it back. */
function editClusterName(span) {
  const clusterId = Number(span.dataset.cluster);
  if (!Number.isInteger(clusterId)) return;
  const original = span.textContent;
  const input = document.createElement('input');
  input.type = 'text';
  input.value = original;
  input.maxLength = 80;
  input.className = 'name-edit';
  span.replaceWith(input);
  input.focus();
  input.select();

  let settled = false;
  const restore = (label) => {
    const back = document.createElement('span');
    back.className = 'name';
    back.dataset.cluster = String(clusterId);
    back.title = '双击可以改名字';
    back.textContent = label;
    input.replaceWith(back);
  };
  const commit = async () => {
    if (settled) return;
    settled = true;
    const label = input.value.trim();
    if (!label || label === original) { restore(original); return; }
    try {
      const body = { cluster_id: clusterId, topic_label: label };
      const answer = await api('/api/map/cluster-name', {
        method: 'POST',
        headers: { 'X-Paper-Token': state.token, 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const profile = answer.profile || {};
      const cluster = state.clusters.find((row) => Number(row.id) === clusterId);
      if (cluster) cluster.profile = profile;
      restore(profile.topic_label || label);
      renderLegend();
      notice('分区名字已改。');
    } catch (error) {
      restore(original);
      notice('没能保存分区名字：' + (error && error.message ? error.message : error));
    }
  };
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') { event.preventDefault(); commit(); }
    if (event.key === 'Escape') { settled = true; restore(original); }
  });
  input.addEventListener('blur', commit);
}

document.addEventListener('dblclick', (event) => {
  const span = event.target.closest('.legend-row .name[data-cluster]');
  if (span) { event.preventDefault(); editClusterName(span); }
});

function applyFilters() {
  const query = state.query.trim().toLowerCase();
  const parsedYear = state.year === '' ? null : Number(state.year);
  if (state.onlyUnmapped) {
    state.filtered = (state.unmapped || []).filter((row) => {
      if (!query) return true;
      return [row.title, row.journal, (row.authors || []).join(' ')].join(' ').toLowerCase().includes(query);
    });
  } else {
    state.filtered = state.points.filter((point) => {
      if (query) {
        const haystack = [point.title, point.journal, (point.authors || []).join(' ')].join(' ').toLowerCase();
        if (!haystack.includes(query)) return false;
      }
      if (state.collection && !point.collections.includes(state.collection)) return false;
      if (state.cluster !== '' && point.cluster !== Number(state.cluster)) return false;
      if (parsedYear !== null && point.year !== parsedYear) return false;
      return true;
    });
  }
  state.filtered.sort((a, b) => (b.year || 0) - (a.year || 0) || String(a.title).localeCompare(String(b.title), 'zh'));
  $('#list-count').textContent = state.filtered.length === state.points.length
    ? `${state.filtered.length} / ${state.points.length} 篇`
    : `${state.filtered.length} / ${state.points.length} 篇（已筛选）`;
  $('#list-scroll').scrollTop = 0;
  renderList();
}

function rowHtml(row) {
  // Rows come either from the mapped points or from the library items without a vector.
  const point = row.point || state.lookup.get(row.key);
  const selected = state.selected && state.selected.key === row.key;
  const color = point ? colorOf(point) : '#ffffff';
  const word = point ? clusterFullName(point.cluster) : '无向量';
  return `<button class="row${selected ? ' selected' : ''}" data-key="${esc(row.key)}" role="listitem" title="${esc(row.title)}">
    <span class="cell-title"><span class="swatch" style="background:${color}"></span><span><span>${esc(row.title || '（无标题）')}</span><small>${esc((row.authors || []).slice(0, 2).join(' / ') || row.journal || '')}</small></span></span>
    <span class="cell-year">${esc(row.year ?? '—')}</span>
    <span class="cell-cluster${point ? '' : ' unmapped'}">${esc(point ? word : '未上图')}</span>
  </button>`;
}

function renderList() {
  const rows = state.filtered;
  const scroller = $('#list-scroll');
  const spacer = $('#list-spacer');
  const container = $('#list-rows');
  spacer.style.height = (rows.length * ROW_HEIGHT) + 'px';
  $('#list-empty').hidden = rows.length > 0;
  const start = Math.max(0, Math.floor(scroller.scrollTop / ROW_HEIGHT) - 6);
  const visible = Math.ceil(scroller.clientHeight / ROW_HEIGHT) + 12;
  const slice = rows.slice(start, start + visible);
  container.style.transform = `translateY(${start * ROW_HEIGHT}px)`;
  container.innerHTML = slice.map(rowHtml).join('');
}

/* --------------------------------------------------------------- interaction */

function select(point, options) {
  state.selected = point || null;
  renderDetail();
  renderList();
  state.dirty = true;
  draw();
  if (point && options && options.center) centerOn(point);
}

function centerOn(point) {
  if (!state.view) return;
  const scale = Math.max(state.view.scale, Math.min(size.w, size.h) / (2 * 0.34));
  state.view = { scale, tx: size.w / 2 - point.x * scale, ty: size.h / 2 + point.y * scale };
  state.dirty = true;
  draw();
}

function renderDetail() {
  const point = state.selected;
  if (!point) { $('#detail').innerHTML = '<p class="muted">在图上点一个点，或在列表里点一行。</p>'; return; }
  const zotero = 'zotero://select/library/items/' + point.key;
  $('#detail').innerHTML = `
    <p class="d-title">${esc(point.title || '（无标题）')}</p>
    <dl>
      <dt>年份</dt><dd>${esc(point.year ?? '未提供')}</dd>
      <dt>来源</dt><dd>${esc(point.journal || '—')}</dd>
      <dt>作者</dt><dd>${esc((point.authors || []).join(' / ') || '未提供')}</dd>
      <dt>分区</dt><dd>${clusterFullName(point.cluster)} · 与全库平均方向余弦距离 ${Number.isFinite(point.centroidDistance) ? point.centroidDistance.toFixed(3) : '—'}</dd>
      <dt>Zotero</dt><dd>${esc(point.key)}</dd>
    </dl>
    <div class="d-actions">
      <button class="button" id="open-explorer">在论文探索中打开</button>
      <a class="button ghost" id="open-zotero" href="${esc(zotero)}">在 Zotero 中打开 ↗</a>
    </div>
    <p class="tiny-tag" style="margin-top:9px;display:inline-block">地图上的位置只表示相对语义邻近</p>`;
  const open = $('#open-explorer');
  if (open) open.onclick = () => {
    try { localStorage.setItem(HANDOFF_KEY, point.key); } catch { /* private mode: hash alone still works */ }
    location.href = '/#explorer';
  };
}

function setColorMode(mode) {
  state.colorMode = mode;
  renderLegend();
  state.dirty = true;
  draw();
}

function bindViewport() {
  const viewport = $('#viewport');
  const tooltip = $('#tooltip');
  let dragging = null;

  viewport.addEventListener('wheel', (event) => {
    event.preventDefault();
    if (!state.view) return;
    const rect = canvas.getBoundingClientRect();
    const x = event.clientX - rect.left, y = event.clientY - rect.top;
    const factor = Math.exp(-event.deltaY * 0.0016);
    const scale = Math.max(20, Math.min(20000, state.view.scale * factor));
    state.view.tx = x - (x - state.view.tx) * (scale / state.view.scale);
    state.view.ty = y - (y - state.view.ty) * (scale / state.view.scale);
    state.view.scale = scale;
    state.dirty = true;
    draw();
  }, { passive: false });

  viewport.addEventListener('pointerdown', (event) => {
    viewport.setPointerCapture(event.pointerId);
    dragging = { x: event.clientX, y: event.clientY, moved: false };
    viewport.classList.add('dragging');
  });

  viewport.addEventListener('pointermove', (event) => {
    const rect = canvas.getBoundingClientRect();
    const x = event.clientX - rect.left, y = event.clientY - rect.top;
    if (dragging) {
      const dx = event.clientX - dragging.x, dy = event.clientY - dragging.y;
      if (Math.abs(dx) + Math.abs(dy) > 2) dragging.moved = true;
      state.view.tx += dx;
      state.view.ty += dy;
      dragging.x = event.clientX;
      dragging.y = event.clientY;
      state.dirty = true;
      draw();
      return;
    }
    const point = hit(x, y);
    if (point !== state.hovered) {
      state.hovered = point;
      state.dirty = true;
      draw();
    }
    if (point) {
      tooltip.hidden = false;
      tooltip.innerHTML = `<b>${esc(point.title || '（无标题）')}</b>${esc(point.year ?? '年份未提供')} · ${esc(point.journal || '未标注来源')}<small>${clusterLabel(point.cluster)} · ${esc(point.key)}</small>`;
      const offsetX = x + 16 + 330 > size.w ? x - 340 : x + 16;
      tooltip.style.left = Math.max(6, offsetX) + 'px';
      tooltip.style.top = Math.max(6, Math.min(y - 10, size.h - 92)) + 'px';
    } else {
      tooltip.hidden = true;
    }
  });

  const end = (event) => {
    if (dragging && !dragging.moved) {
      const rect = canvas.getBoundingClientRect();
      const point = hit(event.clientX - rect.left, event.clientY - rect.top);
      select(point, { center: false });
    }
    dragging = null;
    viewport.classList.remove('dragging');
  };
  viewport.addEventListener('pointerup', end);
  viewport.addEventListener('pointercancel', () => { dragging = null; viewport.classList.remove('dragging'); });
  viewport.addEventListener('pointerleave', () => {
    state.hovered = null;
    tooltip.hidden = true;
    state.dirty = true;
    draw();
  });
  $('#reset-view').onclick = () => { fitView(); state.dirty = true; draw(); };
}

function bindControls() {
  $('#color-mode').onchange = (event) => setColorMode(event.target.value);
  $('#reload').onclick = async () => {
    const button = $('#reload');
    button.disabled = true;
    notice('正在重新计算投影，全量读取索引约需十几秒…');
    try { await load(true); } catch (error) { notice(error.message); } finally { button.disabled = false; }
  };
  const recompute = async (event) => {
    const body = {
      k: Number($('#k-select').value || 8),
      method: $('#method-select').value,
      cluster_mode: $('#cluster-mode').value,
      neighbors: Number($('#neighbors-select').value || 30),
    };
    notice('正在重新计算投影与分区…');
    try {
      const payload = await api('/api/map/recluster', {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Paper-Token': state.token },
        body: JSON.stringify(body),
      });
      const settings = payload.settings || {};
      enrich(payload);
      state.settings = Object.assign({}, settings, state.settings);
      fillFilters();
      renderQuality();
      renderLegend();
      applyFilters();
      state.selected = null;
      renderDetail();
      state.dirty = true;
      draw();
    } catch (error) {
      notice(error.message + ' 已回到上一次的分区结果。');
      await load(false).catch(() => {});
    }
  };
  $('#k-select').onchange = recompute;
  $('#method-select').onchange = recompute;
  $('#cluster-mode').onchange = recompute;
  $('#neighbors-select').onchange = recompute;
  $('#q').oninput = (event) => { state.query = event.target.value; applyFilters(); };
  $('#filter-collection').onchange = (event) => { state.collection = event.target.value; applyFilters(); };
  $('#filter-cluster').onchange = (event) => { state.cluster = event.target.value; applyFilters(); };
  $('#filter-year').onchange = (event) => { state.year = event.target.value; applyFilters(); };
  $('#only-unmapped').onchange = (event) => { state.onlyUnmapped = event.target.checked; applyFilters(); };
  $('#list-scroll').addEventListener('scroll', renderList);
  $('#list-rows').addEventListener('click', (event) => {
    const button = event.target.closest('.row');
    if (!button) return;
    const point = state.lookup.get(button.dataset.key);
    if (point) select(point, { center: true });
  });
  window.addEventListener('resize', resize);
// The window is not the only thing that changes the viewport's size: the
// diagnostics panel opens and closes, and the layout reflows.
if (typeof ResizeObserver === 'function') {
  const viewport = document.getElementById('viewport');
  if (viewport) new ResizeObserver(() => resize()).observe(viewport);
}
}

function unmappedRows(libraryItems) {
  const mapped = new Set(state.points.map((p) => p.key));
  state.unmapped = libraryItems.filter((row) => !mapped.has(row.key));
}

async function startup() {
  resize();
  bindViewport();
  bindControls();
  try {
    const bootstrap = await api('/api/bootstrap');
    state.token = bootstrap.token || '';
    await load(false);
    try {
      const library = await api('/api/library?limit=2000');
      unmappedRows(library.items || []);
    } catch { state.unmapped = []; }
  } catch (error) {
    notice(error.message);
    $('#quality').innerHTML = '<p class="quality-note">投影不可用。请确认 Zotero 与语义索引可读，然后点右上角「重新计算」。</p>';
    $('#legend').innerHTML = '<p class="muted">没有数据。</p>';
    $('#list-count').textContent = '0 篇';
  }
}

startup();
// Exposed so an end-to-end check can assert what the page actually computed,
// instead of scraping rendered text and racing the recompute.
window.__prState = state;
