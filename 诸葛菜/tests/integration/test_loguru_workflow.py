# -*- coding: utf-8 -*-
"""
test_loguru_workflow.py — loguru 日志模块集成测试

使用真实 SQLite 数据库文件（非内存数据库），验证 loguru 日志在完整业务
流程中的记录行为。通过 monkey-patch 将业务模块的 logger 切换为 loguru
版本，验证日志输出与业务操作的一致性。

覆盖测试场景：
- test_task_lifecycle_logging:  任务完整生命周期中的日志记录（添加→查询→更新→删除）
- test_task_filtering_logging:  任务筛选功能中的日志记录（按分类/象限筛选）

每个测试函数完全独立，使用独立的数据库文件和日志文件，测试后自动清理。

注意：业务模块使用 logging 风格的 %s/%d 占位符，loguru 不会自动解析
这类占位符（loguru 使用 {} 风格）。因此 loguru 会将格式模板原样写入
日志文件。测试断言基于格式模板关键词而非具体参数值。
"""

import os

import pytest
from unittest.mock import patch


# ── 辅助 fixture ─────────────────────────────────────────────────


@pytest.fixture()
def loguru_env(tmp_path):
    """
    为每个测试创建独立的 loguru 日志环境。

    配置 loguru 输出到临时日志文件，便于断言日志内容。
    返回 (loguru_logger, log_file_path)。
    """
    from backend.logger_loguru import reset_logging, setup_logging

    reset_logging()
    log_dir = str(tmp_path / "logs")
    log_file = os.path.join(log_dir, "integration_loguru.log")
    logger = setup_logging(level="INFO", log_dir=log_dir, log_file=log_file)
    yield logger, log_file
    reset_logging()


def _read_log(log_file: str) -> str:
    """读取日志文件全部内容。"""
    if not os.path.isfile(log_file):
        return ""
    with open(log_file, "r", encoding="utf-8") as f:
        return f.read()


def _count_occurrences(text: str, keyword: str) -> int:
    """统计关键词在文本中出现的次数。"""
    return text.count(keyword)


# ── 集成测试 ─────────────────────────────────────────────────────


@pytest.mark.integration
class TestLoguruWorkflow:
    """loguru 日志在完整业务场景中的集成测试。"""

    # ════════════════════════════════════════════════════════════════
    #  测试 1：任务完整生命周期中的日志记录
    # ════════════════════════════════════════════════════════════════

    def test_task_lifecycle_logging(self, client, auth_headers, loguru_env):
        """
        测试任务完整生命周期中 loguru 的日志记录。

        验证每个关键业务步骤都产生了对应的日志条目：
        Step 1 — 添加任务：应记录 "添加任务" 和 "任务添加成功" INFO 日志
        Step 2 — 查询任务：应记录 "查询任务列表" INFO 日志
        Step 3 — 更新任务：应记录 "更新任务" 和 "任务更新成功" INFO 日志
        Step 4 — 删除任务：应记录 "删除任务" 和 "任务删除成功" INFO 日志
        Step 5 — 删除不存在的任务：应记录 WARNING 日志
        Step 6 — 验证模块标识：日志中应包含 "tasks" 模块名
        """
        from backend.logger_loguru import get_logger

        loguru_tasks_logger = get_logger("tasks")

        with patch("backend.tasks.logger", loguru_tasks_logger):

            _, log_file = loguru_env

            # ── Step 1：添加任务 → 验证日志 ──────────────────────
            add_resp = client.post("/api/tasks", headers=auth_headers, json={
                "title": "日志生命周期测试任务",
                "description": "验证 loguru 日志记录完整性",
                "category": "工作",
                "quadrant": 1,
            })
            assert add_resp.status_code == 200, f"添加任务失败: {add_resp.text}"
            task_id = add_resp.json()["id"]

            log_content = _read_log(log_file)
            assert "添加任务" in log_content, "添加任务时应记录日志"
            assert "任务添加成功" in log_content, "添加成功后应记录日志"
            assert "INFO" in log_content, "添加任务应为 INFO 级别"
            assert "tasks" in log_content, "日志应包含 tasks 模块标识"

            # ── Step 2：查询任务 → 验证日志 ──────────────────────
            list_resp = client.get("/api/tasks", headers=auth_headers)
            assert list_resp.status_code == 200
            tasks = list_resp.json()
            # 确认任务确实存在于返回列表中
            target = [t for t in tasks if t["id"] == task_id]
            assert len(target) == 1, "应在列表中找到刚添加的任务"

            log_content = _read_log(log_file)
            assert "查询任务列表" in log_content, "查询任务时应记录日志"
            assert _count_occurrences(log_content, "查询") >= 1, \
                "至少有一条查询日志"

            # ── Step 3：更新任务 → 验证日志 ──────────────────────
            update_resp = client.put(
                f"/api/tasks/{task_id}", headers=auth_headers,
                json={
                    "title": "已更新的日志测试任务",
                    "status": "进行中",
                },
            )
            assert update_resp.status_code == 200
            assert update_resp.json()["message"] == "任务已更新"

            log_content = _read_log(log_file)
            assert "更新任务" in log_content, "更新任务时应记录日志"
            assert "任务更新成功" in log_content, "更新成功后应记录日志"
            # 状态变更应被记录
            assert "任务状态变更" in log_content, "状态从待办→进行中应记录变更日志"

            # ── Step 4：删除任务 → 验证日志 ──────────────────────
            del_resp = client.delete(
                f"/api/tasks/{task_id}", headers=auth_headers,
            )
            assert del_resp.status_code == 200

            log_content = _read_log(log_file)
            assert "删除任务" in log_content, "删除任务时应记录日志"
            assert "任务删除成功" in log_content, "删除成功后应记录日志"

            # ── Step 5：重复删除 → 验证 WARNING 日志 ─────────────
            re_del_resp = client.delete(
                f"/api/tasks/{task_id}", headers=auth_headers,
            )
            assert re_del_resp.status_code == 404

            log_content = _read_log(log_file)
            assert "WARNING" in log_content, "删除不存在的任务应记录 WARNING"
            assert "删除失败" in log_content, \
                "WARNING 日志应包含删除失败信息"

            # ── Step 6：验证日志完整性 ───────────────────────────
            # 整个生命周期至少应有 6 条 tasks 模块日志
            tasks_log_count = _count_occurrences(log_content, "| tasks:")
            assert tasks_log_count >= 6, \
                f"整个生命周期至少应有 6 条 tasks 日志，实际 {tasks_log_count} 条"

    # ════════════════════════════════════════════════════════════════
    #  测试 2：任务筛选功能中的日志记录
    # ════════════════════════════════════════════════════════════════

    def test_task_filtering_logging(self, client, auth_headers, loguru_env):
        """
        测试任务筛选功能中 loguru 的日志记录。

        验证各种筛选操作产生了准确的日志：
        Step 1 — 准备数据：创建多分类、多象限的任务矩阵
        Step 2 — 按分类筛选：日志应记录查询操作
        Step 3 — 按象限筛选：日志应记录查询操作
        Step 4 — 组合筛选：日志条数应递增
        Step 5 — 分组查询：日志应记录分组操作
        Step 6 — 验证日志级别和模块标识一致性
        """
        from backend.logger_loguru import get_logger

        loguru_tasks_logger = get_logger("tasks")

        with patch("backend.tasks.logger", loguru_tasks_logger):

            _, log_file = loguru_env

            # ── Step 1：准备数据 — 清除默认任务并创建测试矩阵 ────
            default_tasks = client.get(
                "/api/tasks", headers=auth_headers,
            ).json()
            for t in default_tasks:
                client.delete(f"/api/tasks/{t['id']}", headers=auth_headers)

            test_tasks = [
                ("筛选测试-工作-Q1", "工作", 1),
                ("筛选测试-工作-Q2", "工作", 2),
                ("筛选测试-学习-Q1", "学习", 1),
                ("筛选测试-学习-Q2", "学习", 2),
                ("筛选测试-生活-Q3", "生活", 3),
            ]

            for title, category, quadrant in test_tasks:
                resp = client.post("/api/tasks", headers=auth_headers, json={
                    "title": title,
                    "category": category,
                    "quadrant": quadrant,
                })
                assert resp.status_code == 200, \
                    f"创建任务 '{title}' 失败: {resp.text}"

            # 记录数据准备完成后的日志行数作为基线
            baseline_log = _read_log(log_file)
            baseline_query_count = _count_occurrences(baseline_log, "查询任务列表")

            # ── Step 2：按分类筛选 ───────────────────────────────
            work_resp = client.get(
                "/api/tasks?category=工作", headers=auth_headers,
            )
            assert work_resp.status_code == 200
            work_tasks = work_resp.json()
            assert len(work_tasks) == 2, \
                f"工作分类应有 2 个任务，实际 {len(work_tasks)} 个"

            log_after_cat_filter = _read_log(log_file)
            cat_query_count = _count_occurrences(
                log_after_cat_filter, "查询任务列表",
            )
            assert cat_query_count > baseline_query_count, \
                "按分类筛选应新增查询日志"
            # 验证结果条数日志
            assert "查询到" in log_after_cat_filter, \
                "查询后应记录结果条数日志"

            # ── Step 3：按象限筛选 ───────────────────────────────
            q1_resp = client.get(
                "/api/tasks?quadrant=1", headers=auth_headers,
            )
            assert q1_resp.status_code == 200
            q1_tasks = q1_resp.json()
            assert len(q1_tasks) == 2, \
                f"象限 1 应有 2 个任务，实际 {len(q1_tasks)} 个"

            log_after_q_filter = _read_log(log_file)
            q_query_count = _count_occurrences(
                log_after_q_filter, "查询任务列表",
            )
            assert q_query_count > cat_query_count, \
                "按象限筛选应新增查询日志"

            # ── Step 4：组合筛选（分类 + 象限） ──────────────────
            combo_resp = client.get(
                "/api/tasks?category=学习&quadrant=2", headers=auth_headers,
            )
            assert combo_resp.status_code == 200
            combo_tasks = combo_resp.json()
            assert len(combo_tasks) == 1, \
                f"学习+象限2 应有 1 个任务，实际 {len(combo_tasks)} 个"
            assert combo_tasks[0]["title"] == "筛选测试-学习-Q2"

            log_after_combo = _read_log(log_file)
            combo_query_count = _count_occurrences(
                log_after_combo, "查询任务列表",
            )
            assert combo_query_count > q_query_count, \
                "组合筛选应新增查询日志"

            # 空结果筛选
            empty_resp = client.get(
                "/api/tasks?category=生活&quadrant=1", headers=auth_headers,
            )
            assert empty_resp.status_code == 200
            assert len(empty_resp.json()) == 0, "生活+象限1 应无任务"

            # ── Step 5：分组查询 ─────────────────────────────────
            grouped_resp = client.get(
                "/api/tasks/grouped?group_by=category", headers=auth_headers,
            )
            assert grouped_resp.status_code == 200
            grouped = grouped_resp.json()
            assert "工作" in grouped, "分组结果应包含工作分类"
            assert len(grouped["工作"]) == 2, "工作分组应有 2 个任务"

            log_after_grouped = _read_log(log_file)
            assert "查询分组任务" in log_after_grouped or \
                   "分组查询完成" in log_after_grouped, \
                "分组查询应记录日志"

            # ── Step 6：验证日志级别和模块标识一致性 ──────────────
            final_log = _read_log(log_file)

            # 所有日志行都应是 INFO 级别（筛选操作不应触发 WARNING）
            log_lines = [
                line for line in final_log.split("\n")
                if line.strip() and "| tasks:" in line
            ]
            assert len(log_lines) >= 5, \
                f"筛选相关日志至少应有 5 行，实际 {len(log_lines)} 行"

            for line in log_lines:
                assert "INFO" in line, \
                    f"筛选操作日志应为 INFO 级别，但发现: {line}"
                assert "tasks" in line, \
                    f"日志应包含 tasks 模块标识，但发现: {line}"
