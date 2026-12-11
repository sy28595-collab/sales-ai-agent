// Dark/Light Mode Toggle
const toggleBtn = document.getElementById('theme-toggle');
const body = document.body;

// Pehle se saved theme check karo
if (localStorage.getItem('theme') === 'dark') {
    body.classList.add('dark');
    if (toggleBtn) toggleBtn.textContent = '☀️';
}

if (toggleBtn) {
    toggleBtn.addEventListener('click', () => {
        body.classList.toggle('dark');
        if (body.classList.contains('dark')) {
            toggleBtn.textContent = '☀️';
            localStorage.setItem('theme', 'dark');
        } else {
            toggleBtn.textContent = '🌙';
            localStorage.setItem('theme', 'light');
        }
    });
}

// Lead Form - Connected to FastAPI
const leadForm = document.getElementById('leadForm');
if (leadForm) {
    leadForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const formData = new FormData(leadForm);
        const data = Object.fromEntries(formData.entries());
        data.consent = formData.has('consent');
       const apiMeta = document.querySelector(
    'meta[name="sales-ai-api-base-url"]'
);

const apiBaseUrl = apiMeta && apiMeta.content
    ? apiMeta.content.trim().replace(/\/+$/, '')
    : 'http://127.0.0.1:8000/api/v1';

        const msg = document.getElementById('form-msg');
        msg.textContent = 'Sending...';
        msg.style.color = 'orange';

        try {
            const res = await fetch(`${apiBaseUrl}/leads`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });

            const result = await res.json();

            if (res.ok && result.success) {
                msg.textContent = '✅ Thank you! Your lead has been saved.';
                msg.style.color = 'green';
                leadForm.reset();
            } else {
                msg.textContent = '❌ ' + result.message;
                msg.style.color = 'red';
            }
        } catch (error) {
            msg.textContent = '❌ Could not connect to the API. Check the API URL and try again.';
            msg.style.color = 'red';
        }
    });
}