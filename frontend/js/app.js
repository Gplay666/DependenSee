/*
 * DependenSee — фронтенд визуализации графа зависимостей пакетов.
 *
 * Граф рисуется Sigma.js 4 (WebGL) поверх graphology, раскладка считается
 * d3-force в Web Worker. Подписи и кольца подсветки — на отдельном 2D-canvas,
 * потому что встроенный рендер подписей Sigma ломает дефисы в именах пакетов.
 */
(() => {
  'use strict';

  // ---------------------------------------------------------------------------
  // Конфигурация
  // ---------------------------------------------------------------------------

  const CONFIG = {
    // Бэкенд DependenSee (FastAPI). Если API недоступно, показывается
    // встроенный демо-набор. При отдельном запуске фронта можно переопределить
    // через window.DEPENDENSE_CONFIG = { apiUrl: 'http://localhost:8000/api/graph' }.
    apiUrl: (window.DEPENDENSE_CONFIG && window.DEPENDENSE_CONFIG.apiUrl) || '/api/graph',
    apiTimeoutMs: 2500,
    physics: {
      repulsion: 170, // сила отталкивания (charge), по модулю
      attraction: 72, // 0–100: чем больше, тем короче связи и сильнее притяжение
      gravity: 0.03   // тяга узлов к центру
    },
    layout: {
      initialTicks: 220,
      reheatTicks: 160,
      minAlpha: 0.004,
      alphaDecay: 0.04,
      reheatAlphaDecay: 0.045
    },
    nodeRadius: {
      min: 5.5,
      max: 22,
      sqrtScale: 0.55,
      degreeScale: 1.3
    },
    typeOrder: ['manual', 'dependency', 'orphan', 'system']
  };

  const LARGE_GRAPH_NODES = 800;
  const LARGE_GRAPH_PIXEL_RATIO = 1;
  const LABEL_FONT = '"Roboto", "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif';
  const LABEL_SIZE = 11;
  const LABEL_HEIGHT = 14;
  const MAX_LABELS = 90;
  const MAX_FORCED_LABELS = 50;
  const TAU = Math.PI * 2;

  // Цвета ролей Material 3 читаются из CSS-переменных темы (light/dark)
  // и синхронизируются с WebGL-рендером Sigma при переключении темы.
  const palette = {
    edge: 'rgba(121, 116, 126, 0.38)',
    edgeOutgoing: '#6750a4',
    edgeIncoming: '#7d5260',
    edgeDim: 'rgba(121, 116, 126, 0.08)',
    label: '#1d1b20',
    labelMuted: '#49454f',
    labelStrong: '#6750a4',
    labelHalo: 'rgba(254, 247, 255, 0.92)',
    ringSelected: '#1d1b20',
    ringHover: '#6750a4'
  };

  const TYPE_GLOW_VARS = {
    manual: '--type-manual-glow',
    dependency: '--type-dependency-glow',
    orphan: '--type-orphan-glow',
    system: '--type-system-glow'
  };

  const TYPE_META = {
    manual: {
      label: 'Установлен вручную',
      filterLabel: 'Вручную',
      color: '#6750a4',
      light: '#eaddff',
      glow: 'rgba(103, 80, 164, 0.18)'
    },
    dependency: {
      label: 'Зависимость',
      filterLabel: 'Зависимости',
      color: '#006b47',
      light: '#004f34',
      glow: 'rgba(0, 107, 71, 0.16)'
    },
    orphan: {
      label: 'Кандидат в сироты',
      filterLabel: 'Сироты',
      color: '#9c4600',
      light: '#763400',
      glow: 'rgba(156, 70, 0, 0.16)'
    },
    system: {
      label: 'Системный пакет',
      filterLabel: 'Системные',
      color: '#0061a4',
      light: '#00458c',
      glow: 'rgba(0, 97, 164, 0.16)'
    }
  };

  function cssVar(styles, name, fallback) {
    const value = styles.getPropertyValue(name);
    return value && value.trim() ? value.trim() : fallback;
  }

  function refreshPalette() {
    const styles = getComputedStyle(document.documentElement);

    for (const type of CONFIG.typeOrder) {
      const meta = TYPE_META[type];
      meta.color = cssVar(styles, `--type-${type}`, meta.color);
      meta.light = cssVar(styles, `--type-${type}-boost`, meta.light);
      meta.glow = cssVar(styles, TYPE_GLOW_VARS[type], meta.glow);
    }

    palette.edge = cssVar(styles, '--graph-edge', palette.edge);
    palette.edgeOutgoing = cssVar(styles, '--graph-edge-outgoing', palette.edgeOutgoing);
    palette.edgeIncoming = cssVar(styles, '--graph-edge-incoming', palette.edgeIncoming);
    palette.edgeDim = cssVar(styles, '--graph-edge-dim', palette.edgeDim);
    palette.label = cssVar(styles, '--graph-label', palette.label);
    palette.labelMuted = cssVar(styles, '--graph-label-muted', palette.labelMuted);
    palette.labelStrong = cssVar(styles, '--graph-label-strong', palette.labelStrong);
    palette.labelHalo = cssVar(styles, '--graph-label-halo', palette.labelHalo);
    palette.ringSelected = cssVar(styles, '--graph-ring-selected', palette.ringSelected);
    palette.ringHover = cssVar(styles, '--graph-ring-hover', palette.ringHover);
  }

  const DEFAULT_PHYSICS = { ...CONFIG.physics };

  // ---------------------------------------------------------------------------
  // Состояние
  // ---------------------------------------------------------------------------

  const state = {
    nodes: [],
    links: [],
    nodeById: new Map(),
    outgoing: new Map(),
    incoming: new Map(),
    meta: null,
    dataSource: 'demo',
    fallbackReason: null,

    hiddenTypes: new Set(),
    searchQuery: '',
    searchMatches: new Set(),

    hoveredNode: null,
    selectedNode: null,
    highlightNodeIds: new Set(),
    highlightEdgeKeys: new Set(),

    physics: { ...DEFAULT_PHYSICS },
    sizeMode: 'size',

    isLargeGraph: false,
    layoutRunning: false
  };

  // ---------------------------------------------------------------------------
  // DOM
  // ---------------------------------------------------------------------------

  const $ = (id) => document.getElementById(id);

  const dom = {
    graph: $('graph'),
    labels: $('labels'),
    loading: $('loading'),
    loadingText: $('loading-text'),
    toast: $('toast'),
    stats: $('stats'),
    searchInput: $('search-input'),
    searchClear: $('search-clear'),
    typeFilters: $('type-filters'),
    visibleCount: $('visible-count'),
    sizeModes: $('size-modes'),
    sizeModeHint: $('size-mode-hint'),
    repulsion: $('repulsion'),
    repulsionValue: $('repulsion-value'),
    attraction: $('attraction'),
    attractionValue: $('attraction-value'),
    gravity: $('gravity'),
    gravityValue: $('gravity-value'),
    resetPhysics: $('reset-physics'),
    zoomIn: $('zoom-in'),
    zoomOut: $('zoom-out'),
    zoomFit: $('zoom-fit'),
    infoPanel: $('info-panel'),
    infoClose: $('info-close'),
    infoTypeBadge: $('info-type-badge'),
    infoTitle: $('info-title'),
    infoDesc: $('info-desc'),
    infoSize: $('info-size'),
    infoDeps: $('info-deps'),
    infoReverse: $('info-reverse'),
    infoDepsTitle: $('info-deps-title'),
    infoDepsList: $('info-deps-list'),
    infoReverseTitle: $('info-reverse-title'),
    infoReverseList: $('info-reverse-list'),
    themeToggle: $('theme-toggle'),
    themeColor: $('theme-color'),
    sidePanel: $('side-panel'),
    panelToggle: $('panel-toggle'),
    panelClose: $('panel-close'),
    scrim: $('scrim')
  };

  const labelCtx = dom.labels.getContext('2d');

  let graph = null;
  let sigma = null;
  let layoutWorker = null;
  let layoutRunId = 0;
  let layoutDebounce = null;
  let initialLayoutComplete = false;
  let pendingPositions = null;
  let positionFrame = null;
  let labelFrame = null;
  let toastTimer = null;
  let workerFailed = false;
  let dragging = null;
  let autoRescaleFrozen = false;
  const labelWidthCache = new Map();

  // ---------------------------------------------------------------------------
  // Утилиты
  // ---------------------------------------------------------------------------

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function nodeRadiusFor(sizeMb, degree, mode) {
    const config = CONFIG.nodeRadius;
    if (mode === 'degree') {
      return clamp(
        config.min + Math.sqrt(Math.max(0, degree)) * config.degreeScale,
        config.min,
        config.max
      );
    }
    return clamp(
      config.min + Math.sqrt(Math.max(0, sizeMb)) * config.sqrtScale,
      config.min,
      config.max
    );
  }

  function pluralRu(n, forms) {
    const abs = Math.abs(n);
    const n10 = abs % 10;
    const n100 = abs % 100;
    if (n10 === 1 && n100 !== 11) return forms[0];
    if (n10 >= 2 && n10 <= 4 && (n100 < 12 || n100 > 14)) return forms[1];
    return forms[2];
  }

  function formatSize(sizeMb) {
    if (!Number.isFinite(sizeMb) || sizeMb <= 0) return '—';
    const rounded = sizeMb >= 100 ? Math.round(sizeMb) : Math.round(sizeMb * 10) / 10;
    return `${rounded.toLocaleString('ru-RU')} МБ`;
  }

  function showToast(message, duration = 2600) {
    dom.toast.textContent = message;
    dom.toast.classList.add('is-visible');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      dom.toast.classList.remove('is-visible');
    }, duration);
  }

  function setHiddenLoading(hidden) {
    dom.loading.classList.toggle('is-hidden', hidden);
  }

  function setLoadingText(text) {
    if (dom.loadingText) dom.loadingText.textContent = text;
  }

  // ---------------------------------------------------------------------------
  // Загрузка и нормализация данных
  // ---------------------------------------------------------------------------

  function normalizeRawData(raw) {
    const rawNodes = Array.isArray(raw && raw.nodes) ? raw.nodes : [];
    const rawLinks = Array.isArray(raw && raw.links) ? raw.links : [];

    const seen = new Set();
    const nodes = [];

    for (const item of rawNodes) {
      if (!item || item.id === undefined || item.id === null) continue;
      const id = String(item.id);
      if (seen.has(id)) continue;
      seen.add(id);

      const rawType = item.type === undefined || item.type === null ? 'dependency' : String(item.type);
      const type = TYPE_META[rawType] ? rawType : 'dependency';
      const size = Number(item.size_mb);
      const sizeMb = Number.isFinite(size) && size >= 0 ? size : 0;

      nodes.push({
        id,
        label: String(item.label !== undefined ? item.label : (item.name !== undefined ? item.name : id)),
        type,
        size_mb: sizeMb,
        description: typeof item.description === 'string' ? item.description : '',
        r: nodeRadiusFor(sizeMb, 0, 'size'),
        degree: 0,
        labelPriority: false,
        x: 0,
        y: 0
      });
    }

    const nodeById = new Map(nodes.map((node) => [node.id, node]));

    const links = [];
    const seenLinks = new Set();

    for (const item of rawLinks) {
      if (!item) continue;
      const rawSource = typeof item.source === 'object' && item.source !== null ? item.source.id : item.source;
      const rawTarget = typeof item.target === 'object' && item.target !== null ? item.target.id : item.target;
      if (rawSource === undefined || rawSource === null || rawTarget === undefined || rawTarget === null) continue;

      const source = String(rawSource);
      const target = String(rawTarget);
      if (source === target) continue;
      if (!nodeById.has(source) || !nodeById.has(target)) continue;

      const key = `${source}\u0000${target}`;
      if (seenLinks.has(key)) continue;
      seenLinks.add(key);

      links.push({
        source,
        target,
        _sourceId: source,
        _targetId: target,
        _key: key
      });
    }

    const outgoing = new Map(nodes.map((node) => [node.id, new Set()]));
    const incoming = new Map(nodes.map((node) => [node.id, new Set()]));

    for (const link of links) {
      outgoing.get(link._sourceId).add(link._targetId);
      incoming.get(link._targetId).add(link._sourceId);
      nodeById.get(link._sourceId).degree += 1;
      nodeById.get(link._targetId).degree += 1;
    }

    for (const node of nodes) {
      node.labelPriority = node.type !== 'dependency' || node.degree >= 7;
      node.r = nodeRadiusFor(node.size_mb, node.degree, 'size');
    }

    return {
      nodes,
      links,
      nodeById,
      outgoing,
      incoming,
      meta: raw && typeof raw.meta === 'object' ? raw.meta : null
    };
  }

  async function loadGraphData() {
    const mock = window.DEPENDENSE_MOCK_DATA;

    if (window.location.protocol === 'file:') {
      if (!mock) throw new Error('Не найден js/mock-data.js с демо-данными');
      return { ...normalizeRawData(mock), source: 'demo', fallbackReason: 'file://' };
    }

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), CONFIG.apiTimeoutMs);

    try {
      const response = await fetch(CONFIG.apiUrl, {
        headers: { Accept: 'application/json' },
        signal: controller.signal
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (!data || !Array.isArray(data.nodes) || data.nodes.length === 0) {
        throw new Error('API вернуло пустой или некорректный граф');
      }
      return { ...normalizeRawData(data), source: 'api', fallbackReason: null };
    } catch (error) {
      const reason = error && error.name === 'AbortError' ? 'таймаут' : (error && error.message) || 'ошибка сети';
      console.info(`[DependenSee] API ${CONFIG.apiUrl} недоступно (${reason}). Показан демо-набор.`);
      if (!mock) throw error;
      return { ...normalizeRawData(mock), source: 'demo', fallbackReason: reason };
    } finally {
      clearTimeout(timeoutId);
    }
  }

  // ---------------------------------------------------------------------------
  // Начальные позиции и graphology
  // ---------------------------------------------------------------------------

  function assignInitialPositions() {
    for (let i = 0; i < state.nodes.length; i += 1) {
      const angle = i * 2.399963229728653;
      const radius = Math.sqrt(0.5 + i) * 10;
      state.nodes[i].x = Math.cos(angle) * radius;
      state.nodes[i].y = Math.sin(angle) * radius;
    }
  }

  function nodeSizeScale() {
    if (state.isLargeGraph) return 1.3;
    return state.nodes.length > 200 ? 0.8 : 0.45;
  }

  function buildGraph() {
    const GraphCtor = window.graphology && window.graphology.Graph;
    if (typeof GraphCtor !== 'function') {
      throw new Error('Библиотека graphology не загружена (vendor/graphology/graphology.umd.min.js)');
    }

    const g = new GraphCtor({ type: 'directed', multi: false });
    const sizeScale = nodeSizeScale();

    for (const node of state.nodes) {
      const meta = TYPE_META[node.type] || TYPE_META.dependency;
      const size = node.r * sizeScale;
      g.addNode(node.id, {
        x: node.x,
        y: node.y,
        nodeType: node.type,
        size,
        boostSize: size + 2.2,
        selectedSize: size + 4,
        color: meta.color,
        boostColor: meta.light,
        selectedColor: meta.light,
        label: node.label,
        visibility: state.hiddenTypes.has(node.type) ? 'hidden' : 'visible'
      });
    }

    for (const link of state.links) {
      g.addEdgeWithKey(link._key, link._sourceId, link._targetId, {
        size: 1,
        boostSize: 1.8,
        color: palette.edge,
        dimColor: palette.edgeDim,
        outgoingColor: palette.edgeOutgoing,
        incomingColor: palette.edgeIncoming
      });
    }

    return g;
  }

  // ---------------------------------------------------------------------------
  // Sigma
  // ---------------------------------------------------------------------------

  function limitPixelRatio() {
    if (!state.isLargeGraph) return;

    const native = window.devicePixelRatio || 1;
    if (native <= LARGE_GRAPH_PIXEL_RATIO) return;

    try {
      Object.defineProperty(window, 'devicePixelRatio', {
        configurable: true,
        get: () => LARGE_GRAPH_PIXEL_RATIO
      });
    } catch (error) {
      console.warn('[DependenSee] Не удалось ограничить devicePixelRatio:', error);
    }
  }

  function initSigma() {
    const SigmaCtor = window.Sigma;
    if (typeof SigmaCtor !== 'function') {
      throw new Error('Библиотека Sigma не загружена (vendor/sigma/sigma.min.js)');
    }

    sigma = new SigmaCtor(graph, dom.graph, {
      settings: {
        renderLabels: false,
        renderEdgeLabels: false,
        enableNodeDrag: true,
        minCameraRatio: 0.08,
        maxCameraRatio: 6
      },
      styles: {
        nodes: [
          {
            x: { attribute: 'x' },
            y: { attribute: 'y' },
            size: { attribute: 'size' },
            color: { attribute: 'color' },
            visibility: { attribute: 'visibility' },
            opacity: 1
          },
          { whenState: 'isDimmed', then: { opacity: 0.13 } },
          {
            whenState: 'isBoosted',
            then: {
              size: { attribute: 'boostSize' },
              color: { attribute: 'boostColor' }
            }
          },
          {
            whenState: 'isSelected',
            then: {
              size: { attribute: 'selectedSize' },
              color: { attribute: 'selectedColor' }
            }
          }
        ],
        edges: [
          {
            size: { attribute: 'size' },
            color: { attribute: 'color' },
            opacity: 1,
            head: 'arrow'
          },
          { whenState: 'isDimmed', then: { color: { attribute: 'dimColor' }, opacity: 0.5 } },
          {
            whenState: 'isOutgoing',
            then: {
              size: { attribute: 'boostSize' },
              color: { attribute: 'outgoingColor' }
            }
          },
          {
            whenState: 'isIncoming',
            then: {
              size: { attribute: 'boostSize' },
              color: { attribute: 'incomingColor' }
            }
          }
        ]
      }
    });

    sigma.on('enterNode', ({ node }) => handleNodeHover(node));
    sigma.on('leaveNode', () => handleNodeHover(null));
    sigma.on('clickNode', ({ node }) => {
      const item = state.nodeById.get(node);
      if (item) focusNode(item);
    });
    sigma.on('clickStage', () => selectNode(null));
    sigma.on('nodeDragStart', ({ node }) => {
      const index = state.nodes.findIndex((item) => item.id === node);
      if (index < 0 || !graph.hasNode(node)) return;
      const attrs = graph.getNodeAttributes(node);
      state.nodes[index].x = attrs.x;
      state.nodes[index].y = attrs.y;
      dragging = { id: node, index };
      freezeAutoRescale();
      stopLayout();
      startLayout(false, {
        mode: 'drag',
        pinnedIndex: index,
        alpha: 0.5,
        alphaTarget: 0.3
      });
    });
    sigma.on('nodeDrag', ({ node }) => {
      if (!dragging || dragging.id !== node || !graph.hasNode(node)) return;
      const attrs = graph.getNodeAttributes(node);
      state.nodes[dragging.index].x = attrs.x;
      state.nodes[dragging.index].y = attrs.y;
      if (layoutWorker && state.layoutRunning) {
        layoutWorker.postMessage({
          type: 'pin',
          runId: layoutRunId,
          index: dragging.index,
          x: attrs.x,
          y: attrs.y
        });
      }
    });
    sigma.on('nodeDragEnd', ({ node }) => {
      const dragged = dragging;
      dragging = null;
      const item = state.nodeById.get(node);
      if (!item || !graph.hasNode(node)) return;
      const attrs = graph.getNodeAttributes(node);
      item.x = attrs.x;
      item.y = attrs.y;
      if (dragged && dragged.id === node) {
        startLayout(true, {
          pinnedIndex: dragged.index,
          alpha: 0.55
        });
      }
    });
    sigma.on('afterRender', scheduleLabels);

    fitGraph(0);
  }

  function fitGraph(duration = 550) {
    if (!sigma) return;
    sigma.getCamera().animate({ x: 0.5, y: 0.5, ratio: 1.05 }, { duration });
  }

  function zoomBy(factor, duration = 220) {
    if (!sigma) return;
    const camera = sigma.getCamera();
    camera.animate({ ratio: camera.getState().ratio / factor }, { duration });
  }

  // ---------------------------------------------------------------------------
  // Видимость, фильтры, поиск
  // ---------------------------------------------------------------------------

  function isNodeVisible(id) {
    const node = state.nodeById.get(id);
    return Boolean(node) && !state.hiddenTypes.has(node.type);
  }

  function countVisible() {
    let nodes = 0;
    for (const node of state.nodes) {
      if (!state.hiddenTypes.has(node.type)) nodes += 1;
    }

    let links = 0;
    for (const link of state.links) {
      if (!state.hiddenTypes.has(state.nodeById.get(link._sourceId).type) &&
          !state.hiddenTypes.has(state.nodeById.get(link._targetId).type)) {
        links += 1;
      }
    }

    return { nodes, links };
  }

  function applyVisibility() {
    if (!graph) return;
    graph.updateEachNodeAttributes((id, attrs) => {
      const node = state.nodeById.get(id);
      const visibility = node && state.hiddenTypes.has(node.type) ? 'hidden' : 'visible';
      if (attrs.visibility === visibility) return attrs;
      return { ...attrs, visibility };
    }, { attributes: ['visibility'] });
    sigma.refresh();
  }

  function recomputeSearchMatches() {
    state.searchMatches = new Set();
    if (!state.searchQuery) return;
    for (const node of state.nodes) {
      if (state.hiddenTypes.has(node.type)) continue;
      if (
        node.label.toLowerCase().includes(state.searchQuery) ||
        node.id.toLowerCase().includes(state.searchQuery)
      ) {
        state.searchMatches.add(node.id);
      }
    }
  }

  function applySearch(rawValue) {
    state.searchQuery = String(rawValue || '').trim().toLowerCase();
    recomputeSearchMatches();
    dom.searchClear.hidden = state.searchQuery.length === 0;
    updateVisualState();
    scheduleLabels();
  }

  function clearSearch() {
    dom.searchInput.value = '';
    applySearch('');
    dom.searchInput.focus();
  }

  function renderTypeFilters() {
    dom.typeFilters.textContent = '';

    for (const type of CONFIG.typeOrder) {
      const meta = TYPE_META[type];
      const count = state.nodes.reduce((acc, node) => acc + (node.type === type ? 1 : 0), 0);

      const button = document.createElement('button');
      button.type = 'button';
      button.className = `filter-chip ${type} is-active`;
      button.dataset.type = type;
      button.setAttribute('aria-pressed', 'true');
      button.title = `${meta.label}: ${count} ${pluralRu(count, ['пакет', 'пакета', 'пакетов'])}`;

      const dot = document.createElement('span');
      dot.className = 'dot';

      const label = document.createElement('span');
      label.textContent = meta.filterLabel;

      const countEl = document.createElement('span');
      countEl.className = 'count';
      countEl.textContent = String(count);

      button.append(dot, label, countEl);
      button.addEventListener('click', () => {
        const isHidden = state.hiddenTypes.has(type);
        setTypeVisible(type, isHidden);
      });

      dom.typeFilters.append(button);
    }
  }

  function updateFilterButtons() {
    const buttons = dom.typeFilters.querySelectorAll('.filter-chip');
    buttons.forEach((button) => {
      const type = button.dataset.type;
      const visible = !state.hiddenTypes.has(type);
      button.classList.toggle('is-active', visible);
      button.classList.toggle('is-off', !visible);
      button.setAttribute('aria-pressed', String(visible));
    });

    const { nodes } = countVisible();
    dom.visibleCount.textContent = `${nodes} из ${state.nodes.length}`;
  }

  function setTypeVisible(type, visible) {
    if (!TYPE_META[type]) return;

    if (visible) state.hiddenTypes.delete(type);
    else state.hiddenTypes.add(type);

    if (state.selectedNode && state.hiddenTypes.has(state.selectedNode.type)) {
      selectNode(null);
    }
    if (state.hoveredNode && state.hiddenTypes.has(state.hoveredNode.type)) {
      state.hoveredNode = null;
      state.highlightNodeIds = new Set();
      state.highlightEdgeKeys = new Set();
    }

    recomputeSearchMatches();
    applyVisibility();
    updateStats();
    updateVisualState();
    scheduleLabels();
  }

  // ---------------------------------------------------------------------------
  // Подсветка при наведении
  // ---------------------------------------------------------------------------

  function rebuildHoverHighlight() {
    state.highlightNodeIds = new Set();
    state.highlightEdgeKeys = new Set();

    const hovered = state.hoveredNode;
    if (!hovered) return;

    state.highlightNodeIds.add(hovered.id);

    graph.forEachNeighbor(hovered.id, (neighbor) => {
      if (isNodeVisible(neighbor)) state.highlightNodeIds.add(neighbor);
    });

    graph.forEachEdge(hovered.id, (edge, attrs, source, target) => {
      if (isNodeVisible(source) && isNodeVisible(target)) {
        state.highlightEdgeKeys.add(edge);
      }
    });
  }

  function handleNodeHover(nodeKey) {
    const next = nodeKey && isNodeVisible(nodeKey) ? state.nodeById.get(nodeKey) : null;
    const previousId = state.hoveredNode ? state.hoveredNode.id : null;
    const nextId = next ? next.id : null;
    if (nextId === previousId) return;

    state.hoveredNode = next;
    rebuildHoverHighlight();
    updateVisualState();
    scheduleLabels();
  }

  function updateVisualState() {
    if (!sigma || !graph) return;

    const hoveredId = state.hoveredNode ? state.hoveredNode.id : null;
    const selectedId = state.selectedNode ? state.selectedNode.id : null;
    const searchActive = Boolean(state.searchQuery);

    const nodeGroups = new Map();
    graph.forEachNode((id, attrs) => {
      if (attrs.visibility === 'hidden') return;

      const isSelected = id === selectedId;
      const hoverMatch = !hoveredId || state.highlightNodeIds.has(id);
      const searchMatch = !searchActive || state.searchMatches.has(id);
      const isDimmed = !isSelected && (!hoverMatch || !searchMatch);
      const isBoosted = Boolean(hoveredId) && state.highlightNodeIds.has(id) && !isSelected;
      const flags = { isDimmed, isBoosted, isSelected };
      const key = `${isDimmed ? 1 : 0}${isBoosted ? 1 : 0}${isSelected ? 1 : 0}`;

      if (!nodeGroups.has(key)) nodeGroups.set(key, { flags, ids: [] });
      nodeGroups.get(key).ids.push(id);
    });

    for (const { flags, ids } of nodeGroups.values()) {
      sigma.setNodesState(ids, flags);
    }

    const edgeGroups = new Map();
    graph.forEachEdge((edge, attrs, source, target) => {
      if (!isNodeVisible(source) || !isNodeVisible(target)) return;

      const isHoverEdge = Boolean(hoveredId) && state.highlightEdgeKeys.has(edge);
      const isOutgoing = isHoverEdge && source === hoveredId;
      const isIncoming = isHoverEdge && target === hoveredId;
      const searchMatch = !searchActive ||
        (state.searchMatches.has(source) && state.searchMatches.has(target));
      const isDimmed = !isHoverEdge && (Boolean(hoveredId) || (searchActive && !searchMatch));
      const flags = { isDimmed, isOutgoing, isIncoming };
      const key = `${isDimmed ? 1 : 0}${isOutgoing ? 1 : 0}${isIncoming ? 1 : 0}`;

      if (!edgeGroups.has(key)) edgeGroups.set(key, { flags, ids: [] });
      edgeGroups.get(key).ids.push(edge);
    });

    for (const { flags, ids } of edgeGroups.values()) {
      sigma.setEdgesState(ids, flags);
    }
  }

  // ---------------------------------------------------------------------------
  // Режим размера узлов: размер пакета или число связей
  // ---------------------------------------------------------------------------

  function updateSizeModeUI() {
    if (!dom.sizeModes) return;
    for (const button of dom.sizeModes.querySelectorAll('.segment')) {
      const active = button.dataset.mode === state.sizeMode;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-pressed', String(active));
    }
    if (dom.sizeModeHint) {
      dom.sizeModeHint.textContent = state.sizeMode === 'degree'
        ? 'Размер узла — число связей.'
        : 'Размер узла — размер пакета.';
    }
  }

  function setSizeMode(mode) {
    const next = mode === 'degree' ? 'degree' : 'size';
    state.sizeMode = next;

    for (const node of state.nodes) {
      node.r = nodeRadiusFor(node.size_mb, node.degree, next);
    }
    updateSizeModeUI();

    if (!graph) return;

    const sizeScale = nodeSizeScale();
    graph.updateEachNodeAttributes((id, attrs) => {
      const node = state.nodeById.get(id);
      if (!node) return attrs;
      const size = node.r * sizeScale;
      return { ...attrs, size, boostSize: size + 2.2, selectedSize: size + 4 };
    }, { attributes: ['size', 'boostSize', 'selectedSize'] });

    if (sigma) {
      sigma.refresh();
      scheduleLabels();
    }
    if (initialLayoutComplete) scheduleLayoutReheat();
  }

  // ---------------------------------------------------------------------------
  // Выбор узла и карточка пакета
  // ---------------------------------------------------------------------------

  function selectNode(node) {
    state.selectedNode = node || null;

    if (!node) {
      dom.infoPanel.classList.remove('is-open');
      dom.infoPanel.setAttribute('aria-hidden', 'true');
      updateVisualState();
      scheduleLabels();
      return;
    }

    renderInfoPanel(node);
    updateVisualState();
    scheduleLabels();
  }

  function focusNode(node) {
    if (!node || !sigma || !graph.hasNode(node.id)) return;

    if (state.hiddenTypes.has(node.type)) {
      setTypeVisible(node.type, true);
      showToast(`Тип «${TYPE_META[node.type].label}» снова включён`);
    }

    stopLayout();
    selectNode(node);

    const attrs = graph.getNodeAttributes(node.id);
    node.x = attrs.x;
    node.y = attrs.y;

    const camera = sigma.getCamera();
    const framed = sigma.graphToFramedGraph({ x: attrs.x, y: attrs.y });
    const targetRatio = Math.min(camera.getState().ratio, 0.85);
    camera.animate({ x: framed.x, y: framed.y, ratio: targetRatio }, { duration: 500 });
  }

  function buildNeighborChip(nodeId) {
    const node = state.nodeById.get(nodeId);
    if (!node) return null;

    const button = document.createElement('button');
    button.type = 'button';
    button.className = `node-chip ${node.type}`;
    button.title = node.description || node.label;

    const dot = document.createElement('span');
    dot.className = 'dot';

    const label = document.createElement('span');
    label.textContent = node.label;

    button.append(dot, label);
    button.addEventListener('click', () => focusNode(node));
    return button;
  }

  function renderNeighborList(container, titleEl, baseTitle, ids, emptyText) {
    container.textContent = '';
    titleEl.textContent = `${baseTitle} · ${ids.length}`;

    if (ids.length === 0) {
      const note = document.createElement('p');
      note.className = 'empty-note';
      note.textContent = emptyText;
      container.append(note);
      return;
    }

    const sorted = [...ids].sort((a, b) => {
      const na = state.nodeById.get(a);
      const nb = state.nodeById.get(b);
      return (nb ? nb.size_mb : 0) - (na ? na.size_mb : 0);
    });

    for (const id of sorted) {
      const chip = buildNeighborChip(id);
      if (chip) container.append(chip);
    }
  }

  function renderInfoPanel(node) {
    const meta = TYPE_META[node.type] || TYPE_META.dependency;
    const outgoingIds = [...(state.outgoing.get(node.id) || [])];
    const incomingIds = [...(state.incoming.get(node.id) || [])];

    dom.infoTypeBadge.className = `badge ${node.type}`;
    dom.infoTypeBadge.textContent = meta.label;
    dom.infoTitle.textContent = node.label;
    dom.infoDesc.textContent = node.description || 'Описание пакета не указано.';
    dom.infoSize.textContent = formatSize(node.size_mb);
    dom.infoDeps.textContent = String(outgoingIds.length);
    dom.infoReverse.textContent = String(incomingIds.length);

    renderNeighborList(
      dom.infoDepsList,
      dom.infoDepsTitle,
      'Зависит от',
      outgoingIds,
      'Нет прямых зависимостей'
    );
    renderNeighborList(
      dom.infoReverseList,
      dom.infoReverseTitle,
      'От него зависят',
      incomingIds,
      'От него ничего не зависит'
    );

    dom.infoPanel.classList.add('is-open');
    dom.infoPanel.setAttribute('aria-hidden', 'false');
  }

  // ---------------------------------------------------------------------------
  // Раскладка (d3-force в Web Worker)
  // ---------------------------------------------------------------------------

  function syncPositionsFromGraph() {
    if (!graph) return;
    for (const node of state.nodes) {
      if (!graph.hasNode(node.id)) continue;
      const attrs = graph.getNodeAttributes(node.id);
      node.x = attrs.x;
      node.y = attrs.y;
    }
  }

  function ensureLayoutWorker() {
    if (layoutWorker) return true;
    if (workerFailed) return false;

    if (window.location.protocol === 'file:') {
      workerFailed = true;
      return false;
    }

    try {
      layoutWorker = new Worker('js/layout-worker.js');
      layoutWorker.onmessage = handleLayoutMessage;
      layoutWorker.onerror = (event) => {
        console.warn('[DependenSee] Worker раскладки недоступен:', event.message || event);
        workerFailed = true;
        if (layoutWorker) layoutWorker.terminate();
        layoutWorker = null;
        runFallbackLayout(!initialLayoutComplete);
      };
      return true;
    } catch (error) {
      console.warn('[DependenSee] Не удалось запустить Worker раскладки:', error);
      workerFailed = true;
      return false;
    }
  }

  function startLayout(reheat = false, options = {}) {
    if (!sigma || !graph) return;
    const mode = options.mode || 'settle';
    if (!ensureLayoutWorker()) {
      if (mode === 'drag') {
        state.layoutRunning = false;
        return;
      }
      runFallbackLayout(!reheat, reheat, options.pinnedIndex ?? -1);
      return;
    }

    syncPositionsFromGraph();
    layoutRunId += 1;
    const runId = layoutRunId;
    state.layoutRunning = true;

    const nodeIndex = new Map(state.nodes.map((node, index) => [node.id, index]));
    const nodes = state.nodes.map((node) => ({ x: node.x, y: node.y, r: node.r }));
    const links = state.links.map((link) => [
      nodeIndex.get(link._sourceId),
      nodeIndex.get(link._targetId)
    ]);

    layoutWorker.postMessage({
      type: 'layout',
      runId,
      nodes,
      links,
      physics: { ...state.physics },
      maxTicks: reheat ? CONFIG.layout.reheatTicks : CONFIG.layout.initialTicks,
      alphaDecay: reheat ? CONFIG.layout.reheatAlphaDecay : CONFIG.layout.alphaDecay,
      minAlpha: CONFIG.layout.minAlpha,
      interactive: mode === 'drag',
      pinnedIndex: options.pinnedIndex ?? -1,
      alpha: options.alpha ?? 1,
      alphaTarget: options.alphaTarget ?? 0
    });
  }

  function stopLayout() {
    layoutRunId += 1;
    state.layoutRunning = false;
    if (layoutWorker) layoutWorker.postMessage({ type: 'cancel' });
  }

  function freezeAutoRescale() {
    if (!sigma || autoRescaleFrozen) return;
    sigma.autoRescaleFrozen = true;
    sigma.setSetting('autoRescale', 'once');
    autoRescaleFrozen = true;
  }

  function releaseAutoRescale() {
    if (!sigma || !autoRescaleFrozen) return;
    autoRescaleFrozen = false;
    sigma.setSetting('autoRescale', true);
  }

  function scheduleLayoutReheat() {
    clearTimeout(layoutDebounce);
    layoutDebounce = setTimeout(() => {
      layoutDebounce = null;
      startLayout(true);
    }, 140);
  }

  function handleLayoutMessage(event) {
    const message = event.data;
    if (!message || message.runId !== layoutRunId) return;

    if (message.positions) {
      applyPositions(message.positions, message.type === 'done');
    }

    if (message.type === 'tick') {
      if (!initialLayoutComplete) {
        const progress = Math.min(99, Math.round((1 - message.alpha) * 100));
        setLoadingText(`Раскладка графа… ${progress}%`);
      }
      return;
    }

    if (message.type === 'done') {
      state.layoutRunning = false;
      finishLayout();
    }
  }

  function applyPositions(positions, immediate = false) {
    pendingPositions = positions;
    if (immediate) {
      if (positionFrame !== null) {
        cancelAnimationFrame(positionFrame);
        positionFrame = null;
      }
      flushPositions();
      return;
    }
    if (positionFrame !== null) return;
    positionFrame = requestAnimationFrame(() => {
      positionFrame = null;
      flushPositions();
    });
  }

  function flushPositions() {
    const positions = pendingPositions;
    pendingPositions = null;
    if (!positions || !graph) return;

    const pinnedIndex = dragging ? dragging.index : -1;
    for (let i = 0; i < state.nodes.length; i += 1) {
      if (i === pinnedIndex) continue;
      state.nodes[i].x = positions[i * 2];
      state.nodes[i].y = positions[i * 2 + 1];
    }

    graph.updateEachNodeAttributes((id, attrs) => {
      const node = state.nodeById.get(id);
      return { ...attrs, x: node.x, y: node.y };
    }, { attributes: ['x', 'y'] });

    scheduleLabels();
  }

  function finishLayout() {
    releaseAutoRescale();
    if (initialLayoutComplete) {
      scheduleLabels();
      return;
    }
    initialLayoutComplete = true;
    fitGraph(0);
    setHiddenLoading(true);
    scheduleLabels();
  }

  function runFallbackLayout(showLoading, reheat = false, pinnedIndex = -1) {
    if (!sigma || !graph) return;

    const d3 = window.d3;
    if (!d3 || typeof d3.forceSimulation !== 'function') {
      if (showLoading) {
        initialLayoutComplete = true;
        fitGraph(0);
        setHiddenLoading(true);
        showToast('Раскладка недоступна: не загружена d3-force');
      }
      return;
    }

    stopLayout();
    const token = layoutRunId;
    syncPositionsFromGraph();

    let ticks = 0;
    const maxTicks = reheat ? CONFIG.layout.reheatTicks : CONFIG.layout.initialTicks;
    const simNodes = state.nodes.map((node, index) => ({
      index,
      x: node.x,
      y: node.y,
      r: node.r
    }));
    if (Number.isInteger(pinnedIndex) && simNodes[pinnedIndex]) {
      simNodes[pinnedIndex].fx = simNodes[pinnedIndex].x;
      simNodes[pinnedIndex].fy = simNodes[pinnedIndex].y;
    }
    const nodeIndex = new Map(state.nodes.map((node, index) => [node.id, index]));
    const simLinks = state.links.map((link) => ({
      source: nodeIndex.get(link._sourceId),
      target: nodeIndex.get(link._targetId)
    }));
    const linkDistanceBase = 130 - (state.physics.attraction / 100) * 80;

    const simulation = d3.forceSimulation(simNodes)
      .force('link', d3.forceLink(simLinks)
        .id((node) => node.index)
        .distance((link) => linkDistanceBase + link.source.r + link.target.r))
      .force('charge', d3.forceManyBody()
        .strength(-Math.abs(state.physics.repulsion))
        .distanceMax(simNodes.length > 800 ? 420 : 620))
      .force('center', d3.forceCenter(0, 0))
      .force('x', d3.forceX(0).strength(state.physics.gravity))
      .force('y', d3.forceY(0).strength(state.physics.gravity))
      .force('collide', d3.forceCollide()
        .radius((node) => node.r * 1.15 + 1)
        .strength(0.6)
        .iterations(1))
      .velocityDecay(0.35)
      .alphaDecay(reheat ? CONFIG.layout.reheatAlphaDecay : CONFIG.layout.alphaDecay)
      .stop();

    state.layoutRunning = true;

    function step() {
      if (token !== layoutRunId) return;

      const chunk = simNodes.length > 500 ? 4 : maxTicks;
      for (let i = 0; i < chunk; i += 1) {
        simulation.tick();
        ticks += 1;
        if (simulation.alpha() <= CONFIG.layout.minAlpha || ticks >= maxTicks) break;
      }

      const positions = new Float32Array(simNodes.length * 2);
      for (let i = 0; i < simNodes.length; i += 1) {
        positions[i * 2] = simNodes[i].x;
        positions[i * 2 + 1] = simNodes[i].y;
      }
      applyPositions(positions, true);

      if (simulation.alpha() > CONFIG.layout.minAlpha && ticks < maxTicks) {
        setTimeout(step, 0);
      } else {
        state.layoutRunning = false;
        finishLayout();
      }
    }

    step();
  }

  // ---------------------------------------------------------------------------
  // Подписи и кольца поверх графа
  // ---------------------------------------------------------------------------

  function resizeLabelCanvas() {
    const width = dom.graph.clientWidth || window.innerWidth;
    const height = dom.graph.clientHeight || window.innerHeight;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const pixelWidth = Math.round(width * dpr);
    const pixelHeight = Math.round(height * dpr);

    if (dom.labels.width !== pixelWidth || dom.labels.height !== pixelHeight) {
      dom.labels.width = pixelWidth;
      dom.labels.height = pixelHeight;
      dom.labels.style.width = `${width}px`;
      dom.labels.style.height = `${height}px`;
    }

    labelCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { width, height };
  }

  function scheduleLabels() {
    if (labelFrame !== null) return;
    labelFrame = requestAnimationFrame(() => {
      labelFrame = null;
      drawLabels();
    });
  }

  function labelWidth(text, weight) {
    const key = `${weight}:${text}`;
    let width = labelWidthCache.get(key);
    if (width === undefined) {
      labelCtx.font = `${weight} ${LABEL_SIZE}px ${LABEL_FONT}`;
      width = labelCtx.measureText(text).width;
      labelWidthCache.set(key, width);
    }
    return width;
  }

  function overlaps(box, boxes) {
    for (const other of boxes) {
      if (box.x1 < other.x2 && box.x2 > other.x1 && box.y1 < other.y2 && box.y2 > other.y1) {
        return true;
      }
    }
    return false;
  }

  function drawLabels() {
    if (!sigma || !graph) return;

    const { width, height } = resizeLabelCanvas();
    const ctx = labelCtx;
    ctx.clearRect(0, 0, width, height);

    const cameraRatio = sigma.getCamera().getState().ratio;
    const hoveredId = state.hoveredNode ? state.hoveredNode.id : null;
    const selectedId = state.selectedNode ? state.selectedNode.id : null;
    const searchActive = Boolean(state.searchQuery);
    const priorityRatio = state.isLargeGraph ? 0.8 : 1.6;
    const allRatio = state.isLargeGraph ? 0.5 : 1.2;
    const showPriority = cameraRatio <= priorityRatio;
    const showAll = cameraRatio <= allRatio;

    const candidates = [];
    graph.forEachNode((id, attrs) => {
      if (attrs.visibility === 'hidden') return;

      const node = state.nodeById.get(id);
      if (!node) return;

      const point = sigma.graphToViewport({ x: attrs.x, y: attrs.y });
      const screenRadius = sigma.scaleSize(attrs.size);
      if (
        point.x < -80 ||
        point.x > width + 80 ||
        point.y < -40 ||
        point.y > height + 40
      ) {
        return;
      }

      const isHovered = id === hoveredId;
      const isSelected = id === selectedId;
      const isNeighbor = Boolean(hoveredId) && state.highlightNodeIds.has(id);
      const isSearchMatch = searchActive && state.searchMatches.has(id);
      const isForced = isHovered || isSelected || isNeighbor || isSearchMatch;

      let show = isForced;
      if (!show && !searchActive && !hoveredId) {
        if (showAll) show = true;
        else if (showPriority && node.labelPriority) show = true;
        else if (screenRadius >= 11) show = true;
      }
      if (!show) return;

      candidates.push({
        id,
        node,
        point,
        screenRadius,
        isForced,
        isHovered,
        isSelected,
        isSearchMatch,
        isPriority: node.labelPriority
      });
    });

    candidates.sort((a, b) => (
      ((b.isHovered || b.isSelected) ? 1 : 0) - ((a.isHovered || a.isSelected) ? 1 : 0) ||
      (b.isForced - a.isForced) ||
      (b.isPriority - a.isPriority) ||
      (b.node.r - a.node.r)
    ));

    // Кольца рисуем только для выбранного и наведённого узла: подсветка
    // соседей уже видна по цвету, а тысячи колец стоили бы кадров.
    for (const item of candidates) {
      if (!item.isHovered && !item.isSelected) continue;
      const { point, screenRadius, node } = item;

      if (item.isSelected) {
        ctx.beginPath();
        ctx.arc(point.x, point.y, screenRadius + 4, 0, TAU);
        ctx.strokeStyle = palette.ringSelected;
        ctx.lineWidth = 2;
        ctx.stroke();
      } else {
        ctx.beginPath();
        ctx.arc(point.x, point.y, screenRadius + 3, 0, TAU);
        ctx.fillStyle = TYPE_META[node.type].glow;
        ctx.fill();
        ctx.strokeStyle = palette.ringHover;
        ctx.lineWidth = 1.1;
        ctx.stroke();
      }
    }

    const boxes = [];
    const forcedLabels = [];
    const normalLabels = [];
    let forcedCount = 0;
    let normalCount = 0;

    for (const item of candidates) {
      const { point, screenRadius, node, isForced } = item;
      const weight = (isForced || item.isPriority) ? 600 : 500;
      const text = node.label;
      const textWidth = labelWidth(text, weight);
      const y = Math.round(point.y + screenRadius + 4);
      const box = {
        x1: point.x - textWidth / 2 - 3,
        x2: point.x + textWidth / 2 + 3,
        y1: y - 1,
        y2: y + LABEL_HEIGHT
      };

      if (isForced) {
        if (forcedCount >= MAX_FORCED_LABELS) continue;
        if (!item.isHovered && !item.isSelected && overlaps(box, boxes)) continue;
        forcedCount += 1;
        boxes.push(box);
        forcedLabels.push({ ...item, weight, y });
        continue;
      }

      if (normalCount >= MAX_LABELS) break;
      if (overlaps(box, boxes)) continue;
      normalCount += 1;
      boxes.push(box);
      normalLabels.push({ ...item, weight, y });
    }

    function paint(item) {
      const { point, node, weight, y, isForced, isHovered, isSelected, isSearchMatch } = item;
      ctx.font = `${weight} ${LABEL_SIZE}px ${LABEL_FONT}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.lineJoin = 'round';
      ctx.lineWidth = 3;
      ctx.strokeStyle = palette.labelHalo;
      ctx.strokeText(node.label, Math.round(point.x), y);
      const highlighted = isHovered || isSelected || isSearchMatch;
      ctx.fillStyle = highlighted
        ? palette.labelStrong
        : (isForced ? palette.label : palette.labelMuted);
      ctx.fillText(node.label, Math.round(point.x), y);
    }

    for (const item of normalLabels) paint(item);
    for (const item of forcedLabels) paint(item);
  }

  // ---------------------------------------------------------------------------
  // Статистика и физика в UI
  // ---------------------------------------------------------------------------

  function updateStats() {
    const visible = countVisible();
    const totalNodes = state.nodes.length;
    const totalLinks = state.links.length;

    dom.stats.textContent = '';

    const line = document.createElement('span');
    if (visible.nodes === totalNodes) {
      line.innerHTML =
        `<strong>${totalNodes}</strong> ${pluralRu(totalNodes, ['пакет', 'пакета', 'пакетов'])} · ` +
        `<strong>${totalLinks}</strong> ${pluralRu(totalLinks, ['связь', 'связи', 'связей'])}`;
    } else {
      line.innerHTML =
        `Показано <strong>${visible.nodes}</strong> из ${totalNodes} · ` +
        `<strong>${visible.links}</strong> ${pluralRu(visible.links, ['связь', 'связи', 'связей'])}`;
    }

    const source = document.createElement('span');
    source.className = `source-badge${state.dataSource === 'demo' ? ' is-demo' : ''}`;
    source.textContent = state.dataSource === 'api' ? 'источник: API' : 'источник: демо-данные';
    source.title = state.fallbackReason
      ? `API недоступно (${state.fallbackReason}), показан встроенный демо-набор`
      : (state.meta && state.meta.description ? String(state.meta.description) : '');

    dom.stats.append(line, source);
    updateFilterButtons();
  }

  function updateRangeFill(input) {
    const min = Number(input.min);
    const max = Number(input.max);
    const value = Number(input.value);
    const percent = max > min ? ((value - min) / (max - min)) * 100 : 0;
    input.style.setProperty('--range-progress', `${clamp(percent, 0, 100)}%`);
  }

  function updatePhysicsInputs() {
    dom.repulsion.value = String(state.physics.repulsion);
    dom.attraction.value = String(state.physics.attraction);
    dom.gravity.value = String(state.physics.gravity);

    dom.repulsionValue.textContent = String(state.physics.repulsion);
    dom.attractionValue.textContent = `${state.physics.attraction}%`;
    dom.gravityValue.textContent = Number(state.physics.gravity).toFixed(2);

    for (const input of [dom.repulsion, dom.attraction, dom.gravity]) {
      updateRangeFill(input);
    }
  }

  function readPhysicsInputs() {
    state.physics.repulsion = Number(dom.repulsion.value);
    state.physics.attraction = Number(dom.attraction.value);
    state.physics.gravity = Number(dom.gravity.value);
    updatePhysicsInputs();
  }

  // ---------------------------------------------------------------------------
  // Тема и боковая панель (Material 3)
  // ---------------------------------------------------------------------------

  const mobilePanelQuery = window.matchMedia('(max-width: 980px)');

  function currentTheme() {
    return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
  }

  function applyThemeToGraph() {
    refreshPalette();
    if (!graph) return;

    graph.updateEachNodeAttributes((id, attrs) => {
      const meta = TYPE_META[attrs.nodeType] || TYPE_META.dependency;
      return {
        ...attrs,
        color: meta.color,
        boostColor: meta.light,
        selectedColor: meta.light
      };
    }, { attributes: ['color', 'boostColor', 'selectedColor'] });

    graph.updateEachEdgeAttributes((edge, attrs) => ({
      ...attrs,
      color: palette.edge,
      dimColor: palette.edgeDim,
      outgoingColor: palette.edgeOutgoing,
      incomingColor: palette.edgeIncoming
    }), { attributes: ['color', 'dimColor', 'outgoingColor', 'incomingColor'] });

    if (sigma) {
      sigma.refresh();
      scheduleLabels();
    }
  }

  function updateThemeToggleUI() {
    if (!dom.themeToggle) return;
    const isDark = currentTheme() === 'dark';
    const label = isDark ? 'Светлая тема' : 'Тёмная тема';
    dom.themeToggle.setAttribute('aria-label', label);
    dom.themeToggle.title = label;
    dom.themeToggle.setAttribute('aria-pressed', String(isDark));
  }

  function setTheme(theme) {
    const next = theme === 'dark' ? 'dark' : 'light';
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem('dependensee-theme', next);
    } catch (error) {
      // Хранилище недоступно — тема просто не запомнится.
    }
    if (dom.themeColor) {
      dom.themeColor.setAttribute('content', next === 'dark' ? '#141218' : '#FEF7FF');
    }
    updateThemeToggleUI();
    applyThemeToGraph();
  }

  function isPanelOpen() {
    return Boolean(dom.sidePanel) && !dom.sidePanel.classList.contains('is-collapsed');
  }

  function syncScrim() {
    if (!dom.scrim) return;
    const visible = isPanelOpen() && mobilePanelQuery.matches;
    dom.scrim.classList.toggle('is-visible', visible);
    dom.scrim.setAttribute('aria-hidden', String(!visible));
  }

  function setPanelOpen(open) {
    if (!dom.sidePanel) return;
    const isOpen = Boolean(open);
    dom.sidePanel.classList.toggle('is-collapsed', !isOpen);

    if (dom.panelToggle) {
      dom.panelToggle.setAttribute('aria-expanded', String(isOpen));
      dom.panelToggle.setAttribute('aria-pressed', String(isOpen));
      dom.panelToggle.classList.toggle('is-active', isOpen);
      const label = isOpen ? 'Скрыть настройки графа' : 'Открыть настройки графа';
      dom.panelToggle.setAttribute('aria-label', label);
      dom.panelToggle.title = label;
    }

    syncScrim();
  }

  // ---------------------------------------------------------------------------
  // Обработчики UI
  // ---------------------------------------------------------------------------

  function bindUI() {
    dom.searchInput.addEventListener('input', (event) => {
      applySearch(event.target.value);
    });

    dom.searchInput.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        const firstMatch = state.nodes.find((node) => state.searchMatches.has(node.id));
        if (firstMatch) focusNode(firstMatch);
        else if (state.searchQuery) showToast('Пакет не найден');
      } else if (event.key === 'Escape') {
        event.preventDefault();
        clearSearch();
      }
    });

    dom.searchClear.addEventListener('click', clearSearch);

    dom.infoClose.addEventListener('click', () => selectNode(null));

    dom.repulsion.addEventListener('input', () => {
      readPhysicsInputs();
      scheduleLayoutReheat();
    });

    dom.attraction.addEventListener('input', () => {
      readPhysicsInputs();
      scheduleLayoutReheat();
    });

    dom.gravity.addEventListener('input', () => {
      readPhysicsInputs();
      scheduleLayoutReheat();
    });

    if (dom.sizeModes) {
      dom.sizeModes.addEventListener('click', (event) => {
        const button = event.target.closest('.segment');
        if (!button || !dom.sizeModes.contains(button)) return;
        setSizeMode(button.dataset.mode);
      });
    }

    dom.resetPhysics.addEventListener('click', () => {
      state.physics = { ...DEFAULT_PHYSICS };
      updatePhysicsInputs();
      scheduleLayoutReheat();
      showToast('Силы возвращены к значениям по умолчанию');
    });

    dom.zoomIn.addEventListener('click', () => zoomBy(1.35));
    dom.zoomOut.addEventListener('click', () => zoomBy(1 / 1.35));
    dom.zoomFit.addEventListener('click', () => fitGraph(550));

    if (dom.themeToggle) {
      dom.themeToggle.addEventListener('click', () => {
        setTheme(currentTheme() === 'dark' ? 'light' : 'dark');
      });
    }
    updateThemeToggleUI();

    if (dom.sidePanel) {
      setPanelOpen(!mobilePanelQuery.matches);

      if (dom.panelToggle) {
        dom.panelToggle.addEventListener('click', () => setPanelOpen(!isPanelOpen()));
      }
      if (dom.panelClose) {
        dom.panelClose.addEventListener('click', () => setPanelOpen(false));
      }
      if (dom.scrim) {
        dom.scrim.addEventListener('click', () => setPanelOpen(false));
      }

      const handleViewportChange = (event) => setPanelOpen(!event.matches);
      if (typeof mobilePanelQuery.addEventListener === 'function') {
        mobilePanelQuery.addEventListener('change', handleViewportChange);
      } else if (typeof mobilePanelQuery.addListener === 'function') {
        mobilePanelQuery.addListener(handleViewportChange);
      }
    }

    document.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape') return;
      if (mobilePanelQuery.matches && isPanelOpen()) {
        setPanelOpen(false);
        return;
      }
      if (document.activeElement !== dom.searchInput && state.selectedNode) {
        selectNode(null);
      }
    });

    let resizeFrame = null;
    window.addEventListener('resize', () => {
      if (resizeFrame !== null) return;
      resizeFrame = requestAnimationFrame(() => {
        resizeFrame = null;
        if (!sigma) return;
        sigma.resize();
        sigma.refresh();
        scheduleLabels();
      });
    });
  }

  // ---------------------------------------------------------------------------
  // Запуск
  // ---------------------------------------------------------------------------

  async function boot() {
    try {
      const loaded = await loadGraphData();

      state.nodes = loaded.nodes;
      state.links = loaded.links;
      state.nodeById = loaded.nodeById;
      state.outgoing = loaded.outgoing;
      state.incoming = loaded.incoming;
      state.meta = loaded.meta;
      state.dataSource = loaded.source;
      state.fallbackReason = loaded.fallbackReason;
      state.physics = { ...DEFAULT_PHYSICS };
      state.isLargeGraph = state.nodes.length > LARGE_GRAPH_NODES;
      refreshPalette();

      assignInitialPositions();
      limitPixelRatio();
      graph = buildGraph();
      initSigma();
      bindUI();
      renderTypeFilters();
      updatePhysicsInputs();
      updateSizeModeUI();
      updateStats();
      updateVisualState();
      scheduleLabels();

      if (state.isLargeGraph) setLoadingText('Раскладка графа… 0%');
      startLayout(false);
    } catch (error) {
      console.error('[DependenSee] Ошибка инициализации графа:', error);
      const message = `Не удалось загрузить граф: ${error && error.message ? error.message : 'неизвестная ошибка'}`;
      dom.loading.classList.remove('is-hidden');
      dom.loading.classList.add('is-error');
      if (dom.loadingText) dom.loadingText.textContent = message;
      else dom.loading.textContent = message;
    }
  }

  // Небольшой отладочный интерфейс (удобно для консоли и будущих интеграций).
  window.DependenSee = {
    getSigma: () => sigma,
    getGraphology: () => graph,
    getGraph: () => sigma,
    getState: () => state,
    fit: () => fitGraph(0),
    getNodeScreenPosition: (id) => {
      if (!sigma || !graph || !graph.hasNode(id)) return null;
      const attrs = graph.getNodeAttributes(id);
      return sigma.graphToViewport({ x: attrs.x, y: attrs.y });
    }
  };

  boot();
})();
