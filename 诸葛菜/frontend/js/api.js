// api.js — API request wrapper (ES Module + backward-compatible global)

const API_BASE = window.location.origin + '/api';

const api = {
    getToken() {
        return localStorage.getItem('zhugecai_token');
    },

    setToken(token) {
        localStorage.setItem('zhugecai_token', token);
    },

    clearAuth() {
        localStorage.removeItem('zhugecai_token');
        localStorage.removeItem('zhugecai_user');
    },

    getUser() {
        const raw = localStorage.getItem('zhugecai_user');
        return raw ? JSON.parse(raw) : null;
    },

    setUser(user) {
        localStorage.setItem('zhugecai_user', JSON.stringify(user));
    },

    async request(path, opts = {}) {
        const url = `${API_BASE}${path}`;
        const headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
        const token = this.getToken();
        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }

        const res = await fetch(url, { ...opts, headers });

        if (res.status === 401) {
            this.clearAuth();
            window.app?.showAuth();
            throw new Error('认证已过期，请重新登录');
        }

        if (!res.ok) {
            const body = await res.json().catch(() => ({}));
            throw new Error(body.detail || `请求失败 (${res.status})`);
        }

        const contentType = res.headers.get('content-type') || '';
        if (contentType.includes('text/csv')) {
            return res.blob();
        }
        if (res.status === 204) return null;

        const text = await res.text();
        if (!text) return null;

        try {
            return JSON.parse(text);
        } catch {
            return text;
        }
    },

    login(data) {
        return this.request('/auth/login', { method: 'POST', body: JSON.stringify(data) });
    },
    register(data) {
        return this.request('/auth/register', { method: 'POST', body: JSON.stringify(data) });
    },
    getMe() {
        return this.request('/auth/me');
    },
    updateProfile(data) {
        return this.request('/auth/profile', { method: 'PUT', body: JSON.stringify(data) });
    },
    changePassword(data) {
        return this.request('/auth/change-password', { method: 'POST', body: JSON.stringify(data) });
    },
    logout() {
        this.clearAuth();
        window.app?.showAuth();
    },

    getTasks(params = {}) {
        const qs = new URLSearchParams(params).toString();
        return this.request(`/tasks${qs ? '?' + qs : ''}`);
    },
    getTasksGrouped(params = {}) {
        const qs = new URLSearchParams(params).toString();
        return this.request(`/tasks/grouped${qs ? '?' + qs : ''}`);
    },
    addTask(data) {
        return this.request('/tasks', { method: 'POST', body: JSON.stringify(data) });
    },
    updateTask(id, data) {
        return this.request(`/tasks/${id}`, { method: 'PUT', body: JSON.stringify(data) });
    },
    deleteTask(id) {
        return this.request(`/tasks/${id}`, { method: 'DELETE' });
    },
    searchTasks(keyword) {
        return this.request(`/tasks/search?q=${encodeURIComponent(keyword)}`);
    },

    getStats() {
        return this.request('/stats');
    },
    getSchedule() {
        return this.request('/tasks/schedule');
    },
    getHistory(params = {}) {
        const qs = new URLSearchParams(params).toString();
        return this.request(`/history${qs ? '?' + qs : ''}`);
    },
    exportCsv(params = {}) {
        const qs = new URLSearchParams(params).toString();
        return this.request(`/export/csv${qs ? '?' + qs : ''}`);
    },

    getCategories() {
        return this.request('/categories');
    },
    addCategory(data) {
        return this.request('/categories', { method: 'POST', body: JSON.stringify(data) });
    },
    updateCategory(id, data) {
        return this.request(`/categories/${id}`, { method: 'PUT', body: JSON.stringify(data) });
    },
    deleteCategory(id) {
        return this.request(`/categories/${id}`, { method: 'DELETE' });
    },

    completePomodoroSession(taskId, data = {}) {
        return this.request(`/tasks/${taskId}/pomodoro/complete`, { method: 'POST', body: JSON.stringify(data) });
    },
    getPomodoroSummary() {
        return this.request('/pomodoro/summary');
    },
    getPomodoroHistory(params = {}) {
        const qs = new URLSearchParams(params).toString();
        return this.request(`/pomodoro/history${qs ? '?' + qs : ''}`);
    },

    syncRecurring() {
        return this.request('/tasks/sync-recurring', { method: 'POST' });
    },
    checkUrgent() {
        return this.request('/tasks/check-urgent', { method: 'POST' });
    },

    getWeeklyReport(weekOffset = 0) {
        return this.request(`/weekly-report?week_offset=${weekOffset}`);
    },
    getAiReview(weekOffset = 0, forceRefresh = false) {
        return this.request(
            `/weekly-report/ai-review?week_offset=${weekOffset}&force_refresh=${forceRefresh}`,
            { method: 'POST' }
        );
    },

    getTodayPopup() {
        return this.request('/tasks/today-popup');
    },
};

export default api;
window.api = api;
