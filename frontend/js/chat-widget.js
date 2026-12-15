(() => {
    'use strict';
    const toggle = document.getElementById('chat-toggle');
    const panel = document.getElementById('chat-window');
    const close = document.getElementById('chat-close');
    const form = document.getElementById('chat-form');
    const input = document.getElementById('chat-input');
    const messages = document.getElementById('chat-messages');
    const status = document.getElementById('chat-status');
    const send = document.getElementById('chat-send');
    if (!toggle || !panel || !form || !input || !messages || !status || !send) return;

    const apiBase = (window.APP_CONFIG?.API_BASE_URL || 'http://127.0.0.1:8000/api/v1').replace(/\\/+$/, '');
    const sessionStorageKey = 'salesai_chat_session_id';
    let sessionId = sessionStorage.getItem(sessionStorageKey);
    if (!sessionId) {
        sessionId = window.crypto?.randomUUID ? window.crypto.randomUUID()
            : `chat-${Date.now()}-${Math.random().toString(36).slice(2)}`;
        sessionStorage.setItem(sessionStorageKey, sessionId);
    }

    function addMessage(text, role) {
        const bubble = document.createElement('div');
        bubble.className = `chat-message ${role === 'user' ? 'user-message' : 'assistant-message'}`;
        bubble.textContent = text;
        messages.appendChild(bubble);
        messages.scrollTop = messages.scrollHeight;
    }

    function setOpen(open) {
        panel.classList.toggle('open', open);
        panel.setAttribute('aria-hidden', String(!open));
        toggle.setAttribute('aria-expanded', String(open));
        if (open) input.focus();
    }
    toggle.addEventListener('click', () => setOpen(!panel.classList.contains('open')));
    close?.addEventListener('click', () => setOpen(false));

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const message = input.value.trim();
        if (!message || send.disabled) return;
        addMessage(message, 'user');
        input.value = '';
        send.disabled = true;
        status.textContent = 'SalesAI is typing...';
        try {
            const response = await fetch(`${apiBase}/chat/message`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ session_id: sessionId, message })
            });
            const payload = await response.json().catch(() => ({}));
            if (!response.ok || !payload.success) {
                throw new Error(payload.message || payload.detail || 'The assistant is temporarily unavailable.');
            }
            const data = payload.data || {};
            if (!data.reply) throw new Error('The assistant returned an empty response.');
            addMessage(data.reply, 'assistant');
            if (data.lead_saved && data.lead) {
                status.textContent = `Enquiry saved to CRM • ${data.lead.category || 'Lead'} lead • Score: ${data.lead.score ?? 'Pending'}/100`;
            } else {
                status.textContent = '';
            }
        } catch (error) {
            status.textContent = error.message || 'Unable to connect. Please try again.';
        } finally {
            send.disabled = false;
            input.focus();
        }
    });
})();
