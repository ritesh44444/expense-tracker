const API_URL =
    window.location.port === "5500" || window.location.protocol === "file:"
        ? "http://127.0.0.1:8000"
        : "";

const CATEGORY_PALETTE = [
    "#4f46e5",
    "#10b981",
    "#f59e0b",
    "#ec4899",
    "#06b6d4",
    "#8b5cf6",
    "#ef4444",
    "#14b8a6",
];

let token = localStorage.getItem("token");
let refreshToken = localStorage.getItem("refresh_token");
let refreshPromise = null;
let currentExpenses = [];
let categoryChartInstance = null;
let pendingDeleteId = null;

const queryState = {
    search: "",
    category: "",
    start_date: "",
    end_date: "",
    sort_by: "date",
    order: "desc",
    limit: 10,
    offset: 0,
    total: 0,
};

// =========================
// UI HELPERS (TOASTS & ALERTS)
// =========================

function showToast(message, type = "info") {
    const container = document.getElementById("toastContainer");
    if (!container) return;

    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);

    setTimeout(() => {
        toast.remove();
    }, 3200);
}

function setInlineMessage(elementId, message = "") {
    const el = document.getElementById(elementId);
    if (!el) return;
    if (!message) {
        el.textContent = "";
        el.classList.add("hidden");
        return;
    }
    el.textContent = message;
    el.classList.remove("hidden");
}

function formatCurrency(amount) {
    return new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    }).format(Number(amount || 0));
}

function categoryColor(name) {
    let hash = 0;
    for (let i = 0; i < name.length; i += 1) {
        hash = (hash * 31 + name.charCodeAt(i)) >>> 0;
    }
    return CATEGORY_PALETTE[hash % CATEGORY_PALETTE.length];
}

function setButtonLoading(button, isBusy, busyLabel, idleLabel) {
    if (!button) return;
    button.disabled = isBusy;
    button.textContent = isBusy ? busyLabel : idleLabel;
}

// =========================
// AUTH
// =========================

async function handleRegister(event) {
    event.preventDefault();
    setInlineMessage("authMessage", "");

    const email = document.getElementById("email").value.trim();
    const password = document.getElementById("password").value;
    const confirmPassword = document.getElementById("confirmPassword").value;
    const button = document.getElementById("registerButton");

    if (!email || !password || !confirmPassword) {
        setInlineMessage("authMessage", "Please fill in all fields.");
        return;
    }
    if (password.length < 8) {
        setInlineMessage(
            "authMessage",
            "Password must be at least 8 characters."
        );
        return;
    }
    if (password !== confirmPassword) {
        setInlineMessage("authMessage", "Passwords do not match.");
        return;
    }

    setButtonLoading(button, true, "Creating account...", "Create Account");

    try {
        const response = await fetch(`${API_URL}/register`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password }),
        });
        const data = await response.json();

        if (!response.ok) {
            const detail = Array.isArray(data.detail)
                ? data.detail[0]?.msg
                : data.detail;
            setInlineMessage("authMessage", detail || "Registration failed.");
            return;
        }

        showToast("Account created! Redirecting to login...", "success");
        setTimeout(() => {
            window.location.href = "login.html";
        }, 700);
    } catch (error) {
        console.error(error);
        setInlineMessage("authMessage", "Cannot connect to the server.");
    } finally {
        setButtonLoading(button, false, "Creating account...", "Create Account");
    }
}

async function handleLogin(event) {
    event.preventDefault();
    setInlineMessage("authMessage", "");

    const email = document.getElementById("email").value.trim();
    const password = document.getElementById("password").value;
    const button = document.getElementById("loginButton");

    if (!email || !password) {
        setInlineMessage("authMessage", "Please enter your email and password.");
        return;
    }

    setButtonLoading(button, true, "Signing in...", "Sign In");

    try {
        const response = await fetch(`${API_URL}/login`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password }),
        });
        const data = await response.json();

        if (!response.ok) {
            const detail = Array.isArray(data.detail)
                ? data.detail[0]?.msg
                : data.detail;
            setInlineMessage("authMessage", detail || "Invalid credentials.");
            return;
        }

        token = data.access_token;
        refreshToken = data.refresh_token || null;
        localStorage.setItem("token", token);
        if (refreshToken) {
            localStorage.setItem("refresh_token", refreshToken);
        }
        window.location.href = "index.html";
    } catch (error) {
        console.error(error);
        setInlineMessage("authMessage", "Cannot connect to the server.");
    } finally {
        setButtonLoading(button, false, "Signing in...", "Sign In");
    }
}

async function handleDemoLogin() {
    setInlineMessage("authMessage", "");
    const button = document.getElementById("demoLoginButton");
    setButtonLoading(button, true, "Preparing demo...", "Try Demo Account (1-Click)");

    try {
        const response = await fetch(`${API_URL}/demo-login`, {
            method: "POST",
        });
        const data = await response.json();
        if (!response.ok) {
            setInlineMessage(
                "authMessage",
                data.detail || "Unable to start demo session."
            );
            return;
        }

        token = data.access_token;
        refreshToken = data.refresh_token || null;
        localStorage.setItem("token", token);
        if (refreshToken) {
            localStorage.setItem("refresh_token", refreshToken);
        }
        window.location.href = "index.html";
    } catch (error) {
        console.error(error);
        setInlineMessage("authMessage", "Cannot connect to the server.");
    } finally {
        setButtonLoading(
            button,
            false,
            "Preparing demo...",
            "Try Demo Account (1-Click)"
        );
    }
}

async function logout() {
    const tokenToRevoke = refreshToken || localStorage.getItem("refresh_token");
    localStorage.removeItem("token");
    localStorage.removeItem("refresh_token");
    token = null;
    refreshToken = null;

    if (tokenToRevoke) {
        await fetch(`${API_URL}/logout`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ refresh_token: tokenToRevoke }),
            keepalive: true,
        }).catch(() => {});
    }

    window.location.replace("login.html");
}

// =========================
// API REQUEST HELPER
// =========================

async function tryRefreshTokens() {
    if (!refreshToken) return false;
    if (!refreshPromise) {
        refreshPromise = (async () => {
            try {
                const res = await fetch(`${API_URL}/refresh`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ refresh_token: refreshToken }),
                });
                if (!res.ok) return false;
                const data = await res.json();
                token = data.access_token;
                refreshToken = data.refresh_token;
                localStorage.setItem("token", token);
                localStorage.setItem("refresh_token", refreshToken);
                return true;
            } catch {
                return false;
            } finally {
                refreshPromise = null;
            }
        })();
    }
    return refreshPromise;
}

async function apiRequest(path, options = {}, retried = false) {
    if (!token) {
        await logout();
        throw new Error("Please log in again.");
    }

    const response = await fetch(`${API_URL}${path}`, {
        ...options,
        headers: {
            ...(options.headers || {}),
            Authorization: `Bearer ${token}`,
        },
    });

    if (response.status === 401 && !retried) {
        const refreshed = await tryRefreshTokens();
        if (refreshed) {
            return apiRequest(path, options, true);
        }
    }

    if (response.status === 401) {
        await logout();
        throw new Error("Your session has expired.");
    }

    return response;
}

// =========================
// SUMMARY & ANALYTICS
// =========================

async function loadSummary() {
    const response = await apiRequest("/expenses/summary");
    if (!response.ok) {
        throw new Error("Failed to load summary.");
    }
    const summary = await response.json();

    document.getElementById("totalSpending").textContent = formatCurrency(
        summary.total_spending
    );
    document.getElementById("monthlySpending").textContent = formatCurrency(
        summary.monthly_spending
    );

    const topCat = summary.by_category[0];
    document.getElementById("topCategory").textContent = topCat
        ? topCat.category
        : "—";
    document.getElementById("summaryTransactionCount").textContent =
        `${summary.expense_count} transaction${summary.expense_count === 1 ? "" : "s"}`;

    updateCategoryFilterOptions(summary.by_category);
    renderCategoryAnalytics(summary.by_category, Number(summary.total_spending));
}

function updateCategoryFilterOptions(byCategory) {
    const select = document.getElementById("categoryFilter");
    if (!select) return;

    const currentSelection = queryState.category;
    const categories = byCategory
        .map((item) => item.category)
        .sort((a, b) => a.localeCompare(b));

    select.replaceChildren();
    const allOption = document.createElement("option");
    allOption.value = "";
    allOption.textContent = "All Categories";
    select.appendChild(allOption);

    categories.forEach((category) => {
        const option = document.createElement("option");
        option.value = category;
        option.textContent = category;
        select.appendChild(option);
    });

    if (categories.includes(currentSelection)) {
        select.value = currentSelection;
    }
}

function renderCategoryAnalytics(byCategory, totalSpending) {
    const breakdownEl = document.getElementById("categoryBreakdown");
    const chartWrapper = document.querySelector(".chart-wrapper");
    const canvas = document.getElementById("categoryChart");

    breakdownEl.replaceChildren();

    if (!byCategory.length || totalSpending <= 0) {
        if (categoryChartInstance) {
            categoryChartInstance.destroy();
            categoryChartInstance = null;
        }
        chartWrapper?.classList.add("hidden");

        const empty = document.createElement("p");
        empty.className = "empty-state";
        empty.textContent = "Add expenses to see your category breakdown.";
        breakdownEl.appendChild(empty);
        return;
    }

    if (typeof window.Chart === "function" && canvas) {
        chartWrapper?.classList.remove("hidden");
        const labels = byCategory.map((item) => item.category);
        const values = byCategory.map((item) => Number(item.total));
        const colors = labels.map((label) => categoryColor(label));

        if (categoryChartInstance) {
            categoryChartInstance.destroy();
        }
        categoryChartInstance = new window.Chart(canvas, {
            type: "doughnut",
            data: {
                labels,
                datasets: [
                    {
                        data: values,
                        backgroundColor: colors,
                        borderWidth: 2,
                        borderColor: "#ffffff",
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "66%",
                plugins: {
                    legend: { display: false },
                },
            },
        });
    } else {
        chartWrapper?.classList.add("hidden");
    }

    byCategory.forEach((item) => {
        const amount = Number(item.total);
        const pct = totalSpending > 0 ? Math.round((amount / totalSpending) * 100) : 0;

        const row = document.createElement("div");
        row.className = "breakdown-row";

        const meta = document.createElement("div");
        meta.className = "breakdown-meta";

        const name = document.createElement("span");
        name.className = "breakdown-name";
        name.textContent = `${item.category} (${item.count})`;

        const value = document.createElement("span");
        value.className = "breakdown-amount";
        value.textContent = `${formatCurrency(amount)} · ${pct}%`;

        meta.append(name, value);

        const track = document.createElement("div");
        track.className = "breakdown-track";

        const fill = document.createElement("div");
        fill.className = "breakdown-fill";
        fill.style.width = `${pct}%`;
        fill.style.backgroundColor = categoryColor(item.category);

        track.appendChild(fill);
        row.append(meta, track);
        breakdownEl.appendChild(row);
    });
}

// =========================
// EXPENSES LIST & PAGINATION
// =========================

function buildExpensesQueryString() {
    const params = new URLSearchParams();
    if (queryState.category) params.set("category", queryState.category);
    if (queryState.start_date) params.set("start_date", queryState.start_date);
    if (queryState.end_date) params.set("end_date", queryState.end_date);
    if (queryState.search) params.set("search", queryState.search);
    params.set("sort_by", queryState.sort_by);
    params.set("order", queryState.order);
    params.set("limit", String(queryState.limit));
    params.set("offset", String(queryState.offset));
    return params.toString();
}

async function loadExpenses() {
    const container = document.getElementById("expenses");
    if (!container) return;

    const qs = buildExpensesQueryString();
    const response = await apiRequest(`/expenses?${qs}`);
    if (!response.ok) {
        const err = await response.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to load expenses.");
    }

    const page = await response.json();
    currentExpenses = page.items;
    queryState.total = page.total;

    renderExpenses(page.items);
    updatePaginationUI(page);
}

async function refreshDashboard() {
    try {
        await Promise.all([
            loadSummary(),
            loadExpenses(),
            loadBudgets(),
            loadRecurring(),
        ]);
    } catch (error) {
        console.error(error);
        showToast(error.message || "Unable to refresh dashboard.", "error");
    }
}

function renderExpenses(items) {
    const container = document.getElementById("expenses");
    const countEl = document.getElementById("expenseCount");

    container.replaceChildren();
    countEl.textContent = `${queryState.total} matching expense${queryState.total === 1 ? "" : "s"}`;

    if (items.length === 0) {
        const empty = document.createElement("p");
        empty.className = "empty-state";
        empty.textContent =
            queryState.total === 0 && !hasActiveFilters()
                ? "No expenses yet. Add your first expense on the left."
                : "No expenses match your current filters.";
        container.appendChild(empty);
        return;
    }

    items.forEach((expense) => {
        const card = document.createElement("article");
        card.className = "expense-card";

        const main = document.createElement("div");
        main.className = "expense-main";

        const titleRow = document.createElement("div");
        titleRow.className = "expense-title-row";

        const title = document.createElement("h3");
        title.textContent = expense.title;

        const tag = document.createElement("span");
        tag.className = "category-tag";
        tag.textContent = expense.category;

        titleRow.append(title, tag);

        const meta = document.createElement("div");
        meta.className = "expense-meta";

        const dateEl = document.createElement("span");
        dateEl.textContent = expense.date;

        const descEl = document.createElement("span");
        descEl.textContent = expense.description || "No description";

        meta.append(dateEl, descEl);
        main.append(titleRow, meta);

        const side = document.createElement("div");
        side.className = "expense-side";

        const amount = document.createElement("span");
        amount.className = "expense-amount";
        amount.textContent = formatCurrency(expense.amount);

        const actions = document.createElement("div");
        actions.className = "expense-actions";

        const editBtn = document.createElement("button");
        editBtn.type = "button";
        editBtn.className = "edit-button";
        editBtn.textContent = "Edit";
        editBtn.addEventListener("click", () => startEditExpense(expense.id));

        const deleteBtn = document.createElement("button");
        deleteBtn.type = "button";
        deleteBtn.className = "delete-button";
        deleteBtn.textContent = "Delete";
        deleteBtn.addEventListener("click", () =>
            openDeleteModal(expense.id, expense.title)
        );

        actions.append(editBtn, deleteBtn);
        side.append(amount, actions);
        card.append(main, side);
        container.appendChild(card);
    });
}

function updatePaginationUI(page) {
    const infoEl = document.getElementById("paginationInfo");
    const prevBtn = document.getElementById("prevPageButton");
    const nextBtn = document.getElementById("nextPageButton");

    if (page.total === 0) {
        infoEl.textContent = "0 results";
    } else {
        const start = page.offset + 1;
        const end = Math.min(page.offset + page.items.length, page.total);
        infoEl.textContent = `Showing ${start}–${end} of ${page.total}`;
    }

    prevBtn.disabled = page.offset <= 0;
    nextBtn.disabled = page.offset + page.limit >= page.total;
}

function hasActiveFilters() {
    return Boolean(
        queryState.search ||
            queryState.category ||
            queryState.start_date ||
            queryState.end_date
    );
}

// =========================
// CREATE / EDIT / DELETE
// =========================

function getExpenseFormData() {
    const title = document.getElementById("title").value.trim();
    const amountRaw = document.getElementById("amount").value;
    const category = document.getElementById("category").value.trim();
    const dateVal = document.getElementById("date").value;
    const description = document.getElementById("description").value.trim();

    if (!title || !amountRaw || !category || !dateVal) {
        setInlineMessage(
            "formMessage",
            "Please fill in title, amount, category, and date."
        );
        return null;
    }

    const amount = Number(amountRaw);
    if (!Number.isFinite(amount) || amount <= 0) {
        setInlineMessage("formMessage", "Amount must be greater than zero.");
        return null;
    }

    return {
        title,
        amount: amount.toFixed(2),
        category,
        date: dateVal,
        description: description || null,
    };
}

async function handleExpenseSubmit(event) {
    event.preventDefault();
    setInlineMessage("formMessage", "");

    const payload = getExpenseFormData();
    if (!payload) return;

    const editId = document.getElementById("editId").value;
    const isEditing = Boolean(editId);
    const submitBtn = document.getElementById("addButton");

    setButtonLoading(
        submitBtn,
        true,
        isEditing ? "Saving..." : "Adding...",
        isEditing ? "Update Expense" : "Add Expense"
    );

    try {
        const response = await apiRequest(
            isEditing ? `/expenses/${editId}` : "/expenses",
            {
                method: isEditing ? "PATCH" : "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            }
        );

        const data = await response.json();
        if (!response.ok) {
            const detail = Array.isArray(data.detail)
                ? data.detail[0]?.msg
                : data.detail;
            setInlineMessage("formMessage", detail || "Unable to save expense.");
            return;
        }

        showToast(
            isEditing ? "Expense updated." : "Expense added.",
            "success"
        );
        clearExpenseForm();
        await refreshDashboard();
    } catch (error) {
        console.error(error);
        setInlineMessage(
            "formMessage",
            error.message || "Could not connect to server."
        );
    } finally {
        const stillEditing = Boolean(document.getElementById("editId").value);
        setButtonLoading(
            submitBtn,
            false,
            "Saving...",
            stillEditing ? "Update Expense" : "Add Expense"
        );
    }
}

function startEditExpense(expenseId) {
    const expense = currentExpenses.find((item) => item.id === expenseId);
    if (!expense) {
        showToast("Expense not found. Refreshing...", "error");
        refreshDashboard();
        return;
    }

    setInlineMessage("formMessage", "");
    document.getElementById("title").value = expense.title;
    document.getElementById("amount").value = expense.amount;
    document.getElementById("category").value = expense.category;
    document.getElementById("date").value = expense.date;
    document.getElementById("description").value = expense.description || "";
    document.getElementById("editId").value = expense.id;

    document.getElementById("formHeading").textContent = "Edit Expense";
    document.getElementById("formSubheading").textContent =
        "Update this transaction and save.";
    document.getElementById("addButton").textContent = "Update Expense";
    document.getElementById("clearButton").textContent = "Cancel Edit";

    document.querySelector(".expense-form").scrollIntoView({
        behavior: "smooth",
        block: "start",
    });
    document.getElementById("title").focus();
}

function clearExpenseForm() {
    const form = document.getElementById("expenseForm");
    if (!form) return;
    form.reset();
    setInlineMessage("formMessage", "");
    document.getElementById("editId").value = "";
    document.getElementById("formHeading").textContent = "Add Expense";
    document.getElementById("formSubheading").textContent =
        "Record a new transaction.";
    document.getElementById("addButton").textContent = "Add Expense";
    document.getElementById("clearButton").textContent = "Clear";
    setDefaultDateInput();
}

function setDefaultDateInput() {
    const dateInput = document.getElementById("date");
    if (dateInput && !dateInput.value) {
        const now = new Date();
        const yyyy = now.getFullYear();
        const mm = String(now.getMonth() + 1).padStart(2, "0");
        const dd = String(now.getDate()).padStart(2, "0");
        dateInput.value = `${yyyy}-${mm}-${dd}`;
    }
}

function openDeleteModal(expenseId, title) {
    pendingDeleteId = expenseId;
    document.getElementById("deleteModalMessage").textContent =
        `Delete "${title}"? This action cannot be undone.`;
    document.getElementById("deleteModal").classList.remove("hidden");
}

function closeDeleteModal() {
    pendingDeleteId = null;
    document.getElementById("deleteModal").classList.add("hidden");
}

async function confirmDeleteExpense() {
    if (!pendingDeleteId) return;
    const confirmBtn = document.getElementById("confirmDeleteButton");
    setButtonLoading(confirmBtn, true, "Deleting...", "Delete");

    try {
        const response = await apiRequest(`/expenses/${pendingDeleteId}`, {
            method: "DELETE",
        });

        if (!response.ok) {
            const data = await response.json().catch(() => ({}));
            showToast(data.detail || "Failed to delete expense.", "error");
            return;
        }

        if (
            currentExpenses.length === 1 &&
            queryState.offset >= queryState.limit
        ) {
            queryState.offset -= queryState.limit;
        }

        closeDeleteModal();
        showToast("Expense deleted.", "success");
        await refreshDashboard();
    } catch (error) {
        console.error(error);
        showToast(error.message || "Could not connect to server.", "error");
    } finally {
        setButtonLoading(confirmBtn, false, "Deleting...", "Delete");
    }
}

// =========================
// BUDGETS
// =========================

function currentYearMonth() {
    const now = new Date();
    const yyyy = now.getFullYear();
    const mm = String(now.getMonth() + 1).padStart(2, "0");
    return `${yyyy}-${mm}`;
}

async function loadBudgets() {
    const monthInput = document.getElementById("budgetMonth");
    const container = document.getElementById("budgetsList");
    if (!monthInput || !container) return;

    if (!monthInput.value) {
        monthInput.value = currentYearMonth();
    }

    const response = await apiRequest(
        `/budgets?month=${encodeURIComponent(monthInput.value)}`
    );
    if (!response.ok) {
        throw new Error("Failed to load budgets.");
    }
    const data = await response.json();
    renderBudgets(data.items);
}

function renderBudgets(items) {
    const container = document.getElementById("budgetsList");
    if (!container) return;
    container.replaceChildren();

    if (!items.length) {
        const empty = document.createElement("p");
        empty.className = "empty-state full-width";
        empty.textContent = "No budgets set for this month.";
        container.appendChild(empty);
        return;
    }

    const statusLabels = {
        ok: "On Track",
        warning: "Near Limit",
        over_budget: "Over Budget",
    };

    items.forEach((item) => {
        const card = document.createElement("article");
        card.className = "budget-card";

        const top = document.createElement("div");
        top.className = "budget-card-top";

        const name = document.createElement("strong");
        name.textContent = item.category;

        const actions = document.createElement("div");
        actions.className = "budget-card-actions";

        const badge = document.createElement("span");
        badge.className = `budget-badge ${item.status}`;
        badge.textContent = `${statusLabels[item.status] || item.status} (${item.percent_used}%)`;

        const deleteBtn = document.createElement("button");
        deleteBtn.type = "button";
        deleteBtn.className = "delete-button";
        deleteBtn.textContent = "Delete";
        deleteBtn.addEventListener("click", () => deleteBudget(item.id));

        actions.append(badge, deleteBtn);
        top.append(name, actions);

        const numbers = document.createElement("div");
        numbers.className = "budget-numbers";

        const spentEl = document.createElement("span");
        spentEl.textContent = `Spent: ${formatCurrency(item.spent_amount)} / ${formatCurrency(item.limit_amount)}`;

        const remaining = Number(item.remaining_amount);
        const remEl = document.createElement("span");
        remEl.textContent =
            remaining >= 0
                ? `${formatCurrency(remaining)} left`
                : `${formatCurrency(Math.abs(remaining))} over`;

        numbers.append(spentEl, remEl);

        const track = document.createElement("div");
        track.className = "breakdown-track";

        const fill = document.createElement("div");
        fill.className = `breakdown-fill budget-fill ${item.status}`;
        fill.style.width = `${Math.min(100, item.percent_used)}%`;

        track.appendChild(fill);
        card.append(top, numbers, track);
        container.appendChild(card);
    });
}

async function handleBudgetSubmit(event) {
    event.preventDefault();
    setInlineMessage("budgetMessage", "");

    const category = document.getElementById("budgetCategory").value.trim();
    const limitRaw = document.getElementById("budgetLimit").value;
    const month = document.getElementById("budgetMonth").value || currentYearMonth();
    const button = document.getElementById("saveBudgetButton");

    if (!category || !limitRaw) {
        setInlineMessage("budgetMessage", "Please enter a category and limit.");
        return;
    }

    const limitAmount = Number(limitRaw);
    if (!Number.isFinite(limitAmount) || limitAmount <= 0) {
        setInlineMessage("budgetMessage", "Limit must be greater than zero.");
        return;
    }

    setButtonLoading(button, true, "Saving...", "Save Budget");
    try {
        const response = await apiRequest("/budgets", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                category,
                month,
                limit_amount: limitAmount.toFixed(2),
            }),
        });
        const data = await response.json();
        if (!response.ok) {
            const detail = Array.isArray(data.detail)
                ? data.detail[0]?.msg
                : data.detail;
            setInlineMessage("budgetMessage", detail || "Failed to save budget.");
            return;
        }

        document.getElementById("budgetForm").reset();
        showToast(`Budget saved for ${category}.`, "success");
        await loadBudgets();
    } catch (error) {
        setInlineMessage("budgetMessage", error.message || "Unable to save budget.");
    } finally {
        setButtonLoading(button, false, "Saving...", "Save Budget");
    }
}

async function deleteBudget(budgetId) {
    try {
        const response = await apiRequest(`/budgets/${budgetId}`, {
            method: "DELETE",
        });
        if (!response.ok) {
            showToast("Failed to delete budget.", "error");
            return;
        }
        showToast("Budget deleted.", "success");
        await loadBudgets();
    } catch (error) {
        showToast(error.message || "Could not delete budget.", "error");
    }
}

// =========================
// RECURRING EXPENSES
// =========================

async function loadRecurring() {
    const container = document.getElementById("recurringList");
    if (!container) return;

    const response = await apiRequest("/recurring");
    if (!response.ok) {
        throw new Error("Failed to load recurring schedules.");
    }
    const items = await response.json();
    renderRecurring(items);
}

function renderRecurring(items) {
    const container = document.getElementById("recurringList");
    if (!container) return;
    container.replaceChildren();

    if (!items.length) {
        const empty = document.createElement("p");
        empty.className = "empty-state full-width";
        empty.textContent = "No recurring schedules yet.";
        container.appendChild(empty);
        return;
    }

    items.forEach((rule) => {
        const card = document.createElement("article");
        card.className = "budget-card";

        const top = document.createElement("div");
        top.className = "budget-card-top";

        const name = document.createElement("strong");
        name.textContent = rule.title;

        const actions = document.createElement("div");
        actions.className = "budget-card-actions";

        const badge = document.createElement("span");
        badge.className = "category-tag";
        badge.textContent = `${rule.frequency} · ${rule.category}`;

        const deleteBtn = document.createElement("button");
        deleteBtn.type = "button";
        deleteBtn.className = "delete-button";
        deleteBtn.textContent = "Delete";
        deleteBtn.addEventListener("click", () => deleteRecurring(rule.id));

        actions.append(badge, deleteBtn);
        top.append(name, actions);

        const numbers = document.createElement("div");
        numbers.className = "budget-numbers";

        const amtEl = document.createElement("span");
        amtEl.textContent = formatCurrency(rule.amount);

        const nextEl = document.createElement("span");
        nextEl.textContent = `Next: ${rule.next_run_date}`;

        numbers.append(amtEl, nextEl);
        card.append(top, numbers);
        container.appendChild(card);
    });
}

async function handleRecurringSubmit(event) {
    event.preventDefault();
    setInlineMessage("recurringMessage", "");

    const title = document.getElementById("recTitle").value.trim();
    const amountRaw = document.getElementById("recAmount").value;
    const category = document.getElementById("recCategory").value.trim();
    const frequency = document.getElementById("recFrequency").value;
    const nextDate = document.getElementById("recNextDate").value;
    const button = document.getElementById("saveRecurringButton");

    if (!title || !amountRaw || !category || !nextDate) {
        setInlineMessage(
            "recurringMessage",
            "Please fill in title, amount, category, and next date."
        );
        return;
    }

    const amount = Number(amountRaw);
    if (!Number.isFinite(amount) || amount <= 0) {
        setInlineMessage("recurringMessage", "Amount must be greater than zero.");
        return;
    }

    setButtonLoading(button, true, "Saving...", "Add Schedule");
    try {
        const response = await apiRequest("/recurring", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                title,
                amount: amount.toFixed(2),
                category,
                frequency,
                next_run_date: nextDate,
            }),
        });
        const data = await response.json();
        if (!response.ok) {
            setInlineMessage(
                "recurringMessage",
                data.detail || "Unable to save schedule."
            );
            return;
        }
        document.getElementById("recurringForm").reset();
        showToast(`Scheduled "${title}" (${frequency}).`, "success");
        await loadRecurring();
    } catch (error) {
        setInlineMessage(
            "recurringMessage",
            error.message || "Unable to save schedule."
        );
    } finally {
        setButtonLoading(button, false, "Saving...", "Add Schedule");
    }
}

async function handleProcessRecurring() {
    const button = document.getElementById("processRecurringButton");
    setButtonLoading(button, true, "Processing...", "Process Due Now");
    try {
        const response = await apiRequest("/recurring/process", {
            method: "POST",
        });
        const data = await response.json();
        if (!response.ok) {
            showToast(data.detail || "Failed to process schedules.", "error");
            return;
        }
        if (data.generated_count === 0) {
            showToast("No recurring expenses are due yet.", "info");
        } else {
            showToast(
                `Generated ${data.generated_count} due expense(s).`,
                "success"
            );
            await refreshDashboard();
        }
    } catch (error) {
        showToast(error.message || "Failed to process schedules.", "error");
    } finally {
        setButtonLoading(button, false, "Processing...", "Process Due Now");
    }
}

async function deleteRecurring(ruleId) {
    try {
        const response = await apiRequest(`/recurring/${ruleId}`, {
            method: "DELETE",
        });
        if (!response.ok) {
            showToast("Failed to delete schedule.", "error");
            return;
        }
        showToast("Recurring schedule deleted.", "success");
        await loadRecurring();
    } catch (error) {
        showToast(error.message || "Could not delete schedule.", "error");
    }
}

// =========================
// CSV EXPORT & IMPORT
// =========================

async function handleExportCsv() {
    const params = new URLSearchParams();
    if (queryState.category) params.set("category", queryState.category);
    if (queryState.start_date) params.set("start_date", queryState.start_date);
    if (queryState.end_date) params.set("end_date", queryState.end_date);
    if (queryState.search) params.set("search", queryState.search);

    const qs = params.toString();
    const path = qs ? `/expenses/export?${qs}` : "/expenses/export";

    try {
        const response = await apiRequest(path);
        if (!response.ok) {
            const err = await response.json().catch(() => ({}));
            showToast(err.detail || "Export failed.", "error");
            return;
        }

        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = "expenses.csv";
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(url);
        showToast("CSV exported.", "success");
    } catch (error) {
        showToast(error.message || "Export failed.", "error");
    }
}

async function handleImportCsvChange(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    const formData = new FormData();
    formData.append("file", file);

    try {
        const response = await apiRequest("/expenses/import", {
            method: "POST",
            body: formData,
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
            const firstRowErr = data.detail?.errors?.[0];
            const msg = firstRowErr
                ? `Row ${firstRowErr.row}: ${firstRowErr.error}`
                : data.detail?.message || data.detail || "CSV import failed.";
            showToast(msg, "error");
            return;
        }

        showToast(`Imported ${data.imported_count} expense(s).`, "success");
        await refreshDashboard();
    } catch (error) {
        showToast(error.message || "CSV import failed.", "error");
    }
}

// =========================
// FILTERS
// =========================

async function handleFilterSubmit(event) {
    event.preventDefault();

    const startDate = document.getElementById("startDate").value;
    const endDate = document.getElementById("endDate").value;
    if (startDate && endDate && startDate > endDate) {
        showToast("Start date cannot be after end date.", "error");
        return;
    }

    const [sortBy, order] = document
        .getElementById("sortSelect")
        .value.split(":");

    queryState.search = document.getElementById("searchInput").value.trim();
    queryState.category = document.getElementById("categoryFilter").value;
    queryState.start_date = startDate;
    queryState.end_date = endDate;
    queryState.sort_by = sortBy;
    queryState.order = order;
    queryState.offset = 0;

    try {
        await loadExpenses();
    } catch (error) {
        showToast(error.message || "Unable to apply filters.", "error");
    }
}

async function handleResetFilters() {
    document.getElementById("filterForm").reset();
    queryState.search = "";
    queryState.category = "";
    queryState.start_date = "";
    queryState.end_date = "";
    queryState.sort_by = "date";
    queryState.order = "desc";
    queryState.offset = 0;

    try {
        await loadExpenses();
    } catch (error) {
        showToast(error.message || "Unable to reset filters.", "error");
    }
}

// =========================
// INITIALIZATION
// =========================

document.getElementById("loginForm")?.addEventListener("submit", handleLogin);
document
    .getElementById("demoLoginButton")
    ?.addEventListener("click", handleDemoLogin);
document
    .getElementById("registerForm")
    ?.addEventListener("submit", handleRegister);

const expenseForm = document.getElementById("expenseForm");
if (expenseForm) {
    const docsLink = document.getElementById("docsLink");
    if (docsLink) docsLink.href = `${API_URL}/docs`;

    setDefaultDateInput();
    expenseForm.addEventListener("submit", handleExpenseSubmit);
    document
        .getElementById("clearButton")
        ?.addEventListener("click", clearExpenseForm);
    document
        .getElementById("logoutButton")
        ?.addEventListener("click", logout);
    document
        .getElementById("refreshButton")
        ?.addEventListener("click", refreshDashboard);
    document
        .getElementById("filterForm")
        ?.addEventListener("submit", handleFilterSubmit);
    document
        .getElementById("resetFiltersButton")
        ?.addEventListener("click", handleResetFilters);

    document
        .getElementById("pageSizeSelect")
        ?.addEventListener("change", async (e) => {
            queryState.limit = Number(e.target.value);
            queryState.offset = 0;
            await loadExpenses().catch((err) => showToast(err.message, "error"));
        });

    document
        .getElementById("prevPageButton")
        ?.addEventListener("click", async () => {
            queryState.offset = Math.max(0, queryState.offset - queryState.limit);
            await loadExpenses().catch((err) => showToast(err.message, "error"));
        });

    document
        .getElementById("nextPageButton")
        ?.addEventListener("click", async () => {
            if (queryState.offset + queryState.limit < queryState.total) {
                queryState.offset += queryState.limit;
                await loadExpenses().catch((err) => showToast(err.message, "error"));
            }
        });

    document
        .getElementById("cancelDeleteButton")
        ?.addEventListener("click", closeDeleteModal);
    document
        .getElementById("confirmDeleteButton")
        ?.addEventListener("click", confirmDeleteExpense);

    const budgetMonthInput = document.getElementById("budgetMonth");
    if (budgetMonthInput) {
        budgetMonthInput.value = currentYearMonth();
        budgetMonthInput.addEventListener("change", () => {
            loadBudgets().catch((err) => showToast(err.message, "error"));
        });
    }
    document
        .getElementById("budgetForm")
        ?.addEventListener("submit", handleBudgetSubmit);
    document
        .getElementById("recurringForm")
        ?.addEventListener("submit", handleRecurringSubmit);
    document
        .getElementById("processRecurringButton")
        ?.addEventListener("click", handleProcessRecurring);
    document
        .getElementById("exportCsvButton")
        ?.addEventListener("click", handleExportCsv);
    document
        .getElementById("importCsvButton")
        ?.addEventListener("click", () =>
            document.getElementById("csvFileInput")?.click()
        );
    document
        .getElementById("csvFileInput")
        ?.addEventListener("change", handleImportCsvChange);

    if (token) {
        refreshDashboard();
    }
}
