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

    const finish = document.createElement('button');
    finish.type = 'button';
    finish.className = 'chat-finish';
    finish.textContent = 'Finish chat & save enquiry';
    finish.setAttribute('aria-label', 'Finish chat and save enquiry');
    form.insertAdjacentElement('afterend', finish);

    const apiBase = (window.APP_CONFIG?.API_BASE_URL || 'http://127.0.0.1:8000/api/v1').replace(/\/+$/, '');
    const sessionStorageKey = 'salesai_chat_session_id';
    let sessionId = sessionStorage.getItem(sessionStorageKey);
    if (!sessionId) {
        sessionId = window.crypto?.randomUUID ? window.crypto.randomUUID()
            : `chat-${Date.now()}-${Math.random().toString(36).slice(2)}`;
        sessionStorage.setItem(sessionStorageKey, sessionId);
    }
    let hasConversation = false;
    let idleTimer;
    let sessionExpired = false;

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

    function resetIdleTimer() {
        clearTimeout(idleTimer);
        if (!hasConversation || input.disabled) return;
        idleTimer = setTimeout(async () => {
            try {
                const response = await fetch(`${apiBase}/chat/abandon`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ session_id: sessionId }),
                    keepalive: true
                });
                if (response.ok) {
                    sessionExpired = true;
                    hasConversation = false;
                    status.textContent = 'This chat was closed after 5 minutes of inactivity. Send a message to start a new chat.';
                }
            } catch (_) {
                // Backend inactivity worker remains the fallback.
            }
        }, 5 * 60 * 1000);
    }

    function sendAbandonSignal() {
        if (!hasConversation || input.disabled) return;
        const body = JSON.stringify({ session_id: sessionId });
        const blob = new Blob([body], { type: 'application/json' });
        if (navigator.sendBeacon) {
            navigator.sendBeacon(`${apiBase}/chat/abandon`, blob);
        } else {
            fetch(`${apiBase}/chat/abandon`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body,
                keepalive: true
            }).catch(() => {});
        }
    }
    window.addEventListener('pagehide', sendAbandonSignal);

    finish.addEventListener('click', async () => {
        if (finish.disabled) return;
        clearTimeout(idleTimer);
        finish.disabled = true;
        send.disabled = true;
        status.textContent = 'Saving your enquiry...';
        try {
            const response = await fetch(`${apiBase}/chat/end`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ session_id: sessionId })
            });
            const payload = await response.json().catch(() => ({}));
            if (!response.ok || !payload.success) throw new Error(payload.message || payload.detail || 'Unable to finish this chat.');
            const data = payload.data || {};
            if (data.lead_saved) {
                status.textContent = `Enquiry saved to CRM • ${data.lead?.category || 'Lead'} lead • Score: ${data.lead?.score ?? 'Pending'}/100`;
                input.disabled = true;
                finish.textContent = 'Enquiry saved';
            } else {
                const missing = (data.required_missing || []).join(' and ');
                status.textContent = payload.message || (missing ? `Please share a valid ${missing} before finishing.` : 'Conversation retained; no CRM lead was created.');
                finish.disabled = false;
                send.disabled = false;
                resetIdleTimer();
            }
            // Both successful outcomes close the backend conversation. Allow the
            // visitor to continue only by creating a fresh session on next send.
            sessionExpired = true;
            hasConversation = false;
            input.disabled = false;
            send.disabled = false;
            finish.disabled = true;
            status.textContent += ' Send a message to start a new chat.';
        } catch (error) {
            status.textContent = error.message || 'Unable to save this enquiry. Please try again.';
            finish.disabled = false;
            send.disabled = false;
            resetIdleTimer();
        }
    });

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const message = input.value.trim();
        if (!message || send.disabled) return;
        if (sessionExpired) {
            sessionId = window.crypto?.randomUUID ? window.crypto.randomUUID() : `chat-${Date.now()}-${Math.random().toString(36).slice(2)}`;
            sessionStorage.setItem(sessionStorageKey, sessionId);
            sessionExpired = false;
            hasConversation = false;
            messages.replaceChildren();
            addMessage('Starting a new conversation.', 'assistant');
        }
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
            if (response.status === 409) {
                sessionExpired = true;
                status.textContent = 'This chat has ended. Send your message again to start a new chat.';
                throw new Error('Chat expired. Please send your message again to start a new chat.');
            }
            if (!response.ok || !payload.success) throw new Error(payload.message || payload.detail || 'The assistant is temporarily unavailable.');
            const data = payload.data || {};
            if (!data.reply) throw new Error('The assistant returned an empty response.');
            addMessage(data.reply, 'assistant');
            hasConversation = true;
            status.textContent = '';
            resetIdleTimer();
        } catch (error) {
            status.textContent = error.message || 'Unable to connect. Please try again.';
        } finally {
            send.disabled = false;
            input.focus();
        }
    });
})();
