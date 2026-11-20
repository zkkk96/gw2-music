"""把播放管线结果格式化为日志行。"""

from __future__ import annotations

from core.instrument import InstrumentProfile
from core.pipeline import PipelineResult


def pipeline_log_lines(
    result: PipelineResult,
    profile: InstrumentProfile,
) -> list[str]:
    """生成解析、编曲、映射和时间表的日志文本。

    Args:
        result: 管线结果。
        profile: 当前乐器配置。

    Returns:
        日志行列表。
    """
    parsed = result.parsed
    arranged = result.arranged
    mapped = result.mapped
    plan = result.plan
    lines = [
        f"解析：{len(parsed.notes)} 个音符，{parsed.duration:.1f}s，"
        f"{len(parsed.tracks)} 条轨道。",
        f"编曲：移调 {arranged.transpose_applied:+d}，折返 "
        f"{arranged.folded_count}，丢弃 {arranged.dropped_count}，"
        f"复音裁剪 {arranged.polyphony_trimmed}。",
        f"映射：{len(mapped.notes)} 个按键组，跨八度拆分 "
        f"{mapped.split_chord_count}，单音拆分 {mapped.mono_split_count}，"
        f"丢弃 {mapped.dropped_count}。",
        f"时间表：{len(plan.notes)} 个事件，预计 {plan.duration:.1f}s，"
        f"最大延后 {plan.max_delay_ms:.1f}ms。",
    ]
    lines.extend(f"[提示] {warning}" for warning in result.warnings)
    if profile.supports_sustain:
        lines.append("[提示] 该乐器需要持续按键，当前按短音发送，可能偏断奏。")
    if profile.mono:
        lines.append("[提示] 该乐器为单音，和弦会拆成琶音。")
    return lines