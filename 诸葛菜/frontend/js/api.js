// ═══════════════════════════════════════════════════════════════════
//  api.js — API 请求封装
// ═══════════════════════════════════════════════════════════════════

const API_BASE = window.location.origin + '/api';

const api = {
    /** 获取存储的 JWT Token */
    getToken() {
        return localStorage.getItem('zhugecai_token');
    },

    /** 设置 JWT Token */
    setToken(token) {
        localStorage.setItem('zhugecai_token', token);
    },

    /** 清除认证信息 */
    clearAuth() {
        localStorage.removeItem('zhugecai_token');
        localStorage.removeItem('zhugecai_user');
    },

    /** 获取存储的用户信息 */
    getUser() {
        const raw = localStorage.getItem('zhugecai_user');
        return raw ? JSON.parse(raw) : null;
    },

    /** 存储用户信息 */
    setUser(user) {
        localStorage.setItem('zhugecai_user', JSON.stringify(user));
    },

    /**
     * 通用请求方法
     * @param {string} path   - API 路径（不含 /api 前缀）
     * @param {object} opts   - fetch 选项
     * @returns {Promise<any>}
     */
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

        // CSV 导出返回 blob
        if (res.headers.get('content-type')?.includes('text/csv')) {
            return res.blob();
        }
        return res.json();
    },

    // ── 认证相关 ─────────────────────────────────────────────────
    register(data) {
        return this.request('/auth/register', {
            method: 'POST', body: JSON.stringify(data),
        });
    },

    login(data) {
        return this.request('/auth/login', {
            method: 'POST', body: JSON.stringify(data),
        });
    },

    getMe() {
        return this.request('/auth/me');
    },

    updateProfile(data) {
        return this.request('/auth/profile', {
            method: 'PUT', body: JSON.stringify(data),
        });
    },

    changePassword(data) {
        return this.request('/auth/password', {
            method: 'PUT', body: JSON.stringify(data),
        });
    },

    // ── 任务相关 ─────────────────────────────────────────────────
    getTasks(params = {}) {
        const qs = new URLSearchParams();
        for (const [k, v] of Object.entries(params)) {
            if (v != null && v !== '') qs.set(k, v);
        }
        return this.request(`/tasks?${qs}`);
    },

    getTasksGrouped(params = {}) {
        const qs = new URLSearchParams();
        for (const [k, v] of Object.entries(params)) {
            if (v != null && v !== '') qs.set(k, v);
        }
        return this.request(`/tasks/grouped?${qs}`);
    },

    addTask(data) {
        return this.request('/tasks', {
            method: 'POST', body: JSON.stringify(data),
        });
    },

    updateTask(id, data) {
        return this.request(`/tasks/${id}`, {
            method: 'PUT', body: JSON.stringify(data),
        });
    },

    deleteTask(id) {
        return this.request(`/tasks/${id}`, { method: 'DELETE' });
    },

    searchTasks(q) {
        return this.request(`/tasks/search?q=${encodeURIComponent(q)}`);
    },

    syncRecurring() {
        return this.request('/tasks/sync-recurring', { method: 'POST' });
    },

    // ── 统计 / 导出 / 历史 ───────────────────────────────────────
    getStats() {
        return this.request('/stats');
    },

    exportCSV(params = {}) {
        const qs = new URLSearchParams();
        for (const [k, v] of Object.entries(params)) {
            if (v != null && v !== '') qs.set(k, v);
        }
        return this.request(`/export/csv?${qs}`);
    },

    getHistory(params = {}) {
        const qs = new URLSearchParams();
        for (const [k, v] of Object.entries(params)) {
            if (v != null && v !== '') qs.set(k, v);
        }
        return this.request(`/history?${qs}`);
    },

    /**
     * 获取日程概览（今日任务 / 本周任务 / 逾期任务）
     * @returns {{ today: Task[], this_week: Record<string, Task[]>, overdue: Task[] }}
     */
    getSchedule() {
        return this.request('/tasks/schedule');
    },

    /**
     * 触发自动升级紧急任务检查
     * 服务器检查所有设置了 auto_urgent_minutes 的任务，若到期则升级为象限1
     * @returns {{ message: string, upgraded: Array<{id, title}> }}
     */
    checkUrgent() {
        return this.request('/tasks/check-urgent', { method: 'POST' });
    },

    // ── 分类相关 ─────────────────────────────────────────────────
    getCategories() {
        return this.request('/categories');
    },

    addCategory(data) {
        return this.request('/categories', {
            method: 'POST', body: JSON.stringify(data),
        });
    },

    updateCategory(id, data) {
        return this.request(`/categories/${id}`, {
            method: 'PUT', body: JSON.stringify(data),
        });
    },

    deleteCategory(id) {
        return this.request(`/categories/${id}`, { method: 'DELETE' });
    },
};
