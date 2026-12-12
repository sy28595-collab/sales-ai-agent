const API_BASE_URL = window.APP_CONFIG.API_BASE_URL;
const API_URL = `${API_BASE_URL}/leads`;

function getAdminApiKey() {
    let apiKey = sessionStorage.getItem("admin_api_key");

    if (!apiKey) {
        apiKey = prompt("Enter your Admin API Key:");

        if (apiKey) {
            sessionStorage.setItem("admin_api_key", apiKey.trim());
        }
    }

    return apiKey;
}

async function fetchWithAdminAuth(url, options = {}) {
    const apiKey = getAdminApiKey();

    if (!apiKey) {
        throw new Error("Admin API Key is required.");
    }

    return fetch(url, {
        ...options,
        headers: {
            ...options.headers,
            "X-API-Key": apiKey
        }
    });
}

// Load dashboard data

// Load dashboard data
async function loadDashboard() {
    try {
        const summaryURL = API_URL.replace(
            /\/leads$/,
            "/dashboard/summary"
        );

        const [leadsResponse, summaryResponse] = await Promise.all([
            fetchWithAdminAuth(API_URL),
            fetchWithAdminAuth(summaryURL)
        ]);

        if (!leadsResponse.ok || !summaryResponse.ok) {
            throw new Error("Unable to fetch dashboard data");
        }
        const leadsPayload = await leadsResponse.json();
        const summaryPayload = await summaryResponse.json();

        const data = leadsPayload.data ?? leadsPayload;
        const summary = summaryPayload.data ?? summaryPayload;

        const leads = data.data || [];

        const uniqueResults = leads.filter(
        lead => !lead.is_duplicate
        );

        displayLeads(uniqueResults);
        updateStatistics(uniqueResults, leads.length);
        updateReports(uniqueResults);

        displayLeads(uniqueResults);
        updateStatistics(uniqueResults, leads.length);

        // Reports use full-dataset backend summary
        updateReports(summary);

    } catch (error) {
        console.error("Dashboard error:", error);

        document.getElementById("leadTableBody").innerHTML =
            '<tr><td colspan="5">Unable to load dashboard data. Check backend connection.</td></tr>';
    }
}


// Display leads in table
function displayLeads(leads) {
    const tableBody = document.getElementById("leadTableBody");

    tableBody.innerHTML = "";

    if (!leads || leads.length === 0) {
        tableBody.innerHTML =
            `<tr><td colspan="5">No leads found</td></tr>`;
        return;
    }

    leads.forEach(lead => {
        const row = document.createElement("tr");

        const values = [
            lead.customer?.name ?? "-",
            lead.customer?.company ?? "-",
            lead.source ?? "-",
            lead.status ?? "-",
            lead.category ?? "-"
];

        values.forEach(value => {
            const cell = document.createElement("td");
            cell.textContent = value;
            row.appendChild(cell);
        });

        tableBody.appendChild(row);
    });
}

// Update dashboard statistics
function updateStatistics(leads, total) {
    document.getElementById("totalLeads").textContent = total;

    document.getElementById("newLeads").textContent =
        leads.filter(lead =>
            (lead.status || "").toLowerCase() === "new"
        ).length;

    document.getElementById("qualifiedLeads").textContent =
    leads.filter(lead =>
        (lead.status || "").toLowerCase() === "qualified"
    ).length;

    document.getElementById("convertedLeads").textContent =
        leads.filter(lead =>
            (lead.status || "").toLowerCase() === "converted"
        ).length;
}

// Search leads

async function searchLeads() {
    const searchValue = document.getElementById("searchInput").value;
    const status = document.getElementById("statusFilter").value;
    const category = document.getElementById("categoryFilter").value;
    const source = document.getElementById("sourceFilter").value;

    try {
        const params = new URLSearchParams();

        if (searchValue) params.append("search", searchValue);
        if (status) params.append("status", status);
        if (category) params.append("category", category);
        if (source) params.append("source", source);

        const response = await fetchWithAdminAuth(
            `${API_URL}?${params.toString()}`
        );

        if (!response.ok) {
            throw new Error("Filter request failed");
        }

        const data = await response.json();

        const leads = data.data || [];

        const uniqueResults = leads.filter(
        lead => !lead.is_duplicate
        );

        displayLeads(uniqueResults);
        updateStatistics(uniqueResults, leads.length);
        updateReports(uniqueResults);

        } catch (error) {
    console.error("Search/filter error:", error);

    document.getElementById("leadTableBody").innerHTML =
        '<tr><td colspan="5">Unable to load leads. Please try again.</td></tr>';
}
}


// Initialize dashboard
document.addEventListener("DOMContentLoaded", () => {
    loadDashboard();

    document.getElementById("searchInput")
        .addEventListener("input", searchLeads);
        document.getElementById("statusFilter")
    .addEventListener("change", searchLeads);

document.getElementById("categoryFilter")
    .addEventListener("change", searchLeads);

document.getElementById("sourceFilter")
    .addEventListener("change", searchLeads);
});


// Reports functionality - uses full backend summary
function updateReports(summary) {

    // Total eligible leads (duplicates excluded)
    document.getElementById("reportTotal").textContent =
        summary.eligible_leads ?? 0;

    // Conversion rate calculated by backend
    document.getElementById("conversionRate").textContent =
        `${summary.conversion_rate ?? 0}%`;

    // Unique lead sources
    const sources = summary.by_source || {};

    document.getElementById("sourceCount").textContent =
        Object.keys(sources).length;

    // Display report counts
    function displayCounts(elementId, counts) {
        const container = document.getElementById(elementId);

        if (!container) return;

        container.innerHTML = "";

        if (Object.keys(counts).length === 0) {
            const p = document.createElement("p");
            p.textContent = "No data available";
            container.appendChild(p);
            return;
        }

        Object.entries(counts).forEach(([name, count]) => {
            const p = document.createElement("p");
            p.textContent = `${name}: ${count}`;
            container.appendChild(p);
        });
    }

    displayCounts("sourceReport", summary.by_source || {});
    displayCounts("categoryReport", summary.by_category || {});
    displayCounts("pipelineReport", summary.by_pipeline_stage || {});
}


   
// Sidebar navigation
document.querySelectorAll(".nav-link").forEach(link => {
    link.addEventListener("click", function(event) {
        event.preventDefault();

        const page = this.dataset.page;

       const dashboardStats = document.getElementById("dashboardStats");
const leadsSection = document.getElementById("leadsSection");
const reportsSection = document.getElementById("reportsSection");
const settingsSection = document.getElementById("settingsSection");
const pageHeader = document.getElementById("pageHeader");

if (dashboardStats) {
    dashboardStats.style.display =
        page === "dashboard" ? "grid" : "none";
}

if (leadsSection) {
    leadsSection.style.display =
        page === "leads" ? "block" : "none";
}

if (reportsSection) {
    reportsSection.style.display =
        page === "reports" ? "block" : "none";
}

if (settingsSection) {
    settingsSection.style.display =
        page === "settings" ? "block" : "none";
}

if (pageHeader) {
    pageHeader.style.display =
        page === "reports" || page === "settings" ? "none" : "block";
}
        document.querySelectorAll(".nav-link").forEach(item => {
            item.classList.remove("active");
        });

        this.classList.add("active");
    });
});

function toggleSidebar() {
    const sidebar = document.querySelector(".sidebar");

    if (sidebar) {
        sidebar.classList.toggle("active");
    }
}


// Sidebar navigation
document.querySelectorAll(".nav-link").forEach(link => {
    link.addEventListener("click", function (event) {
        event.preventDefault();

        const page = this.dataset.page;

        const sections = {
            dashboard: "dashboardStats",
            leads: "leadsSection",
            reports: "reportsSection",
            settings: "settingsSection"
        };

        // Hide all sections
        Object.values(sections).forEach(sectionId => {
            const section = document.getElementById(sectionId);
            if (section) {
                section.style.display = "none";
            }
        });

        // Show selected section
        const selectedSection = document.getElementById(sections[page]);

        if (selectedSection) {
            selectedSection.style.display = "block";
        }

        // Update active sidebar link
        document.querySelectorAll(".nav-link").forEach(item => {
            item.classList.remove("active");
        });

        this.classList.add("active");
    });
});

// CRM Sidebar Navigation
document.querySelectorAll(".nav-link").forEach(link => {
    link.addEventListener("click", function (event) {
        event.preventDefault();

        const page = this.dataset.page;

        const sections = {
            dashboard: "dashboardStats",
            leads: "leadsSection",
            reports: "reportsSection",
            settings: "settingsSection"
        };

        // Hide all sections
        Object.values(sections).forEach(sectionId => {
            const section = document.getElementById(sectionId);
            if (section) {
                section.style.display = "none";
            }
        });

        // Show selected section
        const selectedSection = document.getElementById(sections[page]);

        if (selectedSection) {
            selectedSection.style.display = "block";
        }

        // Update active sidebar link
        document.querySelectorAll(".nav-link").forEach(item => {
            item.classList.remove("active");
        });

        this.classList.add("active");
    });
});