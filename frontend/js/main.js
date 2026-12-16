// Shared API configuration and site interactions.
// Accessible responsive navigation menu.
const navToggle = document.querySelector('.nav-toggle');
const primaryNavigation = document.getElementById('primary-navigation');

if (navToggle && primaryNavigation) {
    const closeNavigation = () => {
        navToggle.setAttribute('aria-expanded', 'false');
        navToggle.setAttribute('aria-label', 'Open navigation menu');
        primaryNavigation.classList.remove('is-open');
    };

    navToggle.addEventListener('click', () => {
        const isOpen = navToggle.getAttribute('aria-expanded') === 'true';
        navToggle.setAttribute('aria-expanded', String(!isOpen));
        navToggle.setAttribute('aria-label', isOpen ? 'Open navigation menu' : 'Close navigation menu');
        primaryNavigation.classList.toggle('is-open', !isOpen);
    });

    primaryNavigation.querySelectorAll('a').forEach((link) => {
        link.addEventListener('click', closeNavigation);
    });

    document.addEventListener('click', (event) => {
        if (!event.target.closest('.site-header .navbar')) closeNavigation();
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') {
            closeNavigation();
            navToggle.focus();
        }
    });

    window.addEventListener('resize', () => {
        if (window.innerWidth > 850) closeNavigation();
    });
}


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

        const emailInput = leadForm.querySelector('[name="email"]');
        const phoneInput = leadForm.querySelector('[name="phone"]');
        const email = (emailInput?.value || '').trim();
        const phone = (phoneInput?.value || '').trim();
        const validEmail = /^[A-Za-z0-9.!#$%&'*+/=?^`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$/.test(email);
        const phoneDigits = phone.replace(/\D/g, '');
        const normalizedIndianDigits = phoneDigits.length === 12 && phoneDigits.startsWith('91')
            ? phoneDigits.slice(2)
            : phoneDigits.length === 11 && phoneDigits.startsWith('0')
                ? phoneDigits.slice(1)
                : phoneDigits;
        const validPhone = /^[6-9]\d{9}$/.test(normalizedIndianDigits)
            && /^[+]?[-\d\s().]+$/.test(phone);

        if ((!email && !phone) || (email && !validEmail) || (phone && !validPhone)) {
            if (messageElement) {
                messageElement.textContent = !email && !phone
                    ? 'Please provide either a valid email address or a valid 10-digit Indian mobile number.'
                    : email && !validEmail
                        ? 'Please enter a valid email address, or clear it and provide a valid phone number.'
                        : 'Please enter a valid 10-digit Indian mobile number (optionally with +91).';
                messageElement.style.color = 'red';
            }
            (email && !validEmail ? emailInput : phoneInput)?.focus();
            return;
        }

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
