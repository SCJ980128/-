// calendar.js — 日历视图组件（月视图 + 周视图）(ES Module)

import { toast } from './utils/dom.js';
import api from './api.js';

class CalendarView {
    constructor() {
        console.log('[CalendarView] 构造函数开始');
        this.currentDate = new Date();
        this.viewYear = this.currentDate.getFullYear();
        this.viewMonth = this.currentDate.getMonth(); // 0-11

        // 周视图状态：weekStart 为当前显示周的周一
        this.weekStart = this._getWeekStart(new Date());

        // 当前视图模式：'month' | 'week'
        this.viewMode = 'month';

        // 缓存当前加载的任务数据
        this.tasksData = [];

        this.initDOM();
        this.bindEvents();
        console.log('[CalendarView] 构造函数完成, monthView=', this.monthView, ', weekView=', this.weekView, ', grid=', this.grid);
    }

    initDOM() {
        this.container = document.getElementById('tab-home');
        this.grid = document.getElementById('calendar-grid');
        this.monthDisplay = document.getElementById('cal-month-display');
        this.prevBtn = document.getElementById('cal-prev-btn');
        this.nextBtn = document.getElementById('cal-next-btn');
        this.todayBtn = document.getElementById('cal-today-btn');

        // 视图容器
        this.monthView = document.getElementById('calendar-month-view');
        this.weekView = document.getElementById('calendar-week-view');

        // Modal DOM
        this.modalOverlay = document.getElementById('calendar-modal-overlay');
        this.modalClose = document.getElementById('calendar-modal-close');
        this.modalDate = document.getElementById('calendar-modal-date');
        this.modalTasks = document.getElementById('calendar-modal-tasks');

        // 无日期任务区
        this.undatedBtn = document.getElementById('undated-accordion-btn');
        this.undatedContainer = document.getElementById('undated-tasks-container');
    }

    bindEvents() {
        if (this.prevBtn) this.prevBtn.addEventListener('click', () => this.navigate(-1));
        if (this.nextBtn) this.nextBtn.addEventListener('click', () => this.navigate(1));
        if (this.todayBtn) this.todayBtn.addEventListener('click', () => {
            const now = new Date();
            this.viewYear = now.getFullYear();
            this.viewMonth = now.getMonth();
            this.weekStart = this._getWeekStart(now);
            this.loadCalendarData();
        });

        // 视图切换按钮（单按钮）
        const toggleBtn = document.getElementById('cal-view-toggle-btn');
        console.log('[CalendarView] 找到视图切换按钮:', !!toggleBtn);
        if (toggleBtn) {
            toggleBtn.addEventListener('click', () => {
                console.log('[CalendarView] 视图切换点击, 当前模式:', this.viewMode);
                if (this.viewMode === 'month') {
                    // 切到周视图：weekStart 应落在当前聚焦月的某天所在周
                    const focusDate = new Date(this.viewYear, this.viewMonth, 1);
                    // 如果当前月包含今天，则聚焦今天所在周
                    const now = new Date();
                    if (now.getFullYear() === this.viewYear && now.getMonth() === this.viewMonth) {
                        this.weekStart = this._getWeekStart(now);
                    } else {
                        this.weekStart = this._getWeekStart(focusDate);
                    }
                    this.viewMode = 'week';
                    toggleBtn.textContent = '📅 切换到月视图';
                } else {
                    // 切到月视图：回到 weekStart 所在月
                    this.viewYear = this.weekStart.getFullYear();
                    this.viewMonth = this.weekStart.getMonth();
                    this.viewMode = 'month';
                    toggleBtn.textContent = '🗓️ 切换到周视图';
                }
                this._toggleViewContainers();
                this.loadCalendarData();
            });
        }

        if (this.modalClose) {
            this.modalClose.addEventListener('click', () => {
                this.modalOverlay.style.display = 'none';
                if (window.app) window.app.refresh();
            });
        }

        if (this.modalOverlay) {
            this.modalOverlay.addEventListener('click', (e) => {
                if (e.target === this.modalOverlay) {
                    this.modalOverlay.style.display = 'none';
                    if (window.app) window.app.refresh();
                }
            });
        }

        if (this.undatedBtn) {
            this.undatedBtn.addEventListener('click', () => {
                const isHidden = this.undatedContainer.style.display === 'none';
                this.undatedContainer.style.display = isHidden ? 'block' : 'none';
                this.undatedBtn.innerHTML = `📥 无期限任务 (${this.getUndatedTasks().length}) ${isHidden ? '▴' : '▾'}`;
            });
        }
    }

    _toggleViewContainers() {
        console.log('[CalendarView] _toggleViewContainers:', this.viewMode, 'monthView=', !!this.monthView, 'weekView=', !!this.weekView);
        if (this.viewMode === 'month') {
            if (this.monthView) this.monthView.style.display = '';
            if (this.weekView) this.weekView.style.display = 'none';
        } else {
            if (this.monthView) this.monthView.style.display = 'none';
            if (this.weekView) this.weekView.style.display = '';
        }
    }

    navigate(delta) {
        if (this.viewMode === 'month') {
            this.viewMonth += delta;
            if (this.viewMonth < 0) { this.viewMonth = 11; this.viewYear--; }
            else if (this.viewMonth > 11) { this.viewMonth = 0; this.viewYear++; }
        } else {
            // 周视图：前/后一周
            const d = new Date(this.weekStart);
            d.setDate(d.getDate() + delta * 7);
            this.weekStart = d;
        }
        this.loadCalendarData();
    }

    /**
     * 获取包含指定日期的那一周的周一
     */
    _getWeekStart(d) {
        const day = d.getDay(); // 0=周日
        const diff = day === 0 ? -6 : 1 - day;
        const monday = new Date(d);
        monday.setDate(d.getDate() + diff);
        monday.setHours(0, 0, 0, 0);
        return monday;
    }

    /**
     * 加载数据并渲染
     */
    async loadCalendarData() {
        console.log('[CalendarView] loadCalendarData 开始, 模式:', this.viewMode);
        const padZero = n => n.toString().padStart(2, '0');

        if (this.viewMode === 'month') {
            this.monthDisplay.textContent = `${this.viewYear}年${this.viewMonth + 1}月`;
            this.grid.innerHTML = '<div style="grid-column: span 7; padding: 20px; text-align: center;">加载中...</div>';

            const start = new Date(this.viewYear, this.viewMonth - 1, 1);
            const end = new Date(this.viewYear, this.viewMonth + 2, 0);
            const startDateStr = `${start.getFullYear()}-${padZero(start.getMonth() + 1)}-01`;
            const endDateStr = `${end.getFullYear()}-${padZero(end.getMonth() + 1)}-${padZero(end.getDate())}`;

            try {
                const tasks = await api.getTasks({ start_date: startDateStr, end_date: endDateStr });
                console.log('[CalendarView] 月视图数据加载完成, 任务数:', tasks.length);
                this.tasksData = tasks;
                this.renderMonthGrid();
                this.renderUndatedTasks();
            } catch (error) {
                console.error(error);
                this.grid.innerHTML = '<div style="grid-column: span 7; padding: 20px; text-align: center; color: red;">加载数据失败</div>';
            }
        } else {
            // 周视图
            const ws = this.weekStart;
            const we = new Date(ws);
            we.setDate(ws.getDate() + 6);
            const wsStr = this.formatDateStr(ws);
            const weStr = this.formatDateStr(we);
            this.monthDisplay.textContent = `${ws.getMonth() + 1}月${ws.getDate()}日 - ${we.getMonth() + 1}月${we.getDate()}日`;

            try {
                const tasks = await api.getTasks({ start_date: wsStr, end_date: weStr });
                console.log('[CalendarView] 周视图数据加载完成, 任务数:', tasks.length);
                this.tasksData = tasks;
                this.renderWeekView(ws, we);
                this.renderUndatedTasks();
            } catch (error) {
                console.error('[CalendarView] 周视图加载失败:', error);
                console.error(error);
                if (this.weekView) this.weekView.innerHTML = '<div style="padding:20px;text-align:center;color:red;">加载周视图数据失败</div>';
            }
        }
    }

    // ════════════════════════════════════════════════════════════
    //  月视图 - 升级版：显示任务简写而非单纯小点
    // ════════════════════════════════════════════════════════════

    renderMonthGrid() {
        this.grid.innerHTML = '';
        const todayStr = this.formatDateStr(new Date());
        const firstDay = new Date(this.viewYear, this.viewMonth, 1).getDay();
        const startOffset = firstDay === 0 ? 6 : firstDay - 1;
        const daysInMonth = new Date(this.viewYear, this.viewMonth + 1, 0).getDate();
        const prevMonthDays = new Date(this.viewYear, this.viewMonth, 0).getDate();
        const taskMap = this.groupTasksByDate();

        // 上月补齐
        for (let i = startOffset - 1; i >= 0; i--) {
            const dayNum = prevMonthDays - i;
            const dStr = this.formatDateStr(new Date(this.viewYear, this.viewMonth - 1, dayNum));
            this.grid.appendChild(this.createDayCell(dayNum, true, dStr === todayStr, taskMap[dStr], dStr));
        }
        // 当月
        for (let day = 1; day <= daysInMonth; day++) {
            const dStr = this.formatDateStr(new Date(this.viewYear, this.viewMonth, day));
            this.grid.appendChild(this.createDayCell(day, false, dStr === todayStr, taskMap[dStr], dStr));
        }
        // 下月补齐
        const totalCells = startOffset + daysInMonth;
        const remaining = totalCells % 7 === 0 ? 0 : 7 - (totalCells % 7);
        for (let i = 1; i <= remaining; i++) {
            const dStr = this.formatDateStr(new Date(this.viewYear, this.viewMonth + 1, i));
            this.grid.appendChild(this.createDayCell(i, true, dStr === todayStr, taskMap[dStr], dStr));
        }
    }

    createDayCell(day, isOtherMonth, isToday, dayTasks, fullDateStr) {
        const cell = document.createElement('div');
        cell.className = 'calendar-day';
        if (isOtherMonth) cell.classList.add('other-month');
        if (isToday) cell.classList.add('is-today');

        const numSpan = document.createElement('div');
        numSpan.className = 'day-number';
        numSpan.textContent = day;
        cell.appendChild(numSpan);

        const tasksDiv = document.createElement('div');
        tasksDiv.className = 'day-tasks-list';

        if (dayTasks && dayTasks.length > 0) {
            const MAX_SHOW = 3;
            // 按 start_time 或 due_time 排序
            dayTasks.sort((a, b) => {
                const ta = a.start_time || a.due_time || '99:99';
                const tb = b.start_time || b.due_time || '99:99';
                return ta.localeCompare(tb);
            });

            const showList = dayTasks.slice(0, MAX_SHOW);
            showList.forEach(task => {
                const item = document.createElement('div');
                item.className = 'day-task-item';

                // 颜色
                const isDone = task.status === '已完成';
                const catColor = isDone ? '#9ca3af' : this._getCatColor(task.category);
                item.style.borderLeftColor = catColor;
                if (isDone) item.classList.add('done');

                // 时间前缀
                let prefix = '';
                if (task.start_time) prefix = task.start_time + ' ';
                else if (task.due_time) prefix = task.due_time + ' ';

                item.textContent = prefix + task.title;
                item.title = task.title + (task.start_time ? ` (${task.start_time}-${task.end_time})` : '');
                tasksDiv.appendChild(item);
            });

            if (dayTasks.length > MAX_SHOW) {
                const more = document.createElement('div');
                more.className = 'day-task-more';
                more.textContent = `+${dayTasks.length - MAX_SHOW}`;
                tasksDiv.appendChild(more);
            }
        }

        cell.appendChild(tasksDiv);

        // 单击查看详情（延时等待以区分双击）
        let clickTimer = null;
        cell.addEventListener('click', () => {
            if (clickTimer) return; // 已在等待中，忽略
            clickTimer = setTimeout(() => {
                clickTimer = null;
                this.showModalForDate(fullDateStr, dayTasks || []);
            }, 250);
        });
        // 双击创建任务（预填 task_date）
        cell.addEventListener('dblclick', (e) => {
            e.preventDefault();
            e.stopPropagation();
            if (clickTimer) { clearTimeout(clickTimer); clickTimer = null; }
            this._openAddTaskWithDate(fullDateStr);
        });
        return cell;
    }

    _getCatColor(catName) {
        if (window.app && typeof window.app._getCatColor === 'function') {
            return window.app._getCatColor(catName);
        }
        return '#667eea';
    }

    /**
     * 根据象限获取紧急状态颜色（复用项目内 QUADRANT_COLORS）
     * Q1=重要且紧急(红) Q2=重要不紧急(橙) Q3=紧急不重要(绿) Q4=不重要不紧急(灰)
     */
    _getUrgencyColor(task) {
        const URGENCY_COLORS = { 1: '#ff4b4b', 2: '#ffa500', 3: '#21c354', 4: '#aaaaaa' };
        return URGENCY_COLORS[task.quadrant] || '#667eea';
    }

    // ════════════════════════════════════════════════════════════
    //  周视图
    // ════════════════════════════════════════════════════════════

    renderWeekView(weekStart) {
        const container = this.weekView;
        console.log('[CalendarView] renderWeekView 开始, container=', container, 'weekStart=', weekStart);
        if (!container) {
            console.error('[CalendarView] weekView 容器不存在！');
            return;
        }
        container.innerHTML = '';

        const todayStr = this.formatDateStr(new Date());
        const taskMap = this.groupTasksByDate();
        const HOUR_HEIGHT = 60; // 每小时高度（px）
        const weekDayNames = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];

        // 构建 7 天日期数组
        const days = [];
        for (let i = 0; i < 7; i++) {
            const d = new Date(weekStart);
            d.setDate(weekStart.getDate() + i);
            days.push(d);
        }

        // ── 表头 ──
        const headerRow = document.createElement('div');
        headerRow.className = 'wv-header-row';
        // 时间列占位
        const timePlaceholder = document.createElement('div');
        timePlaceholder.className = 'wv-time-col-header';
        headerRow.appendChild(timePlaceholder);

        days.forEach((d, i) => {
            const dStr = this.formatDateStr(d);
            const hd = document.createElement('div');
            hd.className = 'wv-day-header';
            if (dStr === todayStr) hd.classList.add('wv-today-header');
            hd.innerHTML = `<div class="wv-day-name">${weekDayNames[i]}</div>
                            <div class="wv-day-date">${d.getMonth() + 1}/${d.getDate()}</div>`;
            headerRow.appendChild(hd);
        });
        container.appendChild(headerRow);

        // ── 全天/待安排区 ──
        const allDayRow = document.createElement('div');
        allDayRow.className = 'wv-allday-row';
        const allDayLabel = document.createElement('div');
        allDayLabel.className = 'wv-time-label wv-allday-label';
        allDayLabel.textContent = '待安排';
        allDayRow.appendChild(allDayLabel);

        days.forEach(d => {
            const dStr = this.formatDateStr(d);
            const cell = document.createElement('div');
            cell.className = 'wv-allday-cell';
            if (dStr === todayStr) cell.classList.add('wv-today-col');

            const dateTasks = taskMap[dStr] || [];
            const unscheduled = dateTasks.filter(t => !t.start_time || !t.end_time);
            unscheduled.forEach(t => {
                const chip = document.createElement('div');
                chip.className = 'wv-allday-chip';
                const isDone = t.status === '已完成';
                const urgencyColor = isDone ? '#9ca3af' : this._getUrgencyColor(t);
                chip.style.background = urgencyColor + '22';
                chip.style.borderLeftColor = urgencyColor;
                chip.style.color = isDone ? '#9ca3af' : 'var(--text)';
                if (isDone) chip.classList.add('wv-done');
                chip.textContent = t.title;
                chip.title = t.title;
                chip.addEventListener('click', (e) => {
                    e.stopPropagation();
                    this.showModalForDate(dStr, dateTasks);
                });
                cell.appendChild(chip);
            });

            let alClickTimer = null;
            cell.addEventListener('click', () => {
                if (alClickTimer) return;
                alClickTimer = setTimeout(() => { alClickTimer = null; this.showModalForDate(dStr, dateTasks); }, 250);
            });
            cell.addEventListener('dblclick', (e) => {
                e.preventDefault(); e.stopPropagation();
                if (alClickTimer) { clearTimeout(alClickTimer); alClickTimer = null; }
                this._openAddTaskWithDate(dStr);
            });
            allDayRow.appendChild(cell);
        });
        container.appendChild(allDayRow);

        // ── 时间网格（可滚动） ──
        const scrollWrap = document.createElement('div');
        scrollWrap.className = 'wv-scroll-wrap';

        const gridBody = document.createElement('div');
        gridBody.className = 'wv-grid-body';
        gridBody.style.height = `${24 * HOUR_HEIGHT}px`;

        // 时间刻度列
        const timeCol = document.createElement('div');
        timeCol.className = 'wv-time-col';
        for (let h = 0; h < 24; h++) {
            const label = document.createElement('div');
            label.className = 'wv-time-label';
            label.style.top = `${h * HOUR_HEIGHT}px`;
            label.style.height = `${HOUR_HEIGHT}px`;
            label.textContent = `${String(h).padStart(2, '0')}:00`;
            timeCol.appendChild(label);
        }
        gridBody.appendChild(timeCol);

        // 每天一列
        days.forEach(d => {
            const dStr = this.formatDateStr(d);
            const dayCol = document.createElement('div');
            dayCol.className = 'wv-day-col';
            if (dStr === todayStr) dayCol.classList.add('wv-today-col');

            // 网格线
            for (let h = 0; h < 24; h++) {
                const line = document.createElement('div');
                line.className = 'wv-hour-line';
                line.style.top = `${h * HOUR_HEIGHT}px`;
                dayCol.appendChild(line);
            }

            // 渲染有时段的任务
            const dateTasks = taskMap[dStr] || [];
            const scheduled = dateTasks.filter(t => t.start_time && t.end_time);
            const layouted = this._layoutConflicts(scheduled, HOUR_HEIGHT);

            layouted.forEach(item => {
                const block = document.createElement('div');
                block.className = 'wv-task-block';
                const isDone = item.task.status === '已完成';
                const urgencyColor = isDone ? '#9ca3af' : this._getUrgencyColor(item.task);

                block.style.top = `${item.top}px`;
                block.style.height = `${Math.max(item.height, 20)}px`;
                block.style.left = `${item.left}%`;
                block.style.width = `${item.width}%`;
                block.style.background = urgencyColor + (isDone ? '33' : '22');
                block.style.borderLeftColor = urgencyColor;
                block.style.color = isDone ? '#9ca3af' : 'var(--text)';
                if (isDone) block.classList.add('wv-done');

                const titleEl = document.createElement('div');
                titleEl.className = 'wv-task-block-title';
                titleEl.textContent = item.task.title;

                const timeEl = document.createElement('div');
                timeEl.className = 'wv-task-block-time';
                timeEl.textContent = `${item.task.start_time} - ${item.task.end_time}`;

                block.appendChild(titleEl);
                block.appendChild(timeEl);
                block.title = `${item.task.title}\n${item.task.start_time} - ${item.task.end_time}`;
                block.addEventListener('click', (e) => {
                    e.stopPropagation();
                    this.showModalForDate(dStr, dateTasks);
                });
                dayCol.appendChild(block);
            });

            // 单击查看详情（延时区分双击）
            let dcClickTimer = null;
            dayCol.addEventListener('click', (e) => {
                if (e.target.closest('.wv-task-block')) return; // 点击任务块不触发
                if (dcClickTimer) return;
                dcClickTimer = setTimeout(() => { dcClickTimer = null; this.showModalForDate(dStr, dateTasks); }, 250);
            });
            // 双击创建任务，预填 task_date + start_time
            dayCol.addEventListener('dblclick', (e) => {
                if (e.target.closest('.wv-task-block')) return;
                e.preventDefault(); e.stopPropagation();
                if (dcClickTimer) { clearTimeout(dcClickTimer); dcClickTimer = null; }
                // 计算双击位置对应的小时
                const rect = dayCol.getBoundingClientRect();
                const scrollWrap = dayCol.closest('.wv-scroll-wrap');
                const scrollTop = scrollWrap ? scrollWrap.scrollTop : 0;
                const relativeY = e.clientY - rect.top + scrollTop;
                const clickedHour = Math.floor(relativeY / HOUR_HEIGHT);
                const safeHour = Math.max(0, Math.min(23, clickedHour));
                const startTime = `${String(safeHour).padStart(2, '0')}:00`;
                const endHour = Math.min(23, safeHour + 1);
                const endTime = `${String(endHour).padStart(2, '0')}:00`;
                this._openAddTaskWithDate(dStr, startTime, endTime);
            });
            gridBody.appendChild(dayCol);
        });

        scrollWrap.appendChild(gridBody);
        container.appendChild(scrollWrap);

        // 自动滚动到当前时间附近
        requestAnimationFrame(() => {
            const now = new Date();
            const targetScroll = Math.max(0, (now.getHours() - 1) * HOUR_HEIGHT);
            scrollWrap.scrollTop = targetScroll;
        });
    }

    /**
     * 冲突布局算法（每天独立）
     * 将重叠任务并排显示
     */
    _layoutConflicts(tasks, hourHeight) {
        if (tasks.length === 0) return [];

        // 转换为像素坐标
        const items = tasks.map(t => {
            const startMin = this._timeToMinutes(t.start_time);
            const endMin = this._timeToMinutes(t.end_time);
            return {
                task: t,
                startMin,
                endMin,
                top: (startMin / 60) * hourHeight,
                height: ((endMin - startMin) / 60) * hourHeight,
            };
        });

        // 按开始时间排序，辅助按结束时间
        items.sort((a, b) => a.startMin - b.startMin || a.endMin - b.endMin);

        // 划分重叠组
        const groups = [];
        let currentGroup = [items[0]];
        let groupEnd = items[0].endMin;

        for (let i = 1; i < items.length; i++) {
            if (items[i].startMin < groupEnd) {
                // 重叠
                currentGroup.push(items[i]);
                groupEnd = Math.max(groupEnd, items[i].endMin);
            } else {
                groups.push(currentGroup);
                currentGroup = [items[i]];
                groupEnd = items[i].endMin;
            }
        }
        groups.push(currentGroup);

        // 为每个重叠组分配列
        const result = [];
        groups.forEach(group => {
            const columns = []; // columns[col] = endMin of last task in that column
            group.forEach(item => {
                // 找到最左侧可用列
                let col = -1;
                for (let c = 0; c < columns.length; c++) {
                    if (columns[c] <= item.startMin) {
                        col = c;
                        break;
                    }
                }
                if (col === -1) {
                    col = columns.length;
                    columns.push(0);
                }
                columns[col] = item.endMin;
                item.col = col;
            });

            const totalCols = columns.length;
            const PADDING = 1; // 百分比间距
            group.forEach(item => {
                item.width = (100 / totalCols) - PADDING;
                item.left = item.col * (100 / totalCols) + PADDING / 2;
                result.push(item);
            });
        });

        return result;
    }

    _timeToMinutes(timeStr) {
        if (!timeStr) return 0;
        const [h, m] = timeStr.split(':').map(Number);
        return h * 60 + (m || 0);
    }

    // ════════════════════════════════════════════════════════════
    //  公共方法
    // ════════════════════════════════════════════════════════════

    groupTasksByDate() {
        const map = {};
        this.tasksData.forEach(task => {
            // 优先按 task_date 分组显示，兼容旧数据回退到 due_date
            const startDate = task.task_date || task.due_date;
            const endDate = task.task_end_date || startDate;
            if (!startDate) return;

            if (!endDate || endDate === startDate) {
                // 单日任务
                if (!map[startDate]) map[startDate] = [];
                map[startDate].push(task);
            } else {
                // 跨天任务：在覃盖区间内的每一天都显示
                const sd = new Date(startDate + 'T00:00:00');
                const ed = new Date(endDate + 'T00:00:00');
                const maxDays = 100; // 防止数据异常导致无限循环
                let currentD = new Date(sd);
                let count = 0;
                while (currentD <= ed && count < maxDays) {
                    const dateKey = this.formatDateStr(currentD);
                    if (!map[dateKey]) map[dateKey] = [];
                    map[dateKey].push(task);
                    currentD.setDate(currentD.getDate() + 1);
                    count++;
                }
            }
        });
        return map;
    }

    getUndatedTasks() {
        return this.tasksData.filter(t => !t.task_date && !t.task_end_date && !t.due_date);
    }

    renderUndatedTasks() {
        const undated = this.getUndatedTasks();
        this.undatedBtn.innerHTML = `📥 无期限任务 (${undated.length}) ▾`;
        this.undatedContainer.innerHTML = '';

        if (undated.length === 0) {
            this.undatedContainer.innerHTML = '<div style="color:var(--text-muted);font-size:0.85rem;">暂无收纳任务</div>';
            return;
        }

        let html = '';
        undated.forEach(t => {
            if (window.app && typeof window.app._renderTaskCard === 'function') {
                html += window.app._renderTaskCard(t);
            }
        });

        this.undatedContainer.innerHTML = html;
        if (window.app && typeof window.app._bindTaskEvents === 'function') {
            window.app._bindTaskEvents(this.undatedContainer);
        }
    }

    showModalForDate(dateStr, tasks) {
        this.modalDate.textContent = `${dateStr} 当日任务`;
        this.modalTasks.innerHTML = '';

        if (!tasks || tasks.length === 0) {
            this.modalTasks.innerHTML = '<div style="text-align:center;color:var(--text-muted);padding:20px;">无任务安排，好好放松一下！</div>';
        } else {
            tasks.sort((a, b) => a.quadrant - b.quadrant);
            let html = '';
            tasks.forEach(t => {
                if (window.app && typeof window.app._renderTaskCard === 'function') {
                    html += window.app._renderTaskCard(t);
                }
            });
            this.modalTasks.innerHTML = html;
            if (window.app && typeof window.app._bindTaskEvents === 'function') {
                window.app._bindTaskEvents(this.modalTasks);
            }
        }

        this.modalOverlay.style.display = 'flex';
    }

    formatDateStr(d) {
        const pad = n => n.toString().padStart(2, '0');
        return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    }

    /**
     * 双击日历创建任务：跳转到添加任务Tab并预填 task_date（及可选时间）
     */
    _openAddTaskWithDate(dateStr, startTime, endTime) {
        // 切换到添加任务 Tab
        if (window.app && typeof window.app._switchTab === 'function') {
            window.app._switchTab('tab-add');
        }
        // 预填 task_date（开始日期）
        const taskDateInput = document.getElementById('new-task-date');
        if (taskDateInput) taskDateInput.value = dateStr;
        // 跨天开关默认关闭，结束日期清空
        const multiDayToggle = document.getElementById('new-multi-day-toggle');
        if (multiDayToggle) multiDayToggle.checked = false;
        const endDateGroup = document.getElementById('new-task-end-date-group');
        if (endDateGroup) endDateGroup.style.display = 'none';
        const endDateInput = document.getElementById('new-task-end-date');
        if (endDateInput) endDateInput.value = '';
        // 预填 start_time / end_time（如果提供）
        if (startTime) {
            const stInput = document.getElementById('new-start-time');
            if (stInput) stInput.value = startTime;
        }
        if (endTime) {
            const etInput = document.getElementById('new-end-time');
            if (etInput) etInput.value = endTime;
        }
        // 聚焦标题输入框
        setTimeout(() => {
            const titleInput = document.getElementById('new-title');
            if (titleInput) titleInput.focus();
        }, 100);
        if (toast) toast.info(`已预填任务日期：${dateStr}，请填写任务信息后提交`);
    }

    // 给外部app.js调用的钩子
    refresh() {
        this.loadCalendarData();
    }
}

// 挂载到全局
window.calendarApp = new CalendarView();

export default window.calendarApp;
