// ═══════════════════════════════════════════════════════════════════
//  popup.js — 桌面弹窗（今日任务面板）逻辑
// ═══════════════════════════════════════════════════════════════════

const QUADRANT_LABELS = {
    1: 'Q1 紧急重要', 2: 'Q2 重要不急',
    3: 'Q3 紧急不重要', 4: 'Q4 不重不急',
};

const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六'];

/* ── Toast 工具 ──────────────────────────────────────────────── */
const popupToast = {
    _container: null,
    _getContainer() {
        if (!this._container) {
            this._container = document.createElement('div');
            this._container.className = 'popup-toast-container';
            document.body.appendChild(this._container);
        }
        return this._container;
    },
    show(msg, type = 'success') {
        const el = document.createElement('div');
        el.className = `popup-toast popup-toast-${type}`;
        el.textContent = msg;
        this._getContainer().appendChild(el);
        setTimeout(() => el.remove(), 3000);
    },
    success(msg) { this.show(msg, 'success'); },
    error(msg)   { this.show(msg, 'error'); },
};

/* ── HTML 转义 ───────────────────────────────────────────────── */
function esc(str) {
    const d = document.createElement('div');
    d.textContent = str || '';
    return d.innerHTML;
}

/* ═══════════════════════════════════════════════════════════════════
   主弹窗应用
   ═══════════════════════════════════════════════════════════════════ */
const popupApp = {
    token: null,
    categories: [],
    bc: null, // BroadcastChannel

    init() {
        // 从 URL 参数获取 token
        const params = new URLSearchParams(window.location.search);
        this.token = params.get('token');

        // 显示今日日期
        this._showDate();

        if (!this.token) {
            document.getElementById('popup-task-list').innerHTML =
                '<div class="popup-empty"><div class="popup-empty-icon">🔒</div><div class="popup-empty-text">未登录，请从主页面开启弹窗</div></div>';
            return;
        }

        // 初始化 BroadcastChannel 用于与主页面双向同步
        try {
            this.bc = new BroadcastChannel('zhugecai_sync');
            this.bc.onmessage = (e) => {
                if (e.data && e.data.type === 'task_updated') {
                    // 主页面发来了任务更新通知，刷新弹窗数据
                    this.loadData();
                }
            };
        } catch (err) {
            console.warn('BroadcastChannel 不支持:', err);
        }

        // 绑定刷新按钮（带旋转动画）
        const refreshBtn = document.getElementById('popup-refresh-btn');
        refreshBtn?.addEventListener('click', () => {
            refreshBtn.classList.add('spinning');
            refreshBtn.addEventListener('animationend', () => {
                refreshBtn.classList.remove('spinning');
            }, { once: true });
            this.loadData();
        });

        // 加载分类信息（用于颜色展示）
        this.loadCategories().then(() => this.loadData());
    },

    _showDate() {
        const dateEl = document.getElementById('popup-date-label');
        if (!dateEl) return;
        const now = new Date();
        const m = now.getMonth() + 1;
        const d = now.getDate();
        const w = WEEKDAYS[now.getDay()];
        dateEl.textContent = `${m}月${d}日 周${w}`;
    },

    async request(path, opts = {}) {
        const url = `${window.location.origin}/api${path}`;
        const headers = {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${this.token}`,
            ...(opts.headers || {}),
        };
        const res = await fetch(url, { ...opts, headers });
        if (!res.ok) {
            const body = await res.json().catch(() => ({}));
            throw new Error(body.detail || `请求失败 (${res.status})`);
        }
        return res.json();
    },

    async loadCategories() {
        try {
            this.categories = await this.request('/categories');
        } catch (err) {
            this.categories = [];
        }
    },

    _getCatColor(name) {
        const cat = this.categories.find(c => c.name === name);
        return cat ? cat.color : '#667eea';
    },

    async loadData() {
        const listEl = document.getElementById('popup-task-list');
        const pendingEl = document.getElementById('popup-pending-count');
        const doneEl = document.getElementById('popup-done-count');

        try {
            const data = await this.request('/tasks/today-popup');

            // 更新统计数字
            if (pendingEl) this._animateNum(pendingEl, data.pending_count);
            if (doneEl) this._animateNum(doneEl, data.completed_count);

            // 渲染任务列表
            if (!data.tasks || data.tasks.length === 0) {
                listEl.innerHTML = `
                    <div class="popup-empty">
                        <div class="popup-empty-icon">🎉</div>
                        <div class="popup-empty-text">今日暂无任务，享受自由时光！</div>
                    </div>`;
                return;
            }

            let html = '';
            const pending = data.tasks.filter(t => t.status !== '已完成');
            const completed = data.tasks.filter(t => t.status === '已完成');

            if (pending.length > 0) {
                html += '<div class="popup-section-title">待完成</div>';
                for (const t of pending) {
                    html += this._renderTask(t, false);
                }
            }

            if (completed.length > 0) {
                html += '<div class="popup-section-title-done">已完成</div>';
                for (const t of completed) {
                    html += this._renderTask(t, true);
                }
            }

            listEl.innerHTML = html;
            this._bindCompleteEvents(listEl);

        } catch (err) {
            console.error('加载今日任务失败:', err);
            listEl.innerHTML = `
                <div class="popup-empty">
                    <div class="popup-empty-icon">⚠️</div>
                    <div class="popup-empty-text">加载失败，请检查网络连接</div>
                </div>`;
        }
    },

    _renderTask(t, isDone) {
        const qClass = `q${t.quadrant}`;
        const completedClass = isDone ? ' completed' : '';
        const catColor = this._getCatColor(t.category);
        const qLabel = QUADRANT_LABELS[t.quadrant] || '';

        // 截止日期标签
        let dueBadge = '';
        if (t.due_date) {
            if (t.remaining_desc) {
                const isOverdue = t.remaining_desc.includes('逾期');
                dueBadge = `<span class="popup-tag popup-tag-due${isOverdue ? ' overdue' : ''}">
                    ${isOverdue ? '⚠️' : '📅'} ${t.due_date}${t.due_time ? ' ' + t.due_time : ''} · ${esc(t.remaining_desc)}
                </span>`;
            } else {
                dueBadge = `<span class="popup-tag popup-tag-due">📅 ${t.due_date}${t.due_time ? ' ' + t.due_time : ''}</span>`;
            }
        }

        // 时段标签
        let timePeriod = '';
        if (t.start_time && t.end_time) {
            timePeriod = `<span class="popup-tag popup-tag-time-period">⏱️ ${t.start_time}-${t.end_time}</span>`;
        }

        // 操作按钮
        const actionBtn = isDone
            ? '<span class="popup-done-label">✓ 已完成</span>'
            : `<button class="popup-complete-btn" data-task-id="${t.id}">✓ 完成</button>`;

        return `
        <div class="popup-task-item ${qClass}${completedClass}" data-task-id="${t.id}">
            <div class="popup-task-top">
                <div class="popup-task-info">
                    <div class="popup-task-title">${esc(t.title)}</div>
                    <div class="popup-task-meta">
                        <span class="popup-tag popup-tag-cat">
                            ${esc(t.category)}
                        </span>
                        <span class="popup-tag popup-tag-quad">${qLabel}</span>
                        ${timePeriod}
                        ${dueBadge}
                    </div>
                </div>
                ${actionBtn}
            </div>
        </div>`;
    },

    _bindCompleteEvents(container) {
        container.querySelectorAll('.popup-complete-btn').forEach(btn => {
            btn.addEventListener('click', async (e) => {
                e.stopPropagation();
                const taskId = btn.dataset.taskId;
                btn.classList.add('completing');
                btn.textContent = '...';

                try {
                    await this.request(`/tasks/${taskId}`, {
                        method: 'PUT',
                        body: JSON.stringify({ status: '已完成' }),
                    });
                    popupToast.success('任务已完成 ✅');

                    // 通知主页面刷新
                    if (this.bc) {
                        this.bc.postMessage({ type: 'task_updated', taskId: parseInt(taskId) });
                    }

                    // 刷新弹窗数据
                    await this.loadData();
                } catch (err) {
                    popupToast.error(err.message);
                    btn.classList.remove('completing');
                    btn.textContent = '完成';
                }
            });
        });
    },

    _animateNum(el, val) {
        const start = parseInt(el.textContent) || 0;
        if (start === val) return;
        const duration = 400;
        const startTime = performance.now();
        const step = (now) => {
            const progress = Math.min((now - startTime) / duration, 1);
            const ease = 1 - (1 - progress) * (1 - progress);
            el.textContent = Math.round(start + (val - start) * ease);
            if (progress < 1) requestAnimationFrame(step);
        };
        requestAnimationFrame(step);
    },
};

// 页面加载后初始化
document.addEventListener('DOMContentLoaded', () => popupApp.init());
