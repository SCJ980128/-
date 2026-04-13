# 🥬 诸葛菜 · 个人能效管理

> 一款基于 **FastAPI + 原生 HTML/CSS/JS + SQLite** 的个人任务管理工具，围绕艾森豪威尔四象限法组织任务优先级。

当前仓库的默认主线已经从早期的 `Streamlit` 单体重构为 `FastAPI + H5` 前后端分离架构。`app.py` 仍保留在仓库中，但属于遗留实现，不再是默认启动入口。

## 当前状态

- 当前主线版本：`v2.2`
- 默认启动入口：`backend/main.py`
- 默认访问地址：`http://localhost:8000`
- 认证方式：`JWT`
- 数据存储：`SQLite`
- 日志输出：`logs/zhugecai.log`

## 架构概览

```text
Browser
  └── frontend/index.html + css + js
        ├── auth.js       登录/注册
        ├── api.js        fetch 封装 + JWT 注入
        ├── app.js        主应用逻辑
        └── calendar.js   日历视图组件
                 │
                 ▼
FastAPI (backend/main.py)
  ├── auth.py            用户认证 / JWT / 资料管理
  ├── tasks.py           任务 CRUD / 搜索 / 统计 / 导出 / 历史 / 日程 / 重复任务
  ├── categories.py      自定义分类管理
  ├── schemas.py         Pydantic 请求/响应模型
  ├── db.py              SQLite 连接 / 建表 / 索引 / 迁移
  └── logger.py          日志配置
                 │
                 ▼
SQLite (productivity_manager.db)
```

FastAPI 会在启动时完成三件事：

- 初始化日志系统
- 初始化数据库与迁移
- 挂载 `frontend/` 目录为静态页面根路径

## 主要功能

| 模块 | 说明 |
|------|------|
| 用户系统 | 注册、登录、JWT 鉴权、昵称/邮箱维护、修改密码 |
| 任务管理 | 增删改查、标题校验、状态流转、搜索、筛选、分组展示 |
| 四象限视图 | 通过拖拽直接调整任务优先级 |
| 分类管理 | 用户级自定义分类，支持颜色标记 |
| 日程管理 | 截止日期、截止时间、提醒、自动升级紧急 |
| 重复任务 | `daily` / `weekly` / `monthly` 三种重复规则 |
| 日历视图 | 月历展示、有期限/无期限任务收纳、当日弹窗管理 |
| 番茄钟工作法 | 倒计时专注弹窗、自动休息流转、两步取消确认、后端记录、统计汇总 |
| 数据分析 | 首页仪表盘、状态/分类/象限统计、CSV 导出 |
| 个人周报 | 任意周视图切换、数据环比对比、每日完成趋势图、分类/象限分布饼图、最高产日等亮点提取 |
| 历史记录 | 记录任务状态变化历史 |
| 日志与测试 | 标准 logging、loguru 备选实现、单元/集成测试 |

## 技术栈

### 后端

| 技术 | 用途 |
|------|------|
| Python 3.10+ | 核心语言 |
| FastAPI | Web API |
| Uvicorn | ASGI 服务 |
| PyJWT | JWT 认证 |
| SQLite3 | 本地持久化 |
| logging / loguru | 日志系统 |

### 前端

| 技术 | 用途 |
|------|------|
| HTML5 | 页面结构 |
| CSS3 | 页面样式与日历布局 |
| JavaScript (ES6+) | 交互逻辑 |
| Chart.js | 仪表盘图表 |

## 快速启动

### 1. 安装依赖

```bash
pip install -r backend/requirements.txt
```

### 2. 启动服务

```bash
# 备注：必须在诸葛菜目录下执行，即 `cd 诸葛菜 && python -m uvicorn ...`
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

### 3. 浏览器访问

```text
http://localhost:8000
```

### 4. Windows 一键启动

```bat
启动.bat
```

## 测试

```bash
python -m pytest tests/
python -m pytest tests/ -m unit
python -m pytest tests/ -m integration
```

测试约定：

- `tests/unit/` 使用内存数据库 `:memory:` 做函数级隔离
- `tests/integration/` 使用独立临时 `.db` 文件验证完整链路
- 通过 `pytest.ini` 中的 `unit` / `integration` 标记区分测试类型

## 目录结构

```text
诸葛菜/
├── backend/
│   ├── main.py                   # FastAPI 应用入口
│   ├── db.py                     # 数据库连接、建表、迁移、常量
│   ├── auth.py                   # 注册、登录、JWT、用户资料
│   ├── tasks.py                  # 任务主业务
│   ├── categories.py             # 自定义分类 CRUD
│   ├── schemas.py                # Pydantic 模型
│   ├── logger.py                 # 标准 logging 实现
│   ├── logger_loguru.py          # loguru 备选实现
│   └── requirements.txt          # 后端依赖
├── frontend/
│   ├── index.html                # 单页应用入口
│   ├── css/
│   │   ├── style.css             # 全局样式
│   │   └── calendar.css          # 日历样式
│   └── js/
│       ├── api.js                # API 请求封装
│       ├── auth.js               # 登录/注册逻辑
│       ├── app.js                # 主界面逻辑
│       └── calendar.js           # 日历组件
├── tests/
│   ├── unit/                     # 单元测试
│   │   └── test_pomodoro.py      # 番茄钟功能单元测试
│   └── integration/              # 集成测试
├── logs/                         # 日志目录
├── productivity_manager.db       # SQLite 数据库文件
├── 启动.bat                      # Windows 启动脚本
├── app.py                        # 遗留 Streamlit 单体实现
├── requirements.txt              # 遗留 Streamlit 依赖
└── README.md
```

## 数据模型

数据库文件：`productivity_manager.db`

核心表如下：

- `users`：用户账号、密码哈希、昵称、邮箱
- `tasks`：任务主体，包含分类、象限、状态、截止日期、提醒、重复任务字段
- `categories`：用户自定义分类及颜色
- `task_history`：任务状态变更历史

其中 `tasks` 表当前除了基础 CRUD 字段，还包含：

- `pomodoro_estimate` / `pomodoro_completed`
- `due_date` / `due_time`
- `reminders`
- `auto_urgent_minutes`
- `recurrence_rule`
- `recurrence_end_date`
- `recurrence_id`

还有 `pomodoro_sessions` 表用于存储每个番茄钟完成记录（`task_id`、`user_id`、`actual_minutes`、`completed_at`）。

`db.py` 会在启动时自动做向后兼容迁移，为旧库补齐缺失字段和索引。

## API 概览

### 认证

- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET /api/auth/me`
- `PUT /api/auth/profile`
- `PUT /api/auth/password`

### 任务

- `POST /api/tasks`
- `GET /api/tasks`
- `GET /api/tasks/grouped`
- `PUT /api/tasks/{id}`
- `DELETE /api/tasks/{id}`
- `GET /api/tasks/search`
- `GET /api/tasks/schedule`
- `POST /api/tasks/check-urgent`
- `POST /api/tasks/sync-recurring`
- `GET /api/stats`
- `GET /api/export/csv`
- `GET /api/history`

### 番茄钟

- `POST /api/tasks/{id}/pomodoro/complete`
- `GET /api/pomodoro/summary`

### 分类

- `GET /api/categories`
- `POST /api/categories`
- `PUT /api/categories/{id}`
- `DELETE /api/categories/{id}`

## 开发说明

- 所有 SQL 都使用参数化占位符，避免拼接式注入风险
- 用户数据通过 `user_id` 进行隔离
- 登录态由前端保存在 `localStorage`，请求时由 `api.js` 自动注入 `Authorization: Bearer <token>`
- 日历视图通过日期范围查询任务，再由前端分组渲染
- 任务列表筛选目前是前后端混合模式：部分筛选走后端参数，部分在前端二次过滤

## 遗留实现说明

仓库中仍保留：

- `app.py`
- 根级 `requirements.txt`

这两部分属于旧版 `Streamlit + SQLite` 单体实现，仅用于历史兼容和参考。当前默认开发与运行入口应当始终以 `backend/ + frontend/` 为准。
