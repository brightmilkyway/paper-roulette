// The layout of the exploration graph.
//
// The graph is drawn by a small force simulation, and the picture cannot
// be checked by looking at it here — so the layout is checked as numbers:
// the nodes are inside the canvas, they are not piled on top of each
// other, the edges are long enough to see, and a node the reader has
// arranged stays where they put it.
//
// The module is loaded the way the browser loads it.
const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');

const SOURCE = fs.readFileSync(
  path.join(__dirname, '..', 'paper_roulette', 'static', 'bridge-graph.js'), 'utf8');

function loadGraph() {
  const sandbox = { window: {} };
  // eslint-disable-next-line no-new-func
  new Function('window', SOURCE)(sandbox.window);
  return sandbox.window.BridgeGraph;
}

const NODES = [
  { id: 'n1', label: '叙事视角', type: 'concept' },
  { id: 'n2', label: '认知诗学', type: 'theory' },
  { id: 'n3', label: '作者身份判断', type: 'question' },
  { id: 'n4', label: '归因测试', type: 'method' },
];
const EDGES = [
  { from: 'n1', to: 'n2', type: 'supports' },
  { from: 'n1', to: 'n3', type: 'transfers' },
  { from: 'n4', to: 'n3', type: 'supports' },
  { from: 'n2', to: 'n4', type: 'contains' },
];

test.describe('探索图谱的布局', () => {
  test('节点都在画布里', () => {
    const graph = loadGraph();
    const result = graph.layout(NODES, EDGES, { width: 640, height: 420 });
    expect(result.nodes).toHaveLength(4);
    for (const node of result.nodes) {
      expect(node.x).toBeGreaterThanOrEqual(0);
      expect(node.x).toBeLessThanOrEqual(640);
      expect(node.y).toBeGreaterThanOrEqual(0);
      expect(node.y).toBeLessThanOrEqual(420);
    }
  });

  test('节点没有挤在一起', () => {
    const graph = loadGraph();
    const result = graph.layout(NODES, EDGES, { width: 640, height: 420 });
    let closest = Infinity;
    for (let i = 0; i < result.nodes.length; i += 1) {
      for (let j = i + 1; j < result.nodes.length; j += 1) {
        const a = result.nodes[i];
        const b = result.nodes[j];
        closest = Math.min(closest, Math.hypot(a.x - b.x, a.y - b.y));
      }
    }
    // Two nodes on top of each other cannot be told apart.
    expect(closest).toBeGreaterThan(30);
  });

  test('边不是零长', () => {
    const graph = loadGraph();
    const result = graph.layout(NODES, EDGES, { width: 640, height: 420 });
    expect(result.links).toHaveLength(4);
    for (const link of result.links) {
      const distance = Math.hypot(link.from.x - link.to.x, link.from.y - link.to.y);
      expect(distance).toBeGreaterThan(20);
    }
  });

  test('读者安排过的节点不会被移动', () => {
    const graph = loadGraph();
    const placed = NODES.map(node => Object.assign({}, node, { x: 120, y: 90 }));
    const result = graph.layout(placed, EDGES, { width: 640, height: 420 });
    expect(result.nodes.filter(node => node.fixed)).toHaveLength(4);
    for (const node of result.nodes) {
      expect(node.x).toBe(120);
      expect(node.y).toBe(90);
    }
  });

  test('只有一个节点有位置时，其余的被安排开', () => {
    const graph = loadGraph();
    // All the nodes are there; one of them has a position.
    const placed = NODES.map((node, index) =>
      (index === 0 ? Object.assign({}, node, { x: 120, y: 90 }) : node));
    const result = graph.layout(placed, EDGES, { width: 640, height: 420 });
    expect(result.nodes).toHaveLength(4);
    expect(result.nodes.filter(node => node.fixed)).toHaveLength(1);
    const others = result.nodes.filter(node => !node.fixed);
    const spread = new Set(others.map(node => `${Math.round(node.x / 20)},${Math.round(node.y / 20)}`));
    expect(spread.size).toBeGreaterThan(1);
  });

  test('七种节点类型与八种关系类型都有名字', () => {
    const graph = loadGraph();
    expect(Object.keys(graph.TYPES)).toHaveLength(7);
    expect(Object.keys(graph.EDGES)).toHaveLength(8);
    for (const [key, style] of Object.entries(graph.TYPES)) {
      expect(style.label, key).toBeTruthy();
    }
    for (const [key, style] of Object.entries(graph.EDGES)) {
      expect(style.label, key).toBeTruthy();
    }
  });
});
