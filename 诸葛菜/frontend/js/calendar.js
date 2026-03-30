// calendar.js - 日历视图组件独立逻辑

class CalendarView {
    constructor() {
        this.currentDate = new Date();
        this.viewYear = this.currentDate.getFullYear();
        this.viewMonth = this.currentDate.getMonth(); // 0-11
        
        // 缓存当前加载的任务数据
        this.tasksData = [];
        
        this.initDOM();
        this.bindEvents();
    }

    initDOM() {
        this.container = document.getElementById('tab-calendar');
        this.grid = document.getElementById('calendar-grid');
        this.monthDisplay = document.getElementById('cal-month-display');
        this.prevBtn = document.getElementById('cal-prev-btn');
        this.nextBtn = document.getElementById('cal-next-btn');
        this.todayBtn = document.getElementById('cal-today-btn');
        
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
        if (this.prevBtn) this.prevBtn.addEventListener('click', () => this.changeMonth(-1));
        if (this.nextBtn) this.nextBtn.addEventListener('click', () => this.changeMonth(1));
        if (this.todayBtn) this.todayBtn.addEventListener('click', () => {
            const now = new Date();
            this.viewYear = now.getFullYear();
            this.viewMonth = now.getMonth();
            this.loadCalendarData();
        });

        if (this.modalClose) {
            this.modalClose.addEventListener('click', () => {
                this.modalOverlay.style.display = 'none';
                if (window.app) window.app.refresh(); // 刷新数据
            });
        }
        
        if (this.modalOverlay) {
            this.modalOverlay.addEventListener('click', (e) => {
                if(e.target === this.modalOverlay) {
                    this.modalOverlay.style.display = 'none';
                    if (window.app) window.app.refresh(); // 刷新数据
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

    changeMonth(delta) {
        this.viewMonth += delta;
        if (this.viewMonth < 0) {
            this.viewMonth = 11;
            this.viewYear--;
        } else if (this.viewMonth > 11) {
            this.viewMonth = 0;
            this.viewYear++;
        }
        this.loadCalendarData();
    }

    /**
     * 加载当前月及前后1个月的数据
     */
    async loadCalendarData() {
        this.monthDisplay.textContent = `${this.viewYear}年${this.viewMonth + 1}月`;
        this.grid.innerHTML = '<div style="grid-column: span 7; padding: 20px; text-align: center;">加载中...</div>';
        
        // 计算前后一个月的日期区间
        const start = new Date(this.viewYear, this.viewMonth - 1, 1);
        const end = new Date(this.viewYear, this.viewMonth + 2, 0); // 下下个第0天=下个月最后一天
        
        const padZero = n => n.toString().padStart(2, '0');
        const startDateStr = `${start.getFullYear()}-${padZero(start.getMonth() + 1)}-01`;
        const endDateStr = `${end.getFullYear()}-${padZero(end.getMonth() + 1)}-${padZero(end.getDate())}`;

        try {
            // 通过 api.js 获取数据
            const tasks = await api.getTasks({ start_date: startDateStr, end_date: endDateStr });
            this.tasksData = tasks;
            this.renderGrid();
            this.renderUndatedTasks();
        } catch (error) {
            console.error(error);
            this.grid.innerHTML = '<div style="grid-column: span 7; padding: 20px; text-align: center; color: red;">加载数据失败</div>';
        }
    }

    renderGrid() {
        this.grid.innerHTML = '';
        const todayStr = this.formatDateStr(new Date());

        // 本月第一天是星期几 (0是周日) -> 转化为 (1-7)
        const firstDay = new Date(this.viewYear, this.viewMonth, 1).getDay();
        const startOffset = firstDay === 0 ? 6 : firstDay - 1; 

        // 本月天数
        const daysInMonth = new Date(this.viewYear, this.viewMonth + 1, 0).getDate();
        
        // 上月天数
        const prevMonthDays = new Date(this.viewYear, this.viewMonth, 0).getDate();

        // 将任务按日期映射
        const taskMap = this.groupTasksByDate();

        // 补齐上个月的格子
        for (let i = startOffset - 1; i >= 0; i--) {
            const dayNum = prevMonthDays - i;
            const dStr = this.formatDateStr(new Date(this.viewYear, this.viewMonth - 1, dayNum));
            this.grid.appendChild(this.createDayCell(dayNum, true, dStr === todayStr, taskMap[dStr], dStr));
        }

        // 当前月的格子
        for (let day = 1; day <= daysInMonth; day++) {
            const dStr = this.formatDateStr(new Date(this.viewYear, this.viewMonth, day));
            this.grid.appendChild(this.createDayCell(day, false, dStr === todayStr, taskMap[dStr], dStr));
        }

        // 补齐下个月的格子，凑满6行或5行 (7的倍数)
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

        // Number
        const numSpan = document.createElement('div');
        numSpan.className = 'day-number';
        numSpan.textContent = day;
        cell.appendChild(numSpan);

        // Tasks container
        const tasksDiv = document.createElement('div');
        tasksDiv.className = 'day-tasks';
        
        if (dayTasks && dayTasks.length > 0) {
            // 过滤仍需处理或未完成的任务进行优先呈现
            const undones = dayTasks.filter(t => t.status !== '已完成');
            const targetList = undones.length > 0 ? undones : dayTasks;
            
            // 最多显示5个点
            targetList.slice(0, 5).forEach(task => {
                const wrapper = document.createElement('div');
                wrapper.style.display = 'flex';
                wrapper.style.alignItems = 'center';
                
                const badge = document.createElement('span');
                badge.className = `task-badge q${task.quadrant}`;
                wrapper.appendChild(badge);
                
                // 判断是否过期未完成
                if (task.status !== '已完成' && new Date(`${task.due_date}T23:59:59`) < new Date()) {
                    const warn = document.createElement('span');
                    warn.className = 'overdue-icon';
                    warn.innerHTML = '⚠';
                    warn.title = '已逾期';
                    wrapper.appendChild(warn);
                }
                
                tasksDiv.appendChild(wrapper);
            });

            if (dayTasks.length > 5) {
                const more = document.createElement('span');
                more.className = 'task-badge-more';
                more.textContent = `+${dayTasks.length - 5}`;
                tasksDiv.appendChild(more);
            }
        }
        
        cell.appendChild(tasksDiv);
        
        // 点击展示详情
        cell.addEventListener('click', () => this.showModalForDate(fullDateStr, dayTasks || []));

        return cell;
    }

    groupTasksByDate() {
        const map = {};
        this.tasksData.forEach(task => {
            if (task.due_date) {
                if (!map[task.due_date]) map[task.due_date] = [];
                map[task.due_date].push(task);
            }
        });
        return map;
    }
    
    getUndatedTasks() {
        return this.tasksData.filter(t => !t.due_date);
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
            // 按象限排序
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
    
    // 给外部app.js调用的钩子
    refresh() {
        this.loadCalendarData();
    }
}

// 挂载到全局
window.calendarApp = new CalendarView();
