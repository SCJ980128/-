---
description: FastAPI + 原生 H5 前后端分离项目的开发、测试与部署流程
---

# FastAPI + H5 前后端分离开发 Skill

## 1. 项目结构约定

```
项目根目录/
├── backend/          # FastAPI 后端
│   ├── __init__.py
│   ├── main.py       # 应用入口 + 静态文件挂载
│   ├── db.py         # 数据库配置与初始化
│   ├── auth.py       # JWT 认证路由
│   ├── tasks.py      # 业务路由
│   └── schemas.py    # Pydantic 请求/响应模型
├── frontend/         # 原生 H5 前端
│   ├── index.html
│   ├── css/style.css
│   └── js/
│       ├── api.js    # API 封装层（JWT 拦截）
│       ├── auth.js   # 登录/注册逻辑
│       └── app.js    # 主应用逻辑
├── tests/unit/       # Pytest 单元测试
│   ├── conftest.py   # 共享 fixture
│   ├── test_auth.py
│   └── test_tasks.py
└── 启动.bat          # Windows 一键启动
```

## 2. 后端开发要点

### 2.1 FastAPI 静态文件托管（单端口部署）
```python
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

app.mount("/css", StaticFiles(directory="frontend/css"), name="css")
app.mount("/js",  StaticFiles(directory="frontend/js"),  name="js")

@app.get("/")
def index():
    return FileResponse("frontend/index.html")
```

### 2.2 JWT 认证
- 使用 `pyjwt` 生成 Token
- 密码哈希使用 `PBKDF2-HMAC-SHA256 + 随机盐`
- 路由依赖注入 `get_current_user_id`

### 2.3 CSV 导出中文文件名
```python
from urllib.parse import quote
encoded = quote("中文文件名.csv")
headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{encoded}"}
```
> ⚠️ 直接在 `Content-Disposition` 中使用中文会导致 `latin-1` 编码错误

### 2.4 启动命令
```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

## 3. 前端开发要点

### 3.1 API 封装层（统一 JWT + 错误拦截）
```javascript
const api = {
    _headers() { return { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }; },
    async _fetch(url, opts) {
        const res = await fetch(url, { ...opts, headers: this._headers() });
        if (res.status === 401) { /* 跳转登录 */ }
        if (!res.ok) throw new Error((await res.json()).detail);
        return res.json();
    }
};
```

### 3.2 HTML5 Drag and Drop
```javascript
// 拖拽源
card.addEventListener('dragstart', e => {
    e.dataTransfer.setData('text/plain', card.dataset.taskId);
    e.dataTransfer.effectAllowed = 'move';
});

// 放置目标
zone.addEventListener('dragover', e => { e.preventDefault(); });
zone.addEventListener('drop', async e => {
    const taskId = e.dataTransfer.getData('text/plain');
    await api.updateTask(taskId, { quadrant: newQuadrant });
});
```

### 3.3 Chart.js 图表
- **甜甜圈图**：`type: 'doughnut'`，配合 `cutout: '55%'`
- **柱状图**：`type: 'bar'`，配合 `borderRadius: 6` 圆角效果
- **重要**：切换 Tab 前 `chart.destroy()` 避免内存泄漏

## 4. Pytest 测试要点

### 4.1 conftest.py 核心 fixture
```python
import tempfile, os

# 临时数据库隔离
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
import backend.db as _db_module
_db_module.DB_PATH = _tmp_db.name

@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c: yield c

@pytest.fixture(scope="session")
def auth_headers(test_user):
    return {"Authorization": f"Bearer {test_user['token']}"}
```

### 4.2 测试用户名冲突问题
```python
# 使用时间戳生成唯一用户名，避免与其他测试文件冲突
_TEST_USERNAME = f"ut_{int(time.time())}"
```

### 4.3 运行测试
```bash
python -m pytest tests/unit/ -v --tb=short
```

## 5. Git 推送到 Gitee
```bash
# 初始化并关联远程仓库
git init
git remote add origin https://gitee.com/用户名/仓库名.git

# 提交并推送到 main 分支
git add -A
git commit -m "feat: 功能描述"
git push origin HEAD:main
```

## 6. 常见问题

| 问题 | 解决方案 |
|------|----------|
| 端口被占用 | `taskkill /F /IM python.exe` 或换端口 `--port 8001` |
| `ModuleNotFoundError: fastapi` | 确认 conda 环境正确：`conda activate base` |
| CSV 导出中文文件名报错 | 用 `urllib.parse.quote()` 编码文件名 |
| Git LF/CRLF 警告 | 无害警告，不影响代码 |
| pytest fixture 用户名冲突 | 使用 `f"ut_{int(time.time())}"` 动态生成 |
