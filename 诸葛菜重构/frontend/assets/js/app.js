// ═══════════════════════════════════════════════════════════════════
//  app.js — 主应用逻辑
// ═══════════════════════════════════════════════════════════════════

/* 常量 */
const QUADRANT_LABELS = {
    1: '🔴 重要且紧急', 2: '🟡 重要不紧急',
    3: '🟢 紧急不重要', 4: '⚪ 不重要不紧急',
};
const QUADRANT_COLORS = { 1: '#ff4b4b', 2: '#ffa500', 3: '#21c354', 4: '#aaaaaa' };
const STATUS_OPTIONS = ['待办', '进行中', '已完成'];
const STATUS_COLORS = { '待办': '#9ca3af', '进行中': '#ffa500', '已完成': '#21c354' };
const PRESET_COLORS = [
    '#667eea', '#f7971e', '#21c354', '#ff4b4b',
    '#764ba2', '#00b4d8', '#e91e63', '#ff9800',
    '#4caf50', '#9c27b0', '#00bcd4', '#795548',
];

/* Toast 工具 */
const toast = {
    _container: null,
    _getContainer() {
        if (!this._container) {
            this._container = document.createElement('div');
            this._container.className = 'toast-container';
            document.body.appendChild(this._container);
        }
        return this._container;
    },
    show(msg, type = 'info') {
        const el = document.createElement('div');
        el.className = `toast toast-${type}`;
        el.textContent = msg;
        this._getContainer().appendChild(el);
        setTimeout(() => el.remove(), 3000);
    },
    success(msg) { this.show(msg, 'success'); },
    error(msg)   { this.show(msg, 'error'); },
    warning(msg) { this.show(msg, 'warning'); },
    info(msg)    { this.show(msg, 'info'); },
};

/* 转义 HTML */
function esc(str) {
    const d = document.createElement('div');
    d.textContent = str || '';
    return d.innerHTML;
}

/* ═══════════════════════════════════════════════════════════════════
   主应用对象
   ═══════════════════════════════════════════════════════════════════ */
window.app = {
    charts: {},
    editingTaskId: null,
    categories: [], // 缓存用户分类

    pomodoroState: null, // { taskId: 1, stage: 'focus', focusMinutes: 25, totalSeconds: 1500, remainingSeconds: 1500, running: false }
    _pomodoroTicker: null,
    _taskSnapshot: null, // 缓存任务列表供番茄选择使用

    /** 入口 */
    init() {
        auth.init();
        // 检查登录状态
        if (api.getToken() && api.getUser()) {
            this.showApp();
        } else {
            this.showAuth();
        }
    },

    showAuth() {
        document.getElementById('auth-section').classList.remove('hidden');
        document.getElementById('app-section').classList.add('hidden');
    },

    async showApp() {
        document.getElementById('auth-section').classList.add('hidden');
        document.getElementById('app-section').classList.remove('hidden');
        this._bindEvents();
        this._bindPomodoroPanelEvents();
        await this.refresh();
        this._loadPomodoroState();
        // 登录/启动后静默同步重复任务并视情况重新加载
        api.syncRecurring().then(res => {
            if (res && res.added_count > 0) {
                console.log(`补充生成了 ${res.added_count} 个重复实例，重新加载最新数据...`);
                this.refresh();
            }
        }).catch(err => console.error("同步重复任务时出错: ", err));
    },

    /** 全量刷新数据 */
    async refresh() {
        try {
            await this.loadCategories();
            await Promise.all([
                this.loadUserInfo(),
                this.loadStats(),
                this.loadTasks(),
                this.loadQuadrantView(),
                this.loadHistory(),
                this.loadSchedule(),   // 日程概览
            ]);
            if (window.calendarApp && document.getElementById('tab-home').classList.contains('active')) {
                window.calendarApp.refresh();
            }
            // 通知桌面弹窗同步刷新
            this._notifyPopup();
        } catch (err) {
            console.error('刷新失败:', err);
        }
    },

    // ── 分类管理 ─────────────────────────────────────────────

    async loadCategories() {
        try {
            this.categories = await api.getCategories();
        } catch (err) {
            console.error('加载分类失败:', err);
            this.categories = [];
        }
        this._renderCategorySelects();
    },

    _getCatColor(name) {
        const cat = this.categories.find(c => c.name === name);
        return cat ? cat.color : '#667eea';
    },

    _renderCategorySelects() {
        const opts = this.categories.map(c =>
            `<option value="${esc(c.name)}">${esc(c.name)}</option>`
        ).join('');

        // 添加任务 分类下拉
        const newCat = document.getElementById('new-cat');
        if (newCat) newCat.innerHTML = opts;

        // 筛选栏 分类下拉
        const filterCat = document.getElementById('filter-category');
        if (filterCat) {
            const current = filterCat.value;
            filterCat.innerHTML = `<option value="">全部</option>` + opts;
            filterCat.value = current;
        }
    },

    // ── 事件绑定 ─────────────────────────────────────────────────

    _bound: false,
    _bindEvents() {
        if (this._bound) return;
        this._bound = true;

        // 退出登录
        document.getElementById('btn-logout').addEventListener('click', () => {
            api.clearAuth();
            this.showAuth();
            toast.info('已退出登录');
        });

        // 分类管理
        document.getElementById('btn-categories').addEventListener('click', () => this.openCategoryModal());

        // 个人设置
        document.getElementById('btn-profile').addEventListener('click', () => this.openProfileModal());

        // 添加任务
        document.getElementById('add-task-form').addEventListener('submit', (e) => this.handleAddTask(e));

        // 监听重复规则变化
        const recRuleEl = document.getElementById('new-recurrence-rule');
        const recEndGrp = document.getElementById('recurrence-end-date-group');
        if (recRuleEl && recEndGrp) {
            recRuleEl.addEventListener('change', (e) => {
                if (e.target.value) {
                    recEndGrp.style.display = 'block';
                } else {
                    recEndGrp.style.display = 'none';
                    document.getElementById('new-recurrence-end-date').value = '';
                }
            });
        }

        // 监听跨天任务开关
        const multiDayToggle = document.getElementById('new-multi-day-toggle');
        const taskEndDateGroup = document.getElementById('new-task-end-date-group');
        if (multiDayToggle && taskEndDateGroup) {
            multiDayToggle.addEventListener('change', (e) => {
                if (e.target.checked) {
                    taskEndDateGroup.style.display = 'block';
                } else {
                    taskEndDateGroup.style.display = 'none';
                    document.getElementById('new-task-end-date').value = '';
                }
            });
        }

        // 搜索
        let searchTimer;
        document.getElementById('search-input').addEventListener('input', (e) => {
            clearTimeout(searchTimer);
            searchTimer = setTimeout(() => this.handleSearch(e.target.value), 300);
        });

        // 筛选
        ['filter-status', 'filter-category', 'filter-quadrant', 'group-by'].forEach(id => {
            document.getElementById(id).addEventListener('change', () => this.loadTasks());
        });

        // Tab 切换
        document.querySelectorAll('.tab-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
                document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
                btn.classList.add('active');
                document.getElementById(btn.dataset.tab).classList.add('active');
                // 更新侧边栏快捷导航激活状态
                this._updateSidebarNavActive(btn.dataset.tab);
                // 切换到四象限时刷新
                if (btn.dataset.tab === 'tab-quadrant') this.loadQuadrantView();
                // 切换到首页时刷新日历
                if (btn.dataset.tab === 'tab-home' && window.calendarApp) window.calendarApp.refresh();
                // 切换到番茄钟和统计页时加载统计数据
                if (btn.dataset.tab === 'tab-stats') this.loadStats();
                // 切换到周报时加载数据
                if (btn.dataset.tab === 'tab-weekly-report') this.loadWeeklyReport();
            });
        });

        // 导出 CSV
        document.getElementById('btn-export-csv').addEventListener('click', () => this.handleExport());

        // 历史 - 仅已完成 toggle
        document.getElementById('hist-only-done').addEventListener('change', () => this.loadHistory());
        document.getElementById('hist-limit').addEventListener('change', () => this.loadHistory());

        // 日程刷新按钮
        document.getElementById('btn-refresh-schedule')?.addEventListener('click', () => this.loadSchedule());

        // 日程概览标题点击跳转番茄钟和统计页
        document.querySelector('.schedule-title')?.addEventListener('click', () => {
            this._switchTab('tab-stats');
        });

        // 快捷操作入口 + 数字卡片跳转
        document.querySelectorAll('[data-goto]').forEach(el => {
            el.addEventListener('click', () => {
                const target = el.dataset.goto;
                // 如果是任务列表并带筛选条件
                if (target === 'tab-tasks' && el.dataset.filterStatus !== undefined) {
                    const filterVal = el.dataset.filterStatus;
                    const filterSelect = document.getElementById('filter-status');
                    if (filterSelect) filterSelect.value = filterVal;
                }
                this._switchTab(target);
            });
        });

        // 任务列表 子Tab（全部 / 今日 / 本周）
        document.querySelectorAll('.sub-tab-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('.sub-tab-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                this._taskSubTab = btn.dataset.sub;
                this.loadTasks();
            });
        });

        // 登录后立即检查并启动5分钟定时自动升级
        this._startUrgentChecker();

        // 桌面弹窗按钮
        document.getElementById('btn-desktop-popup')?.addEventListener('click', () => this.openDesktopPopup());

        // BroadcastChannel：监听弹窗发来的任务更新通知
        this._initBroadcastChannel();
    },

    /** 统一 Tab 切换工具方法 */
    _switchTab(tabId) {
        const btn = document.querySelector(`.tab-btn[data-tab="${tabId}"]`);
        if (btn) btn.click();
    },

    /** 更新侧边栏快捷导航的激活状态 */
    _updateSidebarNavActive(tabId) {
        document.querySelectorAll('.sidebar-nav-item').forEach(item => {
            if (item.dataset.goto === tabId) {
                item.classList.add('active');
            } else {
                item.classList.remove('active');
            }
        });
    },

    // 子 Tab 状态（'all' | 'today' | 'week'）
    _taskSubTab: 'all',

    // 自动升级紧急任务定时检查
    _startUrgentChecker() {
        const run = async () => {
            try {
                const res = await api.checkUrgent();
                if (res.upgraded && res.upgraded.length > 0) {
                    res.upgraded.forEach(t => {
                        toast.warning(`⚡ 「${t.title}」已自动升级为紧急任务`);
                    });
                    await this.refresh();
                }
            } catch (e) { /* 静默失败 */ }
        };
        run();                              // 登录后立即检查一次
        setInterval(run, 5 * 60 * 1000);   // 每5分钟检查一次
    },

    // ── 用户信息 ─────────────────────────────────────────────────

    async loadUserInfo() {
        const user = api.getUser();
        if (!user) return;
        const display = user.nickname || user.username;
        document.getElementById('user-display-name').textContent = display;
        document.getElementById('user-handle').textContent = '@' + user.username;
    },

    // ── 统计仪表盘 ───────────────────────────────────────────────

    async loadStats() {
        const stats = await api.getStats();
        const byStatus = stats.by_status || {};
        const todo  = byStatus['待办'] || 0;
        const doing = byStatus['进行中'] || 0;
        const done  = byStatus['已完成'] || 0;
        const total = stats.total || 0;
        const pct   = total > 0 ? Math.round((done / total) * 100) : 0;

        // 欢迎区
        const hour = new Date().getHours();
        const greeting = hour < 6 ? '🌙 夜深了' : hour < 12 ? '☀️ 上午好' : hour < 18 ? '🌤️ 下午好' : '🌙 晚上好';
        const user = api.getUser();
        const name = user ? (user.nickname || user.username) : '';
        const greetEl = document.getElementById('dashboard-greeting');
        if (greetEl) greetEl.textContent = `${greeting}，${name}`;

        const dateEl = document.getElementById('dashboard-date');
        if (dateEl) {
            const now = new Date();
            const weekDay = ['日', '一', '二', '三', '四', '五', '六'][now.getDay()];
            dateEl.textContent = `${now.getFullYear()}年${now.getMonth()+1}月${now.getDate()}日 星期${weekDay}`;
        }

        // 数字卡(带动画滚动)
        const animateNum = (id, val) => {
            const el = document.getElementById(id);
            if (!el) return;
            const start = parseInt(el.textContent) || 0;
            if (start === val) return;
            const duration = 500;
            const startTime = performance.now();
            const step = (now) => {
                const progress = Math.min((now - startTime) / duration, 1);
                // easeOutQuad
                const ease = 1 - (1 - progress) * (1 - progress);
                el.textContent = Math.round(start + (val - start) * ease);
                if (progress < 1) requestAnimationFrame(step);
            };
            requestAnimationFrame(step);
        };
        animateNum('dash-total', total);
        animateNum('dash-todo', todo);
        animateNum('dash-doing', doing);
        animateNum('dash-done', done);

        // 完成率
        const pctEl = document.getElementById('dash-pct');
        if (pctEl) pctEl.textContent = `${pct}%`;
        const fillEl = document.getElementById('dash-pct-fill');
        if (fillEl) setTimeout(() => { fillEl.style.width = `${pct}%`; }, 100);
        const detailEl = document.getElementById('dash-progress-detail');
        if (detailEl) detailEl.textContent = `已完成 ${done} / ${total} 项任务，待办 ${todo} 项，进行中 ${doing} 项`;

        // 分类甜甜圈图
        this._renderDonut('chart-category', '按分类', stats.by_category,
            ['#667eea', '#f7971e', '#21c354', '#ff4b4b']);

        // 象限柱状图
        this._renderBar('chart-quadrant', '按优先级统计', stats.by_quadrant,
            ['#ff4b4b', '#ffa500', '#21c354', '#aaaaaa']);

        // 状态甜甜圈图
        this._renderDonut('chart-status', '按状态', byStatus,
            ['#9ca3af', '#ffa500', '#21c354']);

        // 侧边栏摘要
        document.getElementById('sidebar-total').textContent = `共 ${total} 条任务`;
        let catHtml = '';
        for (const cat of this.categories) {
            const cnt = stats.by_category[cat.name] || 0;
            if (cnt > 0) catHtml += `<div class="sidebar-stat-item"><span class="cat-dot" style="background:${cat.color}"></span> ${esc(cat.name)}：${cnt} 条</div>`;
        }
        document.getElementById('sidebar-cat-stats').innerHTML = catHtml;
    },

    _renderDonut(canvasId, title, data, colors) {
        const canvas = document.getElementById(canvasId);
        if (!canvas) return;
        if (this.charts[canvasId]) this.charts[canvasId].destroy();

        this.charts[canvasId] = new Chart(canvas, {
            type: 'doughnut',
            data: {
                labels: Object.keys(data),
                datasets: [{
                    data: Object.values(data),
                    backgroundColor: colors,
                    borderColor: '#fff',
                    borderWidth: 2,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: '55%',
                plugins: {
                    legend: { position: 'right', labels: { font: { size: 11 }, padding: 10 } },
                    title: { display: true, text: title, font: { size: 13, weight: '600' }, color: '#555' },
                },
            },
        });
    },

    _renderBar(canvasId, title, data, colors) {
        const canvas = document.getElementById(canvasId);
        if (!canvas) return;
        if (this.charts[canvasId]) this.charts[canvasId].destroy();

        this.charts[canvasId] = new Chart(canvas, {
            type: 'bar',
            data: {
                labels: Object.keys(data),
                datasets: [{
                    data: Object.values(data),
                    backgroundColor: colors,
                    borderRadius: 6,
                    borderSkipped: false,
                    maxBarThickness: 50,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    title: { display: true, text: title, font: { size: 13, weight: '600' }, color: '#555' },
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: { stepSize: 1, font: { size: 11 } },
                        grid: { color: 'rgba(0,0,0,0.05)' },
                    },
                    x: {
                        ticks: { font: { size: 10 } },
                        grid: { display: false },
                    },
                },
            },
        });
    },

    // ── 任务列表 ─────────────────────────────────────────────────

    _getFilters() {
        const s = document.getElementById('filter-status').value;
        const c = document.getElementById('filter-category').value;
        const q = document.getElementById('filter-quadrant').value;
        const g = document.getElementById('group-by').value;
        const params = {};
        // 'uncompleted' 是前端特殊值，不传 status 参数，由前端过滤
        if (s && s !== 'uncompleted') params.status = s;
        if (c) params.category = c;
        if (q) params.quadrant = q;
        params.group_by = g || 'quadrant';
        return params;
    },

    async loadTasks() {
        const params = this._getFilters();
        const statusFilter = document.getElementById('filter-status').value;
        const subTab = this._taskSubTab || 'all';
        const groups = await api.getTasksGrouped(params);
        const container = document.getElementById('task-list');

        if (!groups || Object.keys(groups).length === 0) {
            container.innerHTML = `<div class="empty-state"><div class="icon">📋</div><p>暂无任务，请在左侧添加任务 👈</p></div>`;
            return;
        }

        // 子Tab日期范围（今日 / 本周）
        const todayStr = new Date().toISOString().slice(0, 10);
        const now = new Date();
        const dayOfWeek = now.getDay() || 7; // 1=周一
        const weekStart = new Date(now);
        weekStart.setDate(now.getDate() - dayOfWeek + 1);
        const weekEnd = new Date(weekStart);
        weekEnd.setDate(weekStart.getDate() + 6);
        const weekStartStr = weekStart.toISOString().slice(0, 10);
        const weekEndStr = weekEnd.toISOString().slice(0, 10);

        let html = '';
        for (const [groupKey, tasks] of Object.entries(groups)) {
            // 「未完成」筛选时前端过滤掉已完成任务
            let filtered = statusFilter === 'uncompleted'
                ? tasks.filter(t => t.status !== '已完成')
                : tasks;

            // 子Tab筛选：今日/本周 按任务显示日期区间判断
            if (subTab === 'today') {
                filtered = filtered.filter(t => {
                    const sd = t.task_date || t.due_date;
                    const ed = t.task_end_date || sd;
                    return sd && todayStr >= sd && todayStr <= (ed || sd);
                });
            } else if (subTab === 'week') {
                filtered = filtered.filter(t => {
                    const sd = t.task_date || t.due_date;
                    const ed = t.task_end_date || sd;
                    return sd && (ed || sd) >= weekStartStr && sd <= weekEndStr;
                });
            }

            if (filtered.length === 0) continue;

            const displayName = this._groupDisplayName(groupKey, params.group_by);
            html += `<div class="group-header">${esc(displayName)} <span class="badge">${filtered.length} 条</span></div>`;
            for (const t of filtered) {
                html += this._renderTaskCard(t);
            }
        }
        if (!html) {
            const emptyMsg = subTab === 'today' ? '今日暂无截止任务 🎉' :
                             subTab === 'week'  ? '本周暂无截止任务' : '全部任务已完成！';
            container.innerHTML = `<div class="empty-state"><div class="icon">✅</div><p>${emptyMsg}</p></div>`;
            // 缓存给番茄钟使用，此时虽然无过滤结果，但可以传空数组或从别的接口获取
            // 实际上为了番茄钟，建议拉取全量未完成任务
        } else {
            container.innerHTML = html;
            this._bindTaskEvents(container);
        }
        
        // 缓存全量任务给番茄钟使用
        const allT = [];
        for (const list of Object.values(groups)) allT.push(...list);
        this._taskSnapshot = allT;
        // 如果番茄钟面板存在，刷新它的选项
        if (typeof this._renderPomodoroTaskOptions === 'function') {
            this._renderPomodoroTaskOptions();
        }
        this._updateExportPreview(groups);
    },

    _groupDisplayName(key, groupBy) {
        if (groupBy === 'quadrant') return QUADRANT_LABELS[parseInt(key)] || key;
        return key;
    },

    _renderTaskCard(t) {
        const qClass = `q${t.quadrant}`;
        const qLabel = QUADRANT_LABELS[t.quadrant] || '';
        const statusClass = t.status === '已完成' ? 'done' : t.status === '进行中' ? 'doing' : '';
        const completedClass = t.status === '已完成' ? ' completed' : '';
        const catColor = this._getCatColor(t.category);

        // 计算截止时间标签和逾期状态
        let dueBadge = '';
        let overdueClass = '';
        if (t.due_date) {
            const now = new Date();
            // 安全构造 due datetime，避免字符串解析的时区/NaN 问题
            const [dy, dm, dd] = t.due_date.split('-').map(Number);
            let dueDateTime;
            if (t.due_time) {
                const [dh, dmin] = t.due_time.split(':').map(Number);
                dueDateTime = new Date(dy, dm - 1, dd, dh, dmin);
            } else {
                dueDateTime = new Date(dy, dm - 1, dd, 23, 59);
            }
            const isOverdue = t.status !== '已完成' && dueDateTime < now;

            if (isOverdue) {
                overdueClass = ' overdue-card';
                const diffMs = now - dueDateTime;
                const diffD = Math.floor(diffMs / 86400000);
                const diffH = Math.floor(diffMs / 3600000);
                const overdueText = diffD >= 1 ? `已逾期${diffD}天` : diffH >= 1 ? `已逾期${diffH}小时` : '已逾期';
                dueBadge = `<span class="tag-due overdue">⚠️ ${t.due_date}${t.due_time ? ' ' + t.due_time : ''} · ${overdueText}</span>`;
            } else if (t.status !== '已完成') {
                const diffMs = dueDateTime - now;
                const diffD = Math.floor(diffMs / 86400000);
                const diffH = Math.floor(diffMs / 3600000);
                const remainText = diffD >= 1 ? `还剩${diffD}天` : diffH >= 1 ? `还剩${diffH}小时` : `还剩${Math.floor(diffMs/60000)}分钟`;
                dueBadge = `<span class="tag-due">📅 ${t.due_date}${t.due_time ? ' ' + t.due_time : ''} · ${remainText}</span>`;
            }
        }

        const statusOptions = STATUS_OPTIONS.map(s =>
            `<option value="${esc(s)}" ${s === t.status ? 'selected' : ''}>${esc(s)}</option>`
        ).join('');

        let recBadge = '';
        if (t.recurrence_rule) {
            const ruleText = t.recurrence_rule === 'daily' ? '每天重复' : 
                             t.recurrence_rule === 'weekly' ? '每周重复' : 
                             t.recurrence_rule === 'monthly' ? '每月重复' : '重复记录';
            recBadge = `<span class="tag tag-recurrence">🔄 ${ruleText}</span>`;
        }

        let multiDayBadge = '';
        if (t.task_date && t.task_end_date && t.task_end_date !== t.task_date) {
            multiDayBadge = `<span class="tag tag-multi-day">📅 ${t.task_date} ~ ${t.task_end_date}</span>`;
        }

        return `
        <div class="task-card ${qClass}${completedClass}${overdueClass}" data-id="${t.id}">
            <div class="task-body">
                <div class="task-title">${esc(t.title)}</div>
                ${t.description ? `<div class="task-desc">${esc(t.description)}</div>` : ''}
                <div class="task-meta">
                    <span class="tag tag-cat" style="background:${catColor}22;color:${catColor};border:1px solid ${catColor}44">
                        <span class="cat-dot" style="background:${catColor}"></span>${esc(t.category)}
                    </span>
                    <span class="tag tag-status ${statusClass}">${esc(t.status)}</span>
                    <span class="tag-quad">${qLabel}</span>
                    ${t.start_time && t.end_time ? `<span class="tag tag-time-period">⏱️ ${t.start_time}-${t.end_time}</span>` : ''}
                    ${dueBadge}
                    ${multiDayBadge}
                    ${recBadge}
                    <span class="tag-time">创建于 ${t.created_at || ''}</span>
                </div>
            </div>
            <div class="task-actions">
                <select class="task-status-select" data-id="${t.id}">${statusOptions}</select>
                <button class="btn btn-icon btn-edit" data-id="${t.id}" title="编辑">✏️</button>
                <button class="btn btn-icon btn-delete" data-id="${t.id}" title="删除">🗑️</button>
            </div>
        </div>`;
    },

    _bindTaskEvents(container) {
        // 状态下拉
        container.querySelectorAll('.task-status-select').forEach(sel => {
            sel.addEventListener('change', async (e) => {
                try {
                    await api.updateTask(e.target.dataset.id, { status: e.target.value });
                    toast.success('状态已更新');
                    await this.refresh();
                } catch (err) { toast.error(err.message); }
            });
        });

        // 编辑
        container.querySelectorAll('.btn-edit').forEach(btn => {
            btn.addEventListener('click', () => this.openEditPanel(btn.dataset.id, container));
        });

        // 删除
        container.querySelectorAll('.btn-delete').forEach(btn => {
            btn.addEventListener('click', async () => {
                if (!confirm('确定要删除此任务吗？')) return;
                try {
                    await api.deleteTask(btn.dataset.id);
                    toast.success('任务已删除');
                    await this.refresh();
                } catch (err) { toast.error(err.message); }
            });
        });
    },

    // ── 编辑面板 ─────────────────────────────────────────────────

    async openEditPanel(taskId, container) {
        // 关闭之前的编辑面板
        container.querySelectorAll('.edit-panel').forEach(p => p.remove());

        const card = container.querySelector(`.task-card[data-id="${taskId}"]`);
        if (!card) return;

        // 从当前卡片信息解析任务数据
        const tasks = await api.getTasks();
        const task = tasks.find(t => t.id === parseInt(taskId));
        if (!task) return;

        const catOptions = this.categories.map(c =>
            `<option value="${esc(c.name)}" ${c.name === task.category ? 'selected' : ''}>${esc(c.name)}</option>`
        ).join('');

        const quadOptions = Object.entries(QUADRANT_LABELS).map(([k, v]) =>
            `<option value="${k}" ${parseInt(k) === task.quadrant ? 'selected' : ''}>${v}</option>`
        ).join('');

        const panel = document.createElement('div');
        panel.className = 'edit-panel';
        panel.innerHTML = `
            <div class="form-group"><label>标题</label><input id="edit-title" value="${esc(task.title)}"></div>
            <div class="form-group"><label>描述</label><textarea id="edit-desc" rows="2">${esc(task.description)}</textarea></div>
            <div class="form-group"><label>分类</label><select id="edit-cat">${catOptions}</select></div>
            <div class="form-group"><label>象限</label><select id="edit-quad">${quadOptions}</select></div>
            <div class="form-group">
                <label>📅 开始日期（任务从哪天开始显示在日历中）</label>
                <input type="date" id="edit-task-date" value="${task.task_date || ''}">
            </div>
            <div class="form-group">
                <label class="toggle-switch" style="white-space:nowrap;font-size:.82rem;margin-bottom:6px;">
                    <input type="checkbox" id="edit-multi-day-toggle" ${(task.task_end_date && task.task_end_date !== task.task_date) ? 'checked' : ''}>
                    <span class="toggle-slider"></span>
                    跨天任务
                </label>
            </div>
            <div class="form-group" id="edit-task-end-date-group" style="${(task.task_end_date && task.task_end_date !== task.task_date) ? '' : 'display:none'}">
                <label>📅 结束日期（任务显示到哪天）</label>
                <input type="date" id="edit-task-end-date" value="${task.task_end_date || ''}">
            </div>
            <div style="display:flex;gap:12px">
                <div class="form-group" style="flex:1">
                    <label>⏳ 截止日期</label>
                    <input type="date" id="edit-due-date" value="${task.due_date || ''}">
                </div>
                <div class="form-group" style="flex:1">
                    <label>⏰ 截止时间</label>
                    <input type="time" id="edit-due-time" value="${task.due_time || ''}">
                </div>
            </div>
            <div style="display:flex;gap:12px">
                <div class="form-group" style="flex:1">
                    <label>▶️ 开始时间</label>
                    <input type="time" id="edit-start-time" value="${task.start_time || ''}">
                </div>
                <div class="form-group" style="flex:1">
                    <label>⏹️ 结束时间</label>
                    <input type="time" id="edit-end-time" value="${task.end_time || ''}">
                </div>
            </div>
            <div class="edit-actions">
                <button class="btn btn-secondary btn-sm btn-cancel-edit">取消</button>
                <button class="btn btn-primary btn-sm btn-save-edit" style="width:auto">保存</button>
            </div>
        `;
        card.after(panel);

        panel.querySelector('.btn-cancel-edit').addEventListener('click', () => panel.remove());

        // 编辑面板 - 跨天开关
        const editMultiDayToggle = panel.querySelector('#edit-multi-day-toggle');
        const editEndDateGroup = panel.querySelector('#edit-task-end-date-group');
        if (editMultiDayToggle && editEndDateGroup) {
            editMultiDayToggle.addEventListener('change', (e) => {
                editEndDateGroup.style.display = e.target.checked ? '' : 'none';
                if (!e.target.checked) {
                    const endInput = document.getElementById('edit-task-end-date');
                    if (endInput) endInput.value = '';
                }
            });
        }

        panel.querySelector('.btn-save-edit').addEventListener('click', async () => {
            try {
                const taskDateVal = document.getElementById('edit-task-date').value;
                const isMultiDay = document.getElementById('edit-multi-day-toggle')?.checked;
                const taskEndDateVal = isMultiDay ? (document.getElementById('edit-task-end-date')?.value || '') : '';
                const dueDateVal = document.getElementById('edit-due-date').value;
                const dueTimeVal = document.getElementById('edit-due-time').value;
                const startTimeVal = document.getElementById('edit-start-time').value;
                const endTimeVal = document.getElementById('edit-end-time').value;

                // 跨天日期校验
                if (isMultiDay && taskDateVal && taskEndDateVal && taskEndDateVal < taskDateVal) {
                    return toast.error('任务结束日期不能早于开始日期');
                }

                // 时段验证
                if ((startTimeVal && !endTimeVal) || (!startTimeVal && endTimeVal)) {
                    return toast.error('开始时间和结束时间必须同时填写');
                }
                if (startTimeVal && endTimeVal && endTimeVal <= startTimeVal) {
                    return toast.error('结束时间必须晚于开始时间');
                }

                // 计算实际的 task_end_date：非跨天时设为空（后端会设为与 task_date 相同）
                const finalTaskEndDate = isMultiDay ? (taskEndDateVal || taskDateVal || '') : (taskDateVal || '');

                await api.updateTask(taskId, {
                    title:          document.getElementById('edit-title').value,
                    description:    document.getElementById('edit-desc').value,
                    category:       document.getElementById('edit-cat').value,
                    quadrant:       parseInt(document.getElementById('edit-quad').value),
                    task_date:      taskDateVal || '',
                    task_end_date:  finalTaskEndDate,
                    due_date:       dueDateVal || '',
                    due_time:       dueTimeVal || '',
                    start_time:     startTimeVal || '',
                    end_time:       endTimeVal || '',
                });
                toast.success('任务已更新');
                panel.remove();
                await this.refresh();
            } catch (err) { toast.error(err.message); }
        });
    },

    // ── 添加任务 ─────────────────────────────────────────────────

    async handleAddTask(e) {
        e.preventDefault();

        // 收集提醒时间多选值
        const checkedReminders = [...document.querySelectorAll('#reminder-options input:checked')]
            .map(cb => cb.value);
        const remindersJson = checkedReminders.length > 0 ? JSON.stringify(checkedReminders) : null;

        // 收集自动升级单选值
        const autoUrgentEl = document.querySelector('input[name="auto-urgent"]:checked');
        const autoUrgentVal = autoUrgentEl && autoUrgentEl.value ? parseInt(autoUrgentEl.value) : null;

        const recRule = document.getElementById('new-recurrence-rule')?.value || null;
        const recEndDate = document.getElementById('new-recurrence-end-date')?.value || null;

        const data = {
            title:               document.getElementById('new-title').value.trim(),
            description:         document.getElementById('new-desc').value.trim(),
            category:            document.getElementById('new-cat').value,
            quadrant:            parseInt(document.getElementById('new-quad').value),
            task_date:           document.getElementById('new-task-date')?.value || null,
            task_end_date:       null,
            due_date:            document.getElementById('new-due-date')?.value || null,
            due_time:            document.getElementById('new-due-time')?.value || null,
            start_time:          document.getElementById('new-start-time')?.value || null,
            end_time:            document.getElementById('new-end-time')?.value || null,
            reminders:           remindersJson,
            auto_urgent_minutes: autoUrgentVal,
            recurrence_rule:     recRule,
            recurrence_end_date: recEndDate,
        };

        // 处理跨天任务结束日期
        const isMultiDay = document.getElementById('new-multi-day-toggle')?.checked;
        if (isMultiDay) {
            data.task_end_date = document.getElementById('new-task-end-date')?.value || data.task_date;
        } else {
            data.task_end_date = data.task_date; // 单日任务 end = start
        }

        if (!data.title) return toast.error('请输入任务标题');

        // 跨天日期校验
        if (data.task_date && data.task_end_date && data.task_end_date < data.task_date) {
            return toast.error('任务结束日期不能早于开始日期');
        }

        // 时段验证：start_time 和 end_time 必须成对出现
        if ((data.start_time && !data.end_time) || (!data.start_time && data.end_time)) {
            return toast.error('开始时间和结束时间必须同时填写');
        }
        if (data.start_time && data.end_time) {
            if (data.end_time <= data.start_time) {
                return toast.error('结束时间必须晚于开始时间');
            }
            // 时段任务需要 task_date 才能在日历上找到位置
            if (!data.task_date && !data.due_date) {
                return toast.error('填写时段任务时，必须填写任务日期或截止日期');
            }
            // 自动补全：如果只填了 due_date 没有 task_date，将 task_date 设为 due_date
            if (!data.task_date && data.due_date) {
                data.task_date = data.due_date;
            }
        }

        try {
            const res = await api.addTask(data);
            if (res.warning) toast.warning(res.warning);
            toast.success('任务已添加 ✅');
            document.getElementById('add-task-form').reset();
            // form.reset() 不会触发 change 事件，手动隐藏跨天结束日期和重复结束日期面板
            const endDateGrp = document.getElementById('new-task-end-date-group');
            if (endDateGrp) endDateGrp.style.display = 'none';
            const recEndGrp = document.getElementById('recurrence-end-date-group');
            if (recEndGrp) recEndGrp.style.display = 'none';

            const resultEl = document.getElementById('add-task-result');
            if (resultEl) {
                const qLabel = QUADRANT_LABELS[data.quadrant] || '';
                const dueInfo = data.due_date ? ` · 截止: ${data.due_date}${data.due_time ? ' ' + data.due_time : ''}` : '';
                resultEl.innerHTML = `<div style="background:var(--bg);border-radius:var(--radius-sm);padding:14px 18px;border-left:4px solid var(--primary);animation:fadeInUp 0.3s ease">
                    <div style="font-weight:700;margin-bottom:4px">✅ 已成功添加任务</div>
                    <div style="font-size:.85rem;color:var(--text-secondary)">${esc(data.title)} · ${esc(data.category)} · ${qLabel}${esc(dueInfo)}</div>
                </div>`;
                setTimeout(() => { resultEl.innerHTML = ''; }, 4000);
            }
            await this.refresh();
        } catch (err) { toast.error(err.message); }
    },

    // ── 搜索 ─────────────────────────────────────────────────────

    async handleSearch(keyword) {
        const container = document.getElementById('search-results');
        if (!keyword.trim()) {
            container.innerHTML = '';
            return;
        }
        try {
            const results = await api.searchTasks(keyword);
            if (results.length === 0) {
                container.innerHTML = '<div style="font-size:.82rem;color:#888;padding:8px">🔎 未找到匹配任务</div>';
                return;
            }
            container.innerHTML = `<div style="font-size:.78rem;color:#888;margin-bottom:4px">找到 <b>${results.length}</b> 条匹配任务</div>` +
                results.map(r => {
                    const safeTitle = esc(r.title);
                    const safeKw = esc(keyword.trim());
                    const hiTitle = safeTitle.replace(new RegExp(safeKw.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'),
                        match => `<mark>${match}</mark>`);
                    const qColor = QUADRANT_COLORS[r.quadrant] || '#ddd';
                    return `<div class="search-result" style="border-left-color:${qColor}">
                        <b>${hiTitle}</b>
                        <div class="search-meta">${esc(r.category)} · ${esc(r.status)} · ${r.created_at || ''}</div>
                    </div>`;
                }).join('');
        } catch (err) { console.error(err); }
    },

    // ── 导出 CSV ─────────────────────────────────────────────────

    async handleExport() {
        const filters = this._getFilters();
        delete filters.group_by;
        try {
            const blob = await api.exportCSV(filters);
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            const now = new Date();
            a.href = url;
            a.download = `诸葛菜任务_${now.getFullYear()}${String(now.getMonth()+1).padStart(2,'0')}${String(now.getDate()).padStart(2,'0')}.csv`;
            a.click();
            URL.revokeObjectURL(url);
            toast.success('导出成功');
        } catch (err) { toast.error(err.message); }
    },

    _updateExportPreview(groups) {
        const allTasks = [];
        for (const tasks of Object.values(groups)) allTasks.push(...tasks);
        const el = document.getElementById('export-preview');
        if (allTasks.length === 0) {
            el.innerHTML = '<div class="empty-state"><div class="icon">📭</div><p>当前筛选条件下暂无任务</p></div>';
            return;
        }
        let html = `<p style="font-size:.85rem;font-weight:600;margin-bottom:8px">预览（共 ${allTasks.length} 条）</p>`;
        html += '<table style="width:100%;border-collapse:collapse;font-size:.82rem">';
        html += '<thead><tr style="background:var(--bg);text-align:left"><th style="padding:8px">标题</th><th style="padding:8px">分类</th><th style="padding:8px">象限</th><th style="padding:8px">状态</th><th style="padding:8px">创建时间</th></tr></thead><tbody>';
        for (const t of allTasks) {
            html += `<tr style="border-bottom:1px solid var(--border)">
                <td style="padding:8px">${esc(t.title)}</td>
                <td style="padding:8px">${esc(t.category)}</td>
                <td style="padding:8px">${QUADRANT_LABELS[t.quadrant] || ''}</td>
                <td style="padding:8px">${esc(t.status)}</td>
                <td style="padding:8px">${t.created_at || ''}</td>
            </tr>`;
        }
        html += '</tbody></table>';
        el.innerHTML = html;
    },

    // ── 完成历史 ─────────────────────────────────────────────────

    async loadHistory() {
        const onlyDone = document.getElementById('hist-only-done')?.checked ?? true;
        const limit = parseInt(document.getElementById('hist-limit')?.value || '50');
        try {
            // 并行获取任务状态变更历史和番茄完成历史
            const [history, pomodoroHistory] = await Promise.all([
                api.getHistory({ only_completed: onlyDone, limit }),
                api.getPomodoroHistory({}).catch(() => []),
            ]);
            const container = document.getElementById('history-list');

            // 将番茄完成事件转为统一格式
            const pomodoroItems = (pomodoroHistory || []).map(r => ({
                _type: 'pomodoro',
                task_title: r.task_title || '自由专注',
                actual_minutes: r.actual_minutes || 25,
                changed_at: r.created_at || '',
            }));

            // 任务状态变更事件
            const statusItems = (history || []).map(h => ({
                _type: 'status_change',
                ...h,
            }));

            // 合并并按时间降序排序
            const merged = [...statusItems, ...pomodoroItems]
                .sort((a, b) => (b.changed_at || '').localeCompare(a.changed_at || ''))
                .slice(0, limit);

            if (merged.length === 0) {
                container.innerHTML = '<div class="empty-state"><div class="icon">📝</div><p>暂无历史记录。修改任务状态后会自动记录在此。</p></div>';
                return;
            }
            document.getElementById('history-count').textContent = `共 ${merged.length} 条记录`;
            container.innerHTML = merged.map(h => {
                if (h._type === 'pomodoro') {
                    return `<div class="history-item">
                        <div class="history-body">
                            <div class="history-title">🍅 ${esc(h.task_title)}</div>
                            <div class="history-meta">番茄钟完成</div>
                        </div>
                        <div class="history-status">
                            <span class="status-badge" style="background:#f9731622;color:#f97316">专注 ${h.actual_minutes} 分钟</span>
                        </div>
                        <div class="history-time">${h.changed_at || ''}</div>
                    </div>`;
                }
                const oldC = STATUS_COLORS[h.old_status] || '#aaa';
                const newC = STATUS_COLORS[h.new_status] || '#aaa';
                const qLabel = QUADRANT_LABELS[h.quadrant] || '';
                return `<div class="history-item">
                    <div class="history-body">
                        <div class="history-title">${esc(h.task_title)}</div>
                        <div class="history-meta">${esc(h.category)} · ${qLabel}</div>
                    </div>
                    <div class="history-status">
                        <span class="status-badge" style="background:${oldC}22;color:${oldC}">${esc(h.old_status)}</span>
                        <span style="color:#bbb">→</span>
                        <span class="status-badge" style="background:${newC}22;color:${newC}">${esc(h.new_status)}</span>
                    </div>
                    <div class="history-time">${h.changed_at || ''}</div>
                </div>`;
            }).join('');
        } catch (err) { console.error(err); }
    },

    // ── 日程概览 ─────────────────────────────────────────────────

    /**
     * 加载并渲染日程概览板块（今日 / 本周 / 逾期）
     * 调用 GET /api/tasks/schedule，然后分别渲染三个区域
     */
    async loadSchedule() {
        try {
            const data = await api.getSchedule();

            // ── 今日任务 ──────────────────────────────────────────
            const todayList = document.getElementById('today-tasks-list');
            const todayCount = document.getElementById('today-count');
            if (todayList && todayCount) {
                todayCount.textContent = data.today.length;
                if (data.today.length === 0) {
                    todayList.innerHTML = '<div class="schedule-empty">今日暂无截止任务 🎉</div>';
                } else {
                    todayList.innerHTML = data.today.map(t => this._renderScheduleTask(t, false)).join('');
                }
            }

            // ── 本周任务（按日期分组） ─────────────────────────────
            const weekList = document.getElementById('week-tasks-list');
            const weekCount = document.getElementById('week-count');
            if (weekList && weekCount) {
                const weekTasks = Object.values(data.this_week).flat();
                weekCount.textContent = weekTasks.length;
                if (weekTasks.length === 0) {
                    weekList.innerHTML = '<div class="schedule-empty">本周暂无截止任务</div>';
                } else {
                    let weekHtml = '';
                    // 按日期分组渲染
                    for (const [dateStr, tasks] of Object.entries(data.this_week)) {
                        const dateLabel = this._formatWeekDate(dateStr);
                        weekHtml += `<div class="schedule-date-group">${dateLabel}</div>`;
                        weekHtml += tasks.map(t => this._renderScheduleTask(t, false)).join('');
                    }
                    weekList.innerHTML = weekHtml;
                }
            }

            // ── 逾期任务 ──────────────────────────────────────────
            const overdueList = document.getElementById('overdue-tasks-list');
            const overdueCount = document.getElementById('overdue-count');
            const overdueAlert = document.getElementById('overdue-alert');
            const overdueAlertText = document.getElementById('overdue-alert-text');
            if (overdueList && overdueCount) {
                overdueCount.textContent = data.overdue.length;
                if (data.overdue.length === 0) {
                    overdueList.innerHTML = '<div class="schedule-empty">暂无逾期任务 ✅</div>';
                    overdueAlert?.classList.add('hidden');
                } else {
                    overdueList.innerHTML = data.overdue.map(t => this._renderScheduleTask(t, true)).join('');
                    // 显示逾期警告横幅
                    if (overdueAlert) {
                        overdueAlert.classList.remove('hidden');
                        if (overdueAlertText) {
                            overdueAlertText.textContent = `您有 ${data.overdue.length} 条逾期未完成的任务`;
                        }
                    }
                }
            }
        } catch (err) {
            console.error('加载日程概览失败:', err);
        }

        // 绑定日程卡片快速操作按钮事件
        this._bindScheduleActions();
    },

    /** 绑定日程概览中任务卡片的快速操作按钮 */
    _bindScheduleActions() {
        // 完成按钮
        document.querySelectorAll('.btn-sch-complete').forEach(btn => {
            btn.addEventListener('click', async (e) => {
                e.stopPropagation();
                const taskId = btn.dataset.taskId;
                try {
                    await api.updateTask(taskId, { status: '已完成' });
                    toast.success('任务已完成 ✅');
                    await this.refresh();
                } catch (err) { toast.error(err.message); }
            });
        });

        // 查看按钮（跳转到任务列表Tab）
        document.querySelectorAll('.btn-sch-view').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                this._switchTab('tab-tasks');
            });
        });
    },

    /**
     * 渲染单条日程任务卡片
     * @param {object} t - 任务对象（含 remaining_desc 字段）
     * @param {boolean} isOverdue - 是否为逾期任务（控制高亮样式）
     */
    _renderScheduleTask(t, isOverdue) {
        const catColor = this._getCatColor(t.category);
        const qLabel = QUADRANT_LABELS[t.quadrant] || '';
        const overdueClass = isOverdue ? ' schedule-task-overdue' : '';
        const overdueIcon = isOverdue ? '⚠️ ' : '';
        const timeStr = t.due_time ? ` ${t.due_time}` : '';
        const remainStr = t.remaining_desc ? ` · ${t.remaining_desc}` : '';

        let recBadge = '';
        if (t.recurrence_rule) {
            recBadge = `<span style="font-size:.7rem;color:var(--text-secondary);margin-left:4px;" title="重复任务">🔄</span>`;
        }

        // 快速操作按钮（完成 / 查看）
        const actionBtns = t.status !== '已完成' ? `
            <div class="schedule-task-actions">
                <button class="btn-sch-complete" data-task-id="${t.id}" title="标记完成">✅ 完成</button>
                <button class="btn-sch-view" data-task-id="${t.id}" title="在任务列表中查看">🔍 查看</button>
            </div>` : '';

        return `<div class="schedule-task${overdueClass}">
            <div class="schedule-task-title">${overdueIcon}${esc(t.title)}${recBadge}</div>
            <div class="schedule-task-meta">
                <span style="background:${catColor}22;color:${catColor};border-radius:50px;padding:1px 8px;font-size:.7rem;font-weight:600">
                    ${esc(t.category)}
                </span>
                <span class="schedule-task-time">${t.due_date}${timeStr}${remainStr}</span>
                <span style="color:var(--text-muted);font-size:.7rem">${qLabel}</span>
            </div>
            ${actionBtns}
        </div>`;
    },

    /**
     * 格式化本周日期标签，如 "今天 (3/30)" ，"明天 (3/31)"，"周三 (4/2)"
     */
    _formatWeekDate(dateStr) {
        const today = new Date();
        const d = new Date(dateStr + 'T00:00:00');
        const todayStr = today.toISOString().slice(0, 10);
        const tomorrowStr = new Date(today.getTime() + 86400000).toISOString().slice(0, 10);
        const weekDays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
        const mStr = `${d.getMonth() + 1}/${d.getDate()}`;
        if (dateStr === todayStr) return `📌 今天 (${mStr})`;
        if (dateStr === tomorrowStr) return `⏭️ 明天 (${mStr})`;
        return `${weekDays[d.getDay()]} (${mStr})`;
    },

    // ── 四象限泡泡视图 ───────────────────────────────────────────

    _quadBubbles: {},     // { quadrant: [ { el, task, vx, vy, x, y } ] }
    _quadAnimFrame: null, // requestAnimationFrame ID

    async loadQuadrantView() {
        try {
            // 清除之前的动画循环
            if (this._quadAnimFrame) {
                cancelAnimationFrame(this._quadAnimFrame);
                this._quadAnimFrame = null;
            }
            this._quadBubbles = {};

            const tasks = await api.getTasks();

            // ── 只显示本周任务（包含已完成和未完成） ──
            // 本周范围：周一到周日
            const now = new Date();
            const dayOfWeek = now.getDay() || 7; // 1=周一, 7=周日
            const weekStart = new Date(now);
            weekStart.setDate(now.getDate() - dayOfWeek + 1);
            weekStart.setHours(0, 0, 0, 0);
            const weekEnd = new Date(weekStart);
            weekEnd.setDate(weekStart.getDate() + 6);
            const weekStartStr = weekStart.toISOString().slice(0, 10);
            const weekEndStr = weekEnd.toISOString().slice(0, 10);

            // 筛选逻辑：任务的 [task_date, task_end_date] 与本周 [weekStartStr, weekEndStr] 有交集
            const weekTasks = tasks.filter(t => {
                const sd = t.task_date || t.due_date;
                const ed = t.task_end_date || sd;
                if (!sd) return false; // 无日期任务不显示在四象限周视图中
                // 交集条件：task_end >= weekStart && task_start <= weekEnd
                return (ed || sd) >= weekStartStr && sd <= weekEndStr;
            });

            const grouped = { 1: [], 2: [], 3: [], 4: [] };
            for (const t of weekTasks) {
                const q = t.quadrant >= 1 && t.quadrant <= 4 ? t.quadrant : 4;
                grouped[q].push(t);
            }
            for (let q = 1; q <= 4; q++) {
                const container = document.getElementById(`quad-tasks-${q}`);
                if (!container) continue;
                container.innerHTML = '';
                container.style.position = 'relative';
                container.style.overflow = 'hidden';
                this._quadBubbles[q] = [];

                if (grouped[q].length === 0) {
                    container.innerHTML = '<div class="quadrant-empty">暂无任务</div>';
                } else {
                    grouped[q].forEach((t, idx) => {
                        const bubble = this._createBubble(t, q, container, idx, grouped[q].length);
                        this._quadBubbles[q].push(bubble);
                    });
                }
            }
            this._startBubbleAnimation();
            this._bindQuadDragEvents();
        } catch (err) {
            console.error('四象限加载失败:', err);
        }
    },

    _createBubble(t, quadrant, container, idx, total) {
        const isDone = t.status === '已完成';
        const urgencyColor = isDone ? '#9ca3af' : (QUADRANT_COLORS[t.quadrant] || '#aaa');

        // 泡泡大小：根据标题长度动态调整，最小50px，最大100px
        const radius = Math.max(28, Math.min(50, 20 + t.title.length * 3));
        const size = radius * 2;

        const el = document.createElement('div');
        el.className = 'quad-bubble' + (isDone ? ' quad-bubble-done' : '');
        el.dataset.taskId = t.id;
        el.dataset.quadrant = quadrant;
        el.draggable = true;
        el.style.width = `${size}px`;
        el.style.height = `${size}px`;
        el.style.setProperty('--bubble-color', urgencyColor);

        // 泡泡内容
        const titleSpan = document.createElement('span');
        titleSpan.className = 'quad-bubble-title';
        titleSpan.textContent = t.title.length > 8 ? t.title.slice(0, 7) + '…' : t.title;
        el.appendChild(titleSpan);

        // Hover 浮层
        const tooltip = document.createElement('div');
        tooltip.className = 'quad-bubble-tooltip';
        tooltip.innerHTML = `
            <div class="qbt-title">${esc(t.title)}</div>
            <div class="qbt-meta">${esc(t.category)} · ${esc(t.status)}</div>
            ${!isDone ? '<button class="qbt-complete-btn">✅ 已完成</button>' : '<span class="qbt-done-label">已完成</span>'}
        `;
        el.appendChild(tooltip);

        // 完成按钮事件
        const completeBtn = tooltip.querySelector('.qbt-complete-btn');
        if (completeBtn) {
            completeBtn.addEventListener('click', async (e) => {
                e.stopPropagation();
                try {
                    await api.updateTask(t.id, { status: '已完成' });
                    toast.success('任务已完成 ✅');
                    await this.refresh();
                } catch (err) { toast.error(err.message); }
            });
        }

        container.appendChild(el);

        // 初始位置：在容器内随机分布
        const cw = container.clientWidth || 300;
        const ch = container.clientHeight || 200;
        const x = Math.random() * Math.max(0, cw - size - 10) + 5;
        const y = Math.random() * Math.max(0, ch - size - 10) + 5;
        el.style.left = `${x}px`;
        el.style.top = `${y}px`;

        // 随机速度（已完成的不运动）
        const speed = isDone ? 0 : (0.3 + Math.random() * 0.5);
        const angle = Math.random() * Math.PI * 2;

        return {
            el, task: t, quadrant,
            x, y, size,
            vx: Math.cos(angle) * speed,
            vy: Math.sin(angle) * speed,
            hovered: false, dragging: false, done: isDone
        };
    },

    _startBubbleAnimation() {
        const animate = () => {
            for (const q of Object.keys(this._quadBubbles)) {
                const container = document.getElementById(`quad-tasks-${q}`);
                if (!container) continue;
                const cw = container.clientWidth || 300;
                const ch = container.clientHeight || 200;

                for (const b of this._quadBubbles[q]) {
                    if (b.hovered || b.dragging || b.done) continue;

                    b.x += b.vx;
                    b.y += b.vy;

                    // 边界反弹
                    if (b.x <= 0) { b.x = 0; b.vx = Math.abs(b.vx); }
                    if (b.y <= 0) { b.y = 0; b.vy = Math.abs(b.vy); }
                    if (b.x + b.size >= cw) { b.x = cw - b.size; b.vx = -Math.abs(b.vx); }
                    if (b.y + b.size >= ch) { b.y = ch - b.size; b.vy = -Math.abs(b.vy); }

                    b.el.style.left = `${b.x}px`;
                    b.el.style.top = `${b.y}px`;
                }
            }
            this._quadAnimFrame = requestAnimationFrame(animate);
        };
        this._quadAnimFrame = requestAnimationFrame(animate);
    },

    _bindQuadDragEvents() {
        // Bubble hover: stop movement
        document.querySelectorAll('.quad-bubble').forEach(el => {
            const taskId = el.dataset.taskId;
            const qKey = el.dataset.quadrant;
            const bubbleData = (this._quadBubbles[qKey] || []).find(b => String(b.task.id) === taskId);

            el.addEventListener('mouseenter', () => {
                if (bubbleData) bubbleData.hovered = true;
            });
            el.addEventListener('mouseleave', () => {
                if (bubbleData) bubbleData.hovered = false;
            });

            // Drag start
            el.addEventListener('dragstart', (e) => {
                e.dataTransfer.setData('text/plain', taskId);
                e.dataTransfer.effectAllowed = 'move';
                el.classList.add('dragging');
                if (bubbleData) bubbleData.dragging = true;
            });
            el.addEventListener('dragend', () => {
                el.classList.remove('dragging');
                if (bubbleData) bubbleData.dragging = false;
                document.querySelectorAll('.quadrant-cell').forEach(c => c.classList.remove('drag-over'));
            });
        });

        // 象限 drop zone
        document.querySelectorAll('.quadrant-cell').forEach(zone => {
            zone.addEventListener('dragover', (e) => {
                e.preventDefault();
                e.dataTransfer.dropEffect = 'move';
                zone.classList.add('drag-over');
            });
            zone.addEventListener('dragleave', () => {
                zone.classList.remove('drag-over');
            });
            zone.addEventListener('drop', async (e) => {
                e.preventDefault();
                zone.classList.remove('drag-over');
                const taskId = e.dataTransfer.getData('text/plain');
                const newQuadrant = parseInt(zone.dataset.quadrant);
                if (!taskId || !newQuadrant) return;

                // 从 bubble data 查找原象限
                let originalQuadrant = null;
                for (const q of Object.keys(this._quadBubbles)) {
                    if ((this._quadBubbles[q] || []).find(b => String(b.task.id) === taskId)) {
                        originalQuadrant = parseInt(q);
                        break;
                    }
                }
                if (originalQuadrant === newQuadrant) return;

                try {
                    await api.updateTask(taskId, { quadrant: newQuadrant });
                    toast.success(`已移至「${QUADRANT_LABELS[newQuadrant]}」`);
                    await this.refresh();
                } catch (err) {
                    toast.error(err.message);
                }
            });
        });
    },

    // ── 分类管理弹窗 ───────────────────────────────────────────────

    openCategoryModal() {
        const overlay = document.createElement('div');
        overlay.className = 'modal-overlay';

        const renderList = () => {
            const listHtml = this.categories.map(c => `
                <div class="cat-item" data-id="${c.id}">
                    <span class="cat-dot" style="background:${c.color}"></span>
                    <span class="cat-name">${esc(c.name)}</span>
                    <div class="cat-item-actions">
                        <button class="btn btn-icon btn-edit-cat" data-id="${c.id}" title="编辑">✏️</button>
                        <button class="btn btn-icon btn-del-cat" data-id="${c.id}" title="删除">🗑️</button>
                    </div>
                </div>
            `).join('');

            const colorPicker = PRESET_COLORS.map(c =>
                `<div class="color-option" data-color="${c}" style="background:${c}" title="${c}"></div>`
            ).join('');

            return `
            <div class="modal-card cat-modal-card">
                <div class="modal-title">📁 分类管理</div>
                <div class="cat-list">${listHtml || '<div style="color:var(--text-muted);text-align:center;padding:16px">暂无分类</div>'}</div>
                <hr style="border:none;border-top:1px solid var(--border);margin:16px 0">
                <div class="cat-add-section">
                    <div class="form-group">
                        <label>新增分类</label>
                        <input id="cat-new-name" placeholder="输入分类名称（1~20字符）" maxlength="20">
                    </div>
                    <div class="form-group">
                        <label>选择颜色</label>
                        <div class="color-picker" id="cat-color-picker">${colorPicker}</div>
                    </div>
                    <button class="btn btn-primary" id="btn-add-cat" style="margin-bottom:12px">➕ 添加分类</button>
                </div>
                <button class="btn btn-secondary btn-close-modal" style="width:100%">关闭</button>
            </div>`;
        };

        const bindModalEvents = () => {
            let selectedColor = PRESET_COLORS[0];

            // 颜色选择
            overlay.querySelectorAll('.color-option').forEach(el => {
                if (el.dataset.color === selectedColor) el.classList.add('selected');
                el.addEventListener('click', () => {
                    overlay.querySelectorAll('.color-option').forEach(o => o.classList.remove('selected'));
                    el.classList.add('selected');
                    selectedColor = el.dataset.color;
                });
            });

            // 添加分类
            overlay.querySelector('#btn-add-cat')?.addEventListener('click', async () => {
                const name = document.getElementById('cat-new-name')?.value.trim();
                if (!name) return toast.error('请输入分类名称');
                try {
                    await api.addCategory({ name, color: selectedColor });
                    toast.success(`分类「${name}」已创建`);
                    await this.loadCategories();
                    overlay.querySelector('.modal-card').outerHTML = renderList().trim();
                    // 需要重新查询 modal-card
                    const newCard = overlay.querySelector('.modal-card');
                    if (newCard) {
                        // 重新绑定关闭
                        overlay.querySelector('.btn-close-modal')?.addEventListener('click', () => overlay.remove());
                        bindModalEvents();
                    }
                } catch (err) { toast.error(err.message); }
            });

            // 删除分类
            overlay.querySelectorAll('.btn-del-cat').forEach(btn => {
                btn.addEventListener('click', async () => {
                    const id = btn.dataset.id;
                    const cat = this.categories.find(c => c.id === parseInt(id));
                    if (!confirm(`确定删除分类「${cat?.name || ''}」？`)) return;
                    try {
                        await api.deleteCategory(id);
                        toast.success('分类已删除');
                        await this.loadCategories();
                        overlay.querySelector('.modal-card').outerHTML = renderList().trim();
                        overlay.querySelector('.btn-close-modal')?.addEventListener('click', () => overlay.remove());
                        bindModalEvents();
                    } catch (err) { toast.error(err.message); }
                });
            });

            // 编辑分类
            overlay.querySelectorAll('.btn-edit-cat').forEach(btn => {
                btn.addEventListener('click', () => {
                    const id = parseInt(btn.dataset.id);
                    const cat = this.categories.find(c => c.id === id);
                    if (!cat) return;
                    const item = btn.closest('.cat-item');
                    if (!item || item.querySelector('.cat-edit-form')) return;

                    const editColorPicker = PRESET_COLORS.map(c =>
                        `<div class="color-option${c === cat.color ? ' selected' : ''}" data-color="${c}" style="background:${c}"></div>`
                    ).join('');

                    const editForm = document.createElement('div');
                    editForm.className = 'cat-edit-form';
                    editForm.innerHTML = `
                        <input class="cat-edit-input" value="${esc(cat.name)}" maxlength="20">
                        <div class="color-picker cat-edit-colors">${editColorPicker}</div>
                        <div class="edit-actions" style="margin-top:8px">
                            <button class="btn btn-secondary btn-sm btn-cancel-edit-cat">取消</button>
                            <button class="btn btn-primary btn-sm btn-save-edit-cat" style="width:auto">保存</button>
                        </div>
                    `;
                    item.appendChild(editForm);

                    let editColor = cat.color;
                    editForm.querySelectorAll('.color-option').forEach(el => {
                        el.addEventListener('click', () => {
                            editForm.querySelectorAll('.color-option').forEach(o => o.classList.remove('selected'));
                            el.classList.add('selected');
                            editColor = el.dataset.color;
                        });
                    });

                    editForm.querySelector('.btn-cancel-edit-cat').addEventListener('click', () => editForm.remove());
                    editForm.querySelector('.btn-save-edit-cat').addEventListener('click', async () => {
                        const newName = editForm.querySelector('.cat-edit-input').value.trim();
                        if (!newName) return toast.error('名称不能为空');
                        try {
                            await api.updateCategory(id, { name: newName, color: editColor });
                            toast.success('分类已更新');
                            await this.loadCategories();
                            overlay.querySelector('.modal-card').outerHTML = renderList().trim();
                            overlay.querySelector('.btn-close-modal')?.addEventListener('click', () => overlay.remove());
                            bindModalEvents();
                        } catch (err) { toast.error(err.message); }
                    });
                });
            });
        };

        overlay.innerHTML = renderList();
        document.body.appendChild(overlay);

        overlay.addEventListener('click', (e) => { if (e.target === overlay) overlay.remove(); });
        overlay.querySelector('.btn-close-modal').addEventListener('click', () => overlay.remove());
        bindModalEvents();
    },

    // ── 个人设置 ─────────────────────────────────────────────────

    openProfileModal() {
        const user = api.getUser();
        if (!user) return;

        const overlay = document.createElement('div');
        overlay.className = 'modal-overlay';
        overlay.innerHTML = `
        <div class="modal-card">
            <div class="modal-title">👤 个人设置</div>
            <form id="profile-form">
                <div class="form-group"><label>昵称</label><input id="pf-nickname" value="${esc(user.nickname || '')}"></div>
                <div class="form-group"><label>邮箱</label><input id="pf-email" value="${esc(user.email || '')}"></div>
                <button type="submit" class="btn btn-primary" style="margin-bottom:16px">保存资料</button>
            </form>
            <hr style="border:none;border-top:1px solid var(--border);margin:16px 0">
            <form id="pwd-form">
                <div class="form-group"><label>原密码</label><input type="password" id="pf-old-pwd"></div>
                <div class="form-group"><label>新密码</label><input type="password" id="pf-new-pwd" placeholder="至少 6 位"></div>
                <div class="form-group"><label>确认新密码</label><input type="password" id="pf-new-pwd2"></div>
                <button type="submit" class="btn btn-secondary" style="width:100%;margin-bottom:12px">修改密码</button>
            </form>
            <button class="btn btn-secondary btn-close-modal" style="width:100%">关闭</button>
        </div>`;

        document.body.appendChild(overlay);
        overlay.addEventListener('click', (e) => { if (e.target === overlay) overlay.remove(); });
        overlay.querySelector('.btn-close-modal').addEventListener('click', () => overlay.remove());

        overlay.querySelector('#profile-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            try {
                await api.updateProfile({
                    nickname: document.getElementById('pf-nickname').value.trim(),
                    email: document.getElementById('pf-email').value.trim(),
                });
                const u = api.getUser();
                u.nickname = document.getElementById('pf-nickname').value.trim();
                u.email = document.getElementById('pf-email').value.trim();
                api.setUser(u);
                toast.success('资料已更新');
                this.loadUserInfo();
                overlay.remove();
            } catch (err) { toast.error(err.message); }
        });

        overlay.querySelector('#pwd-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            const np = document.getElementById('pf-new-pwd').value;
            const np2 = document.getElementById('pf-new-pwd2').value;
            if (np !== np2) return toast.error('两次密码不一致');
            try {
                await api.changePassword({
                    old_password: document.getElementById('pf-old-pwd').value,
                    new_password: np,
                    new_password2: np2,
                });
                toast.success('密码修改成功');
            } catch (err) { toast.error(err.message); }
        });
    },


    // ── 桌面弹窗（今日任务面板） ───────────────────────────────────

    _popupWindow: null,
    _broadcastChannel: null,

    /** 初始化 BroadcastChannel，监听弹窗发来的任务状态变更 */
    _initBroadcastChannel() {
        try {
            this._broadcastChannel = new BroadcastChannel('zhugecai_sync');
            this._broadcastChannel.onmessage = (e) => {
                if (e.data && e.data.type === 'task_updated') {
                    // 弹窗中完成了任务，主页面同步刷新
                    console.log('收到弹窗任务更新通知, taskId:', e.data.taskId);
                    this.refresh();
                }
            };
        } catch (err) {
            console.warn('BroadcastChannel 不可用:', err);
        }
    },

    /** 通知弹窗刷新数据（主页面操作后调用） */
    _notifyPopup() {
        if (this._broadcastChannel) {
            try {
                this._broadcastChannel.postMessage({ type: 'task_updated' });
            } catch (e) { /* 静默 */ }
        }
    },

    /**
     * 打开桌面弹窗（独立 popup 小窗）
     * - 不重复打开多个实例（closed 检测 + 聚焦复用）
     * - 定位到屏幕右下角
     * - 被浏览器拦截时给出明确提示
     */
    openDesktopPopup() {
        // 检查是否已有该弹窗且未关闭
        if (this._popupWindow && !this._popupWindow.closed) {
            // 复用已有弹窗：聚焦并通知刷新
            this._popupWindow.focus();
            this._notifyPopup();
            toast.info('今日任务弹窗已在运行中，已聚焦');
            return;
        }

        const token = api.getToken();
        if (!token) {
            toast.error('未登录，无法打开弹窗');
            return;
        }

        // 弹窗尺寸
        const popupWidth = 380;
        const popupHeight = 560;

        // 尝试定位到右下角
        const screenW = window.screen.availWidth || screen.width;
        const screenH = window.screen.availHeight || screen.height;
        const left = Math.max(0, screenW - popupWidth - 20);
        const top = Math.max(0, screenH - popupHeight - 60);

        const features = [
            `width=${popupWidth}`,
            `height=${popupHeight}`,
            `left=${left}`,
            `top=${top}`,
            'scrollbars=yes',
            'resizable=yes',
            'status=no',
            'menubar=no',
            'toolbar=no',
            'location=no',
        ].join(',');

        const popupUrl = `pages/popup.html?token=${encodeURIComponent(token)}`;

        try {
            this._popupWindow = window.open(popupUrl, 'zhugecai_today_popup', features);

            if (!this._popupWindow || this._popupWindow.closed || typeof this._popupWindow.closed === 'undefined') {
                // 弹窗被浏览器拦截
                toast.warning('⚠️ 弹窗被浏览器拦截！请允许本站点的弹窗权限，然后重试。');
                return;
            }

            // 保存启用状态到 localStorage
            localStorage.setItem('zhugecai_popup_enabled', 'true');
            toast.success('📌 今日任务弹窗已开启');

        } catch (err) {
            console.error('打开弹窗失败:', err);
            toast.error('打开弹窗失败: ' + err.message);
        }
    },


    // ── 番茄钟工作法 ─────────────────────────────────────────────

    /** 绑定番茄钟主面板（非弹窗）事件 */
    _bindPomodoroPanelEvents() {
        // 主面板 模式切换（选择器统一为 .pomodoro-preset）
        document.querySelectorAll('.pomodoro-preset').forEach(btn => {
            btn.addEventListener('click', () => {
                if (this.pomodoroState && this.pomodoroState.running) return;
                document.querySelectorAll('.pomodoro-preset').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                const mode = btn.dataset.mode || 'focus';
                const mins = parseInt(btn.dataset.minutes);
                if (mode === 'focus') {
                    if (!this.pomodoroState) {
                        this.pomodoroState = { taskId: null, stage: 'focus', focusMinutes: mins, totalSeconds: mins * 60, remainingSeconds: mins * 60, running: false };
                    } else {
                        this.pomodoroState.stage = 'focus';
                        this.pomodoroState.focusMinutes = mins;
                        this.pomodoroState.totalSeconds = mins * 60;
                        this.pomodoroState.remainingSeconds = mins * 60;
                    }
                } else {
                    this.pomodoroState = {
                        ...(this.pomodoroState || {}),
                        stage: mode === 'short-break' ? 'break' : 'long-break',
                        totalSeconds: mins * 60,
                        remainingSeconds: mins * 60,
                        running: false,
                    };
                }
                if (this.pomodoroState) {
                    this._savePomodoroState();
                    this._updatePomodoroDisplay();
                    this._updateModalDisplay();
                }
            });
        });

        // 任务选择
        document.getElementById('pomodoro-task-select')?.addEventListener('change', (e) => {
            if (this.pomodoroState) {
                const taskId = parseInt(e.target.value);
                this.pomodoroState.taskId = taskId || null;
                this._savePomodoroState();
            }
        });

        // 开始专注（面板按钮）
        document.getElementById('pomodoro-start-btn')?.addEventListener('click', () => {
            if (this.pomodoroState && !this.pomodoroState.running) {
                this._startPomodoroTimer();
                return;
            }
            const sel = document.getElementById('pomodoro-task-select');
            const taskId = sel ? parseInt(sel.value) : null;
            const activeBtn = document.querySelector('.pomodoro-preset.active');
            const mins = activeBtn ? parseInt(activeBtn.dataset.minutes) : 25;
            const mode = activeBtn ? (activeBtn.dataset.mode || 'focus') : 'focus';

            this.pomodoroState = {
                taskId: taskId || null,
                stage: mode === 'focus' ? 'focus' : 'break',
                focusMinutes: mins,
                totalSeconds: mins * 60,
                remainingSeconds: mins * 60,
                running: false
            };
            this._startPomodoroTimer();
        });

        // 暂停（面板按钮）
        document.getElementById('pomodoro-pause-btn')?.addEventListener('click', () => {
            this._pausePomodoroTimer();
        });

        // 重置（面板按钮）
        document.getElementById('pomodoro-reset-btn')?.addEventListener('click', () => {
            if (this.pomodoroState && this.pomodoroState.running) {
                if (!confirm('番茄钟正在运行中，确定要重置吗？')) return;
            }
            this._resetPomodoro();
            toast.info('番茄钟已重置');
        });

        this._bindPomodoroModalEvents();
    },

    /** 从 localStorage 恢复番茄钟状态 */
    _loadPomodoroState() {
        const saved = localStorage.getItem('pomodoroState');
        if (saved) {
            try {
                this.pomodoroState = JSON.parse(saved);
                if (this.pomodoroState.running) {
                    if (this.pomodoroState.remainingSeconds > 0) {
                        this._startPomodoroTimer();
                    } else {
                        this._onPomodoroComplete();
                    }
                } else {
                    this._updatePomodoroDisplay();
                }
            } catch (e) {
                this.pomodoroState = null;
            }
        }
    },

    /** 保存番茄钟状态到 localStorage */
    _savePomodoroState() {
        if (this.pomodoroState) {
            localStorage.setItem('pomodoroState', JSON.stringify(this.pomodoroState));
        } else {
            localStorage.removeItem('pomodoroState');
        }
    },

    /** 同步更新面板 UI */
    _updatePomodoroDisplay() {
        const state = this.pomodoroState;
        const ring = document.getElementById('pomodoro-ring');
        const timeDisplay = document.getElementById('pomodoro-time');
        const stageDisplay = document.getElementById('pomodoro-stage');
        const stateDesc = document.getElementById('pomodoro-state-desc');
        const startBtn = document.getElementById('pomodoro-start-btn');
        const pauseBtn = document.getElementById('pomodoro-pause-btn');

        if (!state) return;

        const total = state.totalSeconds || 1;
        const remaining = state.remainingSeconds || 0;
        const progress = 1 - (remaining / total);

        if (ring) {
            ring.style.setProperty('--pomodoro-progress', progress);
            ring.style.setProperty('--pomodoro-accent', state.stage === 'focus' ? '#f97316' : '#10b981');
        }

        if (timeDisplay) {
            const mins = Math.floor(remaining / 60);
            const secs = remaining % 60;
            timeDisplay.textContent = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
        }

        if (stageDisplay) {
            stageDisplay.textContent = state.stage === 'focus' ? '专注模式' : '休息模式';
            stageDisplay.style.color = state.stage === 'focus' ? '#ea580c' : '#059669';
        }

        if (stateDesc) {
            stateDesc.textContent = state.running
                ? (state.stage === 'focus' ? '保持专注，远离干扰…' : '休息中，放松一下…')
                : '已暂停，点击继续';
        }

        if (startBtn) startBtn.style.display = state.running ? 'none' : '';
        if (pauseBtn) pauseBtn.style.display = state.running ? '' : 'none';
        
        // Update modal display too if open
        if (typeof this._updateModalDisplay === 'function') {
            this._updateModalDisplay();
        }
    },

    /** 填充面板任务选择器 */
    _renderPomodoroTaskOptions() {
        const sel = document.getElementById('pomodoro-task-select');
        if (!sel) return;
        const tasks = (this._taskSnapshot || []).filter(t => t.status !== '已完成');
        let html = '<option value="">— 不选择任务（自由专注） —</option>';
        for (const t of tasks) html += `<option value="${t.id}">${esc(t.title)}</option>`;
        sel.innerHTML = html;
        if (this.pomodoroState && this.pomodoroState.taskId) {
            sel.value = String(this.pomodoroState.taskId);
        }
    },

    /** 开始或恢复定时器 */
    _startPomodoroTimer() {
        if (this._pomodoroTicker) clearInterval(this._pomodoroTicker);
        const state = this.pomodoroState;
        if (!state) return;
        state.running = true;
        this._savePomodoroState();
        this._updatePomodoroDisplay();

        if (typeof this._openFocusModal === 'function') {
            this._openFocusModal();
        }

        this._pomodoroTicker = setInterval(() => {
            if (!this.pomodoroState || !this.pomodoroState.running) {
                clearInterval(this._pomodoroTicker);
                this._pomodoroTicker = null;
                return;
            }
            this.pomodoroState.remainingSeconds -= 1;
            if (this.pomodoroState.remainingSeconds <= 0) {
                this.pomodoroState.remainingSeconds = 0;
                clearInterval(this._pomodoroTicker);
                this._pomodoroTicker = null;
                this._onPomodoroComplete();
                return;
            }
            this._updatePomodoroDisplay();
        }, 1000);
    },

    /** 暂停定时器 */
    _pausePomodoroTimer() {
        if (this._pomodoroTicker) {
            clearInterval(this._pomodoroTicker);
            this._pomodoroTicker = null;
        }
        if (this.pomodoroState) {
            this.pomodoroState.running = false;
            this._savePomodoroState();
            this._updatePomodoroDisplay();
            if (typeof this._updateModalDisplay === 'function') {
                this._updateModalDisplay();
            }
        }
    },

    /** 取消/重置番茄钟 */
    _resetPomodoro() {
        if (this._pomodoroTicker) {
            clearInterval(this._pomodoroTicker);
            this._pomodoroTicker = null;
        }
        const activeBtn = document.querySelector('.pomodoro-preset.active');
        const mins = activeBtn ? parseInt(activeBtn.dataset.minutes) : 25;
        this.pomodoroState = {
            ...(this.pomodoroState || {}),
            totalSeconds: mins * 60,
            remainingSeconds: mins * 60,
            running: false,
        };
        this._savePomodoroState();
        this._updatePomodoroDisplay();
        if (typeof this._closeFocusModal === 'function') {
            this._closeFocusModal();
        }
    },

    /** 番茄/休息倒计时结束 */
    async _onPomodoroComplete() {
        const state = this.pomodoroState;
        if (!state) return;

        state.running = false;
        this._updatePomodoroDisplay();

        if (window.Notification && Notification.permission === 'granted') {
            new Notification(state.stage === 'focus' ? '🍅 专注完成！' : '☕ 休息结束！', {
                body: state.stage === 'focus' ? '干得漂亮，现在休息一下吧。' : '准备好开始下一个番茄钟了吗？'
            });
        }

        if (state.stage === 'focus') {
            toast.success(`🎉 完成了一个 ${state.focusMinutes} 分钟的番茄钟！`);
            try {
                if (state.taskId) {
                    await api.completePomodoro(state.taskId, {
                        actual_minutes: state.focusMinutes
                    });
                }
                await this.refresh();
            } catch (err) {
                console.error("记录番茄钟失败:", err);
                toast.error("未能记录番茄钟，但计时已完成");
            }
        } else {
            toast.info('休息时间到，准备投入工作！');
        }

        if (typeof this._closeFocusModal === 'function') {
            this._closeFocusModal();
        }
    },


    _bindPomodoroModalEvents() {
        // ── 弹窗内按钮 ──────────────────────────────────────

        // 弹窗 模式切换 tabs
        document.querySelectorAll('.pfm-mode-tab').forEach(tab => {
            tab.addEventListener('click', () => {
                // 运行中不允许切模式
                if (this.pomodoroState && this.pomodoroState.running) return;
                document.querySelectorAll('.pfm-mode-tab').forEach(t => t.classList.remove('active'));
                tab.classList.add('active');
                const mode = tab.dataset.mode;
                const mins = parseInt(tab.dataset.minutes);
                if (mode === 'focus') {
                    if (this.pomodoroState) {
                        this.pomodoroState.stage = 'focus';
                        this.pomodoroState.focusMinutes = mins;
                        this.pomodoroState.totalSeconds = mins * 60;
                        this.pomodoroState.remainingSeconds = mins * 60;
                    }
                } else {
                    this.pomodoroState = {
                        ...(this.pomodoroState || {}),
                        stage: mode === 'short-break' ? 'break' : 'long-break',
                        totalSeconds: mins * 60,
                        remainingSeconds: mins * 60,
                        running: false,
                    };
                }
                if (this.pomodoroState) {
                    this._savePomodoroState();
                    this._updatePomodoroDisplay();
                    this._updateModalDisplay();
                }
            });
        });

        // 弹窗 开始/继续
        document.getElementById('pfm-start-btn')?.addEventListener('click', () => {
            if (this.pomodoroState && !this.pomodoroState.running) {
                this._startPomodoroTimer();
                return;
            }
            // 新建番茄
            const pfmTaskSel = document.getElementById('pfm-task-select');
            const taskId = pfmTaskSel ? parseInt(pfmTaskSel.value) : null;
            const activeTab = document.querySelector('.pfm-mode-tab.active');
            const mode = activeTab ? activeTab.dataset.mode : 'focus';
            let mins;
            if (mode === 'focus') {
                const activeFocusPreset = document.querySelector('.pfm-focus-preset.active');
                mins = activeFocusPreset ? parseInt(activeFocusPreset.dataset.minutes) : 25;
            } else {
                mins = activeTab ? parseInt(activeTab.dataset.minutes) : 25;
            }
            this.pomodoroState = {
                taskId: taskId || null,
                stage: mode === 'focus' ? 'focus' : 'break',
                focusMinutes: mins,
                totalSeconds: mins * 60,
                remainingSeconds: mins * 60,
                running: false,
            };
            this._startPomodoroTimer();
        });

        // 弹窗暂停
        document.getElementById('pfm-pause-btn')?.addEventListener('click', () => {
            this._pausePomodoroTimer();
        });

        // 弹窗重置
        document.getElementById('pfm-reset-btn')?.addEventListener('click', () => {
            if (this.pomodoroState && this.pomodoroState.running) {
                this._pausePomodoroTimer();
            }
            if (this._pomodoroTicker) {
                clearInterval(this._pomodoroTicker);
                this._pomodoroTicker = null;
            }
            const activeTab = document.querySelector('.pfm-mode-tab.active');
            const mode = activeTab ? activeTab.dataset.mode : 'focus';
            let mins;
            if (mode === 'focus') {
                const activeFocusPreset = document.querySelector('.pfm-focus-preset.active');
                mins = activeFocusPreset ? parseInt(activeFocusPreset.dataset.minutes) : 25;
            } else {
                mins = activeTab ? parseInt(activeTab.dataset.minutes) : 25;
            }
            this.pomodoroState = {
                ...(this.pomodoroState || {}),
                totalSeconds: mins * 60,
                remainingSeconds: mins * 60,
                running: false,
            };
            this._savePomodoroState();
            this._updatePomodoroDisplay();
            this._updateModalDisplay();
        });

        // 弹窗 任务选择变更
        document.getElementById('pfm-task-select')?.addEventListener('change', (e) => {
            const taskId = parseInt(e.target.value);
            if (this.pomodoroState) {
                this.pomodoroState.taskId = taskId || null;
                this._savePomodoroState();
            }
            const panelSel = document.getElementById('pomodoro-task-select');
            if (panelSel) panelSel.value = e.target.value;
            this._updateModalDisplay();
        });

        // 第一步：点击「放弃本次专注」
        document.getElementById('pfm-cancel-btn')?.addEventListener('click', () => {
            document.getElementById('pfm-cancel-step1').style.display = 'none';
            document.getElementById('pfm-cancel-step2').style.display = '';
            if (this.pomodoroState && this.pomodoroState.running) {
                this._pausePomodoroTimer();
            }
        });

        // 第二步：确定放弃
        document.getElementById('pfm-confirm-yes')?.addEventListener('click', () => {
            this._resetPomodoro();
            toast.warning('已放弃本次番茄，计时未被记录');
        });

        // 第二步：继续专注
        document.getElementById('pfm-confirm-no')?.addEventListener('click', () => {
            document.getElementById('pfm-cancel-step2').style.display = 'none';
            document.getElementById('pfm-cancel-step1').style.display = '';
            this._startPomodoroTimer();
        });

        // 弹窗内专注时长预设按钮
        document.querySelectorAll('.pfm-focus-preset').forEach(btn => {
            btn.addEventListener('click', () => {
                if (this.pomodoroState && this.pomodoroState.running) return;
                document.querySelectorAll('.pfm-focus-preset').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                const mins = parseInt(btn.dataset.minutes);
                if (!this.pomodoroState) {
                    this.pomodoroState = { taskId: null, stage: 'focus', focusMinutes: mins, totalSeconds: mins * 60, remainingSeconds: mins * 60, running: false };
                } else {
                    this.pomodoroState.focusMinutes = mins;
                    this.pomodoroState.totalSeconds = mins * 60;
                    this.pomodoroState.remainingSeconds = mins * 60;
                }
                // 同步主面板的活跃按钮
                document.querySelectorAll('.pomodoro-preset').forEach(b => {
                    b.classList.toggle('active', b.dataset.mode === 'focus' && parseInt(b.dataset.minutes) === mins);
                });
                // 同步弹窗模式tab的分钟数
                const focusTab = document.querySelector('.pfm-mode-tab[data-mode="focus"]');
                if (focusTab) focusTab.dataset.minutes = mins;
                this._savePomodoroState();
                this._updatePomodoroDisplay();
                this._updateModalDisplay();
            });
        });

        // 弹窗模式tab切换时，控制专注时长预设的显示/隐藏
        document.querySelectorAll('.pfm-mode-tab').forEach(tab => {
            tab.addEventListener('click', () => {
                const presetsDiv = document.getElementById('pfm-focus-presets');
                if (presetsDiv) {
                    presetsDiv.style.display = tab.dataset.mode === 'focus' ? '' : 'none';
                }
            });
        });

        // 历史筛选
        document.getElementById('pfm-history-period')?.addEventListener('change', () => this._loadModalHistory());
        document.getElementById('pfm-history-task')?.addEventListener('change', () => this._loadModalHistory());
    },

    /** 打开专注弹窗（锁定页面） */
    _openFocusModal() {
        const modal = document.getElementById('pomodoro-focus-modal');
        if (!modal) return;
        const step1 = document.getElementById('pfm-cancel-step1');
        const step2 = document.getElementById('pfm-cancel-step2');
        if (step1) step1.style.display = '';
        if (step2) step2.style.display = 'none';
        modal.classList.remove('pfm-exiting');
        modal.style.display = 'flex';
        document.body.style.overflow = 'hidden';
        this._renderModalTaskOptions();
        this._updateModalDisplay();
        this._loadModalStats();
        this._loadModalHistory();
    },

    /** 关闭专注弹窗（带退出动画） */
    _closeFocusModal() {
        const modal = document.getElementById('pomodoro-focus-modal');
        if (!modal || modal.style.display === 'none') return;
        modal.classList.add('pfm-exiting');
        setTimeout(() => {
            modal.style.display = 'none';
            modal.classList.remove('pfm-exiting');
            document.body.style.overflow = '';
        }, 280);
    },

    /** 填充弹窗内任务下拉 */
    _renderModalTaskOptions() {
        const sel = document.getElementById('pfm-task-select');
        const historySel = document.getElementById('pfm-history-task');
        if (!sel) return;
        const tasks = (this._taskSnapshot || []).filter(t => t.status !== '已完成');
        let html = '<option value="">— 不选择任务（自由专注） —</option>';
        let historyHtml = '<option value="">全部任务</option>';
        for (const t of tasks) {
            const label = `${t.title}`;
            html += `<option value="${t.id}">${label}</option>`;
            historyHtml += `<option value="${t.id}">${label}</option>`;
        }
        sel.innerHTML = html;
        if (historySel) historySel.innerHTML = historyHtml;
        if (this.pomodoroState && this.pomodoroState.taskId) {
            sel.value = String(this.pomodoroState.taskId);
        }
    },

    /** 更新弹窗内所有显示元素 */
    _updateModalDisplay() {
        const modal = document.getElementById('pomodoro-focus-modal');
        if (!modal || modal.style.display === 'none') return;

        const state = this.pomodoroState;
        const pfmTime       = document.getElementById('pfm-time');
        const pfmStatusText = document.getElementById('pfm-status-text');
        const pfmStartBtn   = document.getElementById('pfm-start-btn');
        const pfmPauseBtn   = document.getElementById('pfm-pause-btn');
        const pfmFocusingHint = document.getElementById('pfm-focusing-hint');
        const pfmFocusingText = document.getElementById('pfm-focusing-text');

        if (!state) {
            if (pfmTime) pfmTime.textContent = '25:00';
            if (pfmStatusText) pfmStatusText.textContent = '专注待机';
            if (pfmStartBtn) pfmStartBtn.style.display = '';
            if (pfmPauseBtn) pfmPauseBtn.style.display = 'none';
            if (pfmFocusingHint) pfmFocusingHint.style.display = 'none';
            return;
        }

        const remaining = state.remainingSeconds || 0;
        const mins = Math.floor(remaining / 60);
        const secs = remaining % 60;

        if (pfmTime) {
            pfmTime.textContent = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
        }

        if (pfmStatusText) {
            if (state.running) {
                const isFocus = state.stage === 'focus';
                pfmStatusText.textContent = isFocus ? '专注中…' : '休息中…';
            } else if (state.remainingSeconds < state.totalSeconds) {
                pfmStatusText.textContent = '已暂停';
            } else {
                pfmStatusText.textContent = '就绪';
            }
        }

        if (pfmStartBtn) {
            pfmStartBtn.textContent = state.running ? '开始' : (state.remainingSeconds < state.totalSeconds ? '继续' : '开始');
            pfmStartBtn.style.display = state.running ? 'none' : '';
        }
        if (pfmPauseBtn) {
            pfmPauseBtn.style.display = state.running ? '' : 'none';
        }

        if (pfmFocusingHint && pfmFocusingText) {
            if (state.running) {
                pfmFocusingHint.style.display = 'flex';
                const task = state.taskId
                    ? (this._taskSnapshot || []).find(t => t.id === state.taskId)
                    : null;
                pfmFocusingText.textContent = task ? `正在专注: ${task.title}` : '正在专注';
            } else {
                pfmFocusingHint.style.display = 'none';
            }
        }
    },

    /** 加载弹窗内统计数据 */
    async _loadModalStats() {
        try {
            const summary = await api.getPomodoroSummary();
            const el = (id) => document.getElementById(id);
            if (el('pfm-today-count')) el('pfm-today-count').textContent = summary.today_completed || 0;
            if (el('pfm-today-mins'))  el('pfm-today-mins').textContent = summary.today_focus_minutes || 0;
            if (el('pfm-total-count')) el('pfm-total-count').textContent = summary.total_completed || 0;
            if (el('pfm-week-count'))  el('pfm-week-count').textContent = summary.week_completed || 0;
        } catch (e) {
            console.error('加载弹窗统计失败:', e);
        }
    },

    /** 加载弹窗内历史记录 */
    async _loadModalHistory() {
        try {
            const period = document.getElementById('pfm-history-period')?.value || '';
            const taskId = document.getElementById('pfm-history-task')?.value || '';
            const params = {};
            if (period) params.period = period;
            if (taskId) params.task_id = taskId;
            const records = await api.getPomodoroHistory(params);
            const listEl = document.getElementById('pfm-history-list');
            if (!listEl) return;
            if (!records || records.length === 0) {
                listEl.innerHTML = '<div class="pfm-history-empty">暂无历史记录</div>';
                return;
            }
            listEl.innerHTML = records.map(r => `
                <div class="pfm-history-item">
                    <span class="pfm-history-task" title="${r.task_title || '自由专注'}">${r.task_title || '自由专注'}</span>
                    <span class="pfm-history-mins">🍅 ${r.actual_minutes}分钟</span>
                    <span class="pfm-history-date">${r.created_at || ''}</span>
                </div>
            `).join('');
        } catch (e) {
            console.error('加载番茄历史失败:', e);
        }
    },

    // ── 周报功能 ─────────────────────────────────────────────────

    _wrOffset: 0,
    _wrBound: false,

    _bindWeeklyReportEvents() {
        if (this._wrBound) return;
        this._wrBound = true;

        document.getElementById('wr-prev-btn')?.addEventListener('click', () => {
            this._wrOffset--;
            this.loadWeeklyReport();
        });
        document.getElementById('wr-next-btn')?.addEventListener('click', () => {
            this._wrOffset++;
            this.loadWeeklyReport();
        });
        document.getElementById('wr-this-week-btn')?.addEventListener('click', () => {
            this._wrOffset = 0;
            this.loadWeeklyReport();
        });

        // AI 点评按钮
        document.getElementById('wr-ai-generate-btn')?.addEventListener('click', () => {
            this._loadAiReview(false);
        });
        document.getElementById('wr-ai-refresh-btn')?.addEventListener('click', () => {
            this._loadAiReview(true);
        });
    },

    async loadWeeklyReport() {
        this._bindWeeklyReportEvents();
        try {
            const data = await api.getWeeklyReport(this._wrOffset);
            this._renderWeeklyReport(data);
        } catch (err) {
            console.error('加载周报失败:', err);
            toast.error('加载周报失败: ' + err.message);
        }
    },

    _renderWeeklyReport(data) {
        // 周标签
        const labelEl = document.getElementById('wr-week-label');
        if (labelEl) labelEl.textContent = data.week_label;

        const s = data.summary;
        const c = data.comparison;
        const isEmpty = s.tasks_created === 0 && s.pomodoro_count === 0;

        // 空状态
        const emptyEl = document.getElementById('wr-empty');
        const cardsEl = document.getElementById('wr-summary-cards');
        const chartsRow = document.querySelector('.wr-charts-row');
        const hlRow = document.getElementById('wr-highlights');

        if (isEmpty) {
            if (emptyEl) emptyEl.style.display = 'block';
            if (cardsEl) cardsEl.style.display = 'none';
            if (chartsRow) chartsRow.style.display = 'none';
            if (hlRow) hlRow.style.display = 'none';
            return;
        }

        if (emptyEl) emptyEl.style.display = 'none';
        if (cardsEl) cardsEl.style.display = '';
        if (chartsRow) chartsRow.style.display = '';
        if (hlRow) hlRow.style.display = '';

        // 数字卡片
        this._setWrValue('wr-tasks-created', s.tasks_created);
        this._setWrValue('wr-tasks-completed', s.tasks_completed);
        this._setWrValue('wr-completion-rate', s.completion_rate + '%');
        this._setWrValue('wr-pomodoro-count', s.pomodoro_count);
        this._setWrValue('wr-focus-minutes', s.focus_minutes);

        // 环比标签
        this._setWrDiff('wr-diff-completed', c.tasks_completed_diff);
        this._setWrDiff('wr-diff-rate', c.completion_rate_diff, '%');
        this._setWrDiff('wr-diff-pomodoro', c.pomodoro_count_diff);
        this._setWrDiff('wr-diff-focus', c.focus_minutes_diff, '分钟');
        // 新建任务没有比较基线，留空
        const createdDiffEl = document.getElementById('wr-diff-created');
        if (createdDiffEl) createdDiffEl.innerHTML = '';

        // 图表
        this._renderWeeklyTrendChart(data.daily_stats);
        this._renderWeeklyCategoryChart(data.category_distribution);
        this._renderWeeklyQuadrantChart(data.quadrant_distribution);

        // 亮点
        const hl = data.highlights;
        const prodEl = document.getElementById('wr-hl-productive-text');
        if (prodEl) {
            prodEl.textContent = hl.most_productive_day
                ? `${hl.most_productive_day.weekday} (${hl.most_productive_day.date}) · 完成 ${hl.most_productive_day.completed} 个任务`
                : '暂无数据';
        }
        const focusEl = document.getElementById('wr-hl-focus-text');
        if (focusEl) {
            focusEl.textContent = hl.longest_focus_day
                ? `${hl.longest_focus_day.weekday} (${hl.longest_focus_day.date}) · 专注 ${hl.longest_focus_day.minutes} 分钟`
                : '暂无数据';
        }
        const catEl = document.getElementById('wr-hl-category-text');
        if (catEl) {
            catEl.textContent = hl.top_category || '暂无数据';
        }

        // 切换周次时重置 AI 点评区域
        this._resetAiReview();
    },

    _setWrValue(id, val) {
        const el = document.getElementById(id);
        if (el) el.textContent = val;
    },

    _setWrDiff(id, diff, unit = '') {
        const el = document.getElementById(id);
        if (!el) return;
        if (diff > 0) {
            el.className = 'wr-card-diff diff-up';
            el.textContent = `↑ +${diff}${unit}`;
        } else if (diff < 0) {
            el.className = 'wr-card-diff diff-down';
            el.textContent = `↓ ${diff}${unit}`;
        } else {
            el.className = 'wr-card-diff diff-same';
            el.textContent = `— 持平`;
        }
    },

    _renderWeeklyTrendChart(dailyStats) {
        const canvasId = 'wr-chart-daily-trend';
        const canvas = document.getElementById(canvasId);
        if (!canvas) return;
        if (this.charts[canvasId]) this.charts[canvasId].destroy();

        const labels = dailyStats.map(d => d.weekday);
        const completedData = dailyStats.map(d => d.tasks_completed);
        const pomodoroData = dailyStats.map(d => d.pomodoro_count);
        const focusData = dailyStats.map(d => d.focus_minutes);

        this.charts[canvasId] = new Chart(canvas, {
            type: 'line',
            data: {
                labels,
                datasets: [
                    {
                        label: '完成任务',
                        data: completedData,
                        borderColor: '#21c354',
                        backgroundColor: 'rgba(33, 195, 84, 0.1)',
                        fill: true,
                        tension: 0.4,
                        borderWidth: 2.5,
                        pointRadius: 4,
                        pointHoverRadius: 6,
                    },
                    {
                        label: '番茄钟',
                        data: pomodoroData,
                        borderColor: '#f97316',
                        backgroundColor: 'rgba(249, 115, 22, 0.1)',
                        fill: true,
                        tension: 0.4,
                        borderWidth: 2.5,
                        pointRadius: 4,
                        pointHoverRadius: 6,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: 'index', intersect: false },
                plugins: {
                    legend: { position: 'top', labels: { font: { size: 11 }, padding: 12 } },
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: { stepSize: 1, font: { size: 11 } },
                        grid: { color: 'rgba(0,0,0,0.04)' },
                    },
                    x: {
                        ticks: { font: { size: 11 } },
                        grid: { display: false },
                    },
                },
            },
        });
    },

    _renderWeeklyCategoryChart(catData) {
        const canvasId = 'wr-chart-category';
        const canvas = document.getElementById(canvasId);
        if (!canvas) return;
        if (this.charts[canvasId]) this.charts[canvasId].destroy();

        const labels = Object.keys(catData);
        const totals = labels.map(k => catData[k].total);
        const completed = labels.map(k => catData[k].completed);

        if (labels.length === 0) {
            this.charts[canvasId] = new Chart(canvas, {
                type: 'doughnut',
                data: { labels: ['暂无数据'], datasets: [{ data: [1], backgroundColor: ['#e5e7eb'] }] },
                options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
            });
            return;
        }

        const colors = ['#667eea', '#f7971e', '#21c354', '#ff4b4b', '#764ba2', '#00b4d8', '#e91e63', '#ff9800'];
        this.charts[canvasId] = new Chart(canvas, {
            type: 'doughnut',
            data: {
                labels,
                datasets: [{
                    data: totals,
                    backgroundColor: colors.slice(0, labels.length),
                    borderColor: '#fff',
                    borderWidth: 2,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: '55%',
                plugins: {
                    legend: { position: 'bottom', labels: { font: { size: 10 }, padding: 8 } },
                },
            },
        });
    },

    _renderWeeklyQuadrantChart(quadData) {
        const canvasId = 'wr-chart-quadrant';
        const canvas = document.getElementById(canvasId);
        if (!canvas) return;
        if (this.charts[canvasId]) this.charts[canvasId].destroy();

        const qColors = { '1': '#ff4b4b', '2': '#ffa500', '3': '#21c354', '4': '#aaaaaa' };
        const qLabels = { '1': '重要且紧急', '2': '重要不紧急', '3': '紧急不重要', '4': '不重要不紧急' };
        const keys = Object.keys(quadData);

        if (keys.length === 0) {
            this.charts[canvasId] = new Chart(canvas, {
                type: 'doughnut',
                data: { labels: ['暂无数据'], datasets: [{ data: [1], backgroundColor: ['#e5e7eb'] }] },
                options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
            });
            return;
        }

        this.charts[canvasId] = new Chart(canvas, {
            type: 'doughnut',
            data: {
                labels: keys.map(k => qLabels[k] || `象限${k}`),
                datasets: [{
                    data: keys.map(k => quadData[k].total),
                    backgroundColor: keys.map(k => qColors[k] || '#ccc'),
                    borderColor: '#fff',
                    borderWidth: 2,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: '55%',
                plugins: {
                    legend: { position: 'bottom', labels: { font: { size: 10 }, padding: 8 } },
                },
            },
        });
    },

    // ── AI 周报点评 ─────────────────────────────────────────────────

    /** 重置 AI 点评区域为初始空状态 */
    _resetAiReview() {
        const empty = document.getElementById('wr-ai-empty');
        const loading = document.getElementById('wr-ai-loading');
        const error = document.getElementById('wr-ai-error');
        const content = document.getElementById('wr-ai-content');
        const footer = document.getElementById('wr-ai-footer');
        const genBtn = document.getElementById('wr-ai-generate-btn');
        const refreshBtn = document.getElementById('wr-ai-refresh-btn');

        if (empty) empty.style.display = '';
        if (loading) loading.style.display = 'none';
        if (error) error.style.display = 'none';
        if (content) content.style.display = 'none';
        if (footer) footer.style.display = 'none';
        if (genBtn) genBtn.style.display = '';
        if (refreshBtn) refreshBtn.style.display = 'none';
    },

    /** 调用 AI 点评接口并渲染结果 */
    async _loadAiReview(forceRefresh = false) {
        const empty = document.getElementById('wr-ai-empty');
        const loading = document.getElementById('wr-ai-loading');
        const error = document.getElementById('wr-ai-error');
        const content = document.getElementById('wr-ai-content');
        const footer = document.getElementById('wr-ai-footer');
        const genBtn = document.getElementById('wr-ai-generate-btn');
        const refreshBtn = document.getElementById('wr-ai-refresh-btn');

        // 切换到加载状态
        if (empty) empty.style.display = 'none';
        if (loading) loading.style.display = 'flex';
        if (error) error.style.display = 'none';
        if (content) content.style.display = 'none';
        if (footer) footer.style.display = 'none';
        if (genBtn) genBtn.style.display = 'none';
        if (refreshBtn) refreshBtn.style.display = 'none';

        try {
            const data = await api.getAiReview(this._wrOffset, forceRefresh);

            // 检查错误响应
            if (data.error) {
                if (loading) loading.style.display = 'none';
                if (error) {
                    error.style.display = 'block';
                    error.innerHTML = `
                        <div class="wr-ai-error-card">
                            <span class="wr-ai-error-icon">⚠️</span>
                            <span>${esc(data.error)}</span>
                        </div>`;
                }
                if (genBtn) genBtn.style.display = '';
                return;
            }

            // 成功 — 渲染内容
            if (loading) loading.style.display = 'none';
            this._renderAiReview(data);

        } catch (err) {
            if (loading) loading.style.display = 'none';
            if (error) {
                error.style.display = 'block';
                error.innerHTML = `
                    <div class="wr-ai-error-card">
                        <span class="wr-ai-error-icon">❌</span>
                        <span>加载 AI 点评失败：${esc(err.message)}</span>
                    </div>`;
            }
            if (genBtn) genBtn.style.display = '';
        }
    },

    /** 将 AI 结构化点评渲染成卡片 */
    _renderAiReview(data) {
        const content = document.getElementById('wr-ai-content');
        const footer = document.getElementById('wr-ai-footer');
        const genBtn = document.getElementById('wr-ai-generate-btn');
        const refreshBtn = document.getElementById('wr-ai-refresh-btn');

        if (!content || !data.review) return;

        const r = data.review;
        const score = r.overall_score || 0;

        // 评分颜色
        let scoreColor = '#21c354';
        if (score < 40) scoreColor = '#ff4b4b';
        else if (score < 60) scoreColor = '#ffa500';
        else if (score < 80) scoreColor = '#667eea';

        // 构建列表 HTML
        const listHtml = (items, colorClass) => {
            if (!items || items.length === 0) return '<div class="wr-ai-list-empty">暂无</div>';
            return items.map(item => `
                <div class="wr-ai-list-item ${colorClass}">
                    <span class="wr-ai-list-dot"></span>
                    <span>${esc(item)}</span>
                </div>
            `).join('');
        };

        content.innerHTML = `
            <!-- 评分 + 总结 -->
            <div class="wr-ai-score-row">
                <div class="wr-ai-score-ring">
                    <svg viewBox="0 0 120 120" class="wr-ai-ring-svg">
                        <circle cx="60" cy="60" r="52" fill="none" stroke="#e5e7eb" stroke-width="8"/>
                        <circle cx="60" cy="60" r="52" fill="none"
                            stroke="${scoreColor}" stroke-width="8"
                            stroke-dasharray="${2 * Math.PI * 52}"
                            stroke-dashoffset="${2 * Math.PI * 52 * (1 - score / 100)}"
                            stroke-linecap="round"
                            transform="rotate(-90 60 60)"
                            class="wr-ai-ring-progress"/>
                    </svg>
                    <div class="wr-ai-score-value" style="color:${scoreColor}">${score}</div>
                    <div class="wr-ai-score-label">综合评分</div>
                </div>
                <div class="wr-ai-summary-text">
                    <div class="wr-ai-summary-title">📋 本周总结</div>
                    <p>${esc(r.summary || '暂无总结')}</p>
                </div>
            </div>

            <!-- 三栏：优势 / 风险 / 建议 -->
            <div class="wr-ai-columns">
                <div class="wr-ai-column">
                    <div class="wr-ai-column-header wr-ai-col-green">
                        <span>💪</span> 做得好
                    </div>
                    ${listHtml(r.strengths, 'item-green')}
                </div>
                <div class="wr-ai-column">
                    <div class="wr-ai-column-header wr-ai-col-orange">
                        <span>⚠️</span> 需关注
                    </div>
                    ${listHtml(r.risks, 'item-orange')}
                </div>
                <div class="wr-ai-column">
                    <div class="wr-ai-column-header wr-ai-col-blue">
                        <span>💡</span> 建议
                    </div>
                    ${listHtml(r.suggestions, 'item-blue')}
                </div>
            </div>

            <!-- 下周重点 + 鼓励 -->
            <div class="wr-ai-bottom-row">
                <div class="wr-ai-focus-card">
                    <div class="wr-ai-focus-label">🎯 下周核心关注</div>
                    <div class="wr-ai-focus-text">${esc(r.next_week_focus || '保持当前节奏')}</div>
                </div>
                <div class="wr-ai-encourage-card">
                    <div class="wr-ai-encourage-text">${esc(r.encouragement || '加油！💪')}</div>
                </div>
            </div>
        `;

        content.style.display = 'block';

        // 底部信息
        if (footer) {
            const cachedLabel = data.cached
                ? '<span class="wr-ai-badge wr-ai-badge-cache">📦 缓存</span>'
                : '<span class="wr-ai-badge wr-ai-badge-fresh">✨ 新生成</span>';
            footer.innerHTML = `
                ${cachedLabel}
                <span class="wr-ai-meta">模型: ${esc(data.model_name || '-')}</span>
                <span class="wr-ai-meta">生成时间: ${esc(data.generated_at || '-')}</span>
            `;
            footer.style.display = 'flex';
        }

        // 按钮状态
        if (genBtn) genBtn.style.display = 'none';
        if (refreshBtn) refreshBtn.style.display = '';
    },
};

/* ── 启动 ────────────────────────────────────────────────────────── */
document.addEventListener('DOMContentLoaded', () => window.app.init());

