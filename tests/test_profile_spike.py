"""send_profile_spike 的选择器测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
for _path in (_PROJECT_ROOT, _PROJECT_ROOT / "spike"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import send_profile_spike as profile_spike  # noqa: E402


class ResolveFunctionIdsTests(unittest.TestCase):
    """功能选择器解析测试。"""

    def test_notes_selector(self) -> None:
        """notes 应解析为 8 个音阶。"""
        ids = profile_spike.resolve_function_ids("notes")
        self.assertEqual(ids, [f"note_{index}" for index in range(1, 9)])

    def test_all_selector(self) -> None:
        """all 应包含全部功能。"""
        self.assertEqual(len(profile_spike.resolve_function_ids("all")), 17)

    def test_mixed_selectors_deduplicate(self) -> None:
        """混合选择器应去重并保持顺序。"""
        ids = profile_spike.resolve_function_ids("note_1, octaves note_1")
        self.assertEqual(ids, ["note_1", "octave_down", "octave_up"])

    def test_unknown_selector_raises(self) -> None:
        """未知选择器应抛出异常。"""
        with self.assertRaises(ValueError):
            profile_spike.resolve_function_ids("unknown")

    def test_empty_selector_raises(self) -> None:
        """空选择器应抛出异常。"""
        with self.assertRaises(ValueError):
            profile_spike.resolve_function_ids("   ")


if __name__ == "__main__":
    unittest.main()