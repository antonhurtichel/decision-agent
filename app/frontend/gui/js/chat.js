"use strict";
const Chat = (() => {
    const messagesEl = document.getElementById('messages');
    const inputEl = document.getElementById('chatInput');
    const sendBtn = document.getElementById('sendBtn');
    let sessionId = null;
    async function initSession() {
        try {
            const res = await fetch(`${CHAT_API}/chat/new-session`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    nodearcs_batch: true,
                    params_flat_batch: true,
                    coding: false,
                    skill: true,
                }),
            });
            if (res.ok) {
                const data = await res.json();
                sessionId = data.session_id;
            }
        }
        catch (_) { }
    }
    initSession();
    // ── Copy helpers ──
    function makeCopyBtn(title) {
        const btn = document.createElement('button');
        btn.className = 'copy-btn';
        btn.title = title || 'Copy';
        btn.innerHTML = `
      <svg class="copy-icon" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="9" y="9" width="13" height="13" rx="2"/>
        <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>
      </svg>
      <svg class="check-icon" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="20 6 9 17 4 12"/>
      </svg>`;
        return btn;
    }
    function triggerCopy(btn, text) {
        navigator.clipboard.writeText(text).then(() => {
            btn.classList.add('copied');
            setTimeout(() => btn.classList.remove('copied'), 1800);
        });
    }
    inputEl.addEventListener('input', () => {
        inputEl.style.height = 'auto';
        inputEl.style.height = Math.min(inputEl.scrollHeight, 160) + 'px';
    });
    inputEl.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            send();
        }
    });
    function scroll() { messagesEl.scrollTop = messagesEl.scrollHeight; }
    function addMessage(role, text) {
        const msg = document.createElement('div');
        msg.className = `message ${role}`;
        const content = document.createElement('div');
        content.className = 'message-content';
        content.textContent = text;
        msg.appendChild(content);
        messagesEl.appendChild(msg);
        scroll();
        return msg;
    }
    function esc(s) {
        const d = document.createElement('div');
        d.textContent = s;
        return d.innerHTML;
    }
    function renderMd(text) {
        return marked.parse(text, { breaks: true, gfm: true });
    }
    // ── Live streaming assistant message ──
    function createStreamingMsg() {
        const msg = document.createElement('div');
        msg.className = 'message assistant';
        msg.id = 'streaming-msg';
        const toggleRow = document.createElement('div');
        toggleRow.className = 'actions-toggle-row';
        toggleRow.style.display = 'none';
        const toggle = document.createElement('button');
        toggle.className = 'actions-toggle open';
        toggle.innerHTML = `
      <svg width="9" height="9" viewBox="0 0 10 10" fill="currentColor"><polygon points="2,1 9,5 2,9"/></svg>
      <span class="toggle-label">Running tools…</span>
    `;
        toggleRow.appendChild(toggle);
        msg.appendChild(toggleRow);
        const actionsList = document.createElement('div');
        actionsList.className = 'actions-list open';
        msg.appendChild(actionsList);
        toggle.addEventListener('click', () => {
            toggle.classList.toggle('open');
            actionsList.classList.toggle('open');
        });
        const content = document.createElement('div');
        content.className = 'message-content';
        content.innerHTML = '<div class="typing-indicator"><span></span><span></span><span></span></div>';
        msg.appendChild(content);
        messagesEl.appendChild(msg);
        scroll();
        return { msg, toggle, toggleRow, actionsList, content, actions: [] };
    }
    function appendToolCard(streamCtx, action) {
        const { toggle, toggleRow, actionsList } = streamCtx;
        const isErr = !!action.result?.error;
        streamCtx.actions.push(action);
        const card = document.createElement('div');
        card.className = 'action-card' + (isErr ? ' error' : '');
        const header = document.createElement('div');
        header.className = 'card-header';
        const left = document.createElement('div');
        left.className = 'card-header-left';
        left.innerHTML = `
      <span class="tool-badge">${esc(action.tool)}</span>
      ${isErr ? '<span class="tool-error-badge">error</span>' : ''}
    `;
        const right = document.createElement('div');
        right.className = 'card-header-right';
        const toolCopyBtn = makeCopyBtn('Copy tool result');
        toolCopyBtn.classList.add('copy-btn--tool');
        toolCopyBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            triggerCopy(toolCopyBtn, `=== Tool: ${action.tool} ===\n${JSON.stringify(action.result, null, 2)}`);
        });
        const chevron = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        chevron.setAttribute('class', 'card-chevron');
        chevron.setAttribute('width', '10');
        chevron.setAttribute('height', '10');
        chevron.setAttribute('viewBox', '0 0 10 10');
        chevron.setAttribute('fill', 'currentColor');
        chevron.innerHTML = '<polygon points="2,1 9,5 2,9"/>';
        right.appendChild(toolCopyBtn);
        right.appendChild(chevron);
        header.appendChild(left);
        header.appendChild(right);
        const pre = document.createElement('pre');
        pre.className = 'action-json';
        pre.textContent = JSON.stringify(action.result, null, 2);
        card.appendChild(header);
        card.appendChild(pre);
        header.addEventListener('click', () => card.classList.toggle('expanded'));
        actionsList.appendChild(card);
        toggleRow.style.display = '';
        scroll();
    }
    function finalizeStreamingMsg(streamCtx, text, actionCount) {
        const label = streamCtx.toggle.querySelector('.toggle-label');
        if (actionCount === 0) {
            streamCtx.toggleRow.style.display = 'none';
        }
        else {
            label.textContent = `${actionCount} action${actionCount > 1 ? 's' : ''} executed`;
            const allCopyBtn = makeCopyBtn('Copy all (tools + message)');
            allCopyBtn.classList.add('copy-btn--all');
            allCopyBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                const parts = streamCtx.actions.map(a => `=== Tool: ${a.tool} ===\n${JSON.stringify(a.result, null, 2)}`);
                if (text)
                    parts.push(`=== Message ===\n${text}`);
                triggerCopy(allCopyBtn, parts.join('\n\n'));
            });
            streamCtx.toggleRow.appendChild(allCopyBtn);
        }
        streamCtx.content.innerHTML = renderMd(text);
        if (text) {
            const msgWrapper = document.createElement('div');
            msgWrapper.className = 'message-copy-row';
            const msgCopyBtn = makeCopyBtn('Copy message');
            msgCopyBtn.classList.add('copy-btn--message');
            msgCopyBtn.addEventListener('click', () => triggerCopy(msgCopyBtn, text));
            msgWrapper.appendChild(msgCopyBtn);
            streamCtx.msg.appendChild(msgWrapper);
        }
        streamCtx.msg.removeAttribute('id');
        scroll();
    }
    function finalizeAbortedMsg(streamCtx, tool, consecutiveErrors, actionCount) {
        const label = streamCtx.toggle.querySelector('.toggle-label');
        if (actionCount === 0) {
            streamCtx.toggleRow.style.display = 'none';
        }
        else {
            label.textContent = `${actionCount} action${actionCount > 1 ? 's' : ''} executed`;
        }
        streamCtx.content.innerHTML = `
      <div class="mcp-abort-error">
        <strong>Process aborted</strong> — ${consecutiveErrors} consecutive MCP tool errors in <code>${esc(tool)}</code>.<br>
        The agent was unable to recover from the failure in this step.
      </div>`;
        streamCtx.msg.removeAttribute('id');
        scroll();
    }
    // ── SSE stream consumer ──
    async function send() {
        const text = inputEl.value.trim();
        if (!text)
            return;
        inputEl.value = '';
        inputEl.style.height = 'auto';
        sendBtn.disabled = true;
        addMessage('user', text);
        const streamCtx = createStreamingMsg();
        let actionCount = 0;
        try {
            if (!sessionId)
                await initSession();
            const res = await fetch(`${CHAT_API}/chat/`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: text, session_id: sessionId }),
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({ detail: res.statusText }));
                streamCtx.msg.remove();
                addMessage('system-msg', `Error ${res.status}: ${err.detail ?? JSON.stringify(err)}`);
                return;
            }
            const reader = res.body.getReader();
            const decoder = new TextDecoder();
            let buffer = '';
            while (true) {
                const { done, value } = await reader.read();
                if (done)
                    break;
                buffer += decoder.decode(value, { stream: true });
                const parts = buffer.split('\n\n');
                buffer = parts.pop();
                for (const part of parts) {
                    const lines = part.split('\n');
                    let event = '', data = '';
                    for (const line of lines) {
                        if (line.startsWith('event: '))
                            event = line.slice(7);
                        else if (line.startsWith('data: '))
                            data = line.slice(6);
                    }
                    if (!event || !data)
                        continue;
                    const parsed = JSON.parse(data);
                    if (event === 'tool_call') {
                        appendToolCard(streamCtx, parsed);
                        actionCount++;
                    }
                    else if (event === 'message') {
                        finalizeStreamingMsg(streamCtx, parsed.text.trimStart(), actionCount);
                    }
                    else if (event === 'mcp_abort') {
                        finalizeAbortedMsg(streamCtx, parsed.tool, parsed.consecutive_errors, actionCount);
                    }
                    else if (event === 'graph') {
                        Visual.render(parsed);
                        Numerical.render(parsed);
                    }
                }
            }
        }
        catch (err) {
            streamCtx.msg.remove();
            addMessage('system-msg', `Network error: ${err.message}`);
        }
        finally {
            sendBtn.disabled = false;
            inputEl.focus();
        }
    }
    async function clearHistory() {
        try {
            await fetch(`${CHAT_API}/chat/history?session_id=${sessionId ?? ''}`, { method: 'DELETE' });
        }
        catch (_) { }
        await initSession();
        messagesEl.innerHTML = '<div class="message system-msg"><div class="message-content">History cleared.</div></div>';
    }
    return { send, clearHistory };
})();
//# sourceMappingURL=chat.js.map