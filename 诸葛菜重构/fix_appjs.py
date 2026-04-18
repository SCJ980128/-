# -*- coding: utf-8 -*-
"""Fix app.js: pomodoro event binding, API call, and history merge"""
import os

filepath = os.path.join(os.path.dirname(__file__), 'frontend', 'assets', 'js', 'app.js')
with open(filepath, 'r', encoding='utf-8') as f:
    content = f.read()

changes = 0

# === Fix 1: Main panel selector .pomodoro-mode-btn -> .pomodoro-preset ===
# The HTML uses class="pomodoro-preset" but JS queries ".pomodoro-mode-btn"

old_bind = """    /** 绑定番茄钟主面板（非弹窗）事件 */
    _bindPomodoroPanelEvents() {
        // 主面板 模式切换
        document.querySelectorAll('.pomodoro-mode-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                if (this.pomodoroState && this.pomodoroState.running) return;
                document.querySelectorAll('.pomodoro-mode-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                const mode = btn.dataset.mode;
                const mins = parseInt(btn.dataset.minutes);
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
        });"""

new_bind = """    /** 绑定番茄钟主面板（非弹窗）事件 */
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
        });"""

if old_bind in content:
    content = content.replace(old_bind, new_bind)
    changes += 1
    print("OK: Fix 1 - Main panel selector fixed (.pomodoro-mode-btn -> .pomodoro-preset)")
else:
    print("ERROR: Fix 1 - Could not find main panel binding")


# === Fix 2: Start button fallback selector ===
old_start = """            const activeBtn = document.querySelector('.pomodoro-mode-btn.active');
            const mins = activeBtn ? parseInt(activeBtn.dataset.minutes) : 25;
            const mode = activeBtn ? activeBtn.dataset.mode : 'focus';"""

new_start = """            const activeBtn = document.querySelector('.pomodoro-preset.active');
            const mins = activeBtn ? parseInt(activeBtn.dataset.minutes) : 25;
            const mode = activeBtn ? (activeBtn.dataset.mode || 'focus') : 'focus';"""

count = content.count(old_start)
if count > 0:
    content = content.replace(old_start, new_start)
    changes += count
    print(f"OK: Fix 2 - Start button fallback selector fixed ({count} occurrences)")
else:
    print("ERROR: Fix 2 - Could not find start button fallback")


# === Fix 3: Reset fallback selector ===
old_reset = "        const activeBtn = document.querySelector('.pomodoro-mode-btn.active');\n        const mins = activeBtn ? parseInt(activeBtn.dataset.minutes) : 25;"
new_reset = "        const activeBtn = document.querySelector('.pomodoro-preset.active');\n        const mins = activeBtn ? parseInt(activeBtn.dataset.minutes) : 25;"

if old_reset in content:
    content = content.replace(old_reset, new_reset)
    changes += 1
    print("OK: Fix 3 - Reset fallback selector fixed")
else:
    print("WARN: Fix 3 - Reset fallback not found (may already be fixed)")


# === Fix 4: API call parameter order in _onPomodoroComplete ===
old_api = """        if (state.stage === 'focus') {
            toast.success(`🎉 完成了一个 ${state.focusMinutes} 分钟的番茄钟！`);
            try {
                await api.completePomodoro({
                    task_id: state.taskId,
                    actual_minutes: state.focusMinutes
                });
                await this.refresh();
            } catch (err) {
                console.error("记录番茄钟失败:", err);
                toast.error("未能记录番茄钟，但计时已完成");
            }"""

new_api = """        if (state.stage === 'focus') {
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
            }"""

if old_api in content:
    content = content.replace(old_api, new_api)
    changes += 1
    print("OK: Fix 4 - API call parameter order fixed")
else:
    print("ERROR: Fix 4 - Could not find API call")


# === Fix 5: Modal mode tab - add focus preset binding ===
# Add pfm-focus-preset binding inside _bindPomodoroModalEvents

old_modal_bind = """        // 历史筛选
        document.getElementById('pfm-history-period')?.addEventListener('change', () => this._loadModalHistory());
        document.getElementById('pfm-history-task')?.addEventListener('change', () => this._loadModalHistory());
    },"""

new_modal_bind = """        // 弹窗内专注时长预设按钮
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
    },"""

if old_modal_bind in content:
    content = content.replace(old_modal_bind, new_modal_bind)
    changes += 1
    print("OK: Fix 5 - Modal focus preset binding added")
else:
    print("ERROR: Fix 5 - Could not find modal bind insertion point")


# === Fix 6: loadHistory - merge pomodoro events ===
old_history = """    async loadHistory() {
        const onlyDone = document.getElementById('hist-only-done')?.checked ?? true;
        const limit = parseInt(document.getElementById('hist-limit')?.value || '50');
        try {
            const history = await api.getHistory({ only_completed: onlyDone, limit });
            const container = document.getElementById('history-list');
            if (!history || history.length === 0) {
                container.innerHTML = '<div class="empty-state"><div class="icon">📝</div><p>暂无历史记录。修改任务状态后会自动记录在此。</p></div>';
                return;
            }
            document.getElementById('history-count').textContent = `共 ${history.length} 条记录`;
            container.innerHTML = history.map(h => {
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
    },"""

new_history = """    async loadHistory() {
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
    },"""

if old_history in content:
    content = content.replace(old_history, new_history)
    changes += 1
    print("OK: Fix 6 - loadHistory merged with pomodoro events")
else:
    print("ERROR: Fix 6 - Could not find loadHistory")


# === Fix 7: Modal reset button fallback selector ===
old_modal_reset = """            const activeTab = document.querySelector('.pfm-mode-tab.active');
            const mins = activeTab ? parseInt(activeTab.dataset.minutes) : 25;
            this.pomodoroState = {
                ...(this.pomodoroState || {}),
                totalSeconds: mins * 60,
                remainingSeconds: mins * 60,
                running: false,
            };
            this._savePomodoroState();
            this._updatePomodoroDisplay();
            this._updateModalDisplay();
        });"""

new_modal_reset = """            const activeTab = document.querySelector('.pfm-mode-tab.active');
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
        });"""

if old_modal_reset in content:
    content = content.replace(old_modal_reset, new_modal_reset)
    changes += 1
    print("OK: Fix 7 - Modal reset button uses focus preset")
else:
    print("WARN: Fix 7 - Could not find modal reset (may not be critical)")


# === Fix 8: Modal start button - pick minutes from focus preset ===
old_modal_start = """            const activeTab = document.querySelector('.pfm-mode-tab.active');
            const mins = activeTab ? parseInt(activeTab.dataset.minutes) : 25;
            const mode = activeTab ? activeTab.dataset.mode : 'focus';
            this.pomodoroState = {
                taskId: taskId || null,
                stage: mode === 'focus' ? 'focus' : 'break',
                focusMinutes: mins,
                totalSeconds: mins * 60,
                remainingSeconds: mins * 60,
                running: false,
            };
            this._startPomodoroTimer();
        });"""

new_modal_start = """            const activeTab = document.querySelector('.pfm-mode-tab.active');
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
        });"""

if old_modal_start in content:
    content = content.replace(old_modal_start, new_modal_start)
    changes += 1
    print("OK: Fix 8 - Modal start button uses focus preset")
else:
    print("WARN: Fix 8 - Could not find modal start (may not be critical)")


with open(filepath, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"\nDone! Applied {changes} fixes total.")
