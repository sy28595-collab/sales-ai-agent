/* =========================================================
   SalesAI CRM dashboard
   Plain JavaScript, no build step. All data shown on screen is
   inserted with textContent (never innerHTML) to prevent XSS.
   ========================================================= */
(function () {
    "use strict";

    // ---------- Configuration ----------
    const LOCAL_HOSTS = ["localhost", "127.0.0.1", "[::1]", ""];
    const isLocalPage = LOCAL_HOSTS.includes(window.location.hostname) || window.location.protocol === "file:";
    const configuredApi = (window.APP_CONFIG && window.APP_CONFIG.API_BASE_URL) || "";
    // When the dashboard is opened from your own computer, talk to the local backend.
    const API_BASE = (isLocalPage ? "http://127.0.0.1:8000/api/v1" : configuredApi || "/api/v1").replace(/\/+$/, "");

    // Mirrors backend/models/constants.py
    const STATUSES = ["new", "in_progress", "qualified", "disqualified", "converted", "closed"];
    const CATEGORIES = ["Hot", "Warm", "Nurture", "Disqualified"];
    const SOURCES = ["website_form", "chat", "manual"];
    const STAGES = ["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"];

    const LABELS = {
        new: "New", in_progress: "In progress", qualified: "Qualified", disqualified: "Disqualified",
        converted: "Converted", closed: "Closed", contacted: "Contacted", proposal: "Proposal",
        negotiation: "Negotiation", won: "Won", lost: "Lost",
        website_form: "Website", chat: "Chat", manual: "Manual",
        Hot: "Hot", Warm: "Warm", Nurture: "Nurture", Disqualified: "Disqualified", Unscored: "Unscored",
        None: "Unscored", null: "Unscored",
    };
    const CATEGORY_COLORS = { Hot: "#f43f5e", Warm: "#f59e0b", Nurture: "#3b82f6", Disqualified: "#a8a29e", Unscored: "#d6d3d1" };
    const SOURCE_COLORS = { website_form: "linear-gradient(90deg,#f97316,#fb923c)", chat: "linear-gradient(90deg,#ec4899,#f472b6)", manual: "linear-gradient(90deg,#8b5cf6,#a78bfa)" };
    const STATUS_COLORS = {
        new: "#3b82f6", in_progress: "#f59e0b", qualified: "#8b5cf6", disqualified: "#a8a29e", converted: "#22c55e", closed: "#78716c",
    };
    const STAGE_GRADIENT = "linear-gradient(90deg,#f97316,#ec4899)";

    const STORAGE = {
        key: "crm_admin_key",
        theme: "crm_theme",
        pageSize: "crm_page_size",
        agent: "crm_agent_name",
        filters: "crm_lead_filters",
    };
    const MAX_API_LIMIT = 100; // backend caps limit at 100 per request
    const MAX_EXPORT_ROWS = 10000;
    const AUTO_REFRESH_MS = 60000;

    // ---------- Small helpers ----------
    const $ = (selector, root = document) => root.querySelector(selector);
    const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

    /** Create an element. Text children are always inserted as text, never HTML. */
    function el(tag, attrs, ...children) {
        const node = document.createElement(tag);
        if (attrs) {
            for (const [name, value] of Object.entries(attrs)) {
                if (value === null || value === undefined || value === false) continue;
                if (name === "class") node.className = value;
                else if (name === "text") node.textContent = value;
                else if (name === "style" && typeof value === "object") {
                    for (const [prop, val] of Object.entries(value)) {
                        // CSS custom properties (--x) only work through setProperty.
                        if (prop.startsWith("--")) node.style.setProperty(prop, val);
                        else node.style[prop] = val;
                    }
                }
                else if (name.startsWith("on") && typeof value === "function") node.addEventListener(name.slice(2), value);
                else if (name === "dataset") Object.assign(node.dataset, value);
                else node.setAttribute(name, value === true ? "" : String(value));
            }
        }
        for (const child of children.flat()) {
            if (child === null || child === undefined || child === false) continue;
            node.append(child instanceof Node ? child : document.createTextNode(String(child)));
        }
        return node;
    }

    // Static, trusted SVG markup only.
    const ICONS = {
        check: '<path d="M5 12l5 5L20 7"/>',
        x: '<path d="M18 6L6 18M6 6l12 12"/>',
        info: '<circle cx="12" cy="12" r="9"/><path d="M12 8h.01M11 12h1v4h1"/>',
        alert: '<path d="M12 9v4M12 17h.01M10.3 3.9L1.8 18a2 2 0 001.7 3h17a2 2 0 001.7-3L13.7 3.9a2 2 0 00-3.4 0z"/>',
        inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5.1L2 12v6a2 2 0 002 2h16a2 2 0 002-2v-6l-3.5-6.9A2 2 0 0016.8 4H7.2a2 2 0 00-1.7 1.1z"/>',
        search: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
        wifi: '<path d="M1 1l22 22M16.7 11.1A10.9 10.9 0 0119 12.6M5 12.6a10.9 10.9 0 015.2-2.5M10.7 5a16 16 0 0112.3 3.6M1 8.6a16 16 0 014.7-2.9M8.5 16.1a5 5 0 017 0M12 20h.01"/>',
        mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
        phone: '<path d="M22 16.9v3a2 2 0 01-2.2 2 19.8 19.8 0 01-8.6-3.1 19.5 19.5 0 01-6-6A19.8 19.8 0 012.1 4.2 2 2 0 014.1 2h3a2 2 0 012 1.7c.1.9.4 1.8.7 2.7a2 2 0 01-.5 2.1L8 9.8a16 16 0 006 6l1.3-1.3a2 2 0 012.1-.4c.9.3 1.8.6 2.7.7a2 2 0 011.7 2z"/>',
        link: '<path d="M10 13a5 5 0 007.5.5l3-3a5 5 0 00-7-7l-1.7 1.7M14 11a5 5 0 00-7.5-.5l-3 3a5 5 0 007 7l1.7-1.7"/>',
    };
    function icon(name, className) {
        const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        svg.setAttribute("viewBox", "0 0 24 24");
        svg.setAttribute("aria-hidden", "true");
        if (className) svg.setAttribute("class", className);
        svg.innerHTML = ICONS[name] || "";
        return svg;
    }

    const label = (value) => (value === null || value === undefined || value === "" ? "—" : LABELS[value] || String(value).replace(/_/g, " "));
    const fmtNumber = (n) => new Intl.NumberFormat().format(Number(n) || 0);

    function parseDate(value) {
        if (!value) return null;
        // Backend times are UTC; treat a timestamp without an offset as UTC.
        const text = /[zZ]|[+-]\d\d:?\d\d$/.test(value) ? value : `${value}Z`;
        const date = new Date(text);
        return Number.isNaN(date.getTime()) ? null : date;
    }
    function fmtDate(value) {
        const date = parseDate(value);
        return date ? date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—";
    }
    const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
    function fmtRelative(value) {
        const date = parseDate(value);
        if (!date) return "—";
        const seconds = Math.round((date.getTime() - Date.now()) / 1000);
        const units = [["year", 31536000], ["month", 2592000], ["week", 604800], ["day", 86400], ["hour", 3600], ["minute", 60]];
        for (const [unit, size] of units) {
            if (Math.abs(seconds) >= size) return rtf.format(Math.round(seconds / size), unit);
        }
        return "just now";
    }

    function initials(name) {
        const clean = String(name || "?").replace(/\(.*?\)/g, "").trim();
        const parts = clean.split(/\s+/).filter(Boolean);
        return ((parts[0] || "?")[0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
    }
    const AVATAR_PAIRS = [["#f97316", "#ec4899"], ["#8b5cf6", "#ec4899"], ["#f59e0b", "#f97316"], ["#06b6d4", "#3b82f6"], ["#10b981", "#06b6d4"], ["#e11d48", "#f97316"]];
    function avatar(name) {
        let hash = 0;
        for (const ch of String(name || "")) hash = (hash * 31 + ch.charCodeAt(0)) | 0;
        const [a1, a2] = AVATAR_PAIRS[Math.abs(hash) % AVATAR_PAIRS.length];
        return el("span", { class: "avatar", "aria-hidden": "true", style: { "--a1": a1, "--a2": a2 } }, initials(name));
    }

    function debounce(fn, wait) {
        let timer;
        return (...args) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), wait); };
    }

    const storage = {
        get(store, key) { try { return store.getItem(key); } catch { return null; } },
        set(store, key, value) { try { store.setItem(key, value); } catch { /* storage unavailable */ } },
        remove(store, key) { try { store.removeItem(key); } catch { /* storage unavailable */ } },
    };

    function animateNumber(node, target, { suffix = "", decimals = 0 } = {}) {
        const end = Number(target) || 0;
        const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        const fmt = (v) => `${v.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}${suffix}`;
        if (reduce) { node.textContent = fmt(end); return; }
        const start = performance.now();
        const duration = 700;
        const step = (now) => {
            const t = Math.min(1, (now - start) / duration);
            const eased = 1 - Math.pow(1 - t, 3);
            node.textContent = fmt(end * eased);
            if (t < 1) requestAnimationFrame(step);
        };
        requestAnimationFrame(step);
    }

    // ---------- Toasts ----------
    function toast(message, type = "info", timeout = 4200) {
        const container = $("#toasts");
        const iconName = type === "success" ? "check" : type === "error" ? "alert" : "info";
        const close = el("button", { type: "button", "aria-label": "Dismiss" }, icon("x"));
        const node = el("div", { class: `toast toast-${type}` },
            el("span", { class: "toast-icon" }, icon(iconName)),
            el("p", { text: message }),
            close);
        const remove = () => {
            node.classList.add("is-leaving");
            node.addEventListener("animationend", () => node.remove(), { once: true });
        };
        close.addEventListener("click", remove);
        container.append(node);
        while (container.children.length > 4) container.firstElementChild.remove();
        if (timeout) setTimeout(remove, timeout);
    }

    // ---------- API ----------
    class ApiError extends Error {
        constructor(message, status) { super(message); this.status = status; }
    }

    const auth = {
        key: storage.get(sessionStorage, STORAGE.key) || storage.get(localStorage, STORAGE.key),
        remembered: Boolean(storage.get(localStorage, STORAGE.key)),
        save(key, remember) {
            this.key = key;
            this.remembered = remember;
            storage.set(sessionStorage, STORAGE.key, key);
            if (remember) storage.set(localStorage, STORAGE.key, key);
            else storage.remove(localStorage, STORAGE.key);
        },
        clear() {
            this.key = null;
            storage.remove(sessionStorage, STORAGE.key);
            storage.remove(localStorage, STORAGE.key);
        },
    };

    function unwrap(body) {
        // Lead/notification routes wrap results as {success, message, data, meta};
        // CRM routes return the object directly.
        if (body && typeof body === "object" && "success" in body && "data" in body) return body.data;
        return body;
    }

    async function api(path, { method = "GET", body, params, signal, key = auth.key, raw = false } = {}) {
        const url = new URL(API_BASE + path, window.location.href);
        if (params) {
            for (const [name, value] of Object.entries(params)) {
                if (value !== undefined && value !== null && value !== "") url.searchParams.set(name, value);
            }
        }
        const headers = { Accept: "application/json" };
        if (key) headers["X-API-Key"] = key;
        if (body !== undefined) headers["Content-Type"] = "application/json";

        let response;
        try {
            response = await fetch(url, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined, signal });
        } catch (error) {
            if (error.name === "AbortError") throw error;
            throw new ApiError("Can't reach the server. Check your connection, or wait a moment if it's starting up.", 0);
        }

        let payload = null;
        const text = await response.text();
        if (text) { try { payload = JSON.parse(text); } catch { payload = null; } }

        if (!response.ok) {
            let message = (payload && (payload.message || (typeof payload.detail === "string" && payload.detail))) || `Request failed (${response.status})`;
            if (response.status === 422 && payload && payload.meta && Array.isArray(payload.meta.errors) && payload.meta.errors[0]) {
                message = `${message}: ${payload.meta.errors[0].msg}`;
            }
            if (response.status === 401 && key === auth.key && auth.key) handleExpiredSession();
            throw new ApiError(message, response.status);
        }
        return raw ? payload : unwrap(payload);
    }

    // ---------- Theme ----------
    function currentThemeChoice() { return storage.get(localStorage, STORAGE.theme) || "system"; }
    function applyTheme(choice) {
        const dark = choice === "dark" || (choice === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
        document.documentElement.classList.toggle("dark", dark);
        $$("[data-theme-choice]").forEach((btn) => btn.setAttribute("aria-checked", String(btn.dataset.themeChoice === choice)));
    }
    function setTheme(choice) {
        if (choice === "system") storage.remove(localStorage, STORAGE.theme);
        else storage.set(localStorage, STORAGE.theme, choice);
        applyTheme(choice);
    }
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
        if (currentThemeChoice() === "system") applyTheme("system");
    });

    // ---------- State ----------
    const savedFilters = (() => { try { return JSON.parse(storage.get(sessionStorage, STORAGE.filters)) || {}; } catch { return {}; } })();
    const state = {
        page: "dashboard",
        summary: null,
        leads: {
            search: savedFilters.search || "",
            status: savedFilters.status || "",
            category: savedFilters.category || "",
            source: savedFilters.source || "",
            stage: savedFilters.stage || "",
            sort: savedFilters.sort || "created_at:desc",
            includeDuplicates: Boolean(savedFilters.includeDuplicates),
            pageIndex: 0,
            pageSize: Number(storage.get(localStorage, STORAGE.pageSize)) || 20,
            total: 0,
            controller: null,
            requestId: 0,
        },
        assignees: new Set(),
        drawerLead: null,
        drawerReturnFocus: null,
        addLeadSaving: false,
        sessionNotes: new Map(),
        refreshTimer: null,
    };
    const agentName = () => (storage.get(localStorage, STORAGE.agent) || "").trim() || "Admin";

    // ---------- Views ----------
    function showAuth(message) {
        $("#appView").hidden = true;
        $("#authView").hidden = false;
        $("#loginApiHost").textContent = new URL(API_BASE, window.location.href).host || API_BASE;
        const input = $("#apiKeyInput");
        input.value = "";
        setLoginError(message || "");
        stopAutoRefresh();
        closeDrawer(true);
        requestAnimationFrame(() => input.focus());
    }

    function showApp() {
        $("#authView").hidden = true;
        $("#appView").hidden = false;
        $("#settingsApi").textContent = API_BASE;
        $("#settingsSession").textContent = auth.remembered ? "Kept signed in on this device" : "Until this tab is closed";
        route();
        refreshNotificationsBadge();
        startAutoRefresh();
    }

    function handleExpiredSession() {
        if ($("#appView").hidden) return;
        auth.clear();
        showAuth("Your admin key is no longer valid. Please sign in again.");
    }

    function setLoginError(message) {
        const node = $("#loginError");
        node.textContent = message;
        node.hidden = !message;
        $("#apiKeyInput").classList.toggle("is-invalid", Boolean(message));
        $("#apiKeyInput").setAttribute("aria-invalid", message ? "true" : "false");
    }

    function setLoading(button, loading) {
        button.classList.toggle("is-loading", loading);
        button.disabled = loading;
        button.setAttribute("aria-busy", String(loading));
    }

    async function handleLogin(event) {
        event.preventDefault();
        const form = $("#loginForm");
        const button = $("#loginButton");
        const key = $("#apiKeyInput").value.trim();
        if (!key) {
            setLoginError("Enter the admin API key.");
            form.classList.remove("shake"); void form.offsetWidth; form.classList.add("shake");
            return;
        }
        setLoginError("");
        setLoading(button, true);
        try {
            await api("/leads", { params: { limit: 1 }, key });
            auth.save(key, $("#rememberKey").checked);
            showApp();
            toast("Signed in", "success", 2200);
        } catch (error) {
            let message = error.message;
            if (error.status === 401) message = "That key isn't valid. Check it and try again.";
            else if (error.status === 503) message = "The server has no admin key set up yet (ADMIN_API_KEY).";
            setLoginError(message);
            form.classList.remove("shake"); void form.offsetWidth; form.classList.add("shake");
        } finally {
            setLoading(button, false);
        }
    }

    function signOut() {
        auth.clear();
        state.summary = null;
        state.sessionNotes.clear();
        showAuth("");
        toast("Signed out", "info", 2200);
    }

    // ---------- Routing ----------
    const PAGES = {
        dashboard: { title: "Dashboard", subtitle: "Overview of your sales pipeline", load: loadDashboard },
        leads: { title: "Leads", subtitle: "Search, filter and follow up every enquiry", load: loadLeads },
        reports: { title: "Reports", subtitle: "Lead breakdowns and conversion metrics", load: loadReports },
        settings: { title: "Settings", subtitle: "Connection and preferences", load: loadSettings },
    };

    function route() {
        const page = (window.location.hash || "#dashboard").slice(1).split("/")[0];
        const name = PAGES[page] ? page : "dashboard";
        state.page = name;
        $$(".page").forEach((section) => { section.hidden = section.dataset.page !== name; });
        $$(".nav-link").forEach((link) => {
            const active = link.dataset.page === name;
            link.classList.toggle("active", active);
            if (active) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
        });
        $("#pageTitle").textContent = PAGES[name].title;
        $("#pageSubtitle").textContent = PAGES[name].subtitle;
        document.title = `${PAGES[name].title} · SalesAI CRM`;
        closeSidebar();
        window.scrollTo({ top: 0 });
        PAGES[name].load();
    }

    // ---------- Dashboard ----------
    async function fetchSummary() {
        const summary = await api("/dashboard/summary");
        state.summary = summary;
        setConnection(true);
        const nav = $("#navLeadCount");
        nav.textContent = fmtNumber(summary.eligible_leads ?? summary.total_leads);
        nav.hidden = false;
        setBadge(summary.unread_notifications || 0);
        return summary;
    }

    // The API returns at most 100 leads per request, so walk every page.
    // Stops at MAX_EXPORT_ROWS to keep the browser responsive and reports
    // whether anything was left out, so callers never truncate silently.
    async function fetchAllLeads(params, { signal } = {}) {
        const rows = [];
        let total = 0;
        for (let offset = 0; offset < MAX_EXPORT_ROWS; offset += MAX_API_LIMIT) {
            const payload = await api("/leads", { params: { ...params, limit: MAX_API_LIMIT, offset }, raw: true, signal });
            const batch = (payload && payload.data) || [];
            total = Number(payload && payload.meta && payload.meta.total) || 0;
            rows.push(...batch);
            if (batch.length < MAX_API_LIMIT || rows.length >= total) break;
        }
        return { rows, total, truncated: rows.length < total };
    }

    async function loadDashboard() {
        $$("#statCards [data-value]").forEach((node) => { if (node.textContent === "–") node.replaceChildren(el("span", { class: "skeleton", style: { width: "60px", height: "26px" } })); });
        try {
            const [summary, recent, hot] = await Promise.all([
                fetchSummary(),
                api("/leads", { params: { limit: 6, include_duplicates: false, sort_by: "created_at", descending: true } }),
                fetchAllLeads({ category: "Hot", include_duplicates: false, sort_by: "score", descending: true }).then((result) => result.rows),
            ]);
            renderStats(summary);
            renderCategoryDonut(summary.by_category || {});
            renderBars($("#pipelineBars"), orderedEntries(summary.by_pipeline_stage || {}, STAGES), () => STAGE_GRADIENT);
            renderMiniList($("#recentList"), recent || [], "No leads yet. New enquiries will appear here.", (lead) => fmtRelative(lead.created_at));
            const attention = (hot || []).filter((lead) => !lead.assigned_to && !["converted", "closed", "disqualified"].includes(lead.status)).slice(0, 6);
            renderMiniList($("#attentionList"), attention, "All hot leads have an owner. Nice work!", (lead) => `Score ${lead.score ?? "—"}`);
            collectAssignees(recent);
        } catch (error) {
            if (error.name === "AbortError" || error.status === 401) return;
            setConnection(false);
            $$("#statCards [data-value]").forEach((node) => { node.textContent = "–"; });
            toast(error.message, "error");
        }
    }

    function renderStats(s) {
        const eligible = s.eligible_leads ?? s.total_leads ?? 0;
        const stats = {
            total_leads: { value: s.total_leads, meta: `${fmtNumber(s.new_this_week)} this week · ${fmtNumber(s.duplicate_leads)} duplicates` },
            hot_leads: { value: s.hot_leads, meta: eligible ? `${Math.round(((s.hot_leads || 0) / eligible) * 100)}% of eligible leads` : "No leads yet" },
            unassigned_leads: { value: s.unassigned_leads, meta: s.unassigned_leads ? "Waiting for an owner" : "Everyone has an owner" },
            conversion_rate: { value: s.conversion_rate, meta: `${fmtNumber(s.converted_leads)} of ${fmtNumber(eligible)} converted`, suffix: "%", decimals: Number.isInteger(s.conversion_rate) ? 0 : 1 },
        };
        for (const [name, info] of Object.entries(stats)) {
            const card = $(`[data-stat="${name}"]`);
            if (!card) continue;
            animateNumber($("[data-value]", card), info.value ?? 0, { suffix: info.suffix || "", decimals: info.decimals || 0 });
            $("[data-meta]", card).textContent = info.meta;
        }
        $("#avgScore").textContent = s.average_score !== null && s.average_score !== undefined ? `Average score ${s.average_score}` : "";
    }

    function orderedEntries(counts, order) {
        const known = order.filter((key) => key in counts).map((key) => [key, counts[key]]);
        const extra = Object.entries(counts).filter(([key]) => !order.includes(key));
        return [...known, ...extra];
    }

    function renderCategoryDonut(byCategory) {
        const entries = orderedEntries(byCategory, [...CATEGORIES, "Unscored"]);
        const total = entries.reduce((sum, [, n]) => sum + n, 0);
        const holder = $("#categoryDonut");
        const legend = $("#categoryLegend");
        legend.replaceChildren();

        let cursor = 0;
        const stops = entries.map(([name, count]) => {
            const from = cursor;
            cursor += total ? (count / total) * 100 : 0;
            return `${CATEGORY_COLORS[name] || "#d6d3d1"} ${from}% ${cursor}%`;
        });
        const wrap = holder.parentElement.classList.contains("donut-center") ? holder.parentElement : null;
        const center = wrap || el("div", { class: "donut-center" });
        if (!wrap) { holder.replaceWith(center); center.append(holder); }
        holder.style.setProperty("--donut", total ? `conic-gradient(${stops.join(",")})` : "conic-gradient(var(--track) 0 100%)");
        holder.style.animation = "none"; void holder.offsetWidth; holder.style.animation = "";
        $(".donut-label", center)?.remove();
        center.append(el("div", { class: "donut-label" }, el("strong", { text: fmtNumber(total) }), el("span", { text: "leads" })));
        holder.setAttribute("aria-label", `Leads by category: ${entries.map(([n, c]) => `${label(n)} ${c}`).join(", ") || "none"}`);

        if (!entries.length) {
            legend.append(el("li", { class: "muted" }, "No scored leads yet"));
            return;
        }
        for (const [name, count] of entries) {
            legend.append(el("li", null,
                el("span", { class: "swatch", style: { background: CATEGORY_COLORS[name] || "#d6d3d1" } }),
                label(name),
                el("strong", { text: fmtNumber(count) }),
                el("span", { class: "muted", text: total ? `${Math.round((count / total) * 100)}%` : "0%" })));
        }
    }

    function renderBars(container, entries, colorFor) {
        container.replaceChildren();
        const total = entries.reduce((sum, [, n]) => sum + n, 0);
        const max = Math.max(1, ...entries.map(([, n]) => n));
        if (!entries.length || !total) {
            container.append(el("p", { class: "empty-mini", text: "No data yet" }));
            return;
        }
        entries.forEach(([name, count], index) => {
            const fill = el("div", { class: "bar-fill", style: { "--w": `${(count / max) * 100}%`, "--bar": colorFor(name), animationDelay: `${index * 60}ms` } });
            container.append(el("div", { class: "bar-row" },
                el("span", { class: "bar-name", title: label(name), text: label(name) }),
                el("div", { class: "bar-track", role: "img", "aria-label": `${label(name)}: ${count}` }, fill),
                el("span", { class: "bar-value" }, fmtNumber(count), el("span", { class: "muted", text: `${Math.round((count / total) * 100)}%` }))));
        });
    }

    function renderMiniList(container, leads, emptyText, metaFor) {
        container.replaceChildren();
        if (!leads.length) {
            container.append(el("li", { class: "empty-mini", text: emptyText }));
            return;
        }
        for (const lead of leads) {
            const name = lead.customer?.name || lead.customer?.email || `Lead #${lead.id}`;
            container.append(el("li", null,
                el("button", { type: "button", class: "mini-item", onclick: (e) => openDrawer(lead.id, e.currentTarget) },
                    avatar(name),
                    el("span", { class: "mini-main" },
                        el("strong", { text: name }),
                        el("span", { text: [metaFor(lead), lead.customer?.company || label(lead.source), lead.service_requirement].filter(Boolean).join(" · ") })),
                    categoryBadge(lead.category))));
        }
    }

    function categoryBadge(category) {
        const name = category || "Unscored";
        return el("span", { class: `badge badge-${String(name).toLowerCase()}`, text: label(name) });
    }
    function statusBadge(status) { return el("span", { class: `badge badge-${status}`, text: label(status) }); }

    // ---------- Leads ----------
    function fillSelect(select, values, allLabel) {
        select.replaceChildren(el("option", { value: "", text: allLabel }), ...values.map((v) => el("option", { value: v, text: label(v) })));
    }

    function syncFilterInputs() {
        const s = state.leads;
        $("#searchInput").value = s.search;
        $("#statusFilter").value = s.status;
        $("#categoryFilter").value = s.category;
        $("#sourceFilter").value = s.source;
        $("#stageFilter").value = s.stage;
        $("#sortSelect").value = s.sort;
        $("#duplicatesToggle").checked = s.includeDuplicates;
        $("#pageSize").value = String(s.pageSize);
        ["statusFilter", "categoryFilter", "sourceFilter", "stageFilter"].forEach((id) => $(`#${id}`).classList.toggle("is-active", Boolean($(`#${id}`).value)));
        $("#clearFilters").hidden = !(s.search || s.status || s.category || s.source || s.stage || s.includeDuplicates);
    }

    function saveFilters() {
        const { search, status, category, source, stage, sort, includeDuplicates } = state.leads;
        storage.set(sessionStorage, STORAGE.filters, JSON.stringify({ search, status, category, source, stage, sort, includeDuplicates }));
    }

    function leadQueryParams(extra = {}) {
        const s = state.leads;
        const [sortBy, direction] = s.sort.split(":");
        return {
            search: s.search.trim() || undefined,
            status: s.status || undefined,
            category: s.category || undefined,
            source: s.source || undefined,
            pipeline_stage: s.stage || undefined,
            include_duplicates: s.includeDuplicates,
            sort_by: sortBy,
            descending: direction !== "asc",
            ...extra,
        };
    }

    function renderTableSkeleton(rows = 6) {
        const body = $("#leadTableBody");
        body.replaceChildren();
        for (let i = 0; i < rows; i++) {
            body.append(el("tr", { class: "table-state-skel", "aria-hidden": "true" },
                el("td", null, el("div", { class: "cell-customer" }, el("span", { class: "avatar", style: { background: "var(--track)" } }), el("div", { style: { flex: "1" } }, el("span", { class: "skeleton", style: { width: "70%" } }), el("span", { class: "skeleton", style: { width: "45%", marginTop: "6px" } })))),
                el("td", { class: "hide-md" }, el("span", { class: "skeleton", style: { width: "80%" } })),
                el("td", null, el("span", { class: "skeleton", style: { width: "90px" } })),
                el("td", null, el("span", { class: "skeleton", style: { width: "64px" } })),
                el("td", { class: "hide-sm" }, el("span", { class: "skeleton", style: { width: "64px" } })),
                el("td", { class: "hide-md" }, el("span", { class: "skeleton", style: { width: "70px" } })),
                el("td", { class: "hide-sm" }, el("span", { class: "skeleton", style: { width: "56px" } })),
                el("td", { class: "hide-lg" }, el("span", { class: "skeleton", style: { width: "70px" } }))));
        }
    }

    function renderTableState(iconName, title, text, action) {
        $("#leadTableBody").replaceChildren(el("tr", { class: "table-state" },
            el("td", { colspan: "8" },
                el("div", { class: "state" },
                    el("span", { class: "state-icon" }, icon(iconName)),
                    el("strong", { text: title }),
                    el("span", { text }),
                    action || null))));
    }

    async function loadLeads() {
        const s = state.leads;
        syncFilterInputs();
        if (s.controller) s.controller.abort();
        s.controller = new AbortController();
        const requestId = ++s.requestId;
        renderTableSkeleton(Math.min(s.pageSize, 8));
        updatePager(true);

        try {
            const payload = await api("/leads", {
                params: leadQueryParams({ limit: s.pageSize, offset: s.pageIndex * s.pageSize }),
                signal: s.controller.signal,
                raw: true,
            });
            if (requestId !== s.requestId) return;
            const leads = (payload && payload.data) || [];
            s.total = (payload && payload.meta && payload.meta.total) || 0;

            // A page past the end (e.g. after filtering) jumps back to the last page.
            if (!leads.length && s.total && s.pageIndex > 0) {
                s.pageIndex = Math.max(0, Math.ceil(s.total / s.pageSize) - 1);
                loadLeads();
                return;
            }
            setConnection(true);
            collectAssignees(leads);
            renderLeadRows(leads);
            updatePager(false);
        } catch (error) {
            if (error.name === "AbortError" || requestId !== s.requestId) return;
            if (error.status === 401) return;
            setConnection(error.status !== 0);
            s.total = 0;
            updatePager(false);
            renderTableState("wifi", "Couldn't load leads", error.message,
                el("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: loadLeads, text: "Try again" }));
        }
    }

    function renderLeadRows(leads) {
        const body = $("#leadTableBody");
        const s = state.leads;
        if (!leads.length) {
            const filtered = s.search || s.status || s.category || s.source || s.stage;
            renderTableState(filtered ? "search" : "inbox",
                filtered ? "No leads match these filters" : "No leads yet",
                filtered ? "Try a different search or clear the filters." : "Leads from the website form and chat will appear here, or use Add lead.",
                filtered ? el("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: clearFilters, text: "Clear filters" }) : null);
            return;
        }
        body.replaceChildren();
        leads.forEach((lead, index) => {
            const customer = lead.customer || {};
            const name = customer.name || customer.email || customer.phone || `Lead #${lead.id}`;
            const score = lead.score;
            const scoreColor = lead.category === "Hot" ? "linear-gradient(90deg,#fb7185,#f43f5e)" : lead.category === "Warm" ? "linear-gradient(90deg,#fbbf24,#f59e0b)" : lead.category === "Nurture" ? "linear-gradient(90deg,#60a5fa,#3b82f6)" : "linear-gradient(90deg,#d6d3d1,#a8a29e)";
            const row = el("tr", {
                class: "row-enter",
                tabindex: "0",
                "aria-label": `Open lead ${name}`,
                style: { animationDelay: `${Math.min(index, 12) * 25}ms` },
                onclick: (e) => openDrawer(lead.id, e.currentTarget),
                onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openDrawer(lead.id, e.currentTarget); } },
            },
                el("td", null, el("div", { class: "cell-customer" },
                    avatar(name),
                    el("div", null,
                        el("strong", { text: name }),
                        el("span", { text: customer.email || customer.phone || "No contact details" }),
                        lead.is_duplicate ? el("div", { class: "cell-tags" }, el("span", { class: "badge badge-dup", text: `Duplicate of #${lead.duplicate_of_id}` })) : null))),
                el("td", { class: "hide-md cell-ellipsis", title: customer.company || null }, customer.company || el("span", { class: "muted", text: "—" })),
                el("td", null, el("div", { class: "score" },
                    el("span", { class: "score-num", text: score ?? "—" }),
                    el("span", { class: "score-track" }, el("span", { class: "score-fill", style: { "--w": `${Math.max(0, Math.min(100, score || 0))}%`, "--bar": scoreColor } })),
                    categoryBadge(lead.category))),
                el("td", null, statusBadge(lead.status)),
                el("td", { class: "hide-sm cap nowrap", text: label(lead.pipeline_stage) }),
                el("td", { class: "hide-md cell-ellipsis nowrap" }, lead.assigned_to || el("span", { class: "muted", text: "Unassigned" })),
                el("td", { class: "hide-sm nowrap", text: label(lead.source) }),
                el("td", { class: "hide-lg nowrap muted", title: fmtDate(lead.created_at), text: fmtRelative(lead.created_at) }));
            body.append(row);
        });
    }

    function updatePager(loading) {
        const s = state.leads;
        const pages = Math.max(1, Math.ceil(s.total / s.pageSize));
        const from = s.total ? s.pageIndex * s.pageSize + 1 : 0;
        const to = Math.min(s.total, (s.pageIndex + 1) * s.pageSize);
        $("#pageInfo").textContent = loading ? "Loading…" : s.total ? `Showing ${fmtNumber(from)}–${fmtNumber(to)} of ${fmtNumber(s.total)} leads` : "No leads";
        $("#pageNumber").textContent = `${s.pageIndex + 1} / ${pages}`;
        $("[data-action='prev-page']").disabled = loading || s.pageIndex === 0;
        $("[data-action='next-page']").disabled = loading || s.pageIndex >= pages - 1;
    }

    function changePage(delta) {
        const s = state.leads;
        const pages = Math.max(1, Math.ceil(s.total / s.pageSize));
        const next = Math.min(pages - 1, Math.max(0, s.pageIndex + delta));
        if (next === s.pageIndex) return;
        s.pageIndex = next;
        loadLeads();
        $(".table-card").scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    function applyFilter(name, value) {
        state.leads[name] = value;
        state.leads.pageIndex = 0;
        saveFilters();
        loadLeads();
    }

    function clearFilters() {
        Object.assign(state.leads, { search: "", status: "", category: "", source: "", stage: "", includeDuplicates: false, pageIndex: 0 });
        saveFilters();
        loadLeads();
    }

    function collectAssignees(leads) {
        (leads || []).forEach((lead) => { if (lead.assigned_to) state.assignees.add(lead.assigned_to); });
    }

    // ---------- Lead drawer ----------
    function trapFocus(event) {
        if (event.key !== "Tab") return;
        const drawer = $("#leadDrawer");
        const focusable = $$("a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])", drawer).filter((n) => n.offsetParent !== null);
        if (!focusable.length) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    }

    async function openDrawer(leadId, returnFocus) {
        const drawer = $("#leadDrawer");
        const wasOpen = !drawer.hidden;
        if (!wasOpen) state.drawerReturnFocus = returnFocus || document.activeElement;
        drawer.classList.remove("is-closing");
        drawer.hidden = false;
        $(".drawer-scrim").hidden = false;
        document.body.style.overflow = "hidden";
        $("#drawerKicker").textContent = `Lead #${leadId}`;
        $("#drawerTitle").textContent = "Loading…";
        $("#drawerBody").replaceChildren(
            el("span", { class: "skeleton", style: { height: "84px", borderRadius: "14px" } }),
            el("span", { class: "skeleton", style: { height: "120px", borderRadius: "14px" } }),
            el("span", { class: "skeleton", style: { height: "160px", borderRadius: "14px" } }));
        if (!wasOpen) requestAnimationFrame(() => $(".drawer-head .icon-btn").focus());

        try {
            const lead = await api(`/leads/${encodeURIComponent(leadId)}`);
            state.drawerLead = lead;
            renderDrawer(lead);
        } catch (error) {
            if (error.status === 401) return;
            $("#drawerTitle").textContent = error.status === 404 ? "Lead not found" : "Couldn't load this lead";
            $("#drawerBody").replaceChildren(el("div", { class: "state" },
                el("span", { class: "state-icon" }, icon("alert")),
                el("span", { text: error.status === 404 ? "It may have been deleted." : error.message }),
                error.status === 404 ? null : el("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => openDrawer(leadId), text: "Try again" })));
        }
    }

    function closeDrawer(immediate) {
        const drawer = $("#leadDrawer");
        if (drawer.hidden) return;
        const finish = () => {
            drawer.hidden = true;
            drawer.classList.remove("is-closing");
            $(".drawer-scrim").hidden = true;
            document.body.style.overflow = "";
            state.drawerLead = null;
            const target = state.drawerReturnFocus;
            if (target && document.body.contains(target)) target.focus();
        };
        if (immediate === true || window.matchMedia("(prefers-reduced-motion: reduce)").matches) { finish(); return; }
        // Let clicks reach the page straight away while the panel slides out.
        $(".drawer-scrim").hidden = true;
        document.body.style.overflow = "";
        drawer.classList.add("is-closing");
        drawer.addEventListener("animationend", finish, { once: true });
    }

    function detail(term, value, options = {}) {
        const empty = value === null || value === undefined || value === "";
        return el("div", { class: options.full ? "full" : null },
            el("dt", { text: term }),
            el("dd", { class: empty ? "empty" : null }, empty ? "Not provided" : value));
    }

    function renderDrawer(lead) {
        const customer = lead.customer || {};
        const name = customer.name || customer.email || `Lead #${lead.id}`;
        $("#drawerKicker").textContent = `Lead #${lead.id} · ${label(lead.source)} · ${fmtRelative(lead.created_at)}`;
        $("#drawerTitle").textContent = name;
        const body = $("#drawerBody");
        body.replaceChildren();

        // Tags
        body.append(el("div", { class: "drawer-tags" },
            categoryBadge(lead.category), statusBadge(lead.status),
            el("span", { class: "badge badge-outline cap", text: `Stage: ${label(lead.pipeline_stage)}` }),
            el("span", { class: "badge badge-outline", text: lead.consent ? "Consent given" : "No consent" }),
            lead.score_overridden ? el("span", { class: "badge badge-warm", text: "Score overridden" }) : null));

        if (lead.is_duplicate) {
            body.append(el("div", { class: "callout" }, icon("link"),
                el("span", null, "Repeat enquiry from the same customer. ",
                    el("button", { type: "button", onclick: () => openDrawer(lead.duplicate_of_id), text: `Open original lead #${lead.duplicate_of_id}` }))));
        }

        // Score
        const score = Math.max(0, Math.min(100, lead.score || 0));
        const color = CATEGORY_COLORS[lead.category] || "#d6d3d1";
        const donut = el("div", { class: "donut", style: { "--donut": `conic-gradient(${color} 0 ${score}%, var(--track) ${score}% 100%)` } });
        const factors = (lead.score_factors || []);
        body.append(el("section", { class: "drawer-section" },
            el("h3", { text: "Lead score" }),
            el("div", { class: "score-hero" },
                el("div", { class: "donut-center" }, donut, el("div", { class: "donut-label" }, el("strong", { text: lead.score ?? "—" }), el("span", { text: "of 100" }))),
                el("div", { class: "score-hero-text" },
                    el("strong", { text: lead.category ? `${lead.category} lead` : "Not scored yet" }),
                    el("span", { class: "muted small", text: lead.scoring_version ? `Rules version ${lead.scoring_version}` : "Hybrid AI + rules scoring" }),
                    lead.override_reason ? el("span", { class: "small", text: `Override reason: ${lead.override_reason}` }) : null)),
            factors.length ? el("div", { class: "factors", style: { marginTop: "14px" } },
                factors.map((f) => el("div", { class: "factor" },
                    el("div", { class: "factor-top" }, el("strong", { text: label(f.factor) }), el("span", { class: "muted", text: `${f.points} / ${f.max_points}` })),
                    el("div", { class: "bar-track" }, el("div", { class: "bar-fill", style: { "--w": `${f.max_points ? (f.points / f.max_points) * 100 : 0}%` } })),
                    f.reason ? el("span", { class: "factor-reason", text: f.reason }) : null))) : null));

        // Contact
        body.append(el("section", { class: "drawer-section" },
            el("h3", { text: "Customer" }),
            el("dl", { class: "details" },
                detail("Name", customer.name),
                detail("Company", customer.company),
                detail("Email", customer.email ? el("a", { class: "link", href: `mailto:${customer.email}`, text: customer.email }) : null),
                detail("Phone", customer.phone ? el("a", { class: "link", href: `tel:${customer.phone}`, text: customer.phone }) : null),
                detail("Business type", customer.business_type),
                detail("Assigned to", lead.assigned_to))));

        // Requirement
        const missing = lead.missing_fields || [];
        body.append(el("section", { class: "drawer-section" },
            el("h3", { text: "Requirement" }),
            el("dl", { class: "details" },
                detail("Service needed", lead.service_requirement, { full: true }),
                detail("Budget", lead.budget),
                detail("Timeline", lead.timeline),
                detail("Urgency", lead.urgency),
                detail("Purchase intent", lead.purchase_intent),
                detail("Last updated", fmtDate(lead.updated_at)),
                detail("Message", lead.message, { full: true })),
            missing.length ? el("div", { class: "callout callout-warn", style: { marginTop: "12px" } }, icon("info"),
                el("span", { text: `Still missing: ${missing.map(label).join(", ")}` })) : null));

        // Actions
        body.append(renderActions(lead));
    }

    function renderActions(lead) {
        const statusSelect = el("select", { class: "input select", id: "drawerStatus", "aria-label": "Status" },
            STATUSES.map((s) => el("option", { value: s, text: label(s), selected: s === lead.status })));
        const statusReason = el("input", { class: "input", id: "drawerStatusReason", type: "text", maxlength: "1000", placeholder: "Reason (optional)" });
        const statusButton = el("button", { type: "button", class: "btn btn-primary" }, el("span", { class: "btn-label", text: "Update" }), el("span", { class: "spinner", "aria-hidden": "true" }));

        const listId = "assigneeOptions";
        const assignInput = el("input", { class: "input", id: "drawerAssignee", type: "text", maxlength: "100", list: listId, placeholder: "Sales person's name", value: lead.assigned_to || "" });
        const datalist = el("datalist", { id: listId }, [...state.assignees].sort().map((n) => el("option", { value: n })));
        const assignButton = el("button", { type: "button", class: "btn btn-primary" }, el("span", { class: "btn-label", text: lead.assigned_to ? "Reassign" : "Assign" }), el("span", { class: "spinner", "aria-hidden": "true" }));

        const noteInput = el("textarea", { class: "input", id: "drawerNote", maxlength: "5000", rows: "3", placeholder: "Add an internal note, e.g. call summary or next step" });
        const counter = el("div", { class: "char-count", text: "0 / 5000" });
        const noteButton = el("button", { type: "button", class: "btn btn-primary" }, el("span", { class: "btn-label", text: "Add note" }), el("span", { class: "spinner", "aria-hidden": "true" }));
        const notes = el("ul", { class: "note-list" });
        const existingNotes = Array.isArray(lead.notes) ? lead.notes : [];
        const sessionNotes = state.sessionNotes.get(lead.id) || [];
        const displayedNotes = sessionNotes.length ? sessionNotes : existingNotes;
        displayedNotes.forEach((n) => notes.append(noteItem(n)));
        if (!sessionNotes.length && existingNotes.length) {
            state.sessionNotes.set(lead.id, existingNotes);
        }
        noteInput.addEventListener("input", () => { counter.textContent = `${noteInput.value.length} / 5000`; });

        statusButton.addEventListener("click", async () => {
            if (statusSelect.value === lead.status) { toast("The status is already set to that.", "info"); return; }
            await runAction(statusButton, () => api(`/leads/${lead.id}/status`, {
                method: "PATCH",
                body: { status: statusSelect.value, changed_by: agentName(), reason: statusReason.value.trim() || null },
            }), `Status changed to “${label(statusSelect.value)}”`);
        });

        const doAssign = async () => {
            const person = assignInput.value.trim();
            if (!person) { assignInput.classList.add("is-invalid"); assignInput.focus(); toast("Enter a name to assign this lead to.", "error"); return; }
            assignInput.classList.remove("is-invalid");
            if (person === lead.assigned_to) { toast(`Already assigned to ${person}.`, "info"); return; }
            const ok = await runAction(assignButton, () => api(`/leads/${lead.id}/assign`, {
                method: "POST",
                body: { assigned_to: person, assigned_by: agentName(), reason: null },
            }), `Assigned to ${person}`);
            if (ok) state.assignees.add(person);
        };
        assignButton.addEventListener("click", doAssign);
        assignInput.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); doAssign(); } });

        noteButton.addEventListener("click", async () => {
            const content = noteInput.value.trim();
            if (!content) { noteInput.classList.add("is-invalid"); noteInput.focus(); toast("Write a note first.", "error"); return; }
            noteInput.classList.remove("is-invalid");
            setLoading(noteButton, true);
            try {
                const note = await api(`/leads/${lead.id}/notes`, { method: "POST", body: { content, author: agentName() } });
                const saved = { content: note.content ?? content, author: note.author ?? agentName(), created_at: note.created_at };
                state.sessionNotes.set(lead.id, [saved, ...(state.sessionNotes.get(lead.id) || [])]);
                notes.prepend(noteItem(saved));
                noteInput.value = "";
                counter.textContent = "0 / 5000";
                toast("Note added", "success");
            } catch (error) {
                if (error.status !== 401) toast(error.message, "error");
            } finally {
                setLoading(noteButton, false);
            }
        });

        return el("section", { class: "drawer-section" },
            el("h3", { text: "Actions" }),
            el("div", { class: "action-grid" },
                el("div", { class: "card card-pad", style: { padding: "14px" } },
                    el("div", { class: "action-row" },
                        el("div", { class: "field" }, el("label", { class: "label", for: "drawerStatus", text: "Status" }), statusSelect),
                        statusButton),
                    el("div", { class: "field", style: { marginTop: "10px" } }, statusReason)),
                el("div", { class: "card card-pad", style: { padding: "14px" } },
                    el("div", { class: "action-row" },
                        el("div", { class: "field" }, el("label", { class: "label", for: "drawerAssignee", text: "Assigned to" }), assignInput, datalist),
                        assignButton)),
                el("div", { class: "card card-pad", style: { padding: "14px" } },
                    el("label", { class: "label", for: "drawerNote", text: "Notes" }),
                    noteInput, counter,
                    el("div", { style: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", marginTop: "6px" } },
                        el("span", { class: "muted small", id: "drawerNoteHint", text: "Saved to the lead's history." }),
                        noteButton),
                    notes)));
    }

    function noteItem(note) {
        return el("li", null, el("p", { text: note.content }), el("span", { text: `${note.author || "Admin"} · ${note.created_at ? fmtRelative(note.created_at) : "just now"}` }));
    }

    async function runAction(button, request, successMessage) {
        setLoading(button, true);
        try {
            await request();
            toast(successMessage, "success");
            if (state.drawerLead) await openDrawer(state.drawerLead.id);
            refreshCurrentPage(true);
            return true;
        } catch (error) {
            if (error.status !== 401) toast(error.message, "error");
            return false;
        } finally {
            setLoading(button, false);
        }
    }

    // ---------- Add lead (manual entry) ----------
    // Uses the same public POST /leads endpoint as the website form and the
    // chatbot, so the backend creates, de-duplicates and scores the lead.
    const LEAD_FORM_FIELDS = ["name", "email", "phone", "company", "business_type", "service_requirement",
        "budget", "timeline", "urgency", "purchase_intent", "message"];
    // Mirrors the contact checks in backend/services/lead_scoring.py.
    const EMAIL_PATTERN = /^[^\s@]+@[^\s@.]+(\.[^\s@.]+)+$/;
    const PHONE_PATTERN = /^\+?[\d\s().-]+$/;

    function isValidIndianPhone(phone) {
        if (!PHONE_PATTERN.test(phone)) return false;
        let digits = phone.replace(/\D/g, "");
        if (digits.startsWith("91") && digits.length === 12) digits = digits.slice(2);
        else if (digits.startsWith("0") && digits.length === 11) digits = digits.slice(1);
        return digits.length === 10 && /^[6-9]\d{9}$/.test(digits);
    }

    function setFieldError(input, message) {
        const error = input.parentElement.querySelector(".field-error");
        input.classList.toggle("is-invalid", Boolean(message));
        input.setAttribute("aria-invalid", message ? "true" : "false");
        if (error) {
            error.textContent = message || "";
            error.hidden = !message;
            if (!error.id) error.id = `${input.id}Error`;
            if (message) input.setAttribute("aria-describedby", error.id); else input.removeAttribute("aria-describedby");
        }
    }

    function setAddLeadError(message) {
        const box = $("#addLeadError");
        box.textContent = message || "";
        box.hidden = !message;
    }

    function validateLeadForm(form) {
        const f = form.elements;
        const name = f.name.value.trim();
        const email = f.email.value.trim();
        const phone = f.phone.value.trim();
        const errors = {
            name: name ? "" : "Enter the customer's name.",
            email: email && !EMAIL_PATTERN.test(email) ? "Enter a valid email address, like name@company.com." : "",
            phone: phone && !isValidIndianPhone(phone)
                ? "Enter a valid Indian mobile number (10 digits, starting 6–9)." : "",
        };
        if (!email && !phone) errors.email = "Add an email address or a phone number.";
        [f.name, f.email, f.phone].forEach((input) => setFieldError(input, errors[input.name]));
        const firstInvalid = [f.name, f.email, f.phone].find((input) => errors[input.name]);
        if (firstInvalid) firstInvalid.focus();
        return !firstInvalid;
    }

    function leadFormPayload(form) {
        const payload = { source: "manual", consent: form.elements.consent.checked };
        for (const name of LEAD_FORM_FIELDS) {
            const value = form.elements[name].value.trim();
            if (value) payload[name] = value;
        }
        return payload;
    }

    function resetAddLeadForm() {
        const form = $("#addLeadForm");
        form.reset();
        setAddLeadError("");
        $$(".input", form).forEach((input) => setFieldError(input, ""));
    }

    function openAddLead() {
        const modal = $("#addLeadModal");
        if (modal.open) return;
        toggleNotifications(false);
        setAddLeadError("");
        modal.showModal();
        requestAnimationFrame(() => $("#leadName").focus());
    }

    function closeAddLead() {
        // Keep the dialog open while saving so a request can't be lost mid-way.
        if (state.addLeadSaving) return;
        const modal = $("#addLeadModal");
        if (modal.open) modal.close();
    }

    async function submitAddLead(event) {
        event.preventDefault();
        if (state.addLeadSaving) return; // ignore double clicks / repeated Enter
        const form = event.currentTarget;
        setAddLeadError("");
        if (!validateLeadForm(form)) return;

        const button = $("#addLeadSubmit");
        state.addLeadSaving = true;
        setLoading(button, true);
        $$("[data-action='close-add-lead']", form).forEach((b) => { b.disabled = true; });
        let created = null;
        try {
            created = await api("/leads", { method: "POST", body: leadFormPayload(form) });
        } catch (error) {
            if (error.status !== 401) {
                setAddLeadError(error.message);
                toast(`Couldn't save the lead. ${error.message}`, "error");
            }
            return;
        } finally {
            state.addLeadSaving = false;
            setLoading(button, false);
            $$("[data-action='close-add-lead']", form).forEach((b) => { b.disabled = false; });
        }

        closeAddLead();
        resetAddLeadForm();
        // Show the new lead: newest first is the default sort, so go to page 1.
        state.leads.pageIndex = 0;
        refreshCurrentPage(true);
        fetchSummary().catch(() => {});

        const leadId = created && created.id;
        if (!leadId) { toast("Lead added.", "success"); return; }
        await openDrawer(leadId, $("#addLeadButton"));
        const lead = state.drawerLead;
        if (!lead || lead.id !== leadId) { toast(`Lead #${leadId} added.`, "success"); return; }
        const scored = lead.score !== null && lead.score !== undefined ? ` · score ${lead.score} (${lead.category})` : "";
        toast(`Lead #${leadId} added${scored}.`, "success");
        if (lead.is_duplicate) {
            toast(`This looks like a duplicate of lead #${lead.duplicate_of_id}. Turn on "Show duplicates" to see it in the list.`, "info", 7000);
        }
    }

    // ---------- Reports ----------
    async function loadReports() {
        try {
            const report = await api("/dashboard/reports");
            setConnection(true);
            animateNumber($("#reportEligible"), report.eligible_leads ?? report.total_leads ?? 0);
            animateNumber($("#reportConverted"), report.converted_leads ?? 0);
            const rate = Number(report.conversion_rate) || 0;
            animateNumber($("#reportRate"), rate, { suffix: "%", decimals: Number.isInteger(rate) ? 0 : 1 });
            const ring = $("#reportRing");
            ring.style.setProperty("--p", Math.min(100, rate));
            ring.setAttribute("aria-label", `Conversion rate ${rate}%`);
            renderBars($("#reportStatus"), orderedEntries(report.by_status || {}, STATUSES), (n) => STATUS_COLORS[n] || STAGE_GRADIENT);
            renderBars($("#reportCategory"), orderedEntries(report.by_category || {}, [...CATEGORIES, "Unscored"]), (n) => CATEGORY_COLORS[n] || "#d6d3d1");
            renderBars($("#reportSource"), orderedEntries(report.by_source || {}, SOURCES), (n) => SOURCE_COLORS[n] || STAGE_GRADIENT);
            renderBars($("#reportStage"), orderedEntries(report.by_pipeline_stage || {}, STAGES), () => STAGE_GRADIENT);
        } catch (error) {
            if (error.name === "AbortError" || error.status === 401) return;
            setConnection(error.status !== 0);
            toast(error.message, "error");
        }
    }

    function csvCell(value) {
        let text = value === null || value === undefined ? "" : String(value);
        // Stop spreadsheet apps from running cell contents as formulas.
        // Phone numbers like "+91 98765 43210" are left alone.
        if (/^[=@\t\r]/.test(text) || (/^[+-]/.test(text) && !/^[+-][\d\s()-]+$/.test(text))) text = `'${text}`;
        return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
    }

    async function exportCsv() {
        const button = $("#exportButton");
        setLoading(button, true);
        try {
            const filters = leadQueryParams();
            const { rows, total, truncated } = await fetchAllLeads(filters);
            if (!rows.length) { toast("There are no leads to export with the current filters.", "info"); return; }
            const columns = [
                ["ID", (l) => l.id], ["Name", (l) => l.customer?.name], ["Email", (l) => l.customer?.email], ["Phone", (l) => l.customer?.phone],
                ["Company", (l) => l.customer?.company], ["Business type", (l) => l.customer?.business_type], ["Source", (l) => label(l.source)],
                ["Score", (l) => l.score], ["Category", (l) => l.category], ["Status", (l) => label(l.status)], ["Stage", (l) => label(l.pipeline_stage)],
                ["Assigned to", (l) => l.assigned_to], ["Service requirement", (l) => l.service_requirement], ["Budget", (l) => l.budget],
                ["Timeline", (l) => l.timeline], ["Duplicate of", (l) => l.duplicate_of_id], ["Consent", (l) => (l.consent ? "Yes" : "No")],
                ["Created (UTC)", (l) => l.created_at],
            ];
            const lines = [columns.map(([h]) => csvCell(h)).join(",")];
            rows.forEach((lead) => lines.push(columns.map(([, get]) => csvCell(get(lead))).join(",")));
            const blob = new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
            const url = URL.createObjectURL(blob);
            const link = el("a", { href: url, download: `sales-leads-${new Date().toISOString().slice(0, 10)}.csv` });
            document.body.append(link);
            link.click();
            link.remove();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
            if (truncated) {
                toast(`Exported the first ${fmtNumber(rows.length)} of ${fmtNumber(total)} leads. Add a filter to export the rest.`, "info");
            } else {
                toast(`Exported ${fmtNumber(rows.length)} leads`, "success");
            }
        } catch (error) {
            if (error.status !== 401) toast(error.message, "error");
        } finally {
            setLoading(button, false);
        }
    }

    // ---------- Settings ----------
    function loadSettings() {
        applyTheme(currentThemeChoice());
        $("#defaultPageSize").value = String(state.leads.pageSize);
        $("#agentName").value = storage.get(localStorage, STORAGE.agent) || "";
        testConnection(true);
    }

    async function testConnection(silent) {
        const out = $("#settingsStatus");
        out.textContent = "Checking…";
        const started = performance.now();
        try {
            await api("/leads", { params: { limit: 1 } });
            const ms = Math.round(performance.now() - started);
            out.textContent = `Connected (${ms} ms)`;
            setConnection(true);
            if (!silent) toast("Connection is working", "success");
        } catch (error) {
            if (error.status === 401) return;
            out.textContent = "Not connected";
            setConnection(false);
            if (!silent) toast(error.message, "error");
        }
    }

    function setConnection(ok) {
        const node = $("#connStatus");
        node.classList.toggle("is-down", !ok);
        $("span:last-child", node).textContent = ok ? "Connected" : "Connection problem";
    }

    // ---------- Notifications ----------
    function setBadge(count) {
        const badge = $("#notifBadge");
        badge.textContent = count > 99 ? "99+" : String(count);
        badge.hidden = !count;
        $("#notifButton").setAttribute("aria-label", count ? `Notifications, ${count} unread` : "Notifications");
    }

    async function refreshNotificationsBadge() {
        try { await fetchSummary(); } catch { /* shown elsewhere */ }
    }

    async function loadNotifications() {
        const list = $("#notifList");
        list.replaceChildren(el("li", { class: "empty-mini" }, el("span", { class: "spinner", style: { display: "inline-block" } })));
        try {
            const items = await api("/notifications", { params: { limit: 30, unread_only: $("#notifUnreadOnly").checked } });
            list.replaceChildren();
            if (!items || !items.length) {
                list.append(el("li", { class: "empty-mini", text: $("#notifUnreadOnly").checked ? "You're all caught up." : "No notifications yet." }));
                return;
            }
            for (const n of items) {
                const markButton = n.is_read ? null : el("button", { type: "button", text: "Mark as read" });
                const openButton = n.lead_id ? el("button", { type: "button", text: "Open lead" }) : null;
                const item = el("li", { class: `notif-item${n.is_read ? " is-read" : ""}` },
                    el("span", { class: "dot dot-warm" }),
                    el("div", { class: "notif-body" },
                        el("strong", { text: n.title }),
                        n.message ? el("p", { text: n.message }) : null,
                        el("time", { datetime: n.created_at, title: fmtDate(n.created_at), text: fmtRelative(n.created_at) }),
                        el("div", { class: "notif-actions" }, openButton, markButton)));
                if (markButton) markButton.addEventListener("click", async () => {
                    markButton.disabled = true;
                    try {
                        await api(`/notifications/${n.id}/read`, { method: "PATCH" });
                        item.classList.add("is-read");
                        markButton.remove();
                        refreshNotificationsBadge();
                    } catch (error) {
                        markButton.disabled = false;
                        if (error.status !== 401) toast(error.message, "error");
                    }
                });
                if (openButton) openButton.addEventListener("click", () => { toggleNotifications(false); openDrawer(n.lead_id); });
                list.append(item);
            }
        } catch (error) {
            if (error.status === 401) return;
            list.replaceChildren(el("li", { class: "empty-mini", text: error.message }));
        }
    }

    function toggleNotifications(force) {
        const panel = $("#notifPanel");
        const open = force === undefined ? panel.hidden : force;
        panel.hidden = !open;
        $("#notifButton").setAttribute("aria-expanded", String(open));
        if (open) loadNotifications();
    }

    // ---------- Sidebar (mobile) ----------
    function openSidebar() {
        $("#sidebar").classList.add("is-open");
        $(".scrim").hidden = false;
        $(".menu-btn").setAttribute("aria-expanded", "true");
        $(".nav-link.active, .nav-link", $("#sidebar"))?.focus();
    }
    function closeSidebar() {
        $("#sidebar").classList.remove("is-open");
        $(".scrim").hidden = true;
        $(".menu-btn").setAttribute("aria-expanded", "false");
    }

    // ---------- Refresh ----------
    function refreshCurrentPage(quiet) {
        if ($("#appView").hidden) return;
        if (state.page === "leads") loadLeads();
        else if (state.page === "dashboard") loadDashboard();
        else if (state.page === "reports") loadReports();
        else refreshNotificationsBadge();
        if (!quiet && state.page !== "dashboard") refreshNotificationsBadge();
    }
    function startAutoRefresh() {
        stopAutoRefresh();
        state.refreshTimer = setInterval(() => {
            if (document.visibilityState === "visible" && $("#leadDrawer").hidden) {
                if (state.page === "dashboard") loadDashboard(); else refreshNotificationsBadge();
            }
        }, AUTO_REFRESH_MS);
    }
    function stopAutoRefresh() { if (state.refreshTimer) clearInterval(state.refreshTimer); state.refreshTimer = null; }

    // ---------- Events ----------
    function isTyping(target) {
        return target && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));
    }

    function bindEvents() {
        $("#loginForm").addEventListener("submit", handleLogin);
        $("#apiKeyInput").addEventListener("input", () => setLoginError(""));

        document.addEventListener("click", (event) => {
            const trigger = event.target.closest("[data-action]");
            if (!trigger) {
                if (!$("#notifPanel").hidden && !event.target.closest(".notif")) toggleNotifications(false);
                return;
            }
            const action = trigger.dataset.action;
            switch (action) {
                case "toggle-theme": setTheme(document.documentElement.classList.contains("dark") ? "light" : "dark"); break;
                case "toggle-key": {
                    const input = $("#apiKeyInput");
                    const show = input.type === "password";
                    input.type = show ? "text" : "password";
                    trigger.setAttribute("aria-pressed", String(show));
                    trigger.setAttribute("aria-label", show ? "Hide key" : "Show key");
                    break;
                }
                case "sign-out": signOut(); break;
                case "refresh": {
                    trigger.classList.add("is-spinning");
                    setTimeout(() => trigger.classList.remove("is-spinning"), 800);
                    refreshCurrentPage(false);
                    break;
                }
                case "toggle-notifications": event.stopPropagation(); toggleNotifications(); break;
                case "open-sidebar": openSidebar(); break;
                case "close-sidebar": closeSidebar(); break;
                case "close-drawer": closeDrawer(); break;
                case "prev-page": changePage(-1); break;
                case "next-page": changePage(1); break;
                case "clear-filters": clearFilters(); break;
                case "export-csv": exportCsv(); break;
                case "test-connection": testConnection(false); break;
                case "open-add-lead": openAddLead(); break;
                case "close-add-lead": closeAddLead(); break;
                default: break;
            }
        });

        $$("[data-theme-choice]").forEach((btn) => btn.addEventListener("click", () => setTheme(btn.dataset.themeChoice)));
        $("#notifUnreadOnly").addEventListener("change", loadNotifications);

        // Leads filters
        fillSelect($("#statusFilter"), STATUSES, "All statuses");
        fillSelect($("#categoryFilter"), CATEGORIES, "All categories");
        fillSelect($("#sourceFilter"), SOURCES, "All sources");
        fillSelect($("#stageFilter"), STAGES, "All stages");
        const onSearch = debounce((value) => applyFilter("search", value), 300);
        $("#searchInput").addEventListener("input", (e) => onSearch(e.target.value));
        $("#searchInput").addEventListener("keydown", (e) => { if (e.key === "Escape" && e.target.value) { e.target.value = ""; applyFilter("search", ""); e.stopPropagation(); } });
        $("#statusFilter").addEventListener("change", (e) => applyFilter("status", e.target.value));
        $("#categoryFilter").addEventListener("change", (e) => applyFilter("category", e.target.value));
        $("#sourceFilter").addEventListener("change", (e) => applyFilter("source", e.target.value));
        $("#stageFilter").addEventListener("change", (e) => applyFilter("stage", e.target.value));
        $("#sortSelect").addEventListener("change", (e) => applyFilter("sort", e.target.value));
        $("#duplicatesToggle").addEventListener("change", (e) => applyFilter("includeDuplicates", e.target.checked));
        $("#pageSize").addEventListener("change", (e) => {
            state.leads.pageSize = Number(e.target.value) || 20;
            state.leads.pageIndex = 0;
            loadLeads();
        });

        // Settings
        $("#defaultPageSize").addEventListener("change", (e) => {
            storage.set(localStorage, STORAGE.pageSize, e.target.value);
            state.leads.pageSize = Number(e.target.value) || 20;
            state.leads.pageIndex = 0;
            toast("Saved", "success", 1600);
        });
        $("#agentName").addEventListener("change", (e) => {
            const value = e.target.value.trim().slice(0, 100);
            if (value) storage.set(localStorage, STORAGE.agent, value); else storage.remove(localStorage, STORAGE.agent);
            toast("Saved", "success", 1600);
        });

        $("#leadDrawer").addEventListener("keydown", trapFocus);

        // Add lead dialog
        const addLeadModal = $("#addLeadModal");
        $("#addLeadForm").addEventListener("submit", submitAddLead);
        addLeadModal.addEventListener("cancel", (event) => { if (state.addLeadSaving) event.preventDefault(); });
        // A click on the backdrop lands on the <dialog> itself.
        addLeadModal.addEventListener("click", (event) => { if (event.target === addLeadModal) closeAddLead(); });
        $("#addLeadForm").addEventListener("input", (event) => {
            const input = event.target;
            if (input.classList.contains("is-invalid")) setFieldError(input, "");
            if (input.name === "email" || input.name === "phone") setFieldError(addLeadModal.querySelector("#leadEmail"), "");
        });
        window.addEventListener("hashchange", () => { if (!$("#appView").hidden) route(); });

        document.addEventListener("keydown", (event) => {
            if ($("#addLeadModal").open) return; // the dialog handles its own keys
            if (event.key === "Escape") {
                if (!$("#leadDrawer").hidden) { closeDrawer(); return; }
                if (!$("#notifPanel").hidden) { toggleNotifications(false); $("#notifButton").focus(); return; }
                if ($("#sidebar").classList.contains("is-open")) { closeSidebar(); return; }
            }
            if ($("#appView").hidden || isTyping(event.target) || event.metaKey || event.ctrlKey || event.altKey) return;
            if (!$("#leadDrawer").hidden) return;
            if (event.key === "/") {
                event.preventDefault();
                if (state.page !== "leads") window.location.hash = "#leads";
                requestAnimationFrame(() => $("#searchInput").focus());
            } else if (event.key === "r" || event.key === "R") {
                refreshCurrentPage(false);
            } else if (state.page === "leads" && event.key === "ArrowRight") {
                changePage(1);
            } else if (state.page === "leads" && event.key === "ArrowLeft") {
                changePage(-1);
            }
        });

        document.addEventListener("visibilitychange", () => {
            if (document.visibilityState === "visible" && !$("#appView").hidden) refreshNotificationsBadge();
        });
    }

    // ---------- Start ----------
    function start() {
        applyTheme(currentThemeChoice());
        bindEvents();
        if (auth.key) showApp(); else showAuth("");
    }

    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
    else start();
})();
