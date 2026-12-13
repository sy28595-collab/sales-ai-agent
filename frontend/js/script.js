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

        const reportsURL = API_URL.replace(
            /\/leads$/,
            "/dashboard/reports"
        );

        const [
            leadsResponse,
            summaryResponse,
            reportsResponse
        ] = await Promise.all([
            fetchWithAdminAuth(API_URL),
            fetchWithAdminAuth(summaryURL),
            fetchWithAdminAuth(reportsURL)
        ]);

        if (
            !leadsResponse.ok ||
            !summaryResponse.ok ||
            !reportsResponse.ok
        ) {
            throw new Error("Unable to fetch dashboard data");
        }

        const leadsPayload = await leadsResponse.json();
        const summaryPayload = await summaryResponse.json();
        const reportsPayload = await reportsResponse.json();

        const leads = Array.isArray(leadsPayload.data)
            ? leadsPayload.data
            : Array.isArray(leadsPayload.data?.data)
            ? leadsPayload.data.data
            : [];

        const summary = summaryPayload.data ?? summaryPayload;
        const reports = reportsPayload.data ?? reportsPayload;

        displayLeads(leads);
        updateStatistics(summary);
        updateReports(reports);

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
            `<tr><td colspan="6">No leads found</td></tr>`;
        return;
    }

    leads.forEach(lead => {
        const row = document.createElement("tr");

        const values = [
           lead.customer?.name ?? "-",
           lead.customer?.company ?? "-",
           lead.source ?? "-",
           lead.status ?? "-",
           lead.category ?? "-",
           lead.assigned_to ?? "-"
    ];

        values.forEach(value => {
            const cell = document.createElement("td");
            cell.textContent = value;
            row.appendChild(cell);
        });

        // Actions column
        const actionCell = document.createElement("td");

        const viewButton = document.createElement("button");
        viewButton.textContent = "View Details";
        viewButton.type = "button";

        viewButton.addEventListener("click", () => {
            viewLeadDetails(lead.id);
        });

        
actionCell.appendChild(viewButton);

// Assign Lead button
const assignButton = document.createElement("button");
assignButton.textContent = "Assign Lead";
assignButton.type = "button";

assignButton.addEventListener("click", async () => {
    const assignedTo = prompt("Enter the team member's name:");

    if (!assignedTo || !assignedTo.trim()) {
        return;
    }

    const reason = prompt("Enter assignment reason:") || "";

    try {
        const response = await fetchWithAdminAuth(
            `${API_URL}/${lead.id}/assign`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    assigned_to: assignedTo.trim(),
                    assigned_by: "Admin",
                    reason: reason.trim()
                })
            }
        );

        if (!response.ok) {
            throw new Error("Assignment failed");
        }

        alert("Lead assigned successfully!");

        await loadDashboard();

    } catch (error) {
        console.error("Assignment error:", error);
        alert("Unable to assign lead. Please try again.");
    }
});

actionCell.appendChild(assignButton);


// Change Status button
const statusButton = document.createElement("button");
statusButton.textContent = "Change Status";
statusButton.type = "button";

statusButton.addEventListener("click", async () => {
    const newStatus = prompt(
        "Enter new status:\nnew, in_progress, qualified, disqualified, converted, closed",
        lead.status || "new"
    );

    if (!newStatus) return;

    const validStatuses = [
        "new",
        "in_progress",
        "qualified",
        "disqualified",
        "converted",
        "closed"
    ];

    if (!validStatuses.includes(newStatus.trim().toLowerCase())) {
        alert("Invalid status. Please enter a valid status.");
        return;
    }

    const reason = prompt("Enter reason for status change:") || "";

    try {
        const response = await fetchWithAdminAuth(
            `${API_URL}/${lead.id}/status`,
            {
                method: "PATCH",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    status: newStatus.trim().toLowerCase(),
                    changed_by: "Admin",
                    reason: reason.trim()
                })
            }
        );

        if (!response.ok) {
            throw new Error("Status update failed");
        }

        alert("Lead status updated successfully!");
        await loadDashboard();

    } catch (error) {
        console.error("Status update error:", error);
        alert("Unable to update lead status. Please try again.");
    }
});

actionCell.appendChild(statusButton);

row.appendChild(actionCell);


        tableBody.appendChild(row);
    });
}



async function viewLeadDetails(leadId) {
    try {
        const response = await fetchWithAdminAuth(`${API_URL}/${leadId}`);

        if (!response.ok) {
            throw new Error("Unable to fetch lead details");
        }

        const payload = await response.json();
        const lead = payload.data ?? payload;
        const notes = lead.notes ?? [];

        const notesText = notes.length
            ? notes.map((note, index) =>
                `${index + 1}. ${note.content}\nBy: ${note.author ?? "Unknown"}\nDate: ${note.created_at ?? "-"}`
              ).join("\n\n")
            : "No notes added yet.";

        alert(
            `Lead Details\n\n` +
            `Name: ${lead.customer?.name ?? "-"}\n` +
            `Email: ${lead.customer?.email ?? "-"}\n` +
            `Phone: ${lead.customer?.phone ?? "-"}\n` +
            `Company: ${lead.customer?.company ?? "-"}\n` +
            `Score: ${lead.score ?? "-"}\n` +
            `Category: ${lead.category ?? "-"}\n` +
            `Status: ${lead.status ?? "-"}\n` +
            `Pipeline: ${lead.pipeline_stage ?? "-"}\n` +
            `Assigned To: ${lead.assigned_to ?? "-"}\n\n` +
            `NOTES (${notes.length})\n\n${notesText}`
        );

        const noteContent = prompt("Enter a new note for this lead:");

        if (noteContent && noteContent.trim()) {
            const noteResponse = await fetchWithAdminAuth(
                `${API_URL}/${leadId}/notes`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        content: noteContent.trim(),
                        author: "Admin"
                    })
                }
            );

            if (!noteResponse.ok) {
                throw new Error("Unable to save lead note");
            }

            alert("Note added successfully!");
        }

    } catch (error) {
        console.error("Lead details error:", error);
        alert(error.message || "Unable to load lead details.");
    }
}


// Update dashboard statistics
function updateStatistics(summary) {
    const totalLeads = summary.total_leads ?? 0;
    const statusCounts = summary.by_status || {};

    document.getElementById("totalLeads").textContent =
        totalLeads;

    document.getElementById("newLeads").textContent =
        statusCounts.new ?? 0;

    document.getElementById("qualifiedLeads").textContent =
        statusCounts.qualified ?? 0;

    document.getElementById("convertedLeads").textContent =
        summary.converted_leads ?? 0;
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

        const payload = await response.json();

    const leads = Array.isArray(payload.data)
    ? payload.data
    : Array.isArray(payload.data?.data)
    ? payload.data.data
    : Array.isArray(payload.data?.leads)
    ? payload.data.leads
    : Array.isArray(payload.leads)
    ? payload.leads
    : [];

        displayLeads(leads);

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


function updateReports(summary) {

    // Total leads
    document.getElementById("reportTotal").textContent =
        summary.total_leads ?? 0;

    // Conversion rate
    document.getElementById("conversionRate").textContent =
        `${summary.conversion_rate ?? 0}%`;

    // Number of unique lead sources
    const sources = summary.by_source || {};

    document.getElementById("sourceCount").textContent =
        Object.keys(sources).length;

    // Converted leads
    document.getElementById("reportConverted").textContent =
        summary.converted_leads ?? 0;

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
    displayCounts("statusReport", summary.by_status || {});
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


