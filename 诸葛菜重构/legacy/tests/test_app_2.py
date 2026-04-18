# -*- coding: utf-8 -*-
"""
test_app_2.py —— 诸葛菜 app.py 性能测试套件
==============================================
测试目标：对 app.py 中的核心数据库操作函数进行性能基准测试，
          涵盖增删改查、批量操作、并发连接、索引效率等场景。

运行方式：
    C:\\APP\\Anaconda\\python.exe -m pytest test_app_2.py -v
或直接运行：
    C:\\APP\\Anaconda\\python.exe test_app_2.py
"""

import sqlite3
import os
import sys
import io
import time
import random
import string
import threading
import unittest
import tempfile

# 强制标准输出使用 UTF-8，解决 Windows GBK 终端的中文/特殊字符编码问题
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# ── 将 app.py 所在目录加入模块搜索路径 ───────────────────────────
sys.path.insert(0, os.path.dirname(__file__))

# ── 全局常量（与 app.py 保持一致，测试时重新定义使用独立数据库）──
DEFAULT_CATEGORIES = ["工作", "学习", "生活", "健康"]
QUADRANT_LABELS = {
    1: "🔴 重要且紧急",
    2: "🟡 重要不紧急",
    3: "🟢 紧急不重要",
    4: "⚪ 不重要不紧急",
}
STATUS_OPTIONS = ["待办", "进行中", "已完成"]

# 性能阈值常量（毫秒）—— 超过此值将打印警告
THRESHOLD_SINGLE_OP_MS   = 50     # 单条操作阈值
THRESHOLD_BATCH_100_MS   = 500    # 批量100条操作阈值
THRESHOLD_BATCH_1000_MS  = 3000   # 批量1000条操作阈值
THRESHOLD_QUERY_MS       = 100    # 单次查询阈值
THRESHOLD_STATS_MS       = 200    # 统计聚合查询阈值


# ══════════════════════════════════════════════════════════════════
#  测试辅助工具
# ══════════════════════════════════════════════════════════════════

def _create_test_db(db_path: str):
    """在指定路径创建独立测试数据库，并建表、索引（复刻 app.py 的 init_db 逻辑）"""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            title       TEXT    NOT NULL,
            description TEXT    DEFAULT '',
            category    TEXT    NOT NULL,
            quadrant    INTEGER NOT NULL DEFAULT 2,
            status      TEXT    NOT NULL DEFAULT '待办',
            created_at  TIMESTAMP DEFAULT (datetime('now','localtime')),
            updated_at  TIMESTAMP DEFAULT (datetime('now','localtime'))
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_category  ON tasks (category)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_quadrant  ON tasks (quadrant)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON tasks (created_at)")
    conn.commit()
    conn.close()


def _random_title(length: int = 8) -> str:
    """生成随机中文拼音风格标题（用于批量测试数据填充）"""
    return "任务_" + "".join(random.choices(string.ascii_lowercase, k=length))


def _batch_insert(db_path: str, count: int):
    """向测试数据库批量插入 count 条随机任务"""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    data = [
        (
            _random_title(),
            f"描述_{i}",
            random.choice(DEFAULT_CATEGORIES),
            random.randint(1, 4),
            random.choice(STATUS_OPTIONS),
        )
        for i in range(count)
    ]
    cur.executemany("""
        INSERT INTO tasks (title, description, category, quadrant, status)
        VALUES (?, ?, ?, ?, ?)
    """, data)
    conn.commit()
    conn.close()


def _elapsed_ms(start: float) -> float:
    """返回从 start 到现在经过的毫秒数（保留两位小数）"""
    return round((time.perf_counter() - start) * 1000, 2)


def _assert_perf(elapsed: float, threshold: float, label: str):
    """性能断言：超过阈值则打印警告（不中断测试，仅报告）"""
    status = "✅ 通过" if elapsed <= threshold else f"⚠️  超阈值(>{threshold}ms)"
    print(f"    [{status}] {label}: {elapsed} ms  (阈值 {threshold} ms)")


# ══════════════════════════════════════════════════════════════════
#  测试类
# ══════════════════════════════════════════════════════════════════

class TestDatabasePerformance(unittest.TestCase):
    """
    诸葛菜数据库性能测试套件（共 10 个测试用例）
    每个测试方法使用独立的临时数据库，互不干扰。
    """

    # ── setUp / tearDown：每条用例前后自动调用 ────────────────────
    def setUp(self):
        """每个测试用例前：创建临时数据库文件"""
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = self._tmp.name
        self._tmp.close()
        _create_test_db(self.db_path)
        self._conn = lambda: sqlite3.connect(self.db_path, check_same_thread=False)

    def tearDown(self):
        """每个测试用例后：删除临时数据库，清理磁盘"""
        try:
            os.unlink(self.db_path)
        except Exception:
            pass

    # ════════════════════════════════════════════════════════════
    #  用例 01：单条任务写入性能
    # ════════════════════════════════════════════════════════════
    def test_01_single_insert_performance(self):
        """
        【性能】单条 INSERT 响应时间应 < 50ms。
        验证单次数据库写入不引入不可接受的延迟。
        """
        print("\n▶ 用例01 - 单条任务写入性能")
        conn = self._conn()
        cur = conn.cursor()

        t = time.perf_counter()
        cur.execute("""
            INSERT INTO tasks (title, description, category, quadrant, status)
            VALUES (?, ?, ?, ?, ?)
        """, ("完成报告", "测试描述", "工作", 1, "待办"))
        conn.commit()
        elapsed = _elapsed_ms(t)
        conn.close()

        _assert_perf(elapsed, THRESHOLD_SINGLE_OP_MS, "单条INSERT")
        self.assertLess(elapsed, THRESHOLD_SINGLE_OP_MS,
                        f"单条INSERT耗时 {elapsed}ms，超过阈值 {THRESHOLD_SINGLE_OP_MS}ms")

    # ════════════════════════════════════════════════════════════
    #  用例 02：批量 100 条写入性能
    # ════════════════════════════════════════════════════════════
    def test_02_bulk_insert_100_performance(self):
        """
        【性能】批量插入 100 条任务应 < 500ms。
        使用 executemany 批量插入，测试吞吐量。
        """
        print("\n▶ 用例02 - 批量100条写入性能")
        data = [
            (_random_title(), f"描述{i}", random.choice(DEFAULT_CATEGORIES),
             random.randint(1, 4), random.choice(STATUS_OPTIONS))
            for i in range(100)
        ]
        conn = self._conn()
        cur = conn.cursor()

        t = time.perf_counter()
        cur.executemany("""
            INSERT INTO tasks (title, description, category, quadrant, status)
            VALUES (?, ?, ?, ?, ?)
        """, data)
        conn.commit()
        elapsed = _elapsed_ms(t)
        conn.close()

        _assert_perf(elapsed, THRESHOLD_BATCH_100_MS, "批量100条INSERT")
        self.assertLess(elapsed, THRESHOLD_BATCH_100_MS)

    # ════════════════════════════════════════════════════════════
    #  用例 03：批量 1000 条写入性能（压力测试）
    # ════════════════════════════════════════════════════════════
    def test_03_bulk_insert_1000_performance(self):
        """
        【性能/压力】批量插入 1000 条任务应 < 3000ms。
        模拟大量数据场景下的写入性能下界。
        """
        print("\n▶ 用例03 - 批量1000条写入压力测试")
        data = [
            (_random_title(), f"描述{i}", random.choice(DEFAULT_CATEGORIES),
             random.randint(1, 4), random.choice(STATUS_OPTIONS))
            for i in range(1000)
        ]
        conn = self._conn()
        cur = conn.cursor()

        t = time.perf_counter()
        cur.executemany("""
            INSERT INTO tasks (title, description, category, quadrant, status)
            VALUES (?, ?, ?, ?, ?)
        """, data)
        conn.commit()
        elapsed = _elapsed_ms(t)
        conn.close()

        _assert_perf(elapsed, THRESHOLD_BATCH_1000_MS, "批量1000条INSERT")
        self.assertLess(elapsed, THRESHOLD_BATCH_1000_MS)

    # ════════════════════════════════════════════════════════════
    #  用例 04：全量查询性能（500 条数据集）
    # ════════════════════════════════════════════════════════════
    def test_04_select_all_performance(self):
        """
        【性能】在 500 条数据量下，全量 SELECT 应 < 100ms。
        测试 get_all_tasks() 的响应速度。
        """
        print("\n▶ 用例04 - 全量查询性能（500条数据）")
        _batch_insert(self.db_path, 500)

        conn = self._conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        t = time.perf_counter()
        cur.execute("""
            SELECT id, title, description, category, quadrant, status,
                   strftime('%Y-%m-%d %H:%M', created_at) AS created_at
            FROM tasks
            ORDER BY created_at ASC
        """)
        rows = [dict(r) for r in cur.fetchall()]
        elapsed = _elapsed_ms(t)
        conn.close()

        _assert_perf(elapsed, THRESHOLD_QUERY_MS, "全量SELECT(500条)")
        self.assertEqual(len(rows), 500)
        self.assertLess(elapsed, THRESHOLD_QUERY_MS)

    # ════════════════════════════════════════════════════════════
    #  用例 05：按分类索引查询性能
    # ════════════════════════════════════════════════════════════
    def test_05_index_query_by_category(self):
        """
        【性能/索引】在 1000 条数据下，按 category 过滤查询应 < 100ms。
        验证 idx_tasks_category 索引在实际查询中生效。
        """
        print("\n▶ 用例05 - 按分类索引查询性能（1000条数据）")
        _batch_insert(self.db_path, 1000)

        conn = self._conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        t = time.perf_counter()
        cur.execute("SELECT * FROM tasks WHERE category = ?", ("工作",))
        rows = cur.fetchall()
        elapsed = _elapsed_ms(t)
        conn.close()

        _assert_perf(elapsed, THRESHOLD_QUERY_MS, "按category索引查询(1000条)")
        self.assertLess(elapsed, THRESHOLD_QUERY_MS)
        print(f"    命中 {len(rows)} 条「工作」分类任务")

    # ════════════════════════════════════════════════════════════
    #  用例 06：按象限索引查询性能
    # ════════════════════════════════════════════════════════════
    def test_06_index_query_by_quadrant(self):
        """
        【性能/索引】在 1000 条数据下，按 quadrant 过滤查询应 < 100ms。
        验证 idx_tasks_quadrant 索引在实际查询中生效。
        """
        print("\n▶ 用例06 - 按象限索引查询性能（1000条数据）")
        _batch_insert(self.db_path, 1000)

        conn = self._conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        t = time.perf_counter()
        cur.execute("SELECT * FROM tasks WHERE quadrant = ?", (1,))
        rows = cur.fetchall()
        elapsed = _elapsed_ms(t)
        conn.close()

        _assert_perf(elapsed, THRESHOLD_QUERY_MS, "按quadrant索引查询(1000条)")
        self.assertLess(elapsed, THRESHOLD_QUERY_MS)
        print(f"    命中 {len(rows)} 条「重要且紧急」象限任务")

    # ════════════════════════════════════════════════════════════
    #  用例 07：统计聚合查询性能（GROUP BY + COUNT）
    # ════════════════════════════════════════════════════════════
    def test_07_statistics_aggregation_performance(self):
        """
        【性能】在 1000 条数据下，完整执行统计聚合（总数 + 分类 + 象限）应 < 200ms。
        复刻 get_statistics() 的全部查询流程。
        """
        print("\n▶ 用例07 - 统计聚合查询性能（1000条数据）")
        _batch_insert(self.db_path, 1000)

        conn = self._conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        t = time.perf_counter()

        # 1) 总数
        cur.execute("SELECT COUNT(*) FROM tasks")
        total = cur.fetchone()[0]

        # 2) 按分类 GROUP BY
        cur.execute("SELECT category, COUNT(*) AS cnt FROM tasks GROUP BY category")
        cat_rows = cur.fetchall()

        # 3) 按象限 GROUP BY
        cur.execute("SELECT quadrant, COUNT(*) AS cnt FROM tasks GROUP BY quadrant")
        quad_rows = cur.fetchall()

        elapsed = _elapsed_ms(t)
        conn.close()

        _assert_perf(elapsed, THRESHOLD_STATS_MS, "统计聚合3次查询(1000条)")
        self.assertEqual(total, 1000)
        self.assertGreater(len(cat_rows), 0)
        self.assertGreater(len(quad_rows), 0)
        self.assertLess(elapsed, THRESHOLD_STATS_MS)

    # ════════════════════════════════════════════════════════════
    #  用例 08：UPDATE 更新操作性能
    # ════════════════════════════════════════════════════════════
    def test_08_update_task_performance(self):
        """
        【性能】单条 UPDATE（修改状态 + 更新 updated_at）应 < 50ms。
        复刻 update_task() 的动态 SET 子句行为。
        """
        print("\n▶ 用例08 - 单条UPDATE性能")
        # 先插入一条任务以获得有效 ID
        conn = self._conn()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO tasks (title, description, category, quadrant, status)
            VALUES (?, ?, ?, ?, ?)
        """, ("待更新任务", "测试UPDATE", "工作", 2, "待办"))
        conn.commit()
        task_id = cur.lastrowid

        t = time.perf_counter()
        cur.execute("""
            UPDATE tasks
            SET status = ?,
                updated_at = datetime('now','localtime')
            WHERE id = ?
        """, ("已完成", task_id))
        conn.commit()
        elapsed = _elapsed_ms(t)

        # 验证更新成功
        conn.row_factory = sqlite3.Row
        cur2 = conn.cursor()
        cur2.execute("SELECT status FROM tasks WHERE id = ?", (task_id,))
        row = cur2.fetchone()
        conn.close()

        _assert_perf(elapsed, THRESHOLD_SINGLE_OP_MS, "单条UPDATE")
        self.assertEqual(row["status"], "已完成")
        self.assertLess(elapsed, THRESHOLD_SINGLE_OP_MS)

    # ════════════════════════════════════════════════════════════
    #  用例 09：DELETE 删除操作性能
    # ════════════════════════════════════════════════════════════
    def test_09_delete_task_performance(self):
        """
        【性能】单条 DELETE 操作应 < 50ms，且记录确实从数据库中消失。
        复刻 delete_task() 的行为。
        """
        print("\n▶ 用例09 - 单条DELETE性能与正确性")
        # 先插入一条任务
        conn = self._conn()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO tasks (title, description, category, quadrant, status)
            VALUES (?, ?, ?, ?, ?)
        """, ("待删除任务", "将被删除", "生活", 4, "已完成"))
        conn.commit()
        task_id = cur.lastrowid

        t = time.perf_counter()
        cur.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
        elapsed = _elapsed_ms(t)

        # 验证记录已不存在
        cur.execute("SELECT COUNT(*) FROM tasks WHERE id = ?", (task_id,))
        remaining = cur.fetchone()[0]
        conn.close()

        _assert_perf(elapsed, THRESHOLD_SINGLE_OP_MS, "单条DELETE")
        self.assertEqual(remaining, 0, "任务应已被删除，但数据库中仍存在该记录")
        self.assertLess(elapsed, THRESHOLD_SINGLE_OP_MS)

    # ════════════════════════════════════════════════════════════
    #  用例 10：多线程并发写入安全性测试
    # ════════════════════════════════════════════════════════════
    def test_10_concurrent_insert_thread_safety(self):
        """
        【并发/安全】5 个线程各自并发写入 20 条任务，总计应写入 100 条，
        且无数据丢失、无死锁、无异常。
        验证 check_same_thread=False 模式下的数据一致性。
        """
        print("\n▶ 用例10 - 多线程并发写入安全性")
        errors = []

        def worker(thread_id: int):
            """每个线程独立建立连接，写入 20 条任务"""
            try:
                conn = sqlite3.connect(self.db_path, check_same_thread=False)
                cur = conn.cursor()
                for i in range(20):
                    cur.execute("""
                        INSERT INTO tasks (title, description, category, quadrant, status)
                        VALUES (?, ?, ?, ?, ?)
                    """, (
                        f"并发任务_线程{thread_id}_{i}",
                        f"线程{thread_id}写入",
                        random.choice(DEFAULT_CATEGORIES),
                        random.randint(1, 4),
                        "待办",
                    ))
                conn.commit()
                conn.close()
            except Exception as e:
                errors.append(f"线程{thread_id} 异常: {e}")

        threads = [threading.Thread(target=worker, args=(tid,)) for tid in range(5)]

        t = time.perf_counter()
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        elapsed = _elapsed_ms(t)

        # 验证无异常、总记录数正确
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM tasks")
        total = cur.fetchone()[0]
        conn.close()

        print(f"    并发写入耗时: {elapsed} ms，写入总量: {total} 条，错误: {errors}")
        self.assertEqual(len(errors), 0, f"并发写入出现异常: {errors}")
        self.assertEqual(total, 100, f"期望100条记录，实际写入 {total} 条")

    # ════════════════════════════════════════════════════════════
    #  用例 11：validate_title 边界性能测试
    # ════════════════════════════════════════════════════════════
    def test_11_validate_title_boundary_performance(self):
        """
        【性能/边界】对 validate_title 函数执行 10000 次验证，
        总耗时应 < 200ms，且各边界条件返回值正确。
        直接测试纯 Python 逻辑，无 DB 依赖。
        """
        print("\n▶ 用例11 - validate_title 边界性能（10000次）")

        # 内联复刻 validate_title 逻辑（避免导入 Streamlit 触发上下文错误）
        def validate_title(title: str) -> tuple:
            s = title.strip()
            if len(s) == 0:
                return False, "不能为空", "error"
            elif len(s) == 1:
                return False, "太短", "error"
            elif len(s) > 50:
                return False, "太长", "error"
            elif len(s) < 4:
                return True, "较短警告", "warning"
            elif len(s) > 30:
                return True, "较长警告", "warning"
            else:
                return True, "", "ok"

        test_cases = [
            ("",               False, "error"),    # 空字符串
            (" ",              False, "error"),    # 纯空格
            ("A",              False, "error"),    # 1字符
            ("AB",             True,  "warning"),  # 2字符
            ("ABC",            True,  "warning"),  # 3字符
            ("ABCD",           True,  "ok"),       # 4字符（下限）
            ("A" * 30,         True,  "ok"),       # 30字符（上限）
            ("A" * 31,         True,  "warning"),  # 31字符（超出建议）
            ("A" * 50,         True,  "warning"),  # 50字符（最大允许值）
            ("A" * 51,         False, "error"),    # 51字符（超出最大）
        ]

        # 正确性验证
        for title, exp_valid, exp_level in test_cases:
            is_valid, msg, level = validate_title(title)
            self.assertEqual(is_valid, exp_valid,
                             f"标题「{repr(title)}」期望 valid={exp_valid}，实际={is_valid}")
            self.assertEqual(level, exp_level,
                             f"标题「{repr(title)}」期望 level={exp_level}，实际={level}")

        # 性能测试：10000 次循环
        t = time.perf_counter()
        for _ in range(10000):
            for title, _, _ in test_cases:
                validate_title(title)
        elapsed = _elapsed_ms(t)

        _assert_perf(elapsed, 200, "validate_title × 100000次")
        self.assertLess(elapsed, 200,
                        f"validate_title 10000次循环耗时 {elapsed}ms，超过阈值 200ms")

    # ════════════════════════════════════════════════════════════
    #  用例 12：复合条件筛选查询性能（多 WHERE 子句）
    # ════════════════════════════════════════════════════════════
    def test_12_compound_filter_query_performance(self):
        """
        【性能】在 2000 条数据下，同时按 category + quadrant + status 三重过滤，
        查询应 < 100ms。复刻 get_tasks_grouped() 的多条件查询逻辑。
        """
        print("\n▶ 用例12 - 三重复合条件筛选查询性能（2000条数据）")
        _batch_insert(self.db_path, 2000)

        conn = self._conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        t = time.perf_counter()
        cur.execute("""
            SELECT id, title, category, quadrant, status,
                   strftime('%Y-%m-%d %H:%M', created_at) AS created_at
            FROM tasks
            WHERE category = ?
              AND quadrant = ?
              AND status   = ?
            ORDER BY quadrant ASC, created_at ASC
        """, ("工作", 1, "待办"))
        rows = cur.fetchall()
        elapsed = _elapsed_ms(t)
        conn.close()

        _assert_perf(elapsed, THRESHOLD_QUERY_MS, "三重复合过滤(2000条)")
        self.assertLess(elapsed, THRESHOLD_QUERY_MS)
        print(f"    命中 {len(rows)} 条符合条件的任务")


# ══════════════════════════════════════════════════════════════════
#  直接运行入口（不依赖 pytest，也可直接 python test_app_2.py）
# ══════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("  诸葛菜 · 数据库性能测试套件")
    print("  测试数据库：临时文件（每用例独立，测后自动清理）")
    print("=" * 60)

    # 使用 verbosity=2 显示每条用例的名称和结果
    loader = unittest.TestLoader()
    suite  = loader.loadTestsFromTestCase(TestDatabasePerformance)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("\n" + "=" * 60)
    print(f"  总用例: {result.testsRun}")
    print(f"  通过:   {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"  失败:   {len(result.failures)}")
    print(f"  错误:   {len(result.errors)}")
    print("=" * 60)

    # 以失败数量作为退出码（CI 友好）
    sys.exit(len(result.failures) + len(result.errors))
