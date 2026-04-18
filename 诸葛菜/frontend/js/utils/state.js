// utils/state.js — 简单状态管理

const state = {
    charts: {},
    editingTaskId: null,
    categories: [],
    pomodoroState: null,
    _pomodoroTicker: null,
    _taskSnapshot: null,
    _bound: false,
    _taskSubTab: 'all',
    _quadBubbles: [],
    _quadAnimFrame: null,
    _popupWindow: null,
    _broadcastChannel: null,
    _wrOffset: 0,
    _wrBound: false,
};

export default state;
