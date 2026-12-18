"""把播放管线结果格式化为日志行。"""

from __future__ import annotations

from core.pipeline import PipelineResult


def pipeline_log_lines(result: PipelineResult) -> list[str]:
    """生成解析、分组、映射和时间表的日志文本。

    Args:
        result: 管线结果。

    Returns:
        日志行列表。
    """
    song = result.song
    grouped = result.grouped
    mapped = result.mapped
    plan = result.plan
    lines = [
        f"曲谱：{len(song.notes)} 个音符，{song.duration:.1f}s。",
        f"分组：{len(grouped.groups)} 个和弦，复音裁剪 {grouped.trimmed_count}。",
        f"映射：{len(mapped.notes)} 个按键组，跨八度拆分 "
        f"{mapped.split_chord_count}，丢弃 {mapped.dropped_count}。",
        f"时间表：{len(plan.notes)} 个事件，预计 {plan.duration:.1f}s，"
        f"最大延后 {plan.max_delay_ms:.1f}ms。",
    ]
    lines.extend(f"[提示] {warning}" for warning in result.warnings)
    return lines