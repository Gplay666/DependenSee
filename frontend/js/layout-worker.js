/*
 * DependenSee — раскладка графа в Web Worker.
 *
 * d3-force считает позиции узлов, не блокируя интерфейс. Результат
 * отправляется на основную страницу порциями в виде Float32Array.
 */
'use strict';

importScripts('../vendor/d3-force/d3-force.min.js');

let currentRun = 0;
let activeRun = null;

function postPositions(type, runId, nodes, extra) {
  const positions = new Float32Array(nodes.length * 2);
  for (let i = 0; i < nodes.length; i += 1) {
    positions[i * 2] = nodes[i].x;
    positions[i * 2 + 1] = nodes[i].y;
  }
  self.postMessage({ type, runId, positions, ...extra }, [positions.buffer]);
}

function startLayout(message) {
  const {
    runId,
    nodes,
    links,
    physics,
    maxTicks,
    alphaDecay,
    minAlpha,
    interactive = false,
    pinnedIndex = -1,
    alpha = 1,
    alphaTarget = 0
  } = message;
  currentRun = runId;

  const simNodes = nodes.map((node, index) => ({
    index,
    x: node.x,
    y: node.y,
    r: node.r
  }));

  if (Number.isInteger(pinnedIndex) && simNodes[pinnedIndex]) {
    simNodes[pinnedIndex].fx = simNodes[pinnedIndex].x;
    simNodes[pinnedIndex].fy = simNodes[pinnedIndex].y;
  }

  const simLinks = links.map(([source, target]) => ({ source, target }));
  const linkDistanceBase = 130 - (physics.attraction / 100) * 80;
  const distanceMax = nodes.length > 800 ? 420 : 620;

  const simulation = d3.forceSimulation(simNodes)
    .force('link', d3.forceLink(simLinks)
      .id((node) => node.index)
      .distance((link) => linkDistanceBase + link.source.r + link.target.r))
    .force('charge', d3.forceManyBody()
      .strength(-Math.abs(physics.repulsion))
      .distanceMax(distanceMax))
    .force('center', d3.forceCenter(0, 0))
    .force('x', d3.forceX(0).strength(physics.gravity))
    .force('y', d3.forceY(0).strength(physics.gravity))
    .force('collide', d3.forceCollide()
      .radius((node) => node.r * 1.15 + 1)
      .strength(0.6)
      .iterations(1))
    .velocityDecay(0.35)
    .alpha(alpha)
    .alphaTarget(alphaTarget)
    .alphaDecay(alphaDecay)
    .stop();

  activeRun = { runId, simulation, simNodes };
  let ticks = 0;

  function chunk() {
    if (currentRun !== runId) return;

    for (let i = 0; i < (interactive ? 1 : 4); i += 1) {
      simulation.tick();
      ticks += 1;
      if (!interactive && (simulation.alpha() <= minAlpha || ticks >= maxTicks)) break;
    }

    postPositions('tick', runId, simNodes, {
      ticks,
      maxTicks,
      alpha: simulation.alpha()
    });

    if (interactive) {
      setTimeout(chunk, 16);
      return;
    }

    if (simulation.alpha() > minAlpha && ticks < maxTicks) {
      setTimeout(chunk, 0);
    } else {
      activeRun = null;
      postPositions('done', runId, simNodes, {
        ticks,
        maxTicks,
        alpha: simulation.alpha()
      });
    }
  }

  chunk();
}

function pinNode(message) {
  if (!activeRun || activeRun.runId !== message.runId) return;

  const node = activeRun.simNodes[message.index];
  if (!node || !Number.isFinite(message.x) || !Number.isFinite(message.y)) return;

  node.x = node.fx = message.x;
  node.y = node.fy = message.y;
  node.vx = 0;
  node.vy = 0;
  activeRun.simulation.alpha(Math.max(activeRun.simulation.alpha(), 0.3));
}

self.onmessage = (event) => {
  const message = event.data || {};
  if (message.type === 'cancel') {
    currentRun = 0;
    activeRun = null;
    return;
  }
  if (message.type === 'pin') {
    pinNode(message);
    return;
  }
  if (message.type === 'layout') startLayout(message);
};
