# 🥬 诸葛菜重构

> 在不改变应用功能、启动方式和主要兼容入口的前提下，对原 `诸葛菜` 项目做了一次“结构重整型”重构。

## 项目定位

这份目录是原项目的重构副本，目标是把以下几类内容明确拆开：

- `backend/`：当前主线后端，仍然保持 `python -m uvicorn backend.main:app ...` 的启动方式
- `frontend/`：当前主线前端静态资源
- `data/`：运行期数据库文件
- `runtime/`：日志等运行时产物
- `legacy/`：保留的旧版 Streamlit 实现与历史测试
- `docs/`：审查报告、技能文档等非运行代码

原 `诸葛菜` 目录未被修改；本目录是新的整理版本。

## 功能概览

主应用仍然是 `FastAPI + 原生 HTML/CSS/JS + SQLite`，功能与原项目保持一致：

- 用户注册、登录、JWT 鉴权、资料维护、修改密码
- 任务 CRUD、搜索、筛选、分组、四象限管理
- 分类管理、日程概览、截止时间、提醒与自动升级紧急
- 重复任务生成、番茄钟、数据统计、CSV 导出
- 周报、AI 周报点评、完成历史、桌面弹窗

同时保留旧版 `Streamlit` 单体实现，方便历史兼容和回归参考。

## 新结构

```text
诸葛菜重构/
├── backend/
│   ├── main.py                    # 兼容入口，仍可作为 uvicorn 启动点
│   ├── auth.py / db.py / ...      # 兼容导出层，保证旧导入路径可用
│   ├── requirements.txt
│   └── app/
│       ├── core/
│       │   └── factory.py         # FastAPI 应用工厂
│       ├── entrypoints/
│       │   └── api.py             # 实际 API 入口
│       ├── infrastructure/
│       │   ├── database.py        # SQLite 连接、建表、迁移
│       │   ├── logging_std.py
│       │   └── logging_loguru.py
│       ├── models/
│       │   └── schemas.py
│       ├── routers/
│       │   ├── auth.py
│       │   ├── categories.py
│       │   └── tasks.py
│       └── services/
│           └── ai_review.py
├── frontend/
│   ├── index.html
│   ├── popup.html                 # 兼容跳转页
│   ├── assets/
│   │   ├── css/
│   │   ├── js/
│   │   └── media/
│   └── pages/
│       └── popup.html
├── data/
│   └── productivity_manager.db
├── runtime/
│   └── logs/
├── legacy/
│   ├── streamlit/
│   │   ├── app_main.py
│   │   └── requirements.txt
│   └── tests/
├── docs/
│   ├── reports/
│   └── guides/
├── tests/
├── app.py                         # 兼容入口，仍可 import app
├── requirements.txt              # 兼容入口，转向 legacy/streamlit/requirements.txt
├── project_paths.py              # 全局路径常量
└── 启动.bat
```

## 运行方式

### FastAPI 主线

```bash
cd 诸葛菜重构
pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

访问地址：

```text
http://localhost:8000
```

### Windows 启动

```bat
启动.bat
```

### Legacy Streamlit

```bash
cd 诸葛菜重构
pip install -r requirements.txt
streamlit run app.py
```

## 重构原则

- 不改原项目目录
- 不改 API 路径与主线启动命令
- 不改前端页面功能与用户流程
- 把“运行代码、遗留代码、数据、日志、文档”分区
- 对外保留兼容入口，对内改成更清晰的包结构

## 测试

```bash
cd 诸葛菜重构
python -m pytest tests/
python -m pytest tests/ -m unit
python -m pytest tests/ -m integration
```

单元测试仍主要覆盖当前 FastAPI 主线；`legacy/` 中的测试为历史参考用例。
