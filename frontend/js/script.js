const API_URL = "http://127.0.0.1:8000/api/crm/leads";

// Load dashboard data
async function loadDashboard() {
    try {
        const response = await fetch(API_URL);

        if (!response.ok) {
            throw new Error("Unable to fetch leads");
        }

        const data = await response.json();
        console.log("API Total:", data.total);
        console.log("Leads received:", data.leads);
        console.log("Actual count:", data.leads.length);
        console.log("Leads Array Length:", data.leads.length);

        displayLeads(data.leads);
        updateStatistics(data.leads, data.total);
        updateReports(data.leads);

    } catch (error) {
        console.error("Dashboard error:", error);
        document.getElementById("leadTableBody").innerHTML =
            `<tr><td colspan="5">Unable to load leads. Check backend connection.</td></tr>`;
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
    document.getElementById("totalLeads").textContent = leads.length;;

    document.getElementById("newLeads").textContent =
        leads.filter(lead =>
            (lead.status || "").toLowerCase() === "new"
        ).length;

    document.getElementById("qualifiedLeads").textContent =
        leads.filter(lead =>
            (lead.category || "").toLowerCase() === "qualified"
        ).length;

    document.getElementById("convertedLeads").textContent =
        leads.filter(lead =>
            (lead.status || "").toLowerCase() === "converted"
        ).length;
}

// Search leads
async function searchLeads() {
    const searchValue =
        document.getElementById("searchInput").value;

    try {
        const response = await fetch(
            `${API_URL}?search=${encodeURIComponent(searchValue)}`
        );

        if (!response.ok) {
            throw new Error("Search failed");
        }

        const data = await response.json();
        displayLeads(data.leads);

    } catch (error) {
        console.error("Search error:", error);
    }
}

// Initialize dashboard
document.addEventListener("DOMContentLoaded", () => {
    loadDashboard();

    document.getElementById("searchInput")
        .addEventListener("input", searchLeads);
});

// Reports functionality
function updateReports(leads) {

    // Count leads by field
    function countBy(field) {
        const counts = {};

        leads.forEach(lead => {
            const value = lead[field] || "Uncategorized";
            counts[value] = (counts[value] || 0) + 1;
        });

        return counts;
    }

    // Display report counts
    function displayCounts(elementId, counts) {
        const container = document.getElementById(elementId);

        if (!container) return;

        container.innerHTML = "";

        Object.entries(counts).forEach(([name, count]) => {
            const p = document.createElement("p");
            p.textContent = `${name}: ${count}`;
            container.appendChild(p);
        });
    }

    // Total leads
    document.getElementById("reportTotal").textContent = leads.length;

    // Converted leads
    const converted = leads.filter(lead =>
        (lead.status || "").toLowerCase() === "converted"
    ).length;

    // Conversion rate
    const conversionRate = leads.length
        ? ((converted / leads.length) * 100).toFixed(1)
        : 0;

    document.getElementById("conversionRate").textContent =
        `${conversionRate}%`;

    // Unique lead sources
    const sources = new Set(
        leads.map(lead => lead.source).filter(Boolean)
    );

    // Display unique lead sources
document.getElementById("sourceCount").textContent = sources.size;

// Display source-wise report
displayCounts("sourceReport", countBy("source"));

// Display category-wise report
displayCounts("categoryReport", countBy("category"));

// Display pipeline-wise report
displayCounts("pipelineReport", countBy("pipeline_stage"));

}

    document.getElementById("sourceCount").textContent =
        sources.size;

    // Detailed reports
    displayCounts("sourceReport", countBy("source"));
    displayCounts("categoryReport", countBy("category"));
    displayCounts("pipelineReport", countBy("pipeline_stage"));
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
