# -*- coding: utf-8 -*-
"""
test_regression.py —— 诸葛菜 用户体系回归测试套件
===================================================
测试目标：验证所有接口在引入用户体系后的功能正确性与数据隔离。
覆盖范围：密码安全、注册登录、用户管理、任务 CRUD 用户隔离、
         跨用户越权拦截、统计/搜索/导出/历史记录等全部接口。

运行方式：
    C:\\APP\\Anaconda\\python.exe test_regression.py
"""

import sys
import os
import io
import tempfile
import unittest
import builtins
from unittest.mock import MagicMock

# 强制标准输出使用 UTF-8
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# ══════════════════════════════════════════════════════════════════
#  Mock 外部依赖（Streamlit / Plotly），避免导入时执行 UI 渲染
# ══════════════════════════════════════════════════════════════════

_st = MagicMock()
_st.session_state = {
    "user": {"id": 0, "username": "mock", "nickname": "", "email": ""}
}
_st.cache_resource = lambda f: f

def _mock_columns(spec):
    n = len(spec) if hasattr(spec, "__len__") else int(spec)
    return [MagicMock() for _ in range(n)]

_st.columns = MagicMock(side_effect=_mock_columns)

def _mock_selectbox(label, options, **kwargs):
    opts = list(options) if hasattr(options, "__iter__") and not isinstance(options, str) else [options]
    idx = kwargs.get("index", 0)
    return opts[idx] if opts else None

_st.selectbox = MagicMock(side_effect=_mock_selectbox)
_st.form_submit_button = MagicMock(return_value=False)
_st.button = MagicMock(return_value=False)
_st.toggle = MagicMock(return_value=False)
_st.text_input = MagicMock(return_value="")
_st.text_area = MagicMock(return_value="")
_st.radio = MagicMock(return_value=1)
_st.tabs = MagicMock(return_value=[MagicMock(), MagicMock(), MagicMock()])

sys.modules["streamlit"] = _st
sys.modules["plotly"] = MagicMock()
sys.modules["plotly.graph_objects"] = MagicMock()

_orig_open = builtins.open

def _patched_open(file, *args, **kwargs):
    """拦截 brand.jpg 的 open 调用，返回假图片数据"""
    if isinstance(file, str) and "brand.jpg" in file:
        return io.BytesIO(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01")
    return _orig_open(file, *args, **kwargs)

builtins.open = _patched_open
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app  # noqa: E402

builtins.open = _orig_open

# ── 指向独立的临时测试数据库 ──────────────────────────────────
_test_db_fd, _test_db_path = tempfile.mkstemp(suffix=".db")
os.close(_test_db_fd)
app.DB_PATH = _test_db_path
app.init_db()


# ══════════════════════════════════════════════════════════════════
#  测试辅助工具
# ══════════════════════════════════════════════════════════════════

def _clear_all():
    """清空所有表数据，保留表结构"""
    conn = app.get_connection()
    cur = conn.cursor()
    for tbl in ("task_history", "tasks", "users"):
        cur.execute(f"DELETE FROM {tbl}")
    cur.execute(
        "DELETE FROM sqlite_sequence WHERE name IN ('users','tasks','task_history')"
    )
    conn.commit()
    conn.close()


def _quick_register(username, password="Test1234"):
    """快捷注册并返回 user_id"""
    ok, msg = app.register_user(username, password)
    assert ok, f"注册 {username} 失败: {msg}"
    user = app.login_user(username, password)
    assert user is not None, f"注册后登录 {username} 失败"
    return user["id"]


# ══════════════════════════════════════════════════════════════════
#  1. 密码哈希模块
# ══════════════════════════════════════════════════════════════════

class Test01_PasswordHashing(unittest.TestCase):

    def test_correct_password_passes(self):
        h = app.hash_password("MySecret123")
        self.assertTrue(app.verify_password("MySecret123", h))

    def test_wrong_password_rejected(self):
        h = app.hash_password("MySecret123")
        self.assertFalse(app.verify_password("WrongPass", h))

    def test_same_password_produces_different_hashes(self):
        h1 = app.hash_password("SamePass")
        h2 = app.hash_password("SamePass")
        self.assertNotEqual(h1, h2)

    def test_empty_password_handled(self):
        h = app.hash_password("")
        self.assertTrue(app.verify_password("", h))
        self.assertFalse(app.verify_password("notempty", h))


# ══════════════════════════════════════════════════════════════════
#  2. 注册输入校验
# ══════════════════════════════════════════════════════════════════

class Test02_ValidateRegisterInput(unittest.TestCase):

    def test_empty_username(self):
        ok, _ = app.validate_register_input("", "123456", "123456")
        self.assertFalse(ok)

    def test_username_too_short(self):
        ok, _ = app.validate_register_input("ab", "123456", "123456")
        self.assertFalse(ok)

    def test_username_too_long(self):
        ok, _ = app.validate_register_input("a" * 21, "123456", "123456")
        self.assertFalse(ok)

    def test_username_special_chars_rejected(self):
        ok, _ = app.validate_register_input("user@name!", "123456", "123456")
        self.assertFalse(ok)

    def test_password_too_short(self):
        ok, _ = app.validate_register_input("validuser", "12345", "12345")
        self.assertFalse(ok)

    def test_password_mismatch(self):
        ok, _ = app.validate_register_input("validuser", "123456", "654321")
        self.assertFalse(ok)

    def test_valid_ascii_input(self):
        ok, msg = app.validate_register_input("good_user", "Pass1234", "Pass1234")
        self.assertTrue(ok)
        self.assertEqual(msg, "")

    def test_valid_chinese_username(self):
        ok, _ = app.validate_register_input("测试用户", "Pass1234", "Pass1234")
        self.assertTrue(ok)


# ══════════════════════════════════════════════════════════════════
#  3. 用户注册 / 登录 / 资料管理
# ══════════════════════════════════════════════════════════════════

class Test03_UserRegistrationAndLogin(unittest.TestCase):

    def setUp(self):
        _clear_all()

    def test_register_success(self):
        ok, msg = app.register_user("newuser", "Pass1234")
        self.assertTrue(ok)
        self.assertIn("成功", msg)

    def test_register_creates_default_tasks(self):
        app.register_user("demo", "Pass1234")
        user = app.login_user("demo", "Pass1234")
        tasks = app.get_all_tasks(user["id"])
        self.assertGreaterEqual(len(tasks), 5, "新用户应自动获得默认示例任务")

    def test_register_duplicate_rejected(self):
        app.register_user("dup", "Pass1234")
        ok, msg = app.register_user("dup", "Other999")
        self.assertFalse(ok)
        self.assertIn("已被注册", msg)

    def test_login_success(self):
        app.register_user("loginok", "Pass1234")
        user = app.login_user("loginok", "Pass1234")
        self.assertIsNotNone(user)
        self.assertEqual(user["username"], "loginok")
        self.assertIn("id", user)

    def test_login_wrong_password(self):
        app.register_user("loginfail", "Pass1234")
        self.assertIsNone(app.login_user("loginfail", "WrongPass"))

    def test_login_nonexistent_user(self):
        self.assertIsNone(app.login_user("ghost", "Pass1234"))

    def test_get_user_by_id(self):
        app.register_user("iduser", "Pass1234", "我的昵称", "a@b.com")
        uid = app.login_user("iduser", "Pass1234")["id"]
        u = app.get_user_by_id(uid)
        self.assertEqual(u["username"], "iduser")
        self.assertEqual(u["nickname"], "我的昵称")
        self.assertEqual(u["email"], "a@b.com")

    def test_get_user_by_id_nonexistent(self):
        self.assertIsNone(app.get_user_by_id(99999))

    def test_update_profile(self):
        uid = _quick_register("profuser")
        app.update_user_profile(uid, nickname="新昵称", email="new@x.com")
        u = app.get_user_by_id(uid)
        self.assertEqual(u["nickname"], "新昵称")
        self.assertEqual(u["email"], "new@x.com")

    def test_change_password_success(self):
        uid = _quick_register("pwdok", "OldPass1")
        ok, _ = app.change_password(uid, "OldPass1", "NewPass2")
        self.assertTrue(ok)
        self.assertIsNone(app.login_user("pwdok", "OldPass1"))
        self.assertIsNotNone(app.login_user("pwdok", "NewPass2"))

    def test_change_password_wrong_old(self):
        uid = _quick_register("pwdfail", "Correct1")
        ok, msg = app.change_password(uid, "Wrong111", "NewPass2")
        self.assertFalse(ok)
        self.assertIn("原密码错误", msg)


# ══════════════════════════════════════════════════════════════════
#  4. 任务 CRUD —— 用户数据隔离与越权拦截
# ══════════════════════════════════════════════════════════════════

class Test04_TaskCRUD_UserIsolation(unittest.TestCase):

    def setUp(self):
        _clear_all()
        self.uid_a = _quick_register("alice")
        self.uid_b = _quick_register("bob")
        # 清除注册时的默认示例任务，从零开始
        conn = app.get_connection()
        conn.execute("DELETE FROM tasks")
        conn.execute("DELETE FROM task_history")
        conn.commit()
        conn.close()

    # ── add_task ──────────────────────────────────────────────────

    def test_add_task_binds_to_user(self):
        app.add_task(self.uid_a, "Alice的任务", "工作", 1)
        self.assertEqual(len(app.get_all_tasks(self.uid_a)), 1)
        self.assertEqual(len(app.get_all_tasks(self.uid_b)), 0)

    def test_add_task_fields_stored(self):
        app.add_task(self.uid_a, "报告", "工作", 1, "Q1季度报告")
        t = app.get_all_tasks(self.uid_a)[0]
        self.assertEqual(t["title"], "报告")
        self.assertEqual(t["category"], "工作")
        self.assertEqual(t["quadrant"], 1)
        self.assertEqual(t["description"], "Q1季度报告")
        self.assertEqual(t["status"], "待办")

    # ── get_all_tasks ─────────────────────────────────────────────

    def test_get_all_tasks_isolation(self):
        app.add_task(self.uid_a, "A1", "工作", 1)
        app.add_task(self.uid_a, "A2", "学习", 2)
        app.add_task(self.uid_b, "B1", "生活", 3)
        self.assertEqual(len(app.get_all_tasks(self.uid_a)), 2)
        self.assertEqual(len(app.get_all_tasks(self.uid_b)), 1)

    # ── update_task ───────────────────────────────────────────────

    def test_update_own_task(self):
        app.add_task(self.uid_a, "原标题", "工作", 1)
        tid = app.get_all_tasks(self.uid_a)[0]["id"]
        app.update_task(self.uid_a, tid, title="新标题", status="进行中")
        t = app.get_all_tasks(self.uid_a)[0]
        self.assertEqual(t["title"], "新标题")
        self.assertEqual(t["status"], "进行中")

    def test_update_cross_user_blocked(self):
        """Bob 不能修改 Alice 的任务"""
        app.add_task(self.uid_a, "Alice的任务", "工作", 1)
        tid = app.get_all_tasks(self.uid_a)[0]["id"]
        app.update_task(self.uid_b, tid, title="被篡改")
        self.assertEqual(app.get_all_tasks(self.uid_a)[0]["title"], "Alice的任务")

    # ── delete_task ───────────────────────────────────────────────

    def test_delete_own_task(self):
        app.add_task(self.uid_a, "要删的", "工作", 1)
        tid = app.get_all_tasks(self.uid_a)[0]["id"]
        app.delete_task(self.uid_a, tid)
        self.assertEqual(len(app.get_all_tasks(self.uid_a)), 0)

    def test_delete_cross_user_blocked(self):
        """Bob 不能删除 Alice 的任务"""
        app.add_task(self.uid_a, "Alice的任务", "工作", 1)
        tid = app.get_all_tasks(self.uid_a)[0]["id"]
        app.delete_task(self.uid_b, tid)
        self.assertEqual(len(app.get_all_tasks(self.uid_a)), 1)


# ══════════════════════════════════════════════════════════════════
#  5. 统计接口用户隔离
# ══════════════════════════════════════════════════════════════════

class Test05_Statistics_UserIsolation(unittest.TestCase):

    def setUp(self):
        _clear_all()
        self.uid_a = _quick_register("stat_a")
        self.uid_b = _quick_register("stat_b")
        conn = app.get_connection()
        conn.execute("DELETE FROM tasks")
        conn.commit()
        conn.close()

    def test_total_isolation(self):
        app.add_task(self.uid_a, "A1", "工作", 1)
        app.add_task(self.uid_a, "A2", "学习", 2)
        app.add_task(self.uid_b, "B1", "生活", 3)
        self.assertEqual(app.get_statistics(self.uid_a)["total"], 2)
        self.assertEqual(app.get_statistics(self.uid_b)["total"], 1)

    def test_category_stats_isolation(self):
        app.add_task(self.uid_a, "A1", "工作", 1)
        app.add_task(self.uid_a, "A2", "工作", 2)
        app.add_task(self.uid_b, "B1", "工作", 1)
        sa = app.get_statistics(self.uid_a)
        sb = app.get_statistics(self.uid_b)
        self.assertEqual(sa["by_category"]["工作"], 2)
        self.assertEqual(sb["by_category"]["工作"], 1)

    def test_quadrant_stats_isolation(self):
        app.add_task(self.uid_a, "A1", "工作", 1)
        app.add_task(self.uid_a, "A2", "学习", 1)
        app.add_task(self.uid_b, "B1", "生活", 2)
        sa = app.get_statistics(self.uid_a)
        sb = app.get_statistics(self.uid_b)
        self.assertEqual(sa["by_quadrant"]["🔴 重要且紧急"], 2)
        self.assertEqual(sa["by_quadrant"]["🟡 重要不紧急"], 0)
        self.assertEqual(sb["by_quadrant"]["🔴 重要且紧急"], 0)
        self.assertEqual(sb["by_quadrant"]["🟡 重要不紧急"], 1)

    def test_empty_user_statistics(self):
        stats = app.get_statistics(self.uid_a)
        self.assertEqual(stats["total"], 0)
        for v in stats["by_category"].values():
            self.assertEqual(v, 0)


# ══════════════════════════════════════════════════════════════════
#  6. 分组筛选接口用户隔离
# ══════════════════════════════════════════════════════════════════

class Test06_TasksGrouped_UserIsolation(unittest.TestCase):

    def setUp(self):
        _clear_all()
        self.uid_a = _quick_register("grp_a")
        self.uid_b = _quick_register("grp_b")
        conn = app.get_connection()
        conn.execute("DELETE FROM tasks")
        conn.commit()
        conn.close()

    def _total(self, groups):
        return sum(len(v) for v in groups.values())

    def test_basic_isolation(self):
        app.add_task(self.uid_a, "A1", "工作", 1)
        app.add_task(self.uid_b, "B1", "工作", 1)
        ga = app.get_tasks_grouped(self.uid_a, "category", "全部", "全部", None)
        gb = app.get_tasks_grouped(self.uid_b, "category", "全部", "全部", None)
        self.assertEqual(self._total(ga), 1)
        self.assertEqual(self._total(gb), 1)

    def test_filter_by_status(self):
        app.add_task(self.uid_a, "A1", "工作", 1)
        app.add_task(self.uid_a, "A2", "工作", 2)
        tid = app.get_all_tasks(self.uid_a)[0]["id"]
        app.update_task(self.uid_a, tid, status="已完成")
        g = app.get_tasks_grouped(self.uid_a, "category", "已完成", "全部", None)
        self.assertEqual(self._total(g), 1)

    def test_filter_by_category(self):
        app.add_task(self.uid_a, "A1", "工作", 1)
        app.add_task(self.uid_a, "A2", "学习", 2)
        g = app.get_tasks_grouped(self.uid_a, "quadrant", "全部", "学习", None)
        self.assertEqual(self._total(g), 1)

    def test_filter_by_quadrant(self):
        app.add_task(self.uid_a, "A1", "工作", 1)
        app.add_task(self.uid_a, "A2", "工作", 2)
        g = app.get_tasks_grouped(self.uid_a, "category", "全部", "全部", 1)
        self.assertEqual(self._total(g), 1)

    def test_combined_filters(self):
        app.add_task(self.uid_a, "目标", "工作", 1)
        app.add_task(self.uid_a, "干扰1", "学习", 1)
        app.add_task(self.uid_a, "干扰2", "工作", 2)
        g = app.get_tasks_grouped(self.uid_a, "status", "全部", "工作", 1)
        self.assertEqual(self._total(g), 1)
        titles = [t["title"] for tl in g.values() for t in tl]
        self.assertIn("目标", titles)


# ══════════════════════════════════════════════════════════════════
#  7. 搜索接口用户隔离
# ══════════════════════════════════════════════════════════════════

class Test07_Search_UserIsolation(unittest.TestCase):

    def setUp(self):
        _clear_all()
        self.uid_a = _quick_register("search_a")
        self.uid_b = _quick_register("search_b")
        conn = app.get_connection()
        conn.execute("DELETE FROM tasks")
        conn.commit()
        conn.close()

    def test_search_isolates_users(self):
        app.add_task(self.uid_a, "Python学习计划", "学习", 2)
        app.add_task(self.uid_b, "Python进阶课程", "学习", 2)
        ra = app.search_tasks(self.uid_a, "Python")
        rb = app.search_tasks(self.uid_b, "Python")
        self.assertEqual(len(ra), 1)
        self.assertEqual(ra[0]["title"], "Python学习计划")
        self.assertEqual(len(rb), 1)
        self.assertEqual(rb[0]["title"], "Python进阶课程")

    def test_search_matches_description(self):
        app.add_task(self.uid_a, "任务X", "工作", 1, "关键信息在描述里")
        r = app.search_tasks(self.uid_a, "关键信息")
        self.assertEqual(len(r), 1)

    def test_search_empty_keyword(self):
        self.assertEqual(app.search_tasks(self.uid_a, ""), [])
        self.assertEqual(app.search_tasks(self.uid_a, "   "), [])

    def test_search_no_match(self):
        app.add_task(self.uid_a, "苹果", "生活", 4)
        self.assertEqual(len(app.search_tasks(self.uid_a, "香蕉")), 0)


# ══════════════════════════════════════════════════════════════════
#  8. CSV 导出接口用户隔离
# ══════════════════════════════════════════════════════════════════

class Test08_ExportCSV_UserIsolation(unittest.TestCase):

    def setUp(self):
        _clear_all()
        self.uid_a = _quick_register("csv_a")
        self.uid_b = _quick_register("csv_b")
        conn = app.get_connection()
        conn.execute("DELETE FROM tasks")
        conn.commit()
        conn.close()

    def test_export_isolates_users(self):
        app.add_task(self.uid_a, "Alice的报告", "工作", 1)
        app.add_task(self.uid_b, "Bob的报告", "工作", 1)
        csv_a = app.export_tasks_csv(self.uid_a).decode("utf-8")
        csv_b = app.export_tasks_csv(self.uid_b).decode("utf-8")
        self.assertIn("Alice的报告", csv_a)
        self.assertNotIn("Bob的报告", csv_a)
        self.assertIn("Bob的报告", csv_b)
        self.assertNotIn("Alice的报告", csv_b)

    def test_export_with_category_filter(self):
        app.add_task(self.uid_a, "工作A", "工作", 1)
        app.add_task(self.uid_a, "学习A", "学习", 2)
        csv_text = app.export_tasks_csv(self.uid_a, filter_category="工作").decode("utf-8")
        self.assertIn("工作A", csv_text)
        self.assertNotIn("学习A", csv_text)

    def test_export_with_status_filter(self):
        app.add_task(self.uid_a, "待办任务", "工作", 1)
        app.add_task(self.uid_a, "完成任务", "工作", 1)
        tid = app.get_all_tasks(self.uid_a)[1]["id"]
        app.update_task(self.uid_a, tid, status="已完成")
        csv_text = app.export_tasks_csv(self.uid_a, filter_status="已完成").decode("utf-8")
        self.assertIn("完成任务", csv_text)
        self.assertNotIn("待办任务", csv_text)

    def test_export_contains_bom(self):
        app.add_task(self.uid_a, "测试", "工作", 1)
        raw = app.export_tasks_csv(self.uid_a)
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "CSV 应以 UTF-8 BOM 开头")

    def test_export_empty(self):
        csv_text = app.export_tasks_csv(self.uid_a).decode("utf-8")
        lines = csv_text.strip().split("\n")
        self.assertEqual(len(lines), 1, "无数据时 CSV 应只有表头行")


# ══════════════════════════════════════════════════════════════════
#  9. 任务历史记录用户隔离
# ══════════════════════════════════════════════════════════════════

class Test09_TaskHistory_UserIsolation(unittest.TestCase):

    def setUp(self):
        _clear_all()
        self.uid_a = _quick_register("hist_a")
        self.uid_b = _quick_register("hist_b")
        conn = app.get_connection()
        conn.execute("DELETE FROM tasks")
        conn.execute("DELETE FROM task_history")
        conn.commit()
        conn.close()

    def test_status_change_creates_history(self):
        app.add_task(self.uid_a, "任务X", "工作", 1)
        tid = app.get_all_tasks(self.uid_a)[0]["id"]
        app.update_task(self.uid_a, tid, status="进行中")
        h = app.get_task_history(self.uid_a)
        self.assertEqual(len(h), 1)
        self.assertEqual(h[0]["old_status"], "待办")
        self.assertEqual(h[0]["new_status"], "进行中")
        self.assertEqual(h[0]["task_title"], "任务X")

    def test_same_status_no_history(self):
        """状态未变更时不应写入历史"""
        app.add_task(self.uid_a, "任务Y", "工作", 1)
        tid = app.get_all_tasks(self.uid_a)[0]["id"]
        app.update_task(self.uid_a, tid, status="待办")
        self.assertEqual(len(app.get_task_history(self.uid_a)), 0)

    def test_history_isolation(self):
        app.add_task(self.uid_a, "A任务", "工作", 1)
        app.add_task(self.uid_b, "B任务", "工作", 1)
        tid_a = app.get_all_tasks(self.uid_a)[0]["id"]
        tid_b = app.get_all_tasks(self.uid_b)[0]["id"]
        app.update_task(self.uid_a, tid_a, status="已完成")
        app.update_task(self.uid_b, tid_b, status="进行中")
        ha = app.get_task_history(self.uid_a)
        hb = app.get_task_history(self.uid_b)
        self.assertEqual(len(ha), 1)
        self.assertEqual(ha[0]["new_status"], "已完成")
        self.assertEqual(len(hb), 1)
        self.assertEqual(hb[0]["new_status"], "进行中")

    def test_history_only_completed_filter(self):
        app.add_task(self.uid_a, "任务Z", "工作", 1)
        tid = app.get_all_tasks(self.uid_a)[0]["id"]
        app.update_task(self.uid_a, tid, status="进行中")
        app.update_task(self.uid_a, tid, status="已完成")
        all_h = app.get_task_history(self.uid_a, only_completed=False)
        done_h = app.get_task_history(self.uid_a, only_completed=True)
        self.assertEqual(len(all_h), 2)
        self.assertEqual(len(done_h), 1)
        self.assertEqual(done_h[0]["new_status"], "已完成")

    def test_history_limit(self):
        app.add_task(self.uid_a, "任务W", "工作", 1)
        tid = app.get_all_tasks(self.uid_a)[0]["id"]
        for s in ["进行中", "已完成", "待办", "进行中", "已完成"]:
            app.update_task(self.uid_a, tid, status=s)
        h = app.get_task_history(self.uid_a, limit=3)
        self.assertEqual(len(h), 3)

    def test_cross_user_update_no_history(self):
        """Bob 越权更新 Alice 任务时不应产生历史记录"""
        app.add_task(self.uid_a, "Alice的任务", "工作", 1)
        tid = app.get_all_tasks(self.uid_a)[0]["id"]
        app.update_task(self.uid_b, tid, status="已完成")
        self.assertEqual(len(app.get_task_history(self.uid_a)), 0)
        self.assertEqual(len(app.get_task_history(self.uid_b)), 0)


# ══════════════════════════════════════════════════════════════════
#  10. validate_title 标题校验（与用户无关的纯逻辑）
# ══════════════════════════════════════════════════════════════════

class Test10_ValidateTitle(unittest.TestCase):

    def test_empty(self):
        ok, _, lvl = app.validate_title("")
        self.assertFalse(ok)
        self.assertEqual(lvl, "error")

    def test_whitespace_only(self):
        ok, _, lvl = app.validate_title("   ")
        self.assertFalse(ok)

    def test_one_char(self):
        ok, _, _ = app.validate_title("A")
        self.assertFalse(ok)

    def test_two_chars_warning(self):
        ok, _, lvl = app.validate_title("AB")
        self.assertTrue(ok)
        self.assertEqual(lvl, "warning")

    def test_normal(self):
        ok, msg, lvl = app.validate_title("正常标题测试")
        self.assertTrue(ok)
        self.assertEqual(lvl, "ok")
        self.assertEqual(msg, "")

    def test_max_50_ok(self):
        ok, _, _ = app.validate_title("A" * 50)
        self.assertTrue(ok)

    def test_51_error(self):
        ok, _, lvl = app.validate_title("A" * 51)
        self.assertFalse(ok)
        self.assertEqual(lvl, "error")

    def test_long_warning(self):
        ok, _, lvl = app.validate_title("A" * 31)
        self.assertTrue(ok)
        self.assertEqual(lvl, "warning")


# ══════════════════════════════════════════════════════════════════
#  运行入口
# ══════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("  诸葛菜 · 用户体系回归测试套件")
    print(f"  测试数据库：{_test_db_path}")
    print("=" * 60)

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for tc in [
        Test01_PasswordHashing,
        Test02_ValidateRegisterInput,
        Test03_UserRegistrationAndLogin,
        Test04_TaskCRUD_UserIsolation,
        Test05_Statistics_UserIsolation,
        Test06_TasksGrouped_UserIsolation,
        Test07_Search_UserIsolation,
        Test08_ExportCSV_UserIsolation,
        Test09_TaskHistory_UserIsolation,
        Test10_ValidateTitle,
    ]:
        suite.addTests(loader.loadTestsFromTestCase(tc))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    try:
        os.unlink(_test_db_path)
    except Exception:
        pass

    total = result.testsRun
    fail = len(result.failures)
    err = len(result.errors)
    print("\n" + "=" * 60)
    print(f"  总用例: {total}")
    print(f"  通过:   {total - fail - err}")
    print(f"  失败:   {fail}")
    print(f"  错误:   {err}")
    print("=" * 60)

    sys.exit(fail + err)
