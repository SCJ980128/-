# 诸葛菜 EXE 打包说明

## 文件说明

| 文件 | 用途 |
|------|------|
| `launcher.py` | EXE 入口脚本（启动服务 + 打开浏览器） |
| `zhugecai.spec` | PyInstaller 打包配置 |
| `打包.bat` | 一键打包脚本 |

## 使用方法

### 方式一：双击打包
直接双击 `打包.bat`，等待完成即可。

### 方式二：命令行打包
```bash
cd build_exe
pyinstaller --clean zhugecai.spec
```

### 输出
打包后的 EXE 位于 `build_exe/dist/诸葛菜.exe`

## 分发给别人

只需发送 **`诸葛菜.exe`** 这一个文件，对方：
1. 双击运行
2. 浏览器自动打开 `http://localhost:8000`
3. 关闭黑色窗口即停止服务

数据库文件 `productivity_manager.db` 和 `logs/` 日志目录会自动创建在 EXE 旁边。
