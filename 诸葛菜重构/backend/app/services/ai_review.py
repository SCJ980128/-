# -*- coding: utf-8 -*-
"""
ai_review.py — AI 周报点评服务层

轻量级 AI 服务模块，负责：
  - 读取环境变量配置（API Key / Base URL / Model / Timeout）
  - 将周报数据裁剪为模型消费上下文
  - 计算 source_hash 用于缓存判断
  - 调用 OpenAI-compatible 接口生成结构化点评
  - 校验模型输出格式
"""

import hashlib
import json
import os
import time
from typing import Optional

from ..infrastructure.logging_std import get_logger

logger = get_logger("ai_review")

# ── AI 配置（环境变量驱动） ─────────────────────────────────────

AI_API_KEY = os.environ.get("AI_API_KEY", "")
AI_BASE_URL = os.environ.get("AI_BASE_URL", "https://api.deepseek.com")
AI_MODEL = os.environ.get("AI_MODEL", "deepseek-chat")
AI_TIMEOUT = int(os.environ.get("AI_TIMEOUT", "60"))

# Prompt 版本标识，变更 prompt 时应同步更新
PROMPT_VERSION = "v1"


def is_ai_configured() -> bool:
    """检查 AI 服务是否已配置。"""
    return bool(AI_API_KEY)


# ── Prompt 模板 ─────────────────────────────────────────────────

_SYSTEM_PROMPT = """你是一名专业的个人效率教练和周报分析助手。

规则：
1. 只基于用户提供的结构化周报数据进行分析和评价
2. 不要编造不存在的事实或数据
3. 建议要具体、可执行，避免空话套话
4. 评分标准：0-100分，基于完成率、专注时长、任务分布等综合评估
5. 输出必须严格遵循指定的 JSON 格式，不要输出任何其他内容
6. 使用简体中文回复"""

_USER_PROMPT_TEMPLATE = """请基于以下周报数据，生成结构化的周报点评。

## 周报数据
```json
{context_json}
```

## 输出要求
请严格输出以下 JSON 格式，不要包含任何其他文字：
```json
{{
  "summary": "本周整体总结，2-4句话概括",
  "overall_score": 75,
  "strengths": ["做得好的第1点", "做得好的第2点"],
  "risks": ["存在的问题/风险第1点", "存在的问题/风险第2点"],
  "suggestions": ["下周建议第1点", "下周建议第2点"],
  "next_week_focus": "下周核心关注点，一句话",
  "encouragement": "简短鼓励语，一句话"
}}
```

注意：
- overall_score 为 0-100 的整数
- strengths 列表 2-4 条
- risks 列表 2-4 条
- suggestions 列表 2-4 条
- 所有字段必须存在"""


# ── 上下文裁剪 ─────────────────────────────────────────────────

def prepare_review_context(report_data: dict) -> dict:
    """
    从完整的周报响应中裁剪出模型需要的最小上下文。

    只传递汇总统计数据，不传任务明细、原始数据。
    """
    summary = report_data.get("summary", {})
    comparison = report_data.get("comparison", {})
    highlights = report_data.get("highlights", {})
    daily_stats = report_data.get("daily_stats", [])
    category_distribution = report_data.get("category_distribution", {})
    quadrant_distribution = report_data.get("quadrant_distribution", {})

    # 简化每日数据（只保留关键指标）
    daily_summary = []
    for day in daily_stats:
        daily_summary.append({
            "date": day.get("date", ""),
            "weekday": day.get("weekday", ""),
            "tasks_completed": day.get("tasks_completed", 0),
            "pomodoro_count": day.get("pomodoro_count", 0),
            "focus_minutes": day.get("focus_minutes", 0),
        })

    # 简化分类分布
    cat_summary = {}
    for cat_name, cat_data in category_distribution.items():
        cat_summary[cat_name] = {
            "total": cat_data.get("total", 0),
            "completed": cat_data.get("completed", 0),
        }

    # 简化象限分布
    quad_summary = {}
    for q_key, q_data in quadrant_distribution.items():
        quad_summary[q_key] = {
            "label": q_data.get("label", ""),
            "total": q_data.get("total", 0),
            "completed": q_data.get("completed", 0),
        }

    context = {
        "week_range": {
            "start": report_data.get("week_start", ""),
            "end": report_data.get("week_end", ""),
            "label": report_data.get("week_label", ""),
        },
        "summary": {
            "tasks_created": summary.get("tasks_created", 0),
            "tasks_completed": summary.get("tasks_completed", 0),
            "completion_rate": summary.get("completion_rate", 0),
            "tasks_in_progress": summary.get("tasks_in_progress", 0),
            "tasks_overdue": summary.get("tasks_overdue", 0),
            "pomodoro_count": summary.get("pomodoro_count", 0),
            "focus_minutes": summary.get("focus_minutes", 0),
            "avg_daily_focus": summary.get("avg_daily_focus", 0),
        },
        "vs_last_week": {
            "tasks_completed_diff": comparison.get("tasks_completed_diff", 0),
            "completion_rate_diff": comparison.get("completion_rate_diff", 0),
            "pomodoro_count_diff": comparison.get("pomodoro_count_diff", 0),
            "focus_minutes_diff": comparison.get("focus_minutes_diff", 0),
            "trend": comparison.get("trend", "same"),
        },
        "daily_trend": daily_summary,
        "category_distribution": cat_summary,
        "quadrant_distribution": quad_summary,
        "highlights": {
            "most_productive_day": highlights.get("most_productive_day"),
            "longest_focus_day": highlights.get("longest_focus_day"),
            "top_category": highlights.get("top_category"),
        },
    }

    return context


# ── source_hash 计算 ─────────────────────────────────────────────

def compute_source_hash(context: dict) -> str:
    """
    对裁剪后的周报上下文做稳定的 SHA-256 哈希。

    周报数据变化时哈希自动失效，确保缓存不会错误复用。
    """
    serialized = json.dumps(context, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:16]


# ── 模型调用 ─────────────────────────────────────────────────────

def call_ai_review(context: dict) -> dict:
    """
    调用 OpenAI-compatible 接口，生成结构化周报点评。

    Returns:
        解析并校验后的点评字典

    Raises:
        ValueError: AI 未配置
        RuntimeError: 调用失败或解析失败
    """
    if not is_ai_configured():
        raise ValueError("AI 服务未配置，请设置 AI_API_KEY 环境变量")

    import httpx

    context_json = json.dumps(context, ensure_ascii=False, indent=2)
    user_prompt = _USER_PROMPT_TEMPLATE.format(context_json=context_json)

    url = f"{AI_BASE_URL.rstrip('/')}/v1/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {AI_API_KEY}",
    }
    payload = {
        "model": AI_MODEL,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.7,
        "max_tokens": 1500,
    }

    start_time = time.time()
    try:
        with httpx.Client(timeout=AI_TIMEOUT) as client:
            response = client.post(url, json=payload, headers=headers)
            response.raise_for_status()
    except httpx.TimeoutException:
        elapsed = time.time() - start_time
        logger.error("AI 调用超时: %.1f秒, model=%s", elapsed, AI_MODEL)
        raise RuntimeError("AI 服务调用超时，请稍后重试")
    except httpx.HTTPStatusError as e:
        elapsed = time.time() - start_time
        logger.error("AI 调用 HTTP 错误: status=%d, elapsed=%.1f秒",
                      e.response.status_code, elapsed)
        raise RuntimeError(f"AI 服务调用失败 (HTTP {e.response.status_code})")
    except Exception as e:
        elapsed = time.time() - start_time
        logger.error("AI 调用异常: %s, elapsed=%.1f秒", str(e), elapsed)
        raise RuntimeError("AI 服务调用失败，请检查网络连接")

    elapsed = time.time() - start_time

    # 解析模型响应
    try:
        resp_data = response.json()
        content = resp_data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        logger.error("AI 响应格式异常: %s", str(e))
        raise RuntimeError("AI 返回内容格式异常")

    # 从 content 中提取 JSON（模型可能返回 ```json ... ``` 包裹的内容）
    raw_json = _extract_json(content)

    try:
        review = json.loads(raw_json)
    except json.JSONDecodeError:
        logger.error("AI 返回内容无法解析为 JSON")
        raise RuntimeError("AI 返回内容格式异常，无法解析为 JSON")

    validated = validate_review_output(review)

    logger.info("AI 点评生成完成: model=%s, elapsed=%.1f秒, score=%d",
                AI_MODEL, elapsed, validated.get("overall_score", 0))

    return validated


def _extract_json(content: str) -> str:
    """
    从模型返回的文本中提取 JSON 部分。
    支持 ```json ... ``` 包裹和纯 JSON 两种格式。
    """
    content = content.strip()

    # 尝试提取 ```json ... ``` 中的内容
    if "```json" in content:
        start = content.index("```json") + len("```json")
        end = content.index("```", start)
        return content[start:end].strip()

    # 尝试提取 ``` ... ``` 中的内容
    if content.startswith("```"):
        lines = content.split("\n")
        # 跳过首行 ``` 和末行 ```
        json_lines = []
        inside = False
        for line in lines:
            if line.strip().startswith("```") and not inside:
                inside = True
                continue
            if line.strip() == "```" and inside:
                break
            if inside:
                json_lines.append(line)
        if json_lines:
            return "\n".join(json_lines).strip()

    # 尝试提取 { ... } 之间的内容
    if "{" in content:
        start = content.index("{")
        # 找到最后一个 }
        end = content.rindex("}") + 1
        return content[start:end]

    return content


# ── 输出校验 ─────────────────────────────────────────────────────

_REQUIRED_FIELDS = {
    "summary": "本周暂无具体总结",
    "overall_score": 50,
    "strengths": ["继续保持"],
    "risks": ["暂无明显风险"],
    "suggestions": ["保持当前节奏"],
    "next_week_focus": "继续保持当前工作节奏",
    "encouragement": "加油！每一步都在进步 💪",
}


def validate_review_output(raw: dict) -> dict:
    """
    校验模型输出的结构化点评，确保所有必需字段存在且类型正确。
    缺失或类型错误的字段使用默认值填充。
    """
    validated = {}

    for field, default in _REQUIRED_FIELDS.items():
        value = raw.get(field)

        if field == "overall_score":
            if isinstance(value, (int, float)):
                validated[field] = max(0, min(100, int(value)))
            else:
                validated[field] = default

        elif field in ("strengths", "risks", "suggestions"):
            if isinstance(value, list) and len(value) > 0:
                # 确保列表中都是字符串
                validated[field] = [str(item) for item in value[:6]]
            else:
                validated[field] = default

        elif field in ("summary", "next_week_focus", "encouragement"):
            if isinstance(value, str) and len(value.strip()) > 0:
                validated[field] = value.strip()
            else:
                validated[field] = default

        else:
            validated[field] = value if value is not None else default

    return validated
