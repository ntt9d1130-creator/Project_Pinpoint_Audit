/* ═══════════════════════════════════════════════════════════════
   PINPOINT AUDIT — Frontend Application Logic
   ═══════════════════════════════════════════════════════════════ */

const API = '';
let chartInstances = {};
let appData = {
    projects: [],
    auditResults: [],
    analysis: null,
    sheets: [],
    settings: {
        webhookUrl: '',
    },
};

// ─── Initialization ─────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
    // Load webhook from localStorage
    const saved = localStorage.getItem('pinpointSettings');
    if (saved) {
        appData.settings = JSON.parse(saved);
        const wh = document.getElementById('webhookInput');
        if (wh) wh.value = appData.settings.webhookUrl || '';
    }

    // Nav clicks
    document.querySelectorAll('.nav-item').forEach(item => {
        item.addEventListener('click', () => {
            const view = item.dataset.view;
            showView(view);
        });
    });

    // Hamburger menu
    document.getElementById('menuToggle').addEventListener('click', () => {
        document.getElementById('sidebar').classList.toggle('open');
    });

    // Load existing data
    loadProjects();
});

// ─── Navigation ─────────────────────────────────────────────

function showView(viewName) {
    document.querySelectorAll('.nav-item').forEach(item => {
        item.classList.toggle('active', item.dataset.view === viewName);
    });
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    const view = document.getElementById(`view-${viewName}`);
    if (view) view.classList.add('active');

    const titles = {
        overview: 'Overview',
        audit: 'Audit Results',
        analysis: 'Analysis & Recommendations',
        detail: 'Project Detail',
        settings: 'Sheet Management',
    };
    document.getElementById('pageTitle').textContent = titles[viewName] || viewName;

    if (viewName === 'analysis') loadAnalysis();
    if (viewName === 'audit') loadAuditResults();
    if (viewName === 'settings') loadSheets();

    document.getElementById('sidebar').classList.remove('open');
}

// ─── API Calls ──────────────────────────────────────────────

async function apiCall(url, options = {}) {
    try {
        const resp = await fetch(`${API}${url}`, {
            headers: { 'Content-Type': 'application/json' },
            ...options,
        });
        if (!resp.ok) {
            const err = await resp.json().catch(() => ({ detail: resp.statusText }));
            throw new Error(err.detail || `HTTP ${resp.status}`);
        }
        return await resp.json();
    } catch (e) {
        console.error(`API Error (${url}):`, e);
        throw e;
    }
}

// ─── Sync ───────────────────────────────────────────────────

async function syncSheets() {
    showLoading('Syncing from Google Sheets...');
    try {
        // If we have registered sheets, sync all of them
        const sheetsData = await apiCall('/api/sheets');
        if (sheetsData.count > 0) {
            const result = await apiCall('/api/sheets/sync-all', { method: 'POST' });
            const msg = `Synced ${result.synced} sheets, ${result.total_projects} projects`;
            if (result.failed > 0) {
                toast(`${msg} (${result.failed} failed)`, 'info');
            } else {
                toast(msg + ' ✅', 'success');
            }
        } else {
            // Fallback: sync from .env default
            const result = await apiCall('/api/sheets/sync', { method: 'POST' });
            toast(`Synced! ${result.projects_synced} projects`, 'success');
        }

        // Update sync status
        document.querySelector('.sync-dot').classList.add('active');
        const projects = await apiCall('/api/projects');
        document.querySelector('.sync-text').textContent = `Synced: ${projects.count} projects`;

        await loadProjects();
    } catch (e) {
        toast(`Sync failed: ${e.message}`, 'error');
    }
    hideLoading();
}

// ─── Projects ───────────────────────────────────────────────

async function loadProjects() {
    try {
        const data = await apiCall('/api/projects');
        appData.projects = data.projects || [];
        renderProjects();
        renderOverviewStats();
    } catch (e) { }
}

function renderProjects() {
    const tbody = document.getElementById('projectsBody');
    if (appData.projects.length === 0) {
        tbody.innerHTML = '<tr><td colspan="7" class="empty-state">Click "Sync Sheets" or add sheets in Settings to load data</td></tr>';
        return;
    }
    tbody.innerHTML = appData.projects.map(p => {
        const auditBadge = p.audit_rating
            ? `<span class="badge badge-${p.audit_rating}">${p.audit_score || '—'}/5</span>`
            : '<span class="badge" style="opacity:0.3">N/A</span>';
        return `<tr>
            <td><code style="color:var(--accent-cyan)">${p.charge_code}</code></td>
            <td style="color:var(--text-primary);font-weight:500">${p.client || '—'}</td>
            <td>${fmtNum(p.total_plan_spend)}</td>
            <td>${fmtNum(p.total_actual_spend)}</td>
            <td style="color:var(--accent-green)">${fmtNum(p.total_revenue)}</td>
            <td>${auditBadge}</td>
            <td><button class="btn btn-ghost btn-sm" onclick="viewProject('${p.charge_code}')">View →</button></td>
        </tr>`;
    }).join('');
}

function renderOverviewStats() {
    if (appData.projects.length === 0) return;
    const totalSpend = appData.projects.reduce((s, p) => s + (p.total_actual_spend || 0), 0);
    const totalPlan = appData.projects.reduce((s, p) => s + (p.total_plan_spend || 0), 0);
    const totalRev = appData.projects.reduce((s, p) => s + (p.total_revenue || 0), 0);
    const achievement = totalPlan > 0 ? (totalSpend / totalPlan * 100).toFixed(1) : '—';

    document.getElementById('statProjects').textContent = appData.projects.length;
    document.getElementById('statSpend').textContent = fmtNum(totalSpend);
    document.getElementById('statRevenue').textContent = fmtNum(totalRev);
    document.getElementById('statAchievement').textContent = achievement + '%';

    const good = appData.projects.filter(p => p.audit_rating === 'good').length;
    const avg = appData.projects.filter(p => p.audit_rating === 'average').length;
    const alert = appData.projects.filter(p => p.audit_rating === 'alert').length;
    const total = appData.projects.length || 1;

    document.getElementById('auditGood').textContent = good;
    document.getElementById('auditAvg').textContent = avg;
    document.getElementById('auditAlert').textContent = alert;
    document.getElementById('barGood').style.width = (good / total * 100) + '%';
    document.getElementById('barAvg').style.width = (avg / total * 100) + '%';
    document.getElementById('barAlert').style.width = (alert / total * 100) + '%';

    renderOverviewChart();
}

function filterProjects() {
    const search = document.getElementById('projectSearch').value.toLowerCase();
    const rows = document.querySelectorAll('#projectsBody tr');
    rows.forEach(row => {
        const text = row.textContent.toLowerCase();
        row.style.display = text.includes(search) ? '' : 'none';
    });
}

// ─── Project Detail ─────────────────────────────────────────

async function viewProject(chargeCode) {
    showLoading('Loading project detail...');
    try {
        const data = await apiCall(`/api/projects/${chargeCode}`);
        renderProjectDetail(data);
        showView('detail');
    } catch (e) {
        toast(`Error: ${e.message}`, 'error');
    }
    hideLoading();
}

function renderProjectDetail(data) {
    const project = data.project;
    document.getElementById('detailTitle').textContent = `${project.client || project.charge_code}`;
    document.getElementById('detailBadge').textContent = project.charge_code;
    document.getElementById('detailBadge').className = 'badge badge-on_track';

    const planChannels = data.plan_by_channel || [];
    const actualChannels = data.actual_by_channel || [];
    const allChannels = [...new Set([
        ...planChannels.map(c => c.channel),
        ...actualChannels.map(c => c.channel),
    ])];

    renderChart('detailSpendChart', {
        type: 'bar',
        data: {
            labels: allChannels,
            datasets: [
                {
                    label: 'Plan Spend',
                    data: allChannels.map(ch => { const f = planChannels.find(c => c.channel === ch); return f ? f.spending : 0; }),
                    backgroundColor: 'rgba(59, 130, 246, 0.7)', borderColor: 'rgba(59, 130, 246, 1)', borderWidth: 1, borderRadius: 4,
                },
                {
                    label: 'Actual Spend',
                    data: allChannels.map(ch => { const f = actualChannels.find(c => c.channel === ch); return f ? f.spending : 0; }),
                    backgroundColor: 'rgba(249, 115, 22, 0.7)', borderColor: 'rgba(249, 115, 22, 1)', borderWidth: 1, borderRadius: 4,
                },
            ],
        },
        options: chartOptions(''),
    });

    renderChart('detailFunnelChart', {
        type: 'bar',
        data: {
            labels: allChannels,
            datasets: [
                {
                    label: 'Impressions',
                    data: allChannels.map(ch => { const f = actualChannels.find(c => c.channel === ch); return f ? f.funnel1 : 0; }),
                    backgroundColor: 'rgba(6, 182, 212, 0.6)', borderRadius: 4,
                },
                {
                    label: 'Sessions',
                    data: allChannels.map(ch => { const f = actualChannels.find(c => c.channel === ch); return f ? f.funnel2 : 0; }),
                    backgroundColor: 'rgba(139, 92, 246, 0.6)', borderRadius: 4,
                },
            ],
        },
        options: chartOptions(''),
    });

    const monthly = data.actual_by_month || [];
    renderChart('detailTrendChart', {
        type: 'line',
        data: {
            labels: monthly.map(m => `${m.month}/${m.year}`),
            datasets: [
                { label: 'Spending', data: monthly.map(m => m.spending), borderColor: '#3b82f6', backgroundColor: 'rgba(59, 130, 246, 0.1)', fill: true, tension: 0.4, pointRadius: 4 },
                { label: 'Revenue', data: monthly.map(m => m.revenue), borderColor: '#10b981', backgroundColor: 'rgba(16, 185, 129, 0.1)', fill: true, tension: 0.4, pointRadius: 4 },
            ],
        },
        options: chartOptions(''),
    });
}

// ─── Audit ──────────────────────────────────────────────────

async function runAudit() {
    showLoading('Running audit on all projects...');
    try {
        const result = await apiCall('/api/audit/run', { method: 'POST' });
        toast(`Audit complete! Good: ${result.summary.good}, Average: ${result.summary.average}, Alert: ${result.summary.alert}`, 'success');
        await loadProjects();
        await loadAuditResults();
        showView('audit');
    } catch (e) {
        toast(`Audit failed: ${e.message}`, 'error');
    }
    hideLoading();
}

async function loadAuditResults() {
    try {
        const data = await apiCall('/api/audit/results');
        appData.auditResults = data.results || [];
        renderAuditResults();
    } catch (e) { }
}

function renderAuditResults() {
    const grid = document.getElementById('auditGrid');
    if (appData.auditResults.length === 0) {
        grid.innerHTML = '<div class="empty-state">Click "Run Audit" to evaluate all project dashboards</div>';
        return;
    }
    const byProject = {};
    appData.auditResults.forEach(r => {
        if (!byProject[r.charge_code]) {
            byProject[r.charge_code] = { charge_code: r.charge_code, client: r.client || r.charge_code, total_score: r.total_score, rating: r.rating, rules: [] };
        }
        byProject[r.charge_code].rules.push(r);
    });
    const projects = Object.values(byProject);
    projects.sort((a, b) => a.total_score - b.total_score);

    grid.innerHTML = projects.map(p => {
        const rulesHtml = p.rules.map(r => {
            const icon = r.passed ? '✅' : '❌';
            return `<div class="audit-rule"><span class="rule-icon">${icon}</span><span class="rule-name">${r.rule_name}</span><span class="rule-detail">${r.details || ''}</span></div>`;
        }).join('');
        return `<div class="audit-card" data-rating="${p.rating}">
            <div class="audit-card-header"><div><div class="audit-client">${p.client}</div><div class="audit-code">${p.charge_code}</div></div><div class="audit-score ${p.rating}">${p.total_score}/5</div></div>
            <div class="audit-rules">${rulesHtml}</div>
        </div>`;
    }).join('');
}

function filterAudit() {
    const filter = document.getElementById('auditFilter').value;
    document.querySelectorAll('.audit-card').forEach(card => {
        card.style.display = (filter === 'all' || card.dataset.rating === filter) ? '' : 'none';
    });
}

// ─── Analysis ───────────────────────────────────────────────

async function loadAnalysis() {
    try {
        const data = await apiCall('/api/analysis/overview');
        appData.analysis = data;
        renderAnalysis();
    } catch (e) { }
}

function renderAnalysis() {
    const an = appData.analysis;
    if (!an) return;
    document.getElementById('onTrackCount').textContent = an.on_track;
    document.getElementById('atRiskCount').textContent = an.at_risk;
    document.getElementById('offTrackCount').textContent = an.off_track;

    const tbody = document.getElementById('analysisBody');
    if (!an.projects || an.projects.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" class="empty-state">No analysis data available</td></tr>';
        return;
    }
    tbody.innerHTML = an.projects.map(p => {
        const statusIcons = { on_track: '✅', at_risk: '⚠️', off_track: '🔴' };
        const statusLabels = { on_track: 'On Track', at_risk: 'At Risk', off_track: 'Off Track' };
        return `<tr>
            <td><span class="badge badge-${p.status}">${statusIcons[p.status]} ${statusLabels[p.status]}</span></td>
            <td><code style="color:var(--accent-cyan)">${p.charge_code}</code></td>
            <td style="font-weight:500">${p.client || '—'}</td>
            <td style="color:${p.spend_variance > 0 ? 'var(--accent-red)' : 'var(--accent-green)'}">${p.spend_variance > 0 ? '+' : ''}${p.spend_variance}%</td>
            <td style="color:${(p.roi || 0) >= 0 ? 'var(--accent-green)' : 'var(--accent-red)'}">${p.roi !== null ? p.roi + '%' : 'N/A'}</td>
            <td style="font-size:12px;max-width:300px">${p.recommendation || '—'}</td>
        </tr>`;
    }).join('');
}

// ─── Google Chat ────────────────────────────────────────────

async function sendToChat() {
    showLoading('Sending to Google Chat...');
    try {
        const body = {};
        if (appData.settings.webhookUrl) body.webhook_url = appData.settings.webhookUrl;
        const result = await apiCall('/api/chat/send', { method: 'POST', body: JSON.stringify(body) });
        if (result.chat_result?.success) {
            toast('Recommendation sent to Google Chat! ✅', 'success');
        } else {
            toast(`Chat: ${result.chat_result?.error || 'Preview generated (no webhook URL)'}`, 'info');
        }
    } catch (e) {
        toast(`Chat error: ${e.message}`, 'error');
    }
    hideLoading();
}

// ─── Multi-Sheet Management ─────────────────────────────────

function extractSheetId(input) {
    input = input.trim();
    const match = input.match(/spreadsheets\/d\/([a-zA-Z0-9_-]+)/);
    if (match) return match[1];
    if (input.length > 20 && /^[a-zA-Z0-9_-]+$/.test(input)) return input;
    return input;
}

async function addSheet() {
    const rawInput = document.getElementById('newSheetId').value.trim();
    const sheetName = document.getElementById('newSheetName').value.trim();
    const planTab = document.getElementById('newPlanTab').value.trim() || 'KPIs';
    const actualTab = document.getElementById('newActualTab').value.trim() || 'Raw Data';

    if (!rawInput) { toast('Please enter a Sheet ID or URL', 'error'); return; }
    const sheetId = extractSheetId(rawInput);

    showLoading('Adding & syncing sheet...');
    try {
        const params = new URLSearchParams({
            sheet_id: sheetId,
            sheet_name: sheetName || `Sheet ${sheetId.substring(0, 8)}`,
            plan_tab: planTab,
            actual_tab: actualTab,
        });
        await apiCall(`/api/sheets?${params}`, { method: 'POST' });
        toast('Sheet registered! Syncing data...', 'success');

        document.getElementById('newSheetId').value = '';
        document.getElementById('newSheetName').value = '';

        const syncParams = new URLSearchParams({ sheet_id: sheetId });
        await apiCall(`/api/sheets/sync?${syncParams}`, { method: 'POST' });
        toast('Sheet synced successfully ✅', 'success');

        await loadSheets();
        await loadProjects();
    } catch (e) {
        toast(`Failed: ${e.message}`, 'error');
    }
    hideLoading();
}

async function deleteSheetById(sheetId) {
    if (!confirm(`Delete this sheet and ALL its project data?\n\nSheet ID: ${sheetId}`)) return;
    showLoading('Deleting sheet...');
    try {
        const result = await apiCall(`/api/sheets/${sheetId}`, { method: 'DELETE' });
        toast(`Deleted sheet + ${result.deleted_projects} projects`, 'success');
        await loadSheets();
        await loadProjects();
    } catch (e) {
        toast(`Delete failed: ${e.message}`, 'error');
    }
    hideLoading();
}

async function syncOneSheet(sheetId) {
    showLoading('Syncing sheet...');
    try {
        const params = new URLSearchParams({ sheet_id: sheetId });
        const result = await apiCall(`/api/sheets/sync?${params}`, { method: 'POST' });
        toast(`Synced! ${result.projects_synced} projects`, 'success');
        await loadSheets();
        await loadProjects();
    } catch (e) {
        toast(`Sync failed: ${e.message}`, 'error');
    }
    hideLoading();
}

async function syncAllSheets() {
    showLoading('Syncing all registered sheets...');
    try {
        const result = await apiCall('/api/sheets/sync-all', { method: 'POST' });
        const msg = `Synced ${result.synced} sheets → ${result.total_projects} projects`;
        toast(result.failed > 0 ? `${msg} (${result.failed} failed)` : msg + ' ✅', result.failed > 0 ? 'info' : 'success');
        await loadSheets();
        await loadProjects();
        document.querySelector('.sync-dot').classList.add('active');
        document.querySelector('.sync-text').textContent = `Synced: ${result.total_projects} projects`;
    } catch (e) {
        toast(`Sync all failed: ${e.message}`, 'error');
    }
    hideLoading();
}

async function loadSheets() {
    try {
        const data = await apiCall('/api/sheets');
        appData.sheets = data.sheets || [];
        renderSheets();
    } catch (e) { }
}

function renderSheets() {
    const tbody = document.getElementById('sheetsBody');
    if (!tbody) return;

    if (appData.sheets.length === 0) {
        tbody.innerHTML = '<tr><td colspan="7" class="empty-state">No sheets registered yet. Add one above ☝️</td></tr>';
        return;
    }
    tbody.innerHTML = appData.sheets.map(s => {
        const shortId = s.sheet_id.length > 16 ? s.sheet_id.substring(0, 8) + '…' + s.sheet_id.slice(-6) : s.sheet_id;
        const synced = s.last_synced
            ? new Date(s.last_synced + 'Z').toLocaleString('vi-VN', { dateStyle: 'short', timeStyle: 'short' })
            : '<span style="color:var(--accent-yellow)">Not synced</span>';
        return `<tr>
            <td style="font-weight:600;color:var(--text-primary)">${s.sheet_name || '—'}</td>
            <td><code style="color:var(--accent-cyan);font-size:11px" title="${s.sheet_id}">${shortId}</code></td>
            <td>${s.plan_tab || 'KPIs'}</td>
            <td>${s.actual_tab || 'Raw Data'}</td>
            <td style="font-weight:700">${s.project_count || 0}</td>
            <td style="font-size:12px">${synced}</td>
            <td>
                <div style="display:flex;gap:4px">
                    <button class="btn btn-ghost btn-sm" onclick="syncOneSheet('${s.sheet_id}')" title="Sync">🔄</button>
                    <button class="btn btn-ghost btn-sm" onclick="window.open('${s.sheet_url}','_blank')" title="Open">🔗</button>
                    <button class="btn btn-ghost btn-sm" onclick="deleteSheetById('${s.sheet_id}')" title="Delete" style="color:var(--accent-red)">🗑️</button>
                </div>
            </td>
        </tr>`;
    }).join('');
}

// ─── Settings ────────────────────────────────────────────────

function saveSettings() {
    appData.settings = { webhookUrl: document.getElementById('webhookInput').value.trim() };
    localStorage.setItem('pinpointSettings', JSON.stringify(appData.settings));
    toast('Webhook saved! ✅', 'success');
}

// ─── Charts ──────────────────────────────────────────────────

function renderOverviewChart() {
    const top = [...appData.projects].sort((a, b) => (b.total_actual_spend || 0) - (a.total_actual_spend || 0)).slice(0, 10);
    renderChart('overviewChart', {
        type: 'bar',
        data: {
            labels: top.map(p => p.client || p.charge_code),
            datasets: [
                { label: 'Plan Spend', data: top.map(p => p.total_plan_spend || 0), backgroundColor: 'rgba(59, 130, 246, 0.6)', borderRadius: 4 },
                { label: 'Actual Spend', data: top.map(p => p.total_actual_spend || 0), backgroundColor: 'rgba(249, 115, 22, 0.6)', borderRadius: 4 },
            ],
        },
        options: chartOptions('Top 10 Projects'),
    });
}

function chartOptions(title) {
    return {
        responsive: true, maintainAspectRatio: false,
        plugins: {
            legend: { labels: { color: '#94a3b8', font: { family: 'Inter', size: 11 } } },
            title: title ? { display: true, text: title, color: '#94a3b8', font: { family: 'Inter', size: 12, weight: 'normal' } } : { display: false },
        },
        scales: {
            x: { ticks: { color: '#64748b', font: { size: 10 }, maxRotation: 45 }, grid: { color: 'rgba(255,255,255,0.03)' } },
            y: { ticks: { color: '#64748b', font: { size: 10 }, callback: v => fmtNum(v) }, grid: { color: 'rgba(255,255,255,0.03)' } },
        },
    };
}

function renderChart(canvasId, config) {
    if (chartInstances[canvasId]) chartInstances[canvasId].destroy();
    const ctx = document.getElementById(canvasId);
    if (!ctx) return;
    chartInstances[canvasId] = new Chart(ctx, config);
}

// ─── Utilities ───────────────────────────────────────────────

function fmtNum(n) {
    if (n === null || n === undefined) return '—';
    n = Number(n);
    if (isNaN(n)) return '—';
    if (Math.abs(n) >= 1e9) return (n / 1e9).toFixed(1) + 'B';
    if (Math.abs(n) >= 1e6) return (n / 1e6).toFixed(1) + 'M';
    if (Math.abs(n) >= 1e3) return (n / 1e3).toFixed(1) + 'K';
    return n.toFixed(0);
}

function toast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    const el = document.createElement('div');
    el.className = `toast toast-${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => el.remove(), 3000);
}

function showLoading(text = 'Loading...') {
    document.getElementById('loadingText').textContent = text;
    document.getElementById('loadingOverlay').classList.add('active');
}

function hideLoading() {
    document.getElementById('loadingOverlay').classList.remove('active');
}
