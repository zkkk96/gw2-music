"""core.keybinds 的单元测试。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.keybinds import (  # noqa: E402
    FUNCTIONS,
    KeyBindings,
    KeyBindingsError,
    default_profile_path,
    has_errors,
)
from core.keys import KeyChord, parse_chord  # noqa: E402


class DefaultsTests(unittest.TestCase):
    """默认配置测试。"""

    def test_all_functions_have_defaults(self) -> None:
        """默认配置必须覆盖全部功能。"""
        bindings = KeyBindings.defaults()
        self.assertEqual(len(bindings.items()), len(FUNCTIONS))
        self.assertEqual(bindings.get("note_1"), KeyChord("1"))
        self.assertEqual(bindings.get("note_8"), KeyChord("8"))
        self.assertEqual(bindings.get("accidental_1"), KeyChord("F1"))
        self.assertEqual(bindings.get("octave_down"), KeyChord("9"))
        self.assertEqual(bindings.get("octave_up"), KeyChord("0"))
        self.assertEqual(bindings.get("octave_toggle"), KeyChord("9"))
        self.assertEqual(bindings.get("stop_playing"), KeyChord("0"))

    def test_defaults_have_no_errors(self) -> None:
        """默认键位不应有错误。"""
        issues = KeyBindings.defaults().validate()
        self.assertFalse(has_errors(issues))

    def test_default_profile_path(self) -> None:
        """默认配置路径应位于项目的 profiles 目录。"""
        path = default_profile_path()
        self.assertEqual(path.name, "keybinds.json")
        self.assertEqual(path.parent.name, "profiles")


class MutationTests(unittest.TestCase):
    """修改与冲突检测测试。"""

    def test_get_unknown_function_raises(self) -> None:
        """未知功能 ID 应抛出异常。"""
        with self.assertRaises(KeyBindingsError):
            KeyBindings.defaults().get("unknown")

    def test_set_unknown_function_raises(self) -> None:
        """设置未知功能 ID 应抛出异常。"""
        with self.assertRaises(KeyBindingsError):
            KeyBindings.defaults().set_binding("unknown", KeyChord("1"))

    def test_find_owner(self) -> None:
        """应能查出组合键的占用者。"""
        bindings = KeyBindings.defaults()
        self.assertEqual(bindings.find_owner(KeyChord("3")), "note_3")
        self.assertIsNone(bindings.find_owner(KeyChord("3"), exclude="note_3"))
        self.assertIsNone(bindings.find_owner(KeyChord("F10")))

    def test_octave_modes_may_share_keys(self) -> None:
        """标准八度和长笛八度组之间允许共用键位。"""
        bindings = KeyBindings.defaults()
        self.assertEqual(bindings.get("octave_down"), KeyChord("9"))
        self.assertEqual(bindings.get("octave_toggle"), KeyChord("9"))
        self.assertEqual(bindings.get("octave_up"), KeyChord("0"))
        self.assertEqual(bindings.get("stop_playing"), KeyChord("0"))
        self.assertFalse(has_errors(bindings.validate()))
        self.assertIsNone(
            bindings.find_conflicting_owner(KeyChord("9"), "octave_toggle")
        )
        self.assertIsNone(
            bindings.find_conflicting_owner(KeyChord("9"), "octave_down")
        )
        self.assertIsNone(
            bindings.find_conflicting_owner(KeyChord("0"), "stop_playing")
        )
        self.assertIsNone(
            bindings.find_conflicting_owner(KeyChord("0"), "octave_up")
        )

    def test_same_mode_duplicate_is_error(self) -> None:
        """同一八度模式组内部不允许重复。"""
        bindings = KeyBindings.defaults()
        bindings.set_binding("octave_up", KeyChord("9"))
        self.assertTrue(has_errors(bindings.validate()))
        self.assertEqual(
            bindings.find_conflicting_owner(KeyChord("9"), "octave_up"),
            "octave_down",
        )

        bindings = KeyBindings.defaults()
        bindings.set_binding("stop_playing", KeyChord("9"))
        self.assertTrue(has_errors(bindings.validate()))
        self.assertEqual(
            bindings.find_conflicting_owner(KeyChord("9"), "stop_playing"),
            "octave_toggle",
        )

    def test_note_cannot_share_octave_key(self) -> None:
        """普通功能不能和八度键共用键位。"""
        bindings = KeyBindings.defaults()
        bindings.set_binding("note_1", KeyChord("9"))
        self.assertTrue(has_errors(bindings.validate()))
        self.assertEqual(
            bindings.find_conflicting_owner(KeyChord("9"), "note_1"),
            "octave_down",
        )

    def test_conflict_is_reported_as_error(self) -> None:
        """重复键位应被校验为错误。"""
        bindings = KeyBindings.defaults()
        bindings.set_binding("note_1", KeyChord("2"))
        issues = bindings.validate()
        self.assertTrue(has_errors(issues))
        self.assertTrue(any("多个功能占用" in issue.message for issue in issues))

    def test_reserved_combo_is_error(self) -> None:
        """系统保留组合应被校验为错误。"""
        bindings = KeyBindings.defaults()
        bindings.set_binding("note_1", parse_chord("Alt+F4"))
        issues = bindings.validate()
        self.assertTrue(has_errors(issues))
        self.assertTrue(any("系统保留" in issue.message for issue in issues))

    def test_single_key_warning_is_not_error(self) -> None:
        """F10 等单键提示应为警告而不是错误。"""
        bindings = KeyBindings.defaults()
        bindings.set_binding("note_1", KeyChord("F10"))
        issues = bindings.validate()
        self.assertFalse(has_errors(issues))
        self.assertTrue(any("F10" in issue.message for issue in issues))

    def test_modifier_combo_adds_warning(self) -> None:
        """带修饰键的组合应产生警告。"""
        bindings = KeyBindings.defaults()
        bindings.set_binding("note_1", parse_chord("Ctrl+1"))
        issues = bindings.validate()
        self.assertFalse(has_errors(issues))
        self.assertTrue(any("修饰键" in issue.message for issue in issues))

    def test_reset_restores_defaults(self) -> None:
        """恢复默认应清空全部修改。"""
        bindings = KeyBindings.defaults()
        bindings.set_binding("note_1", KeyChord("A"))
        bindings.reset_to_defaults()
        self.assertEqual(bindings.get("note_1"), KeyChord("1"))

    def test_snapshot_reflects_changes(self) -> None:
        """快照应随修改变化。"""
        bindings = KeyBindings.defaults()
        before = bindings.snapshot()
        bindings.set_binding("note_1", KeyChord("A"))
        self.assertNotEqual(before, bindings.snapshot())


class PersistenceTests(unittest.TestCase):
    """JSON 读写测试。"""

    def test_save_and_load_roundtrip(self) -> None:
        """保存后读取内容应一致。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "nested" / "keybinds.json"
            bindings = KeyBindings.defaults()
            bindings.profile_name = "我的配置"
            bindings.set_binding("note_1", KeyChord("A"))
            bindings.save(path)

            self.assertTrue(path.exists())
            self.assertFalse(path.with_name(path.name + ".tmp").exists())

            loaded = KeyBindings.load(path)
            self.assertEqual(loaded.profile_name, "我的配置")
            self.assertEqual(loaded.get("note_1"), KeyChord("A"))
            self.assertEqual(loaded.get("note_2"), KeyChord("2"))

    def test_load_missing_file_returns_defaults(self) -> None:
        """配置文件不存在时应返回默认配置。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            loaded = KeyBindings.load(Path(temp_dir) / "missing.json")
        self.assertEqual(loaded.get("note_1"), KeyChord("1"))

    def test_load_invalid_json_raises(self) -> None:
        """非法 JSON 应抛出配置错误。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "keybinds.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(KeyBindingsError):
                KeyBindings.load(path)

    def test_load_unknown_function_raises(self) -> None:
        """未知功能 ID 应抛出配置错误。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "keybinds.json"
            path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "bindings": {"unknown_function": {"key": "1", "modifiers": []}},
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(KeyBindingsError):
                KeyBindings.load(path)

    def test_load_missing_function_uses_default(self) -> None:
        """缺少功能时应补默认值并记录警告。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "keybinds.json"
            path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "bindings": {"note_1": {"key": "A", "modifiers": []}},
                    }
                ),
                encoding="utf-8",
            )
            loaded = KeyBindings.load(path)

        self.assertEqual(loaded.get("note_1"), KeyChord("A"))
        self.assertEqual(loaded.get("note_2"), KeyChord("2"))
        self.assertTrue(loaded.load_warnings)

    def test_load_rejects_future_schema(self) -> None:
        """未来版本号应被拒绝。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "keybinds.json"
            path.write_text(
                json.dumps({"schema_version": 99, "bindings": {"note_1": {"key": "1"}}}),
                encoding="utf-8",
            )
            with self.assertRaises(KeyBindingsError):
                KeyBindings.load(path)

    def test_save_rejects_conflicts(self) -> None:
        """存在错误级冲突时应拒绝保存。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "keybinds.json"
            bindings = KeyBindings.defaults()
            bindings.set_binding("note_1", KeyChord("2"))
            with self.assertRaises(KeyBindingsError):
                bindings.save(path)
            self.assertFalse(path.exists())

    def test_save_rejects_reserved_combo(self) -> None:
        """系统保留组合应阻止保存。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "keybinds.json"
            bindings = KeyBindings.defaults()
            bindings.set_binding("note_1", parse_chord("Alt+F4"))
            with self.assertRaises(KeyBindingsError):
                bindings.save(path)

    def test_export_does_not_change_source(self) -> None:
        """导出到其他路径时不应改变来源路径。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "source.json"
            export = Path(temp_dir) / "export.json"
            bindings = KeyBindings.defaults()
            bindings.save(source)
            original_source = bindings.source_path

            bindings.save(export, update_source=False)

            self.assertEqual(bindings.source_path, original_source)
            self.assertTrue(export.exists())


if __name__ == "__main__":
    unittest.main()