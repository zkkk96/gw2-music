"""core.instrument 的单元测试。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.instrument import (  # noqa: E402
    InstrumentProfile,
    InstrumentProfileError,
    default_profiles_path,
    find_profile,
    load_profiles,
)


class InstrumentProfileTests(unittest.TestCase):
    """乐器配置模型测试。"""

    def test_major_accidental_offsets(self) -> None:
        """C 大调的变化音偏移应为 1、3、6、8、10。"""
        profile = InstrumentProfile(
            instrument_id="test",
            name="测试",
            root_midi_note=48,
            octave_count=3,
            start_octave=1,
            scale_offsets=(0, 2, 4, 5, 7, 9, 11, 12),
            accidentals=True,
            mono=False,
            supports_sustain=False,
            note_interval_ms=0,
            layout="standard",
        )
        self.assertEqual(profile.accidental_offsets, (1, 3, 6, 8, 10))
        self.assertEqual(profile.lowest_note, 48)
        self.assertEqual(profile.highest_note, 84)
        self.assertTrue(profile.fits(84))
        self.assertFalse(profile.fits(85))

    def test_dorian_accidental_offsets(self) -> None:
        """D 多利亚的变化音偏移应为 1、4、6、8、11。"""
        profile = InstrumentProfile(
            instrument_id="dorian",
            name="测试",
            root_midi_note=50,
            octave_count=3,
            start_octave=1,
            scale_offsets=(0, 2, 3, 5, 7, 9, 10, 12),
            accidentals=False,
            mono=False,
            supports_sustain=False,
            note_interval_ms=0,
            layout="standard",
        )
        self.assertEqual(profile.accidental_offsets, (1, 4, 6, 8, 11))

    def test_rejects_bad_scale_offsets(self) -> None:
        """非递增的音阶偏移应被拒绝。"""
        with self.assertRaises(InstrumentProfileError):
            InstrumentProfile(
                instrument_id="bad",
                name="测试",
                root_midi_note=48,
                octave_count=3,
                start_octave=0,
                scale_offsets=(0, 4, 2, 5, 7, 9, 11, 12),
                accidentals=True,
                mono=False,
                supports_sustain=False,
                note_interval_ms=0,
                layout="standard",
            )

    def test_accepts_reset_taps(self) -> None:
        """分层乐器可以用 reset_taps 指定重置按键次数。"""
        profile = InstrumentProfile(
            instrument_id="piano",
            name="测试钢琴",
            root_midi_note=48,
            octave_count=3,
            start_octave=0,
            scale_offsets=(0, 2, 4, 5, 7, 9, 11, 12),
            accidentals=True,
            mono=False,
            supports_sustain=False,
            note_interval_ms=0,
            layout="standard",
            reset_taps=4,
        )
        self.assertEqual(profile.reset_taps, 4)

    def test_rejects_bad_reset_taps(self) -> None:
        """reset_taps 小于 1 应报错。"""
        with self.assertRaises(InstrumentProfileError):
            InstrumentProfile(
                instrument_id="piano",
                name="测试钢琴",
                root_midi_note=48,
                octave_count=3,
                start_octave=0,
                scale_offsets=(0, 2, 4, 5, 7, 9, 11, 12),
                accidentals=True,
                mono=False,
                supports_sustain=False,
                note_interval_ms=0,
                layout="standard",
                reset_taps=0,
            )

    def test_toggle_mode_requires_two_octaves(self) -> None:
        """单键八度切换当前只支持两个八度。"""
        with self.assertRaises(InstrumentProfileError):
            InstrumentProfile(
                instrument_id="bad_toggle",
                name="测试",
                root_midi_note=48,
                octave_count=3,
                start_octave=0,
                scale_offsets=(0, 2, 4, 5, 7, 9, 11, 12),
                accidentals=False,
                mono=True,
                supports_sustain=True,
                note_interval_ms=0,
                layout="flute",
                octave_mode="toggle",
                has_stop_key=True,
            )

    def test_rejects_unknown_octave_mode(self) -> None:
        """未知八度模式应被拒绝。"""
        with self.assertRaises(InstrumentProfileError):
            InstrumentProfile(
                instrument_id="bad_mode",
                name="测试",
                root_midi_note=48,
                octave_count=2,
                start_octave=0,
                scale_offsets=(0, 2, 4, 5, 7, 9, 11, 12),
                accidentals=False,
                mono=False,
                supports_sustain=False,
                note_interval_ms=0,
                layout="standard",
                octave_mode="bogus",
            )

    def test_rejects_bad_start_octave(self) -> None:
        """超出范围的起始八度应被拒绝。"""
        with self.assertRaises(InstrumentProfileError):
            InstrumentProfile(
                instrument_id="bad",
                name="测试",
                root_midi_note=48,
                octave_count=2,
                start_octave=2,
                scale_offsets=(0, 2, 4, 5, 7, 9, 11, 12),
                accidentals=True,
                mono=False,
                supports_sustain=False,
                note_interval_ms=0,
                layout="standard",
            )


class LoadProfilesTests(unittest.TestCase):
    """配置文件读取测试。"""

    def test_load_default_profiles(self) -> None:
        """默认配置应包含九件乐器。"""
        profiles = load_profiles()
        self.assertEqual(len(profiles), 9)
        self.assertIn("c_major", profiles)
        self.assertIn("e_major_flute", profiles)
        self.assertIn("gw2_piano", profiles)
        piano = profiles["gw2_piano"]
        self.assertEqual(piano.reset_taps, 4)
        self.assertEqual(piano.start_octave, 0)
        c_major = profiles["c_major"]
        self.assertEqual(c_major.root_midi_note, 48)
        self.assertEqual(c_major.octave_count, 3)
        self.assertTrue(c_major.accidentals)
        self.assertEqual(c_major.highest_note, 84)
        flute = profiles["e_major_flute"]
        self.assertEqual(flute.octave_mode, "toggle")
        self.assertTrue(flute.has_stop_key)
        self.assertEqual(flute.start_octave, 0)
        self.assertEqual(c_major.octave_mode, "separate")
        self.assertFalse(c_major.has_stop_key)

    def test_default_profiles_path(self) -> None:
        """默认配置路径应指向 profiles/instruments.json。"""
        path = default_profiles_path()
        self.assertEqual(path.name, "instruments.json")
        self.assertEqual(path.parent.name, "profiles")

    def test_find_profile(self) -> None:
        """按 ID 查找乐器。"""
        profiles = load_profiles()
        profile = find_profile(profiles.values(), "c_major")
        self.assertEqual(profile.name.startswith("C 大调"), True)
        with self.assertRaises(InstrumentProfileError):
            find_profile(profiles.values(), "missing")

    def test_missing_file_returns_fallback(self) -> None:
        """配置文件不存在时应返回内置兜底配置。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            profiles = load_profiles(Path(temp_dir) / "missing.json")
        self.assertIn("c_major", profiles)
        self.assertEqual(len(profiles), 1)

    def test_invalid_json_raises(self) -> None:
        """非法 JSON 应抛出配置错误。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "instruments.json"
            path.write_text("{broken", encoding="utf-8")
            with self.assertRaises(InstrumentProfileError):
                load_profiles(path)

    def test_duplicate_profile_id_raises(self) -> None:
        """重复 ID 应抛出配置错误。"""
        profile_data = {
            "id": "dup",
            "name": "测试",
            "root_midi_note": 48,
            "octave_count": 3,
            "start_octave": 1,
            "scale_offsets": [0, 2, 4, 5, 7, 9, 11, 12],
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "instruments.json"
            path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "profiles": [profile_data, profile_data],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(InstrumentProfileError):
                load_profiles(path)

    def test_future_schema_rejected(self) -> None:
        """未来版本号应被拒绝。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "instruments.json"
            path.write_text(
                json.dumps({"schema_version": 99, "profiles": []}),
                encoding="utf-8",
            )
            with self.assertRaises(InstrumentProfileError):
                load_profiles(path)


if __name__ == "__main__":
    unittest.main()