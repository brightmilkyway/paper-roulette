/* The exploration graph.

   ADR-011 §4: nodes are papers, theories, concepts, methods, questions,
   collections and hypotheses; the edges say how they relate. The reader
   can keep exploring from any node, and the graph is the record of the
   path rather than a compression of it into a single hypothesis.

   The layout is a small force simulation rather than a library: the graph
   has tens of nodes, not thousands, and a graph library would be a bigger
   commitment than the problem needs. Nodes push each other apart, the
   edges pull their ends together, and the whole thing is pulled gently
   towards the middle so that nothing drifts off the page.

   The nodes are real SVG elements, so they can be read, focused and
   clicked, and the positions are saved with the session — the reader
   arranges the graph, and it stays arranged.
*/
(function (global) {
  'use strict';

  const TYPES = {
    paper: { label: '论文', color: '#8aa17a' },
    theory: { label: '理论', color: '#7f92b8' },
    concept: { label: '概念', color: '#c9a86a' },
    method: { label: '方法', color: '#a98ab8' },
    question: { label: '研究问题', color: '#c98f8f' },
    corpus: { label: '研究集合', color: '#6fa8a0' },
    hypothesis: { label: '假设', color: '#b8845c' },
  };

  const EDGES = {
    similar: { label: '相似', dash: '' },
    contains: { label: '包含', dash: '' },
    supports: { label: '支持', dash: '' },
    conflicts: { label: '冲突', dash: '4 3' },
    transfers: { label: '迁移', dash: '' },
    transforms: { label: '转化', dash: '' },
    causal: { label: '因果机制关联', dash: '' },
    unverified: { label: '尚待验证的联系', dash: '2 3' },
  };

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  /* ------------------------------------------------------------------ layout */

  /**
   * Place the nodes.
   *
   * The simulation runs for a fixed number of steps rather than until it
   * settles: the graph is small and the reader is waiting, and a graph
   * that is still drifting when it is drawn looks broken. Positions the
   * reader has already arranged are kept — the simulation only moves a
   * node that has no position yet.
   */
  function layout(nodes, edges, options) {
    const settings = Object.assign({
      width: 640, height: 420, iterations: 220,
      repulsion: 5200, spring: 0.045, damping: 0.86, gravity: 0.018,
    }, options || {});
    const placed = nodes.map((node, index) => {
      const saved = node.x !== undefined && node.y !== undefined;
      const angle = (index / Math.max(1, nodes.length)) * Math.PI * 2;
      const radius = Math.min(settings.width, settings.height) * 0.3;
      return {
        id: node.id,
        label: node.label || node.id,
        type: node.type || 'concept',
        fixed: saved,
        x: saved ? node.x : settings.width / 2 + Math.cos(angle) * radius,
        y: saved ? node.y : settings.height / 2 + Math.sin(angle) * radius,
        vx: 0, vy: 0,
      };
    });
    const byId = new Map(placed.map((node) => [node.id, node]));
    const links = edges
      .map((edge) => ({ from: byId.get(edge.from), to: byId.get(edge.to), type: edge.type }))
      .filter((edge) => edge.from && edge.to);

    for (let step = 0; step < settings.iterations; step += 1) {
      // Repulsion: every pair pushes apart, more strongly when close.
      for (let i = 0; i < placed.length; i += 1) {
        const a = placed[i];
        for (let j = i + 1; j < placed.length; j += 1) {
          const b = placed[j];
          let dx = b.x - a.x;
          let dy = b.y - a.y;
          let distance = Math.sqrt(dx * dx + dy * dy) || 0.01;
          if (distance > 420) continue;
          const force = settings.repulsion / (distance * distance);
          dx /= distance;
          dy /= distance;
          a.vx -= dx * force;
          a.vy -= dy * force;
          b.vx += dx * force;
          b.vy += dy * force;
        }
      }
      // Springs: the edges pull their ends together.
      links.forEach((link) => {
        const dx = link.to.x - link.from.x;
        const dy = link.to.y - link.from.y;
        const distance = Math.sqrt(dx * dx + dy * dy) || 0.01;
        const force = (distance - 110) * settings.spring;
        const ux = (dx / distance) * force;
        const uy = (dy / distance) * force;
        link.from.vx += ux;
        link.from.vy += uy;
        link.to.vx -= ux;
        link.to.vy -= uy;
      });
      // Gravity: everything drifts gently towards the middle.
      placed.forEach((node) => {
        node.vx += (settings.width / 2 - node.x) * settings.gravity;
        node.vy += (settings.height / 2 - node.y) * settings.gravity;
        if (node.fixed) { node.vx = 0; node.vy = 0; return; }
        node.x += node.vx;
        node.y += node.vy;
        node.vx *= settings.damping;
        node.vy *= settings.damping;
      });
    }
    placed.forEach((node) => {
      node.x = Math.max(50, Math.min(settings.width - 50, node.x));
      node.y = Math.max(34, Math.min(settings.height - 34, node.y));
    });
    return { nodes: placed, links };
  }

  /* ----------------------------------------------------------------- drawing */

  const SVG_NS = 'http://www.w3.org/2000/svg';

  function element(name, attributes) {
    const node = document.createElementNS(SVG_NS, name);
    Object.keys(attributes || {}).forEach((key) => {
      node.setAttribute(key, attributes[key]);
    });
    return node;
  }

  /**
   * Draw the graph into a host element.
   *
   * `onSelect` is called when a node is chosen — that is how the reader
   * keeps exploring from one. `onMove` is called when a node is dragged,
   * so the position can be kept with the session.
   */
  function draw(host, nodes, edges, options) {
    const settings = Object.assign({ width: 640, height: 420 }, options || {});
    host.innerHTML = '';
    if (!nodes || !nodes.length) {
      host.innerHTML = '<p class="helper">图的节点是论文、概念、方法与假设；边是它们之间的关系。</p>';
      return { positions: {} };
    }
    const computed = layout(nodes, edges, settings);
    const svg = element('svg', {
      class: 'bridge-graph-svg', viewBox: `0 0 ${settings.width} ${settings.height}`,
      preserveAspectRatio: 'xMidYMid meet', role: 'group',
      'aria-label': '探索图谱',
    });

    const edgeLayer = element('g', { class: 'graph-edges-layer' });
    const nodeLayer = element('g', { class: 'graph-nodes-layer' });
    svg.appendChild(edgeLayer);
    svg.appendChild(nodeLayer);

    computed.links.forEach((link) => {
      const style = EDGES[link.type] || { label: link.type, dash: '' };
      edgeLayer.appendChild(element('line', {
        x1: link.from.x.toFixed(1), y1: link.from.y.toFixed(1),
        x2: link.to.x.toFixed(1), y2: link.to.y.toFixed(1),
        class: 'graph-edge-line', 'stroke-dasharray': style.dash,
      }));
      const label = element('text', {
        x: ((link.from.x + link.to.x) / 2).toFixed(1),
        y: ((link.from.y + link.to.y) / 2 - 4).toFixed(1),
        class: 'graph-edge-text', 'text-anchor': 'middle',
      });
      label.textContent = style.label;
      edgeLayer.appendChild(label);
    });

    const positions = {};
    computed.nodes.forEach((node) => {
      positions[node.id] = { x: Math.round(node.x), y: Math.round(node.y) };
      const style = TYPES[node.type] || TYPES.concept;
      const group = element('g', {
        class: 'graph-node-group', transform: `translate(${node.x.toFixed(1)},${node.y.toFixed(1)})`,
        tabindex: '0', role: 'button',
        'aria-label': `${node.label}（${style.label}）`,
      });
      const circle = element('circle', { r: node.fixed ? 11 : 9, class: 'graph-node-dot' });
      circle.setAttribute('fill', style.color);
      const text = element('text', { class: 'graph-node-text', 'text-anchor': 'middle', y: 24 });
      text.textContent = node.label.length > 14 ? node.label.slice(0, 13) + '…' : node.label;
      const typeText = element('text', { class: 'graph-node-type', 'text-anchor': 'middle', y: 36 });
      typeText.textContent = style.label;
      group.appendChild(circle);
      group.appendChild(text);
      group.appendChild(typeText);

      group.addEventListener('click', (event) => {
        event.stopPropagation();
        if (settings.onSelect) settings.onSelect(node.id);
      });
      group.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          if (settings.onSelect) settings.onSelect(node.id);
        }
      });

      // Dragging: the reader arranges the graph, and it stays arranged.
      let dragging = false;
      let moved = false;
      let start = null;
      group.addEventListener('pointerdown', (event) => {
        dragging = true;
        moved = false;
        start = { x: event.clientX, y: event.clientY, nx: node.x, ny: node.y };
        group.setPointerCapture(event.pointerId);
      });
      group.addEventListener('pointermove', (event) => {
        if (!dragging) return;
        const dx = event.clientX - start.x;
        const dy = event.clientY - start.y;
        if (Math.abs(dx) > 3 || Math.abs(dy) > 3) moved = true;
        node.x = start.nx + dx;
        node.y = start.ny + dy;
        positions[node.id] = { x: Math.round(node.x), y: Math.round(node.y) };
        group.setAttribute('transform', `translate(${node.x.toFixed(1)},${node.y.toFixed(1)})`);
      });
      group.addEventListener('pointerup', (event) => {
        if (!dragging) return;
        dragging = false;
        try { group.releasePointerCapture(event.pointerId); } catch (e) { /* already released */ }
        if (moved && settings.onMove) settings.onMove(node.id, positions[node.id]);
      });

      nodeLayer.appendChild(group);
    });

    host.appendChild(svg);
    return { positions };
  }

  global.BridgeGraph = { TYPES, EDGES, layout, draw, esc };
}(window));
