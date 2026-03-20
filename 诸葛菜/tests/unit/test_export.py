# -*- coding: utf-8 -*-
"""CSV 导出接口单元测试。"""

import app


class TestExportCSV:
    def test_export_contains_bom(self, uid):
        app.add_task(uid, "测试", "工作", 1)
        raw = app.export_tasks_csv(uid)
        assert raw.startswith(b"\xef\xbb\xbf"), "CSV 应以 UTF-8 BOM 开头"

    def test_export_has_chinese_headers(self, uid):
        app.add_task(uid, "测试", "工作", 1)
        text = app.export_tasks_csv(uid).decode("utf-8")
        assert "任务标题" in text
        assert "分类" in text
        assert "状态" in text

    def test_export_empty_only_header(self, uid):
        text = app.export_tasks_csv(uid).decode("utf-8")
        lines = text.strip().split("\n")
        assert len(lines) == 1

    def test_export_data_present(self, uid):
        app.add_task(uid, "我的报告", "工作", 1)
        text = app.export_tasks_csv(uid).decode("utf-8")
        assert "我的报告" in text

    def test_export_quadrant_readable_label(self, uid):
        app.add_task(uid, "任务", "工作", 1)
        text = app.export_tasks_csv(uid).decode("utf-8")
        assert "重要且紧急" in text

    def test_export_category_filter(self, uid):
        app.add_task(uid, "工作A", "工作", 1)
        app.add_task(uid, "学习A", "学习", 2)
        text = app.export_tasks_csv(uid, filter_category="工作").decode("utf-8")
        assert "工作A" in text
        assert "学习A" not in text

    def test_export_status_filter(self, uid):
        app.add_task(uid, "待办任务", "工作", 1)
        app.add_task(uid, "完成任务", "工作", 1)
        tid = app.get_all_tasks(uid)[1]["id"]
        app.update_task(uid, tid, status="已完成")
        text = app.export_tasks_csv(uid, filter_status="已完成").decode("utf-8")
        assert "完成任务" in text
        assert "待办任务" not in text

    def test_export_quadrant_filter(self, uid):
        app.add_task(uid, "紧急", "工作", 1)
        app.add_task(uid, "不急", "工作", 4)
        text = app.export_tasks_csv(uid, filter_quadrant=1).decode("utf-8")
        assert "紧急" in text
        assert "不急" not in text

    def test_export_isolation(self, two_users):
        alice, bob = two_users
        app.add_task(alice, "Alice报告", "工作", 1)
        app.add_task(bob, "Bob报告", "工作", 1)
        csv_a = app.export_tasks_csv(alice).decode("utf-8")
        assert "Alice报告" in csv_a
        assert "Bob报告" not in csv_a
