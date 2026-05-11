"use strict";
const Numerical = (() => {
    const container = document.getElementById('cpdContent');
    const resultsPanel = document.getElementById('resultsPanel');
    const resultsContent = document.getElementById('resultsContent');
    function render(graph) {
        if (!graph?.nodes?.length) {
            container.innerHTML = '<div class="cpd-placeholder">No nodes in the graph yet.</div>';
            resultsPanel.style.display = 'none';
            return;
        }
        resultsPanel.style.display = '';
        let html = '';
        for (const node of graph.nodes) {
            html += `<div class="node-card">`;
            html += nodeHeader(node);
            html += `<div class="node-card-body">`;
            if (node.type === 'decision') {
                if (node.states?.length) {
                    html += `<div class="section-label">Actions</div>`;
                    html += `<div class="states-list">`;
                    for (const s of node.states) {
                        html += `<span class="state-tag">${esc(s)}</span>`;
                    }
                    html += `</div>`;
                }
            }
            else {
                if (node.states?.length) {
                    html += statesSection(node);
                }
                const cptEntries = (graph.cpts || {})[node.name];
                const utEntries = (graph.utilities || {})[node.name];
                if (node.type === 'chance' && cptEntries) {
                    html += cptSection(node, cptEntries);
                }
                else if (node.type === 'utility' && utEntries) {
                    html += utilitySection(node.name, utEntries);
                }
            }
            html += `</div></div>`;
        }
        container.innerHTML = html;
    }
    function nodeHeader(node) {
        return `
      <div class="node-card-header">
        <span class="node-type-badge ${node.type}">${typeLabel(node.type)}</span>
        <span class="node-card-title">${esc(node.name)}</span>
      </div>`;
    }
    function statesSection(node) {
        let h = '<div class="section-label">States</div><div class="states-list">';
        for (const s of node.states) {
            h += `<span class="state-tag">${esc(s)}</span>`;
        }
        return h + '</div>';
    }
    // ── CPT (chance nodes) ──
    function cptSection(node, entries) {
        if (!entries?.length)
            return '';
        const parents = (entries[0].parents_assignment || []).map(([n]) => n);
        const nodeStates = Object.keys(entries[0].probabilities || {});
        if (!parents.length) {
            const vals = nodeStates.map(s => entries[0].probabilities[s] ?? 0);
            return simpleDist(node.name, nodeStates, vals);
        }
        let h = '<div class="section-label">Conditional probability table</div>';
        h += '<div class="cpd-table-container"><table class="cpd-table"><thead><tr>';
        for (const p of parents)
            h += `<th>${esc(p)}</th>`;
        for (const s of nodeStates)
            h += `<th>P(${esc(s)})</th>`;
        h += '</tr></thead><tbody>';
        for (const entry of entries) {
            h += '<tr>';
            for (const [, val] of entry.parents_assignment)
                h += `<td class="condition">${esc(val)}</td>`;
            const row = nodeStates.map(s => entry.probabilities[s] ?? 0);
            const maxInRow = Math.max(...row);
            for (const v of row) {
                const cls = v === maxInRow && v > 0 ? ' highlight' : '';
                h += `<td class="probability${cls}">${fmt(v)}</td>`;
            }
            h += '</tr>';
        }
        return h + '</tbody></table></div>';
    }
    function simpleDist(nodeName, states, vals) {
        const maxV = Math.max(...vals);
        let h = '<div class="section-label">Probability distribution</div>';
        h += '<div class="cpd-table-container"><table class="cpd-table"><thead><tr>';
        h += `<th>${esc(nodeName)}</th><th>P</th></tr></thead><tbody>`;
        for (let i = 0; i < states.length; i++) {
            const v = vals[i] ?? 0;
            const cls = v === maxV && v > 0 ? ' highlight' : '';
            h += `<tr><td class="condition">${esc(states[i])}</td><td class="probability${cls}">${fmt(v)}</td></tr>`;
        }
        return h + '</tbody></table></div>';
    }
    // ── Utility table ──
    function utilitySection(nodeName, entries) {
        if (!entries?.length)
            return '';
        const parents = (entries[0].assignment || [])
            .filter(([n]) => n !== nodeName)
            .map(([n]) => n);
        if (!parents.length || entries.length === 1) {
            const v = entries[0].value ?? 0;
            const cls = v >= 0 ? 'positive' : 'negative';
            return `<div class="section-label">Utility</div>
              <p class="utility-value ${cls}" style="font-size:16px;font-weight:700">${fmt(v)}</p>`;
        }
        const vals = entries.map(e => e.value ?? 0);
        const maxV = Math.max(...vals);
        let h = '<div class="section-label">Utility table</div>';
        h += '<div class="cpd-table-container"><table class="cpd-table"><thead><tr>';
        for (const p of parents)
            h += `<th>${esc(p)}</th>`;
        h += '<th>Utility</th></tr></thead><tbody>';
        for (const entry of entries) {
            h += '<tr>';
            for (const [name, val] of entry.assignment) {
                if (name !== nodeName)
                    h += `<td class="condition">${esc(val)}</td>`;
            }
            const v = entry.value ?? 0;
            const cls = v >= 0 ? 'positive' : 'negative';
            const high = v === maxV ? ' highlight' : '';
            h += `<td class="utility-value ${cls}${high}">${fmt(v)}</td></tr>`;
        }
        return h + '</tbody></table></div>';
    }
    // ── MEU calculation ──
    async function computeMEU() {
        const btn = document.getElementById('calcBtn');
        btn.disabled = true;
        btn.textContent = 'Computing…';
        try {
            const res = await fetch(`${API}/inference/meu`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({}),
            });
            const data = await res.json();
            if (!res.ok) {
                resultsContent.innerHTML = `<div class="result-item"><span class="result-label">Error</span><span class="result-value negative">${esc(data.detail ?? 'Error')}</span></div>`;
                return;
            }
            let html = '';
            const meuCls = data.meu >= 0 ? 'positive' : 'negative';
            html += `<div class="result-item">
                 <span class="result-label">MEU (Maximum Expected Utility)</span>
                 <span class="result-value ${meuCls}">${fmt(data.meu)}</span>
               </div>`;
            if (data.optimal_decisions) {
                for (const [decNode, policy] of Object.entries(data.optimal_decisions)) {
                    if (Array.isArray(policy) && policy.length) {
                        html += `<div class="result-item" style="flex-direction:column;align-items:flex-start;gap:6px">`;
                        html += `<span class="result-label">Optimal policy — ${esc(decNode)}</span>`;
                        html += `<div style="width:100%">`;
                        for (const p of policy) {
                            const parentStr = Object.keys(p.parents).length
                                ? Object.entries(p.parents).map(([k, v]) => `${k}=${v}`).join(', ')
                                : 'unconditional';
                            html += `<div class="policy-item">
                         <span class="policy-node">${esc(parentStr)}</span>
                         <span class="policy-action">${esc(p.optimal)}</span>
                       </div>`;
                        }
                        html += `</div></div>`;
                    }
                }
            }
            resultsContent.innerHTML = html;
        }
        catch (err) {
            resultsContent.innerHTML = `<div class="result-item"><span class="result-label">Error</span><span class="result-value negative">${esc(err.message)}</span></div>`;
        }
        finally {
            btn.disabled = false;
            btn.textContent = 'Compute MEU';
        }
    }
    // ── Helpers ──
    function fmt(n) {
        if (Number.isInteger(n))
            return n.toString();
        return parseFloat(n.toFixed(4)).toString();
    }
    function typeLabel(t) {
        const labels = { chance: 'Chance', decision: 'Decision', utility: 'Utility' };
        return labels[t] || t;
    }
    function esc(s) {
        const d = document.createElement('div');
        d.textContent = String(s);
        return d.innerHTML;
    }
    return { render, computeMEU };
})();
//# sourceMappingURL=numerical.js.map