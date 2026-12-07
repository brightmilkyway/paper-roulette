/* The material picker: one component every feature can open.
 *
 * A feature that needs material should not have to know how a Zotero
 * collection is expanded, how an Atlas partition is referenced, or how two
 * sources are combined. It asks for a body of material and gets one.
 *
 * The picker is a dialog: the feature opens it, the user assembles
 * material from whatever sources they like, and the picker hands back the
 * keys. A feature that wants a saved corpus instead can pass one in and
 * use it directly.
 *
 * The preview the user sees while choosing runs the same code the server
 * runs when saving, so the count on screen is the count they get.
 */
'use strict';

/* The picker shares the page with the application, and both declare short
 * helpers. Wrapping it keeps them apart: the application already owns `$`
 * and `$$`, and redeclaring them here would be a syntax error that stops
 * the whole page from running. */
(function () {
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

const corpusPicker = {
  host: null,
  onConfirm: null,
  sources: [],
  operations: [],
  filters: {},
  collections: [],
  venues: [],
  clusters: [],
  corpora: [],
  preview: null,
  open: false,
};

/* --- the sources the picker can offer ---------------------------------- */

async function loadPickerSources() {
  const [collections, venues, corpora] = await Promise.all([
    api('/collections').catch(() => ({ collections: [] })),
    api('/venues').catch(() => ({ venues: [] })),
    api('/corpora').catch(() => ({ corpora: [] })),
  ]);
  corpusPicker.collections = collections.collections || [];
  corpusPicker.venues = venues.venues || [];
  corpusPicker.corpora = corpora.corpora || [];
  // The partitions come from the map's current computation. They may not
  // exist yet; the map is built on demand and that takes a while, so the
  // picker asks for them only when the user opens that tab.
  corpusPicker.clusters = [];
}

/* --- the dialog -------------------------------------------------------- */

function corpusPickerMarkup() {
  return `
  <div class="picker-dialog" id="corpus-picker" hidden>
    <div class="picker-backdrop" data-close></div>
    <div class="picker-panel" role="dialog" aria-modal="true" aria-labelledby="corpus-picker-title">
      <header class="picker-head">
        <h2 id="corpus-picker-title">选择研究材料</h2>
        <button type="button" class="picker-close" data-close aria-label="关闭">×</button>
      </header>
      <div class="picker-body">
        <section class="picker-left">
          <div class="picker-tabs">
            <button type="button" class="picker-tab active" data-tab="corpus">已有集合</button>
            <button type="button" class="picker-tab" data-tab="collection">Zotero 合集</button>
            <button type="button" class="picker-tab" data-tab="cluster">语义分区</button>
            <button type="button" class="picker-tab" data-tab="venue">刊物</button>
            <button type="button" class="picker-tab" data-tab="manual">手动选择</button>
          </div>
          <div class="picker-pane" id="picker-pane"></div>
        </section>
        <section class="picker-right">
          <h3>当前组合</h3>
          <div id="picker-sources" class="picker-sources"></div>
          <div id="picker-operations" class="picker-operations"></div>
          <div id="picker-preview" class="picker-preview"></div>
        </section>
      </div>
      <footer class="picker-foot">
        <label class="picker-name">集合名字<input id="picker-name" type="text" placeholder="例如：认知翻译与文学阅读"></label>
        <div class="picker-actions">
          <button type="button" class="secondary" data-close>取消</button>
          <button type="button" id="picker-save" class="primary">保存并使用</button>
          <button type="button" id="picker-use" class="primary">直接使用</button>
        </div>
      </footer>
    </div>
  </div>`;
}

function ensurePickerMarkup() {
  if (!corpusPicker.host) {
    const host = document.createElement('div');
    host.innerHTML = corpusPickerMarkup();
    document.body.appendChild(host);
    corpusPicker.host = host;
    bindPicker();
  }
  return corpusPicker.host;
}

function bindPicker() {
  const host = corpusPicker.host;
  host.querySelectorAll('[data-close]').forEach(button => button.onclick = closeCorpusPicker);
  host.querySelectorAll('.picker-tab').forEach(button => button.onclick = () => {
    host.querySelectorAll('.picker-tab').forEach(other => other.classList.toggle('active', other === button));
    renderPickerPane(button.dataset.tab);
  });
  host.querySelector('#picker-use').onclick = () => confirmCorpusPicker(false);
  host.querySelector('#picker-save').onclick = () => confirmCorpusPicker(true);
}

function openCorpusPicker(options = {}) {
  ensurePickerMarkup();
  corpusPicker.onConfirm = options.onConfirm || null;
  corpusPicker.sources = (options.sources || []).slice();
  corpusPicker.operations = (options.operations || []).slice();
  corpusPicker.filters = { ...(options.filters || {}) };
  corpusPicker.manualKeys = new Set(options.manualKeys || []);
  corpusPicker.open = true;
  corpusPicker.host.querySelector('#corpus-picker').hidden = false;
  corpusPicker.host.querySelector('#picker-name').value = options.name || '';
  loadPickerSources().then(() => {
    renderPickerPane('corpus');
    renderPickerSources();
    refreshPickerPreview();
  });
}

function closeCorpusPicker() {
  corpusPicker.open = false;
  if (corpusPicker.host) corpusPicker.host.querySelector('#corpus-picker').hidden = true;
}

/* --- the panes --------------------------------------------------------- */

function renderPickerPane(tab) {
  const pane = corpusPicker.host.querySelector('#picker-pane');
  if (tab === 'corpus') {
    const rows = corpusPicker.corpora;
    pane.innerHTML = rows.length
      ? rows.map(row => `<button type="button" class="picker-item" data-add-corpus="${esc(row.corpus_id)}">
          <span class="picker-item-name">${esc(row.name)}</span>
          <span class="picker-item-sub">${row.member_count || 0} 篇 · ${esc(row.membership_mode || 'live')}</span>
        </button>`).join('')
      : '<p class="helper">还没有保存的研究集合。</p>';
    pane.querySelectorAll('[data-add-corpus]').forEach(button => button.onclick = () => {
      const row = corpusPicker.corpora.find(c => c.corpus_id === button.dataset.addCorpus);
      if (!row) return;
      addPickerSource({
        source_type: 'corpus',
        source_id: row.corpus_id,
        label: row.name,
      });
    });
  } else if (tab === 'collection') {
    pane.innerHTML = corpusPicker.collections.length
      ? corpusPicker.collections.map(row => `<button type="button" class="picker-item" data-add-collection="${esc(row.key)}">
          <span class="picker-item-name">${esc(row.name)}</span>
        </button>`).join('')
      : '<p class="helper">没有合集。</p>';
    pane.querySelectorAll('[data-add-collection]').forEach(button => button.onclick = () => {
      const row = corpusPicker.collections.find(c => c.key === button.dataset.addCollection);
      if (!row) return;
      addPickerSource({
        source_type: 'zotero_collection',
        source_id: row.key,
        label: row.name,
      });
    });
  } else if (tab === 'cluster') {
    pane.innerHTML = '<p class="helper" id="cluster-loading">正在读取语义分区…</p>';
    loadPickerClusters().then(rows => {
      const target = corpusPicker.host.querySelector('#cluster-loading');
      if (!target) return;
      if (!rows.length) {
        target.textContent = '语义分区尚不可用。';
        return;
      }
      target.outerHTML = rows.map(row => `<button type="button" class="picker-item" data-add-cluster="${esc(row.id)}">
          <span class="picker-item-name">${esc(row.name)}</span>
          <span class="picker-item-sub">${row.size} 篇</span>
        </button>`).join('');
      corpusPicker.host.querySelectorAll('[data-add-cluster]').forEach(button => button.onclick = () => {
        const row = rows.find(r => r.id === button.dataset.addCluster);
        if (!row) return;
        // The number alone is not an identity: the same number means a
        // different set of papers after the map's parameters change. The
        // signature says which computation this partition came from, and
        // the server checks it.
        const sourceId = row.signature ? `${row.id}@${row.signature}` : String(row.id);
        addPickerSource({
          source_type: 'atlas_cluster',
          source_id: sourceId,
          label: row.name,
        });
      });
    });
  } else if (tab === 'venue') {
    pane.innerHTML = corpusPicker.venues.length
      ? corpusPicker.venues.map(row => `<button type="button" class="picker-item" data-add-venue="${esc(row.name)}">
          <span class="picker-item-name">${esc(row.name)}</span>
          <span class="picker-item-sub">${row.count} 篇 · ${esc(row.year_from || '?')}–${esc(row.year_to || '?')}</span>
        </button>`).join('')
      : '<p class="helper">没有刊物。</p>';
    pane.querySelectorAll('[data-add-venue]').forEach(button => button.onclick = () => {
      const row = corpusPicker.venues.find(v => v.name === button.dataset.addVenue);
      if (!row) return;
      addPickerSource({
        source_type: 'venue',
        source_id: row.name,
        label: row.name,
      });
    });
  } else if (tab === 'manual') {
    pane.innerHTML = `<input id="picker-manual-search" type="search" placeholder="输入标题、作者或年份…">
      <div class="picker-manual-list" id="picker-manual-list"></div>`;
    const search = corpusPicker.host.querySelector('#picker-manual-search');
    search.oninput = () => renderManualList(search.value.trim().toLowerCase());
    renderManualList('');
  }
}

async function loadPickerClusters() {
  try {
    const payload = await api('/map?k=8&cluster_mode=kmeans');
    const buckets = new Map();
    (payload.points || []).forEach(point => {
      if (!buckets.has(point.cluster)) buckets.set(point.cluster, []);
      buckets.get(point.cluster).push(point.key);
    });
    // The map names its partitions, so the picker uses the same names
    // rather than showing a number the user has to match up themselves.
    const profiles = new Map((payload.clusters || []).map(row => [String(row.id), row.profile]));
    const signature = payload.partition_signature || '';
    return [...buckets.entries()]
      .sort((a, b) => b[1].length - a[1].length)
      .map(([id, keys]) => {
        const profile = profiles.get(String(id));
        const label = (profile && (profile.topic_label || profile.summary)) || '';
        return {
          id: String(id),
          signature,
          name: label ? `分区 ${id + 1} · ${label}` : `分区 ${id + 1}`,
          size: keys.length,
        };
      });
  } catch (error) {
    return [];
  }
}

function renderManualList(query) {
  const list = corpusPicker.host.querySelector('#picker-manual-list');
  if (!list) return;
  const papers = (state.papers || []).filter(paper => {
    if (!query) return true;
    return `${paper.title} ${(paper.authors || []).join(' ')} ${paper.year || ''}`
      .toLowerCase().includes(query);
  }).slice(0, 60);
  list.innerHTML = papers.map(paper => `<button type="button" class="picker-item${corpusPicker.manualKeys.has(paper.key) ? ' picked' : ''}"
      data-toggle-manual="${esc(paper.key)}">
      <span class="picker-item-name">${esc(paper.title)}</span>
      <span class="picker-item-sub">${esc((paper.authors || []).slice(0, 2).join('、'))} ${esc(paper.year || '')}</span>
    </button>`).join('') || '<p class="helper">没有匹配的文献。</p>';
  list.querySelectorAll('[data-toggle-manual]').forEach(button => button.onclick = () => {
    const key = button.dataset.toggleManual;
    if (corpusPicker.manualKeys.has(key)) corpusPicker.manualKeys.delete(key);
    else corpusPicker.manualKeys.add(key);
    renderManualList(corpusPicker.host.querySelector('#picker-manual-search').value.trim().toLowerCase());
    renderPickerSources();
  });
}

/* --- the combination --------------------------------------------------- */

function addPickerSource(source) {
  const key = `${source.source_type}:${source.source_id}`;
  if (corpusPicker.sources.some(existing => `${existing.source_type}:${existing.source_id}` === key)) return;
  corpusPicker.sources.push(source);
  // The first source is the base; every later one is combined with it.
  if (corpusPicker.sources.length > 1) {
    corpusPicker.operations.push({ op: 'union', target: key });
  }
  renderPickerSources();
  refreshPickerPreview();
}

function removePickerSource(index) {
  // One removal removes one source. The splice already took the intended
  // one out; shifting again removed a second one, so removing the first of
  // three sources left one rather than two.
  corpusPicker.sources.splice(index, 1);
  const keys = new Set(corpusPicker.sources.map(s => `${s.source_type}:${s.source_id}`));
  corpusPicker.operations = corpusPicker.operations.filter(op => keys.has(op.target));
  if (corpusPicker.sources.length > 1 && !corpusPicker.operations.length) {
    corpusPicker.operations.push({ op: 'union', target: [...keys][1] });
  }
  renderPickerSources();
  refreshPickerPreview();
}

function renderPickerSources() {
  const host = corpusPicker.host.querySelector('#picker-sources');
  if (!host) return;
  const rows = corpusPicker.sources.map((source, index) => `
    <div class="picker-source">
      <span class="picker-source-label">${esc(source.label || source.source_type)}</span>
      <span class="picker-source-type">${esc(source.source_type)}</span>
      <button type="button" data-remove-source="${index}" aria-label="移除">×</button>
    </div>`);
  if (corpusPicker.manualKeys.size) {
    rows.push(`<div class="picker-source">
      <span class="picker-source-label">手动选择</span>
      <span class="picker-source-type">${corpusPicker.manualKeys.size} 篇</span>
    </div>`);
  }
  host.innerHTML = rows.join('') || '<p class="helper">还没有选择材料来源。</p>';
  host.querySelectorAll('[data-remove-source]').forEach(button => button.onclick = () => {
    removePickerSource(Number(button.dataset.removeSource));
  });
}

async function refreshPickerPreview() {
  const target = corpusPicker.host.querySelector('#picker-preview');
  if (!target) return;
  if (!corpusPicker.sources.length && !corpusPicker.manualKeys.size) {
    target.innerHTML = '<p class="helper">选择至少一个来源。</p>';
    return;
  }
  target.innerHTML = '<p class="loading"><span class="spinner"></span>正在计算…</p>';
  try {
    const payload = await api('/corpora/preview', {
      sources: corpusPicker.sources,
      operations: corpusPicker.operations,
      filters: corpusPicker.filters,
      manual_keys: [...corpusPicker.manualKeys],
    });
    corpusPicker.preview = payload;
    const availability = payload.availability || {};
    target.innerHTML = `
      <div class="picker-count">${payload.count} 篇</div>
      <div class="picker-availability">
        ${Object.entries(availability).map(([name, slot]) => `
          <span class="picker-avail">${esc(availabilityLabel(name))} ${slot.yes}</span>`).join('')}
      </div>
      ${payload.multi_source ? `<p class="helper">其中 ${payload.multi_source} 篇来自多个来源。</p>` : ''}
      ${(payload.warnings || []).map(w => `<p class="picker-warning">${esc(w)}</p>`).join('')}`;
  } catch (error) {
    target.innerHTML = `<p class="picker-warning">${esc(error.message)}</p>`;
  }
}

function availabilityLabel(name) {
  return ({
    metadata: '题录', abstract: '摘要', vector: '向量', fulltext: '全文',
    year: '年份', item_type: '类型', journal: '刊名', tags: '标签',
  })[name] || name;
}

function pickerPayload() {
  const sources = corpusPicker.sources.slice();
  const operations = corpusPicker.operations.slice();
  // The hand-picked papers are a source like any other, and they need the
  // same set operation to join the others. Pushing them in at the last
  // moment with no operation meant they could fall out of the result.
  if (corpusPicker.manualKeys.size) {
    sources.push({ source_type: 'manual', source_id: '', label: '手动选择' });
    const base = sources.length > 1 ? sources[0] : null;
    if (base) {
      const baseKey = `${base.source_type}:${base.source_id}`;
      const manualKey = 'manual:';
      const joined = operations.some(op => op.target === manualKey);
      if (!joined) operations.push({ op: 'union', target: manualKey });
      if (!operations.some(op => op.target === baseKey) && operations.length > 1) {
        operations.unshift({ op: 'union', target: baseKey });
      }
    }
  }
  return {
    sources,
    operations,
    filters: corpusPicker.filters,
    manual_keys: [...corpusPicker.manualKeys],
  };
}

async function confirmCorpusPicker(save) {
  const name = corpusPicker.host.querySelector('#picker-name').value.trim();
  const payload = pickerPayload();
  if (!payload.sources.length) {
    corpusPicker.host.querySelector('#picker-preview').innerHTML = '<p class="picker-warning">还没有选择材料。</p>';
    return;
  }
  if (save) {
    if (!name) {
      corpusPicker.host.querySelector('#picker-name').focus();
      corpusPicker.host.querySelector('#picker-name').classList.add('invalid');
      return;
    }
    payload.name = name;
    payload.membership_mode = 'live';
    const created = await api('/corpora', payload);
    closeCorpusPicker();
    if (corpusPicker.onConfirm) corpusPicker.onConfirm({ corpus: created, keys: created.members.map(m => m.zotero_key) });
    notice(`已保存「${created.name}」，${created.member_count} 篇。`);
    return;
  }
  // Using it without saving it still needs the whole material, and the
  // preview list is capped for display. So it is saved server-side as an
  // unnamed corpus and referred to by its id; the truncated list is never
  // the thing that gets used.
  const created = await api('/corpora', { ...payload, name: name || '临时材料组合', membership_mode: 'snapshot' });
  closeCorpusPicker();
  if (corpusPicker.onConfirm) {
    corpusPicker.onConfirm({ corpus: created, keys: created.members.map(m => m.zotero_key) });
  }
  notice(`已备好 ${created.member_count} 篇材料。`);
}

/* The only thing that crosses into the application. */
window.openCorpusPicker = openCorpusPicker;
window.closeCorpusPicker = closeCorpusPicker;
})();
