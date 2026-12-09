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

        const inputs = leadForm.querySelectorAll('input, select, textarea');
        const data = {
            name: inputs[0].value,
            email: inputs[1].value,
            phone: inputs[2].value,
            company: inputs[3].value,
            service: leadForm.querySelector('select').value,
            message: leadForm.querySelector('textarea').value,
            consent: true
        };

        const msg = document.getElementById('form-msg');
        msg.textContent = 'Sending...';
        msg.style.color = 'orange';

        try {
            const res = await fetch('http://127.0.0.1:8000/api/v1/leads', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });

            const result = await res.json();

            if (result.success) {
                msg.textContent = '✅ Thank you! Your lead has been saved.';
                msg.style.color = 'green';
                leadForm.reset();
            } else {
                msg.textContent = '❌ ' + result.message;
                msg.style.color = 'red';
            }
        } catch (err) {
            msg.textContent = '❌ Backend is not running. Please start FastAPI server.';
            msg.style.color = 'red';
        }
    });
}