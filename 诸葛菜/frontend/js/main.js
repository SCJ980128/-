// main.js — 应用入口 (ES Module)
// 按依赖顺序导入所有模块

import api from './api.js';
import auth from './auth.js';
import app from './app.js';
import calendarApp from './calendar.js';

// 确保全局可访问（供 HTML 内联事件和 popup.js 使用）
window.api = api;
window.auth = auth;
window.calendarApp = calendarApp;
