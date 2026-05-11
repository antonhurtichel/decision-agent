"use strict";
const Visual = (() => {
    const COLORS = {
        chance: '#8b5cf6',
        decision: '#ef4444',
        utility: '#3b82f6',
    };
    const SHAPES = {
        chance: 'ellipse',
        decision: 'rectangle',
        utility: 'diamond',
    };
    cytoscape.use(cytoscapeDagre);
    let cy = null;
    function init() {
        cy = cytoscape({
            container: document.getElementById('cy'),
            style: [
                {
                    selector: 'node',
                    style: {
                        'label': 'data(label)',
                        'text-valign': 'center',
                        'text-halign': 'center',
                        'font-size': '12px',
                        'font-weight': '600',
                        'font-family': "'Söhne', 'Segoe UI', system-ui, sans-serif",
                        'color': '#ececec',
                        'text-outline-color': '#212121',
                        'text-outline-width': 2,
                        'background-color': 'data(color)',
                        'border-width': 2,
                        'border-color': 'data(color)',
                        'background-opacity': 0.15,
                        'shape': 'data(shape)',
                        'width': 58,
                        'height': 58,
                    },
                },
                {
                    selector: 'node:selected',
                    style: { 'border-width': 3, 'background-opacity': 0.3 },
                },
                {
                    selector: 'edge',
                    style: {
                        'width': 2,
                        'line-color': '#3f3f3f',
                        'target-arrow-color': '#6b7280',
                        'target-arrow-shape': 'triangle',
                        'curve-style': 'bezier',
                        'arrow-scale': 1.1,
                    },
                },
                {
                    selector: 'edge:selected',
                    style: { 'line-color': '#10a37f', 'target-arrow-color': '#10a37f' },
                },
            ],
            layout: { name: 'grid' },
            minZoom: 0.25,
            maxZoom: 3,
            wheelSensitivity: 0.3,
        });
    }
    function render(graph) {
        if (!cy)
            init();
        cy.elements().remove();
        const emptyEl = document.getElementById('graphEmpty');
        if (!graph?.nodes?.length) {
            emptyEl.style.display = '';
            return;
        }
        emptyEl.style.display = 'none';
        const elements = [];
        for (const n of graph.nodes) {
            elements.push({
                group: 'nodes',
                data: {
                    id: n.name,
                    label: n.name,
                    color: COLORS[n.type] || '#888',
                    shape: SHAPES[n.type] || 'ellipse',
                },
            });
        }
        for (const a of (graph.arcs || [])) {
            elements.push({
                group: 'edges',
                data: { id: `${a.from}->${a.to}`, source: a.from, target: a.to },
            });
        }
        cy.add(elements);
        cy.layout({
            name: 'dagre',
            rankDir: 'TB',
            rankSep: 120,
            nodeSep: 80,
            edgeSep: 20,
            animate: true,
            animationDuration: 300,
            padding: 50,
            fit: true,
        }).run();
    }
    function zoomIn() {
        if (cy)
            cy.zoom({ level: cy.zoom() * 1.25, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
    }
    function zoomOut() {
        if (cy)
            cy.zoom({ level: cy.zoom() * 0.8, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
    }
    function fit() {
        if (cy)
            cy.fit(undefined, 50);
    }
    function resize() {
        if (cy)
            cy.resize();
    }
    init();
    return { render, zoomIn, zoomOut, fit, resize };
})();
//# sourceMappingURL=visual.js.map