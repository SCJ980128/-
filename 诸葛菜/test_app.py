import sys
import types
import unittest
from unittest.mock import MagicMock, patch


# ── Mock streamlit，避免导入时执行页面渲染代码 ──────────────────────
def _make_st_mock():
    st = MagicMock()
    st.session_state = {}
    # 让 set_page_config / markdown / columns 等不抛出异常
    st.set_page_config = MagicMock()
    st.markdown = MagicMock()
    # columns 根据传入参数的长度返回对应数量的 mock 列
    st.columns = MagicMock(side_effect=lambda x: [MagicMock() for _ in (x if hasattr(x, '__len__') else range(x))])
    st.divider = MagicMock()
    st.sidebar = MagicMock()
    st.expander = MagicMock()
    st.info = MagicMock()
    # selectbox 返回第一个选项（options 参数的第一个元素）
    def _selectbox(label, options, **kwargs):
        if hasattr(options, '__iter__') and not isinstance(options, str):
            opts = list(options)
            return opts[0] if opts else None
        return options
    st.selectbox = MagicMock(side_effect=_selectbox)
    st.radio = MagicMock(return_value=1)
    st.caption = MagicMock()
    st.header = MagicMock()
    st.form = MagicMock()
    st.text_input = MagicMock(return_value="")
    st.text_area = MagicMock(return_value="")
    st.form_submit_button = MagicMock(return_value=False)
    st.write = MagicMock()
    st.button = MagicMock(return_value=False)
    st.rerun = MagicMock()
    st.error = MagicMock()
    st.success = MagicMock()
    st.warning = MagicMock()
    return st


st_mock = _make_st_mock()
sys.modules["streamlit"] = st_mock

# 用支持 `in` 操作符的字典模拟 session_state
class _SessionState(dict):
    """像字典一样支持 `in` 操作，同时支持属性访问"""
    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError:
            raise AttributeError(key)

    def __setattr__(self, key, value):
        self[key] = value

st_mock.session_state = _SessionState()

# 导入 app 模块中的函数（此时顶层代码已执行，但因为 mock 不会报错）
from app import (  # noqa: E402
    validate_title,
    get_statistics,
    add_task,
    update_task,
    delete_task,
    get_tasks_grouped,
    DEFAULT_CATEGORIES,
    PRIORITY_LABELS,
)


def _clear_tasks():
    """每个测试前清空任务"""
    st_mock.session_state.tasks = {}


# ══════════════════════════════════════════════════════════════════
#  1. validate_title 测试
# ══════════════════════════════════════════════════════════════════
class TestValidateTitle(unittest.TestCase):

    def test_empty_title(self):
        ok, msg, level = validate_title("")
        self.assertFalse(ok)
        self.assertEqual(level, "error")

    def test_whitespace_only(self):
        ok, msg, level = validate_title("   ")
        self.assertFalse(ok)
        self.assertEqual(level, "error")

    def test_one_char(self):
        ok, msg, level = validate_title("A")
        self.assertFalse(ok)
        self.assertEqual(level, "error")

    def test_two_chars_warning(self):
        ok, msg, level = validate_title("AB")
        self.assertTrue(ok)
        self.assertEqual(level, "warning")

    def test_three_chars_warning(self):
        ok, msg, level = validate_title("ABC")
        self.assertTrue(ok)
        self.assertEqual(level, "warning")

    def test_normal_title(self):
        ok, msg, level = validate_title("完成项目报告")
        self.assertTrue(ok)
        self.assertEqual(level, "ok")
        self.assertEqual(msg, "")

    def test_title_31_chars_warning(self):
        ok, msg, level = validate_title("A" * 31)
        self.assertTrue(ok)
        self.assertEqual(level, "warning")

    def test_title_50_chars_ok(self):
        ok, msg, level = validate_title("A" * 50)
        self.assertTrue(ok)

    def test_title_51_chars_error(self):
        ok, msg, level = validate_title("A" * 51)
        self.assertFalse(ok)
        self.assertEqual(level, "error")

    def test_title_with_leading_spaces(self):
        # 前后空格去掉后为正常长度
        ok, msg, level = validate_title("  正常标题  ")
        self.assertTrue(ok)
        self.assertEqual(level, "ok")


# ══════════════════════════════════════════════════════════════════
#  2. add_task / delete_task / update_task 测试
# ══════════════════════════════════════════════════════════════════
class TestTaskCRUD(unittest.TestCase):

    def setUp(self):
        _clear_tasks()

    def test_add_task_creates_entry(self):
        add_task("写测试用例", "工作", 1)
        self.assertEqual(len(st_mock.session_state.tasks), 1)

    def test_add_task_fields(self):
        add_task("写测试用例", "学习", 2, "描述内容")
        task = list(st_mock.session_state.tasks.values())[0]
        self.assertEqual(task["title"], "写测试用例")
        self.assertEqual(task["category"], "学习")
        self.assertEqual(task["priority"], 2)
        self.assertEqual(task["description"], "描述内容")
        self.assertEqual(task["status"], "待办")

    def test_add_multiple_tasks(self):
        add_task("任务一", "工作", 1)
        add_task("任务二", "生活", 3)
        self.assertEqual(len(st_mock.session_state.tasks), 2)

    def test_delete_task(self):
        add_task("要删除的任务", "其他", 2)
        task_id = list(st_mock.session_state.tasks.keys())[0]
        delete_task(task_id)
        self.assertEqual(len(st_mock.session_state.tasks), 0)

    def test_delete_nonexistent_task(self):
        # 删除不存在的 id 不应抛出异常
        delete_task("不存在的id")
        self.assertEqual(len(st_mock.session_state.tasks), 0)

    def test_update_task_status(self):
        add_task("待更新任务", "工作", 1)
        task_id = list(st_mock.session_state.tasks.keys())[0]
        update_task(task_id, status="已完成")
        self.assertEqual(st_mock.session_state.tasks[task_id]["status"], "已完成")

    def test_update_task_multiple_fields(self):
        add_task("旧标题", "工作", 1)
        task_id = list(st_mock.session_state.tasks.keys())[0]
        update_task(task_id, title="新标题", priority=3, category="生活")
        task = st_mock.session_state.tasks[task_id]
        self.assertEqual(task["title"], "新标题")
        self.assertEqual(task["priority"], 3)
        self.assertEqual(task["category"], "生活")

    def test_update_nonexistent_task(self):
        # 更新不存在的 id 不应抛出异常
        update_task("不存在的id", status="已完成")


# ══════════════════════════════════════════════════════════════════
#  3. get_statistics 测试
# ══════════════════════════════════════════════════════════════════
class TestGetStatistics(unittest.TestCase):

    def setUp(self):
        _clear_tasks()

    def test_empty_statistics(self):
        stats = get_statistics()
        self.assertEqual(stats["total"], 0)
        for count in stats["by_category"].values():
            self.assertEqual(count, 0)
        for count in stats["by_priority"].values():
            self.assertEqual(count, 0)

    def test_total_count(self):
        add_task("任务1", "工作", 1)
        add_task("任务2", "学习", 2)
        add_task("任务3", "生活", 3)
        stats = get_statistics()
        self.assertEqual(stats["total"], 3)

    def test_category_stats(self):
        add_task("任务1", "工作", 1)
        add_task("任务2", "工作", 2)
        add_task("任务3", "学习", 1)
        stats = get_statistics()
        self.assertEqual(stats["by_category"]["工作"], 2)
        self.assertEqual(stats["by_category"]["学习"], 1)
        self.assertEqual(stats["by_category"]["生活"], 0)

    def test_priority_stats(self):
        add_task("任务1", "工作", 1)
        add_task("任务2", "学习", 1)
        add_task("任务3", "生活", 2)
        stats = get_statistics()
        self.assertEqual(stats["by_priority"]["🔴 高"], 2)
        self.assertEqual(stats["by_priority"]["🟡 中"], 1)
        self.assertEqual(stats["by_priority"]["🟢 低"], 0)


# ══════════════════════════════════════════════════════════════════
#  4. get_tasks_grouped 测试
# ══════════════════════════════════════════════════════════════════
class TestGetTasksGrouped(unittest.TestCase):

    def setUp(self):
        _clear_tasks()
        add_task("高优工作", "工作", 1)
        add_task("中优学习", "学习", 2)
        add_task("低优生活", "生活", 3)
        # 将第一个任务状态改为已完成
        task_id = list(st_mock.session_state.tasks.keys())[0]
        update_task(task_id, status="已完成")

    def test_group_by_priority(self):
        groups = get_tasks_grouped("priority", "全部", "全部", None)
        self.assertIn(1, groups)
        self.assertIn(2, groups)
        self.assertIn(3, groups)

    def test_group_by_category(self):
        groups = get_tasks_grouped("category", "全部", "全部", None)
        self.assertIn("工作", groups)
        self.assertIn("学习", groups)
        self.assertIn("生活", groups)

    def test_filter_by_status(self):
        groups = get_tasks_grouped("priority", "已完成", "全部", None)
        total = sum(len(v) for v in groups.values())
        self.assertEqual(total, 1)

    def test_filter_by_category(self):
        groups = get_tasks_grouped("priority", "全部", "学习", None)
        total = sum(len(v) for v in groups.values())
        self.assertEqual(total, 1)

    def test_filter_by_priority(self):
        groups = get_tasks_grouped("priority", "全部", "全部", 1)
        total = sum(len(v) for v in groups.values())
        self.assertEqual(total, 1)

    def test_empty_result_when_no_match(self):
        groups = get_tasks_grouped("priority", "进行中", "全部", None)
        total = sum(len(v) for v in groups.values())
        self.assertEqual(total, 0)

    def test_sorted_by_priority(self):
        groups = get_tasks_grouped("category", "全部", "全部", None)
        all_tasks = []
        for task_list in groups.values():
            all_tasks.extend(task_list)
        priorities = [t["priority"] for t in all_tasks]
        self.assertEqual(priorities, sorted(priorities))


if __name__ == "__main__":
    unittest.main(verbosity=2)
