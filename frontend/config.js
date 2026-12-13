window.APP_CONFIG = {
    API_BASE_URL: window.location.hostname === "127.0.0.1" ||
                  window.location.hostname === "localhost"
        ? "http://127.0.0.1:8001/api/v1"
        : "https://sales-ai-agent-guab.onrender.com/api/v1"
};