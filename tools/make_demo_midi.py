"""生成用于测试的演示 MIDI 文件。

运行:
    .venv\\Scripts\\python.exe tools/make_demo_midi.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import mido

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_EXAMPLES = _PROJECT_ROOT / "examples"
_TICKS_PER_BEAT = 480


def _track_from_notes(
    name: str,
    notes: list[tuple[int, int, int]],
    channel: int,
) -> mido.MidiTrack:
    """把 ``(音高, 起始 tick, 时长 tick)`` 列表转换为轨道。

    Args:
        name: 轨道名称。
        notes: 音符列表。
        channel: MIDI 通道。

    Returns:
        mido 轨道。
    """
    track = mido.MidiTrack()
    track.append(mido.MetaMessage("track_name", name=name, time=0))

    events: list[tuple[int, int, mido.Message]] = []
    for pitch, start, duration in notes:
        events.append(
            (
                start,
                1,
                mido.Message(
                    "note_on", note=pitch, velocity=96, channel=channel, time=0
                ),
            )
        )
        events.append(
            (
                start + duration,
                0,
                mido.Message(
                    "note_off", note=pitch, velocity=0, channel=channel, time=0
                ),
            )
        )

    events.sort(key=lambda item: (item[0], item[1]))
    previous = 0
    for tick, _priority, message in events:
        message.time = tick - previous
        track.append(message)
        previous = tick
    return track


def _save(path: Path, tracks: list[mido.MidiTrack]) -> None:
    """保存类型 1 MIDI。

    Args:
        path: 输出路径。
        tracks: 轨道列表。
    """
    midi = mido.MidiFile(type=1, ticks_per_beat=_TICKS_PER_BEAT)
    meta = mido.MidiTrack()
    meta.append(mido.MetaMessage("track_name", name="Conductor", time=0))
    meta.append(
        mido.MetaMessage(
            "set_tempo",
            tempo=mido.bpm2tempo(120),
            time=0,
        )
    )
    midi.tracks.append(meta)
    midi.tracks.extend(tracks)
    path.parent.mkdir(parents=True, exist_ok=True)
    midi.save(path)
    print(f"已生成 {path}")


def main() -> int:
    """生成演示文件。

    Returns:
        进程退出码。
    """
    beat = _TICKS_PER_BEAT

    scale_notes = [
        (60, 0 * beat, beat),
        (62, 1 * beat, beat),
        (64, 2 * beat, beat),
        (65, 3 * beat, beat),
        (67, 4 * beat, beat),
        (69, 5 * beat, beat),
        (71, 6 * beat, beat),
        (72, 7 * beat, beat),
        (60, 8 * beat, 2 * beat),
        (64, 8 * beat, 2 * beat),
        (67, 8 * beat, 2 * beat),
        (74, 10 * beat, 2 * beat),
    ]
    _save(
        _EXAMPLES / "demo_scale.mid",
        [_track_from_notes("Scale and Chord", scale_notes, channel=0)],
    )

    twinkle_melody = [
        (60, 0, beat),
        (60, beat, beat),
        (67, 2 * beat, beat),
        (67, 3 * beat, beat),
        (69, 4 * beat, beat),
        (69, 5 * beat, beat),
        (67, 6 * beat, 2 * beat),
        (65, 8 * beat, beat),
        (65, 9 * beat, beat),
        (64, 10 * beat, beat),
        (64, 11 * beat, beat),
        (62, 12 * beat, beat),
        (62, 13 * beat, beat),
        (60, 14 * beat, 2 * beat),
    ]
    bass = [
        (48, 0, 4 * beat),
        (55, 4 * beat, 4 * beat),
        (53, 8 * beat, 4 * beat),
        (48, 12 * beat, 4 * beat),
    ]
    _save(
        _EXAMPLES / "demo_twinkle.mid",
        [
            _track_from_notes("Melody", twinkle_melody, channel=0),
            _track_from_notes("Bass", bass, channel=1),
        ],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())