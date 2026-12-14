// Keep the public website, chatbot and CRM dashboard on the same API origin.
// The local FastAPI development server runs on port 8000.
(() => {
    const localHosts = ["localhost", "127.0.0.1", "[::1]", ""];
    const isLocal = window.location.protocol === "file:" || localHosts.includes(window.location.hostname);

    window.APP_CONFIG = {
        API_BASE_URL: isLocal
            ? "http://127.0.0.1:8000/api/v1"
            : "https://sales-ai-agent-guab.onrender.com/api/v1"
    };
})();
