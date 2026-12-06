// Teacher Live Monitoring & Dashboard Engine

let currentRoomCode = "";
let currentTeacher = null;
let dashboardData = null;
let ws = null;
let pollingInterval = null;
let currentViewMode = "cards"; // 'cards' or 'table'
let selectedClassFilter = "all";
let currentModalStudentId = null;
let deviceReportsData = [];
const pendingPhoneVerificationIds = new Set();

document.addEventListener("DOMContentLoaded", async () => {
    currentTeacher = getSavedUser();
    if (!currentTeacher || currentTeacher.role !== "teacher") {
        alert("Для доступу до кабінету потрібна авторизація вчителя.");
        window.location.href = "/";
        return;
    }

    const pathParts = window.location.pathname.split("/").filter(Boolean);
    currentRoomCode = pathParts[pathParts.length - 1];

    if (!currentRoomCode) {
        window.location.href = "/hierarchy";
        return;
    }

    document.getElementById("room-code-badge").textContent = currentRoomCode;
    document.getElementById("empty-room-code").textContent = currentRoomCode;

    await refreshDashboardData();
    connectWebSocket();

    // Background fallback polling every 4 seconds
    pollingInterval = setInterval(refreshDashboardData, 4000);
});

function handleClassFilterChange(val) {
    selectedClassFilter = val;
    renderDashboard();
}

function filterStudents() {
    renderDashboard();
}

async function refreshDashboardData() {
    const refreshIcon = document.getElementById("refresh-icon");
    if (refreshIcon) refreshIcon.classList.add("fa-spin");

    try {
        const resp = await fetch(`/api/teacher/rooms/${currentRoomCode}/dashboard`);
        if (!resp.ok) {
            console.error("Failed to load dashboard data");
            return;
        }

        dashboardData = await resp.json();
        renderDashboard();
        if (currentRoomCode === "info-8-pc-investigation") {
            await refreshDeviceReports();
        }
    } catch (err) {
        console.error("Dashboard refresh error:", err);
    } finally {
        if (refreshIcon) refreshIcon.classList.remove("fa-spin");
    }
}

async function refreshDeviceReports() {
    if (currentRoomCode !== "info-8-pc-investigation") return;
    try {
        const response = await fetch(`/api/teacher/rooms/${currentRoomCode}/device-reports`);
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Не вдалося завантажити технічні паспорти.");
        deviceReportsData = data.reports || [];
        renderDeviceReports();
    } catch (error) {
        const status = document.getElementById("device-reports-status");
        if (status) status.textContent = error.message || "Не вдалося завантажити технічні паспорти.";
    }
}

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
    })[character]);
}

function renderDeviceReports() {
    const section = document.getElementById("device-reports-section");
    const list = document.getElementById("device-reports-list");
    const count = document.getElementById("device-reports-count");
    const status = document.getElementById("device-reports-status");
    if (!section || !list) return;

    const isDeviceReportRoom = currentRoomCode === "info-8-pc-investigation";
    section.classList.toggle("hidden", !isDeviceReportRoom);
    if (!isDeviceReportRoom) return;

    const searchValue = (document.getElementById("student-search-input")?.value || "").toLowerCase().trim();
    const filteredReports = deviceReportsData.filter(report => {
        const matchesSearch = !searchValue || (report.student_name || "").toLowerCase().includes(searchValue);
        const matchesClass = selectedClassFilter === "all" || report.class_name === selectedClassFilter;
        return matchesSearch && matchesClass;
    });
    if (count) count.textContent = `${deviceReportsData.length} звітів`;
    if (status) status.textContent = deviceReportsData.length
        ? (filteredReports.length ? `Показано: ${filteredReports.length}` : "За обраними фільтрами звітів не знайдено.")
        : "Учні ще не зберегли технічні паспорти.";

    if (!filteredReports.length) {
        list.innerHTML = deviceReportsData.length
            ? `<div class="xl:col-span-2 rounded-2xl bg-slate-50 p-5 text-center text-sm text-slate-500">За обраними фільтрами звітів не знайдено.</div>`
            : "";
        return;
    }

    list.innerHTML = filteredReports.map(report => {
        const isPhone = report.device_type === "phone";
        const deviceName = isPhone
            ? `${report.phone_platform === "ios" ? "iOS" : "Android"}: ${escapeHtml(report.phone_model)}`
            : "Комп'ютер або ноутбук";
        const specs = [
            ["Процесор", report.cpu_model],
            ["Ядра", report.cpu_cores],
            ["Частота", `${report.cpu_frequency_ghz} ГГц`],
            ["Розрядність", `${report.cpu_bitness} біти`],
            ["RAM", `${report.ram_model} · ${report.ram_capacity_gb} ГБ`],
            ["Довготривала пам'ять", `${report.storage_type} · ${report.storage_capacity_gb} ГБ`],
        ];
        const specRows = specs.map(([label, value]) => `
            <div class="rounded-xl bg-slate-50 border border-slate-100 px-3 py-2">
                <dt class="text-[10px] uppercase tracking-wide font-bold text-slate-500">${escapeHtml(label)}</dt>
                <dd class="mt-0.5 text-sm font-semibold text-slate-800 break-words">${escapeHtml(value)}</dd>
            </div>
        `).join("");
        const verifyButton = isPhone ? `
            <button onclick="verifyPhoneSpecs(${Number(report.id)})" ${pendingPhoneVerificationIds.has(report.id) ? "disabled" : ""}
                    class="inline-flex items-center gap-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 disabled:cursor-wait text-white px-4 py-2 text-xs font-black transition">
                <i class="fa-solid ${pendingPhoneVerificationIds.has(report.id) ? "fa-spinner fa-spin" : "fa-magnifying-glass-chart"}"></i>
                ${pendingPhoneVerificationIds.has(report.id) ? "Перевіряємо…" : "Перевірити телефон в інтернеті"}
            </button>
        ` : "";
        return `
            <article class="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 shadow-sm min-w-0">
                <div class="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                    <div class="min-w-0">
                        <div class="font-black text-slate-900 break-words">${escapeHtml(report.student_name)}</div>
                        <div class="mt-0.5 text-xs text-slate-500">${escapeHtml(report.class_name)} · ${deviceName}</div>
                    </div>
                    ${verifyButton}
                </div>
                <dl class="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-2">${specRows}</dl>
                ${renderVerificationHistory(report.verification_history || [])}
            </article>
        `;
    }).join("");
}

function verificationStatusInfo(status) {
    const statuses = {
        completed: ["Порівняння готове", "bg-emerald-50 text-emerald-700 border-emerald-200"],
        incomplete_sources: ["Неповні джерела", "bg-amber-50 text-amber-800 border-amber-200"],
        ambiguous_model: ["Модель неоднозначна", "bg-amber-50 text-amber-800 border-amber-200"],
        missing_api_key: ["Не налаштовано API-ключ", "bg-rose-50 text-rose-700 border-rose-200"],
        timeout: ["Час очікування вичерпано", "bg-rose-50 text-rose-700 border-rose-200"],
        invalid_response: ["Некоректна відповідь", "bg-rose-50 text-rose-700 border-rose-200"],
        provider_error: ["Помилка сервісу", "bg-rose-50 text-rose-700 border-rose-200"],
    };
    return statuses[status] || ["Перевірка не виконана", "bg-rose-50 text-rose-700 border-rose-200"];
}

function renderVerificationHistory(history) {
    if (!history.length) {
        return `<div class="mt-4 rounded-xl border border-dashed border-slate-300 p-3 text-xs text-slate-500">AI-перевірку ще не запускали.</div>`;
    }

    return `<div class="mt-5 space-y-3">
        <h3 class="text-sm font-black text-slate-800">Історія веб-перевірок (${history.length})</h3>
        ${history.map((verification, index) => {
            const [statusLabel, statusClass] = verificationStatusInfo(verification.status);
            const timestamp = verification.created_at ? new Date(verification.created_at).toLocaleString() : "Час невідомий";
            const reference = verification.reference_specs || {};
            const comparisons = (verification.comparison || []).map(field => {
                const references = (field.reference_values || []).map(escapeHtml).join(" / ") || "Не знайдено";
                const rowStatusClass = field.status === "збігається"
                    ? "text-emerald-700 bg-emerald-50"
                    : field.status === "розбіжність" ? "text-rose-700 bg-rose-50" : "text-amber-800 bg-amber-50";
                return `<tr class="border-t border-slate-100 align-top">
                    <td class="px-2 py-2 font-semibold text-slate-700">${escapeHtml(field.label)}</td>
                    <td class="px-2 py-2 text-slate-800">${escapeHtml(field.submitted)}</td>
                    <td class="px-2 py-2 text-slate-600">${references}</td>
                    <td class="px-2 py-2"><span class="inline-flex rounded-full px-2 py-1 text-[10px] font-black ${rowStatusClass}">${escapeHtml(field.status)}</span>
                        <div class="mt-1 text-[10px] leading-snug text-slate-500">${escapeHtml(field.explanation)}</div></td>
                </tr>`;
            }).join("");
            const sources = (verification.sources || []).map(source => {
                if (!/^https?:\/\//i.test(source.url || "")) return "";
                return `<li><a href="${escapeHtml(source.url)}" target="_blank" rel="noopener noreferrer" class="break-all text-indigo-700 underline hover:text-indigo-900">${escapeHtml(source.title || source.url)}</a></li>`;
            }).join("");
            const referenceDetails = reference.canonical_model ? `
                <div class="mt-2 text-xs text-slate-600">
                    <b>Знайдена модель:</b> ${escapeHtml(reference.canonical_model)}
                    ${reference.notes ? `<span class="block mt-1">${escapeHtml(reference.notes)}</span>` : ""}
                </div>` : "";
            return `<div class="rounded-xl border border-slate-200 bg-slate-50 p-3">
                <div class="flex flex-wrap items-center justify-between gap-2">
                    <div class="text-xs font-black text-slate-700">Запуск ${history.length - index} · ${escapeHtml(timestamp)}</div>
                    <span class="rounded-full border px-2.5 py-1 text-[10px] font-black ${statusClass}">${statusLabel}</span>
                </div>
                ${verification.error_message ? `<p class="mt-2 text-xs font-semibold text-rose-700">${escapeHtml(verification.error_message)}</p>` : ""}
                ${referenceDetails}
                ${comparisons ? `<div class="mt-3 overflow-x-auto rounded-lg border border-slate-200 bg-white"><table class="w-full min-w-[560px] text-left text-[11px]"><thead class="bg-slate-100 text-slate-500 uppercase"><tr><th class="px-2 py-2">Параметр</th><th class="px-2 py-2">Указав учень</th><th class="px-2 py-2">Знайдені варіанти</th><th class="px-2 py-2">Статус і пояснення</th></tr></thead><tbody>${comparisons}</tbody></table></div>` : ""}
                ${sources ? `<div class="mt-3 text-xs"><b class="text-slate-700">Джерела:</b><ul class="mt-1 list-disc pl-5 space-y-1">${sources}</ul></div>` : ""}
            </div>`;
        }).join("")}
    </div>`;
}

async function verifyPhoneSpecs(reportId) {
    pendingPhoneVerificationIds.add(reportId);
    renderDeviceReports();
    const status = document.getElementById("device-reports-status");
    try {
        const response = await fetch(`/api/teacher/device-reports/${reportId}/verify-phone`, { method: "POST" });
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Не вдалося запустити перевірку.");
        await refreshDeviceReports();
        if (data.verification?.error_message && status) status.textContent = data.verification.error_message;
    } catch (error) {
        if (status) status.textContent = error.message || "Помилка під час перевірки телефона.";
    } finally {
        pendingPhoneVerificationIds.delete(reportId);
        renderDeviceReports();
    }
}

function renderDashboard() {
    if (!dashboardData) return;
    renderDeviceReports();

    // Header info
    document.getElementById("room-topic-title").textContent = dashboardData.room.topic_name;
    document.getElementById("topic-grade-subject").textContent = `${dashboardData.room.grade_name} • ${dashboardData.room.subject_name}`;

    // Filter students
    const searchVal = (document.getElementById("student-search-input")?.value || "").toLowerCase().trim();
    const classVal = selectedClassFilter;

    const filteredStudents = dashboardData.students.filter(s => {
        const matchesSearch = s.name.toLowerCase().includes(searchVal);
        const matchesClass = (classVal === "all" || !classVal) ? true : (s.class_name === classVal);
        return matchesSearch && matchesClass;
    });

    // KPIs based on filtered view
    const totalStudents = filteredStudents.length;
    const onlineActive = filteredStudents.filter(s => s.is_online && s.is_tab_active).length;
    const tabHidden = filteredStudents.filter(s => s.is_online && !s.is_tab_active).length;
    
    let totalSolvedSum = 0;
    filteredStudents.forEach(s => totalSolvedSum += s.solved_count);
    const avgProgress = (totalStudents > 0 && dashboardData.room.total_tasks > 0)
        ? Math.round((totalSolvedSum / (totalStudents * dashboardData.room.total_tasks)) * 100)
        : 0;

    document.getElementById("stat-total-students").textContent = totalStudents;
    document.getElementById("stat-active-online").textContent = onlineActive;
    document.getElementById("stat-tab-hidden").textContent = tabHidden;
    document.getElementById("stat-avg-progress").textContent = `${avgProgress}%`;

    const emptyState = document.getElementById("empty-state");
    const cardsView = document.getElementById("students-cards-view");
    const tableView = document.getElementById("students-table-view");

    if (dashboardData.all_students_count === 0 && dashboardData.students.length === 0) {
        emptyState.classList.remove("hidden");
        cardsView.classList.add("hidden");
        tableView.classList.add("hidden");
        return;
    } else {
        emptyState.classList.add("hidden");
    }

    if (currentViewMode === "cards") {
        cardsView.classList.remove("hidden");
        tableView.classList.add("hidden");
        renderCardsView(filteredStudents);
    } else {
        cardsView.classList.add("hidden");
        tableView.classList.remove("hidden");
        renderTableView(filteredStudents);
    }
}

function renderCardsView(students) {
    const container = document.getElementById("students-cards-view");
    container.innerHTML = "";

    if (students.length === 0) {
        container.innerHTML = `<div class="col-span-full py-8 text-center text-slate-400 text-sm">Учнів за обраними критеріями не знайдено.</div>`;
        return;
    }

    students.forEach(s => {
        const card = document.createElement("div");

        // Status badge config
        let statusBadge = "";
        let borderHighlight = "border-slate-200";

        if (s.is_online && s.is_tab_active) {
            statusBadge = `
                <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                    <span class="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span> Онлайн (працює)
                </span>
            `;
            borderHighlight = "border-emerald-300 ring-1 ring-emerald-400/30";
        } else if (s.is_online && !s.is_tab_active) {
            statusBadge = `
                <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold bg-amber-50 text-amber-700 border border-amber-200" title="Учень згорнув сторінку або перемкнувся на іншу вкладку">
                    <i class="fa-solid fa-triangle-exclamation text-amber-500"></i> Згорнув вкладку (${s.seconds_since_heartbeat}с)
                </span>
            `;
            borderHighlight = "border-amber-300 ring-1 ring-amber-400/30";
        } else {
            statusBadge = `
                <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-slate-100 text-slate-500 border border-slate-200">
                    <span class="w-2 h-2 rounded-full bg-slate-300"></span> Офлайн
                </span>
            `;
        }

        const pct = Math.round((s.solved_count / s.total_tasks) * 100);

        // Render 20 mini progress squares
        let matrixHtml = `<div class="grid grid-cols-10 gap-1 my-3">`;
        s.tasks_progress.forEach(tp => {
            let squareClass = "bg-slate-100 text-slate-400 border-slate-200";
            let tooltip = `Завдання #${tp.task_order}: ще не розв'язував`;

            if (tp.is_solved) {
                squareClass = "bg-emerald-500 text-white border-emerald-600 font-bold shadow-xs";
                tooltip = `Завдання #${tp.task_order}: вирішено вірно (${tp.attempt_count} спр.)`;
            } else if (tp.attempt_count > 0 && !tp.last_is_correct) {
                squareClass = "bg-rose-500 text-white border-rose-600 font-bold animate-pulse shadow-xs";
                const isFactor = tp.last_answer && tp.last_answer.includes("множник");
                tooltip = isFactor 
                    ? `Завдання #${tp.task_order}: ⚠️ Невірний множник! ${tp.last_answer} (${tp.attempt_count} спр.)`
                    : `Завдання #${tp.task_order}: помилка! Остання відповідь: "${tp.last_answer}" (${tp.attempt_count} спр.)`;
            } else if (s.is_online && s.current_task_order === tp.task_order) {
                squareClass = "bg-amber-400 text-slate-900 border-amber-500 font-black ring-2 ring-amber-300";
                tooltip = `Завдання #${tp.task_order}: зараз виконує`;
            }

            matrixHtml += `
                <div class="h-6 rounded-md border flex items-center justify-center text-[10px] cursor-pointer transition-transform hover:scale-125 hover:z-10 ${squareClass}"
                     title="${tooltip}" onclick="openStudentModal(${s.user_id})">
                    ${tp.task_order}
                </div>
            `;
        });
        matrixHtml += `</div>`;

        // Check if student has a current error (e.g. incorrect factor or wrong answer)
        const currentTaskProgress = s.tasks_progress.find(tp => tp.task_order === s.current_task_order) || s.tasks_progress[0];
        let currentTaskErrorBanner = "";
        if (currentTaskProgress && currentTaskProgress.attempt_count > 0 && !currentTaskProgress.last_is_correct) {
            const isFactor = currentTaskProgress.last_answer && currentTaskProgress.last_answer.includes("множник");
            currentTaskErrorBanner = `
                <div class="mt-2.5 p-2 rounded-xl bg-rose-50 border border-rose-200 text-[11px] text-rose-800 flex items-start gap-1.5 font-medium shadow-xs">
                    <i class="fa-solid fa-triangle-exclamation text-rose-600 mt-0.5 shrink-0"></i>
                    <div class="truncate flex-1" title="${currentTaskProgress.last_answer}">
                        <strong>${isFactor ? 'Помилка дільника' : 'Помилка'} у #${currentTaskProgress.task_order}:</strong> ${currentTaskProgress.last_answer}
                    </div>
                </div>
            `;
        }

        card.className = `bg-white rounded-3xl p-5 border ${borderHighlight} shadow-sm hover:shadow-md transition-all flex flex-col justify-between`;
        card.innerHTML = `
            <div>
                <div class="flex items-start justify-between gap-2 mb-2">
                    <div>
                        <div class="flex items-center gap-2">
                            <h4 class="text-base font-bold text-slate-900">${s.name}</h4>
                            <span class="px-2 py-0.5 rounded-lg text-xs font-black bg-indigo-50 text-indigo-700 border border-indigo-200">${s.class_name || "6-А"}</span>
                        </div>
                        <div class="text-[11px] text-slate-400 font-mono mt-0.5">
                            IP: ${s.ip_address || "127.0.0.1"} • ID: ${s.device_id ? s.device_id.substring(0, 8) : "—"}
                        </div>
                    </div>
                    ${statusBadge}
                </div>

                <div class="mt-3">
                    <div class="flex justify-between items-center text-xs font-bold text-slate-700 mb-1">
                        <span>Прогрес:</span>
                        <span class="text-brand-600">${s.solved_count} / ${s.total_tasks} (${pct}%)</span>
                    </div>
                    <div class="w-full bg-slate-100 rounded-full h-2 overflow-hidden border border-slate-200">
                        <div class="bg-gradient-to-r from-brand-500 to-emerald-600 h-full rounded-full" style="width: ${pct}%"></div>
                    </div>
                </div>

                <div class="text-xs text-slate-500 mt-3 font-medium flex justify-between">
                    <span>Поточне завдання: <strong class="text-slate-800">#${s.current_task_order || 1}</strong></span>
                    <span>Спроб всього: <strong class="text-slate-800">${s.total_attempts}</strong></span>
                </div>

                ${currentTaskErrorBanner}
                ${matrixHtml}
            </div>

            <div class="pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                <span class="text-slate-400 text-[11px]">Активність: ${s.last_active || "щойно"}</span>
                <button onclick="openStudentModal(${s.user_id})" class="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold transition flex items-center gap-1">
                    <i class="fa-solid fa-list-check text-xs"></i> Детальний звіт
                </button>
            </div>
        `;

        container.appendChild(card);
    });
}

function renderTableView(students) {
    const tbody = document.getElementById("students-table-body");
    tbody.innerHTML = "";

    students.forEach(s => {
        const pct = Math.round((s.solved_count / s.total_tasks) * 100);
        let statusBadge = "";
        if (s.is_online && s.is_tab_active) {
            statusBadge = `<span class="px-2.5 py-1 rounded-full text-xs font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">🟢 Онлайн</span>`;
        } else if (s.is_online && !s.is_tab_active) {
            statusBadge = `<span class="px-2.5 py-1 rounded-full text-xs font-bold bg-amber-50 text-amber-700 border border-amber-200">🟡 Згорнув (${s.seconds_since_heartbeat}с)</span>`;
        } else {
            statusBadge = `<span class="px-2.5 py-1 rounded-full text-xs font-medium bg-slate-100 text-slate-500 border border-slate-200">⚪ Офлайн</span>`;
        }

        const curTask = s.tasks_progress.find(tp => tp.task_order === s.current_task_order);
        let taskAlert = "";
        if (curTask && curTask.attempt_count > 0 && !curTask.last_is_correct) {
            const isFactor = curTask.last_answer && curTask.last_answer.includes("множник");
            taskAlert = `<span class="ml-1.5 px-1.5 py-0.5 rounded text-[10px] font-bold bg-rose-100 text-rose-700 border border-rose-200" title="${curTask.last_answer}">${isFactor ? '⚠️ Невірний множник' : '❌ Помилка'}</span>`;
        }

        const tr = document.createElement("tr");
        tr.className = "hover:bg-slate-50/80 transition";
        tr.innerHTML = `
            <td class="py-3 px-4 font-bold text-slate-900">
                <div class="flex items-center gap-2">
                    <span>${s.name}</span>
                    <span class="px-1.5 py-0.5 rounded text-[11px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-200">${s.class_name || "6-А"}</span>
                </div>
                <div class="text-[10px] text-slate-400 font-mono font-normal">IP: ${s.ip_address || "127.0.0.1"}</div>
            </td>
            <td class="py-3 px-4">${statusBadge}</td>
            <td class="py-3 px-4 font-semibold text-slate-800">Завдання #${s.current_task_order || 1} ${taskAlert}</td>
            <td class="py-3 px-4">
                <div class="flex items-center gap-2">
                    <div class="w-20 bg-slate-100 rounded-full h-2 overflow-hidden border border-slate-200">
                        <div class="bg-brand-500 h-full rounded-full" style="width: ${pct}%"></div>
                    </div>
                    <span class="font-bold text-slate-800">${s.solved_count}/${s.total_tasks}</span>
                </div>
            </td>
            <td class="py-3 px-4 text-slate-600">${s.total_attempts}</td>
            <td class="py-3 px-4 text-right">
                <button onclick="openStudentModal(${s.user_id})" class="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-xs transition">
                    Деталі
                </button>
            </td>
        `;
        tbody.appendChild(tr);
    });
}

function setViewMode(mode) {
    currentViewMode = mode;
    const cardsBtn = document.getElementById("view-mode-cards-btn");
    const tableBtn = document.getElementById("view-mode-table-btn");

    if (mode === "cards") {
        cardsBtn.className = "px-3 py-1.5 rounded-lg bg-white text-indigo-700 shadow-sm transition";
        tableBtn.className = "px-3 py-1.5 rounded-lg text-slate-600 hover:text-slate-900 transition";
    } else {
        tableBtn.className = "px-3 py-1.5 rounded-lg bg-white text-indigo-700 shadow-sm transition";
        cardsBtn.className = "px-3 py-1.5 rounded-lg text-slate-600 hover:text-slate-900 transition";
    }
    renderDashboard();
}

function filterStudents() {
    renderDashboard();
}

function renderPcConfigurationForTeacher(payload) {
    const specs = payload?.specs;
    if (!specs || typeof specs !== "object") return null;
    const classLabels = {
        office: "Офісний ПК",
        home: "Домашній універсальний ПК",
        gaming: "Ігровий ПК"
    };
    const value = field => escapeHtml(specs[field] || "—");
    const field = (label, key, suffix = "") => `
        <label class="block min-w-0">
            <span class="mb-1 block text-[9px] font-black uppercase tracking-wide text-slate-500">${escapeHtml(label)}</span>
            <span class="block min-h-9 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 text-[11px] font-semibold text-slate-800 break-words">${value(key)}${suffix}</span>
        </label>`;
    const link = (label, key) => {
        const url = String(specs[key] || "").trim();
        const safeUrl = /^https?:\/\/[^\s]+$/i.test(url) ? escapeHtml(url) : "";
        return `
            <div class="sm:col-span-2">
                <span class="mb-1 block text-[9px] font-black uppercase tracking-wide text-slate-500">${escapeHtml(label)}</span>
                ${safeUrl
                    ? `<a href="${safeUrl}" target="_blank" rel="noopener noreferrer" class="flex min-h-9 items-center justify-between gap-2 rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-2 text-[11px] font-bold text-indigo-800 hover:bg-indigo-100"><span class="truncate">${safeUrl}</span><i class="fa-solid fa-arrow-up-right-from-square shrink-0"></i></a>`
                    : `<span class="block rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-2 text-[11px] font-semibold text-rose-700">Некоректне посилання</span>`}
            </div>`;
    };
    const total = Number(String(specs.total_price || "").replace(/\s/g, "").replace(",", "."));
    const budget = Number(String(specs.budget || "").replace(/\s/g, "").replace(",", "."));
    const withinBudget = Number.isFinite(total) && Number.isFinite(budget) && total <= budget;

    return `
        <div class="mt-2 w-full overflow-hidden rounded-2xl border border-slate-200 bg-white text-left shadow-sm" role="form" aria-label="Конфігурація комп’ютера">
            <div class="flex flex-wrap items-center justify-between gap-2 bg-slate-900 px-4 py-3 text-white">
                <div>
                    <div class="text-[10px] font-bold uppercase tracking-wider text-slate-300">Конфігурація під потребу</div>
                    <div class="text-sm font-black">${escapeHtml(classLabels[payload.computer_class] || payload.computer_class || "Комп’ютер")}</div>
                </div>
                <span class="rounded-full px-2.5 py-1 text-[10px] font-black ${withinBudget ? "bg-emerald-500 text-white" : "bg-rose-500 text-white"}">${withinBudget ? "У межах бюджету" : "Бюджет перевищено"}</span>
            </div>
            <fieldset class="p-3" disabled>
                <legend class="px-1 text-xs font-black text-slate-800">Системний блок</legend>
                <div class="mt-1 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                    ${link("Посилання на системний блок", "system_unit_url")}
                    ${field("Процесор", "processor")}
                    ${field("Кількість ядер", "cores")}
                    ${field("Базова частота", "base_frequency", " ГГц")}
                    ${field("RAM", "ram", " ГБ")}
                    ${field("SSD", "ssd", " ГБ")}
                    ${field("Відеоадаптер", "video_adapter")}
                    ${field("Тип відеоадаптера", "video_adapter_type")}
                    ${field("Відеопам’ять", "video_memory")}
                </div>
            </fieldset>
            <fieldset class="border-t border-slate-200 p-3" disabled>
                <legend class="px-1 text-xs font-black text-slate-800">Монітор</legend>
                <div class="mt-1 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                    ${link("Посилання на монітор", "monitor_url")}
                    ${field("Діагональ", "diagonal", " дюймів")}
                    ${field("Роздільна здатність", "resolution")}
                    ${field("Частота", "refresh_rate", " Гц")}
                </div>
            </fieldset>
            <fieldset class="border-t border-slate-200 bg-slate-50 p-3" disabled>
                <legend class="px-1 text-xs font-black text-slate-800">Бюджет</legend>
                <div class="mt-1 grid grid-cols-2 gap-2 sm:grid-cols-5">
                    ${field("Системний блок", "system_unit_price", " грн")}
                    ${field("Монітор", "monitor_price", " грн")}
                    ${field("Загальна ціна", "total_price", " грн")}
                    ${field("Бюджет", "budget", " грн")}
                    ${field("Залишок", "remaining", " грн")}
                </div>
            </fieldset>
        </div>`;
}

function renderComputerEvolutionForTeacher(payload) {
    const computers = payload?.computer ? [payload.computer] : payload?.computers;
    if (!Array.isArray(computers) || computers.length === 0) return null;
    const fields = [
        ["Рік створення", "year"], ["Країна створення", "country"],
        ["Розробники", "developers"], ["Елементна база", "element_base"],
        ["Кількість елементів", "element_count"], ["Мікропроцесор", "microprocessor"],
        ["Маса, кг", "mass"], ["Розміри", "dimensions"], ["Площа, м²", "area"],
        ["Швидкодія", "performance"], ["Обсяг пам’яті", "memory"],
        ["Потужність, Вт", "power"], ["Основне призначення", "purpose"]
    ];
    const safeLink = (url, label) => {
        const value = String(url || "").trim();
        if (!/^https?:\/\/[^\s]+$/i.test(value)) return `<span class="text-[10px] font-semibold text-slate-500">${escapeHtml(value || "—")}</span>`;
        return `<a href="${escapeHtml(value)}" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-indigo-50 px-2 py-1 text-[10px] font-black text-indigo-800 hover:bg-indigo-100"><i class="fa-solid fa-arrow-up-right-from-square"></i>${escapeHtml(label)}</a>`;
    };
    const cards = computers.map((computer, index) => `
        <article class="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <header class="border-b border-slate-200 bg-slate-900 px-3 py-2.5 text-white">
                <div class="text-[9px] font-bold uppercase tracking-wider text-slate-400">${escapeHtml(computer?.element_base || `Комп’ютер ${index + 1}`)}</div>
                <div class="text-sm font-black">${escapeHtml(computer?.name || "—")}</div>
            </header>
            <dl class="divide-y divide-slate-100">
                ${fields.map(([label, key]) => `<div class="grid grid-cols-[42%_58%] gap-2 px-3 py-2"><dt class="text-[9px] font-black uppercase tracking-wide text-slate-500">${escapeHtml(label)}</dt><dd class="break-words text-[10px] font-semibold text-slate-800">${escapeHtml(computer?.[key] || "—")}</dd></div>`).join("")}
            </dl>
            <footer class="flex flex-wrap gap-2 border-t border-slate-200 bg-slate-50 px-3 py-2.5">
                ${safeLink(computer?.photo_url, "Фотографія")}
                ${safeLink(computer?.source_url, "Джерело")}
            </footer>
        </article>`).join("");
    return `
        <div class="mt-2 w-full rounded-2xl border border-amber-200 bg-amber-50/50 p-3 text-left" role="form" aria-label="Порівняльна таблиця еволюції комп’ютерів">
            <div class="mb-3 flex items-center gap-2 text-sm font-black text-amber-950"><i class="fa-solid fa-timeline"></i> Еволюція комп’ютерної техніки</div>
            <div class="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">${cards}</div>
        </div>`;
}

function formatSubmittedAnswerForTeacher(ans) {
    if (!ans) return "";
    if (ans.trim().startsWith("{")) {
        try {
            const payload = JSON.parse(ans);
            if (payload?.type === "computer_evolution_form" || payload?.type === "computer_evolution_table") {
                const form = renderComputerEvolutionForTeacher(payload);
                if (form) return form;
            }
            if (payload?.type === "pc_configuration") {
                const form = renderPcConfigurationForTeacher(payload);
                if (form) return form;
            }
            if (Array.isArray(payload.monitors)) {
                const columns = [
                    ["Модель", "model"],
                    ["Виробник", "manufacturer"],
                    ["Діагональ, дюйми", "diagonal"],
                    ["Технологія", "technology"],
                    ["Роздільність, пікселів", "resolution"],
                    ["Час реакції, мс", "response_time"]
                ];
                const header = columns.map(([label]) => `<th class="px-2 py-1.5 text-left font-bold">${escapeHtml(label)}</th>`).join("");
                const rows = payload.monitors.slice(0, 3).map((monitor, index) => `
                    <tr class="border-t border-slate-200">
                        <th class="px-2 py-1.5 text-left font-bold">${index + 1}</th>
                        ${columns.map(([, field]) => `<td class="px-2 py-1.5">${escapeHtml(monitor?.[field] || "—")}</td>`).join("")}
                    </tr>
                `).join("");
                return `<div class="mt-1 overflow-x-auto rounded-lg border border-slate-200 bg-white"><table class="min-w-[760px] w-full text-[10px] text-slate-700"><thead class="bg-slate-100"><tr><th class="px-2 py-1.5 text-left">#</th>${header}</tr></thead><tbody>${rows}</tbody></table></div>`;
            }
        } catch (error) {
            // Fall through and show malformed or non-table answers as escaped text.
        }
    }
    if (ans.includes(";")) {
        const parts = ans.split(";").map(p => p.trim());
        if (parts.length === 4) {
            const finalLabel = ["<", ">", "="].includes(parts[3]) ? "Знак" : "Результат";
            return `НСК: <strong>${parts[0]}</strong> | Дріб 1: <strong>·${parts[1]}</strong> | Дріб 2: <strong>·${parts[2]}</strong> | ${finalLabel}: <strong class="text-amber-800 font-black">${parts[3]}</strong>`;
        }
        if (parts.length === 2 && parts[1].includes("/")) {
            return `НСД: <strong>${parts[0]}</strong> | Скорочений дріб: <strong>${parts[1]}</strong>`;
        }
    }
    return `"${escapeHtml(ans)}"`;
}

function openStudentModal(userId) {
    if (!dashboardData) return;
    const student = dashboardData.students.find(s => s.user_id === userId);
    if (!student) return;

    currentModalStudentId = userId;
    const classLabel = student.class_name ? ` (${student.class_name})` : "";
    document.getElementById("modal-student-name").textContent = `${student.name}${classLabel}`;
    document.getElementById("modal-student-meta").textContent = `Клас: ${student.class_name || "6-А"} • IP: ${student.ip_address || "127.0.0.1"} • ID: ${student.device_id}`;
    
    const statusBadge = document.getElementById("modal-student-status-badge");
    if (student.is_online && student.is_tab_active) {
        statusBadge.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-100 text-emerald-800";
        statusBadge.textContent = "🟢 Онлайн (активний)";
    } else if (student.is_online && !student.is_tab_active) {
        statusBadge.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-amber-100 text-amber-800";
        statusBadge.textContent = "🟡 Згорнув сторінку";
    } else {
        statusBadge.className = "px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-600";
        statusBadge.textContent = "⚪ Офлайн";
    }

    document.getElementById("modal-summary-text").textContent = `Вирішено: ${student.solved_count} з ${student.total_tasks} • Всього спроб: ${student.total_attempts}`;

    const list = document.getElementById("modal-tasks-list");
    list.innerHTML = "";

    student.tasks_progress.forEach(tp => {
        const item = document.createElement("div");
        let itemClass = "bg-slate-50 border-slate-200 text-slate-700";
        let statusText = "Не розв'язано";

        if (tp.is_solved) {
            itemClass = "bg-emerald-50/60 border-emerald-300 text-emerald-900";
            statusText = `✅ Вирішено вірно (${tp.attempt_count} спр.)`;
        } else if (tp.attempt_count > 0 && !tp.last_is_correct) {
            itemClass = "bg-rose-50/60 border-rose-300 text-rose-900";
            statusText = `❌ Помилка в останній спробі (${tp.attempt_count} спр.)`;
        }

        let historyHtml = "";
        if (tp.history && tp.history.length > 0) {
            historyHtml = `<div class="mt-2 pt-2 border-t border-slate-200/60 space-y-1 text-xs">`;
            tp.history.forEach(h => {
                const mark = h.is_correct ? "✅ Вірно" : "❌ Помилка";
                const badgeColor = h.is_correct ? "text-emerald-700 bg-emerald-100" : "text-rose-700 bg-rose-100";
                const isFactorErr = h.submitted_answer && h.submitted_answer.includes("множник");
                const rowClass = isFactorErr ? "bg-rose-50/80 p-2 rounded-xl border border-rose-200 text-rose-900" : "";
                historyHtml += `
                    <div class="flex items-center justify-between text-[11px] ${rowClass}">
                        <div class="min-w-0 flex-1">Спроба #${h.attempt_number}: ${isFactorErr ? '⚠️ ' : ''}введено ${formatSubmittedAnswerForTeacher(h.submitted_answer)} <span class="font-bold ${badgeColor} px-1.5 py-0.5 rounded">${mark}</span></div>
                        <span class="text-slate-400 font-mono">${h.created_at}</span>
                    </div>
                `;
            });
            historyHtml += `</div>`;
        }

        const hasAttempts = tp.attempt_count > 0 || tp.is_solved;
        const taskResetBtn = hasAttempts ? `
            <button onclick="resetStudentTaskProgress(${student.user_id}, ${tp.task_id})" title="Скинути спроби тільки для цього завдання" class="px-2 py-1 rounded-lg bg-rose-100/80 hover:bg-rose-200 text-rose-800 text-[11px] font-bold transition flex items-center gap-1">
                <i class="fa-solid fa-rotate-left"></i> Скинути
            </button>
        ` : "";

        item.className = `p-4 rounded-2xl border ${itemClass} transition`;
        const correctAnswerLabels = {
            PC_CONFIGURATION_TABLE: "Форма конфігурації",
            COMPUTER_EVOLUTION_TABLE: "Порівняльна форма",
            COMPUTER_EVOLUTION_FORM: "Форма дослідження"
        };
        const correctAnswerDisplay = correctAnswerLabels[tp.correct_answer] || escapeHtml(tp.correct_answer);
        item.innerHTML = `
            <div class="flex items-center justify-between gap-2">
                <div>
                    <span class="font-black text-xs uppercase tracking-wider text-slate-500">Завдання #${tp.task_order}</span>
                    <div class="font-mono font-bold text-base text-slate-900">${tp.question}</div>
                </div>
                <div class="text-right flex flex-col items-end gap-1">
                    <span class="text-xs font-bold">${statusText}</span>
                    <div class="text-[11px] text-slate-500 font-mono">Перевірка: <strong>${correctAnswerDisplay}</strong></div>
                    ${taskResetBtn}
                </div>
            </div>
            ${historyHtml}
        `;
        list.appendChild(item);
    });

    document.getElementById("student-modal").classList.remove("hidden");
}

function closeStudentModal() {
    currentModalStudentId = null;
    document.getElementById("student-modal").classList.add("hidden");
}

async function confirmResetStudentProgress() {
    if (!currentModalStudentId) return;
    const student = dashboardData?.students.find(s => s.user_id === currentModalStudentId);
    const studentName = student ? student.name : "учня";

    if (!confirm(`Ви впевнені, що хочете повністю скинути весь прогрес і всі спроби учня "${studentName}"?\nУчень зможе пройти тест заново з першого завдання.`)) {
        return;
    }

    try {
        const resp = await fetch(`/api/teacher/rooms/${currentRoomCode}/students/${currentModalStudentId}/reset`, {
            method: "POST"
        });
        if (resp.ok) {
            showLiveToast(`Прогрес учня <strong>${studentName}</strong> успішно скинуто 🔄`);
            await refreshDashboardData();
            if (currentModalStudentId) {
                openStudentModal(currentModalStudentId);
            }
        } else {
            alert("Помилка під час скидання прогресу.");
        }
    } catch (e) {
        console.error("Reset error:", e);
        alert("Помилка сервера під час скидання.");
    }
}

async function resetStudentTaskProgress(userId, taskId) {
    const student = dashboardData?.students.find(s => s.user_id === userId);
    const studentName = student ? student.name : "учня";

    if (!confirm(`Скинути спроби для завдання учень "${studentName}"?`)) {
        return;
    }

    try {
        const resp = await fetch(`/api/teacher/rooms/${currentRoomCode}/students/${userId}/reset?task_id=${taskId}`, {
            method: "POST"
        });
        if (resp.ok) {
            showLiveToast(`Спроби для завдання учня <strong>${studentName}</strong> скинуто 🔄`);
            await refreshDashboardData();
            if (currentModalStudentId === userId) {
                openStudentModal(userId);
            }
        } else {
            alert("Помилка під час скидання спроб завдання.");
        }
    } catch (e) {
        console.error("Task reset error:", e);
        alert("Помилка сервера під час скидання завдання.");
    }
}

function copyRoomLink() {
    const studentUrl = window.location.origin + "/room/" + currentRoomCode;
    navigator.clipboard.writeText(studentUrl).then(() => {
        alert("Посилання для учнів скопійовано у буфер обміну:\n" + studentUrl);
    }).catch(() => {
        prompt("Скопіюйте посилання:", studentUrl);
    });
}

function showLiveToast(text) {
    const bar = document.getElementById("live-activity-bar");
    const textEl = document.getElementById("live-activity-text");
    const timeEl = document.getElementById("live-activity-time");

    if (bar && textEl) {
        textEl.innerHTML = text;
        const now = new Date();
        timeEl.textContent = now.toLocaleTimeString();
        bar.classList.remove("hidden");
    }
}

// WebSocket Connection
function connectWebSocket() {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const teacherId = currentTeacher.user_id || currentTeacher.id || 0;
    const wsUrl = `${protocol}//${window.location.host}/ws/room/${currentRoomCode}/teacher/${teacherId}`;

    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
        document.getElementById("ws-status-text").textContent = "Live підключено";
    };

    ws.onmessage = (event) => {
        try {
            const msg = JSON.parse(event.data);
            handleLiveEvent(msg);
        } catch (e) {
            console.error("WS Parse error:", e);
        }
    };

    ws.onclose = () => {
        document.getElementById("ws-status-text").textContent = "Перепідключення...";
        setTimeout(connectWebSocket, 3000);
    };

    ws.onerror = (err) => {
        console.warn("WebSocket error:", err);
    };
}

function handleLiveEvent(msg) {
    if (msg.event === "task_attempt") {
        const d = msg.data;
        if (d.submitted_answer && d.submitted_answer.includes("множник")) {
            showLiveToast(`⚠️ Учень <strong>${d.student_name}</strong> у завданні #${d.task_order}: <span class='text-rose-400 font-bold'>${d.submitted_answer} ❌</span>`);
        } else {
            const resultText = d.is_correct ? "<span class='text-emerald-400 font-bold'>Вірно ✅</span>" : "<span class='text-rose-400 font-bold'>Помилка ❌</span>";
            showLiveToast(`Учень <strong>${d.student_name}</strong> відповів на завдання #${d.task_order} (${resultText})`);
        }
        refreshDashboardData();
        if (currentModalStudentId === d.user_id) {
            openStudentModal(d.user_id);
        }
    } else if (msg.event === "presence_update") {
        const d = msg.data;
        if (!d.is_tab_active) {
            showLiveToast(`Учень <strong>${d.student_name}</strong> згорнув вкладку або відволікся ⚠️`);
        }
        refreshDashboardData();
    } else if (msg.event === "student_progress_reset") {
        const d = msg.data;
        showLiveToast(`Прогрес учня <strong>${d.student_name}</strong> скинуто вчителем 🔄`);
        refreshDashboardData();
        if (currentModalStudentId === d.user_id) {
            openStudentModal(d.user_id);
        }
    } else if (msg.event === "device_report_saved") {
        showLiveToast(`Учень <strong>${escapeHtml(msg.data.student_name)}</strong> зберіг технічний паспорт пристрою.`);
        refreshDashboardData();
    }
}
