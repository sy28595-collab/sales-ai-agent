// Shared API configuration and site interactions.
const API_BASE_URL = (
    window.APP_CONFIG?.API_BASE_URL
    || document.querySelector('meta[name="sales-ai-api-base-url"]')?.content
    || 'http://127.0.0.1:8000/api/v1'
).trim().replace(/\/+$/, '');

const toggleBtn = document.getElementById('theme-toggle');
const body = document.body;

if (localStorage.getItem('theme') === 'dark') {
    body.classList.add('dark');
    if (toggleBtn) toggleBtn.textContent = '☀️';
}

if (toggleBtn) {
    toggleBtn.addEventListener('click', () => {
        body.classList.toggle('dark');
        const isDark = body.classList.contains('dark');
        toggleBtn.textContent = isDark ? '☀️' : '🌙';
        localStorage.setItem('theme', isDark ? 'dark' : 'light');
    });
}

const leadForm = document.getElementById('leadForm');
let formMessageTimeout;

if (leadForm) {
    leadForm.addEventListener('submit', async (event) => {
        event.preventDefault();

        const messageElement = document.getElementById('form-msg');
        const submitButton = leadForm.querySelector('button[type="submit"]');
        const formData = new FormData(leadForm);
        const payload = Object.fromEntries(formData.entries());

        payload.consent = formData.has('consent');
        payload.source = 'website_form';

        if (messageElement) {
            window.clearTimeout(formMessageTimeout);
            messageElement.classList.remove('is-fading-out');
            messageElement.textContent = 'Sending your enquiry...';
            messageElement.style.color = 'orange';
        }
        if (submitButton) submitButton.disabled = true;

        try {
            const response = await fetch(`${API_BASE_URL}/leads`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            const result = await response.json().catch(() => ({}));
            if (!response.ok || !result.success) {
                const detail = result.message || result.detail;
                const validationMessage = Array.isArray(detail)
                    ? detail.map((item) => item.msg).filter(Boolean).join(' ')
                    : '';
                const errorMessage = typeof detail === 'string'
                    ? detail
                    : (validationMessage || 'Please check your details and try again.');
                throw new Error(errorMessage);
            }

            const isDuplicate = typeof result.message === 'string' && result.message.toLowerCase().includes('already have an enquiry');
            if (messageElement) {
                messageElement.textContent = isDuplicate
                    ? 'We already have an enquiry with these contact details. Our team will review it and get in touch with you.'
                    : 'Thank you! Your enquiry has been submitted successfully.';
                messageElement.style.color = isDuplicate ? '#b45309' : 'green';
                messageElement.classList.remove('is-fading-out');
                formMessageTimeout = window.setTimeout(() => {
                    messageElement.classList.add('is-fading-out');
                    window.setTimeout(() => {
                        messageElement.textContent = '';
                        messageElement.classList.remove('is-fading-out');
                    }, 400);
                }, 7000);
            }
            leadForm.reset();
        } catch (error) {
            if (messageElement) {
                messageElement.textContent = error.message || 'Unable to submit your enquiry. Please try again.';
                messageElement.style.color = 'red';
            }
        } finally {
            if (submitButton) submitButton.disabled = false;
        }
    });
}
