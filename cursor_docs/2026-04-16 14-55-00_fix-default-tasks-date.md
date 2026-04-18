# 修复：新用户默认任务不出现在日期相关视图中

## 根因分析

`backend/auth.py` 的 `_insert_default_tasks()` 函数在 INSERT 时**只写入了** `title, description, category, quadrant, status, user_id`，**没有写入** `task_date` 和 `task_end_date` 字段，这两个字段默认为 `NULL`。

而四象限、周视图、月视图、today-popup 都依赖 `task_date` / `task_end_date` 字段来判断任务归属哪一天。`NULL` 日期的任务无法被归入任何具体日期，导致新用户注册后看不到默认示例任务。

## 修改文件

| 文件 | 变更类型 | 说明 |
|------|---------|------|
| `backend/auth.py` | **修改** | `_insert_default_tasks()` 新增 `task_date` 和 `task_end_date` 字段，值为 `date.today().isoformat()` |
| `tests/unit/test_default_tasks_date.py` | **新增** | 13 个回归测试用例 |
| `tests/unit/test_popup.py` | **修改** | 适配默认任务带日期后的 today-popup 行为 |

## 修复方式及理由

- **只改后端数据写入**，不修改前端逻辑
- `_insert_default_tasks()` INSERT 语句加入 `task_date = today_str`, `task_end_date = today_str`
- **不设置 `due_date`**：避免刚注册就出现"逾期"提醒
- **不设置 `start_time/end_time/due_time`**：避免异常时段行为
- **`date.today()` 动态计算**：不写死日期，保证任何时候注册都正确

## 测试结果

```
299 passed, 0 failed (28.97s)
```

### 新增 13 个回归测试

| 测试用例 | 验证内容 |
|---------|---------|
| `test_default_tasks_count` | 新用户有 8 个默认任务 |
| `test_default_tasks_have_task_date` | task_date == 注册当天 |
| `test_default_tasks_have_task_end_date` | task_end_date == 注册当天 |
| `test_default_tasks_no_due_date` | due_date 为 NULL |
| `test_default_tasks_visible_in_week_range` | 本周范围查询返回全部（四象限/周视图） |
| `test_default_tasks_visible_on_today` | 今日范围查询返回全部（月视图） |
| `test_default_tasks_quadrant_distribution` | 覆盖全部 4 个象限 |
| `test_weekly_report_counts_default_tasks` | 周报 tasks_created ≥ 8 |
| `test_weekly_report_category_distribution_non_empty` | 分类分布 4 类 |
| `test_weekly_report_quadrant_distribution_non_empty` | 象限分布 4 象限 |
| `test_weekly_report_completed_tasks_from_default` | tasks_completed ≥ 1 |
| `test_default_tasks_status_distribution` | 5待办+2进行中+1已完成 |
| `test_default_tasks_no_time_fields` | 无 start_time/end_time/due_time |

## 修复后各视图行为

| 视图 | 修复前 | 修复后 |
|------|--------|--------|
| **四象限图** | 空白 | 8 个任务按象限分布 |
| **周视图** | 不出现 | 注册当天列，"待安排"区 |
| **月视图** | 不出现 | 注册当天日期格 |
| **周报** | 已正确（基于 created_at） | 无变化，测试确认 |
| **today-popup** | 不出现 | 注册当天显示 |
