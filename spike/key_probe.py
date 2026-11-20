"""M0 按键接收探针。

在没有激战2的电脑上，用这个窗口接收并显示 send_keys_spike.py 发出的按键，
用于验证:

1. SendInput 发送的扫描码是否被 Windows 正常翻译成按键事件。
2. 数字键、字母键、F1-F5 等按键是否都能送达。
3. 按下与抬起之间的时长，以及相邻按键的实际间隔。

使用方式:

    # 终端 1
    py -3 spike/key_probe.py

    # 终端 2（倒计时结束前点回探针窗口）
    py -3 spike/send_keys_spike.py --allow-any-window --countdown 5

注意: 探针只能验证 Windows 层的按键送达，不能验证游戏是否接收、
乐器最小音符间隔、和弦复音上限等游戏内行为。
"""

from __future__ import annotations

import argparse
import datetime
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

MAX_DISPLAY_LINES = 200


class KeyProbeApp:
    """按键接收探针主窗口。"""

    def __init__(self, root: tk.Tk, log_dir: Path) -> None:
        """初始化探针窗口。

        Args:
            root: Tk 根窗口。
            log_dir: 保存日志的目录。
        """
        self.root = root
        self.log_dir = log_dir
        self.lines: list[str] = []
        self.raw_log: list[str] = []
        self.pressed_at: dict[str, float] = {}
        self.last_press_at: float | None = None
        self.press_count = 0
        self.release_count = 0

        self.root.title("GW2 Music M0 按键探针")
        self.root.geometry("860x560")
        self.root.minsize(640, 420)

        self._build_ui()
        self._bind_events()
        self.root.after(100, self.root.focus_force)

    def _build_ui(self) -> None:
        """创建窗口控件。"""
        title = ttk.Label(
            self.root,
            text="保持此窗口在前台，然后在另一个终端运行：\n"
            "py -3 spike/send_keys_spike.py --allow-any-window --countdown 5",
            justify=tk.LEFT,
            padding=10,
        )
        title.pack(fill=tk.X)

        self.status_var = tk.StringVar(value="等待按键...")
        status = ttk.Label(
            self.root,
            textvariable=self.status_var,
            anchor=tk.W,
            relief=tk.SUNKEN,
            padding=6,
        )
        status.pack(fill=tk.X, padx=10)

        self.display_var = tk.StringVar(value="")
        display = ttk.Label(
            self.root,
            textvariable=self.display_var,
            justify=tk.LEFT,
            anchor=tk.NW,
            relief=tk.SUNKEN,
            padding=8,
            font=("Consolas", 10),
        )
        display.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        button_bar = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        button_bar.pack(fill=tk.X)

        ttk.Button(button_bar, text="清空", command=self.clear, takefocus=False).pack(side=tk.LEFT)
        ttk.Button(button_bar, text="保存日志", command=self.save_log, takefocus=False).pack(
            side=tk.LEFT, padx=8
        )
        ttk.Button(button_bar, text="退出", command=self.root.destroy, takefocus=False).pack(
            side=tk.RIGHT
        )

    def _bind_events(self) -> None:
        """绑定按键和点击事件。"""
        self.root.bind("<KeyPress>", self.on_key_press)
        self.root.bind("<KeyRelease>", self.on_key_release)
        # 点击窗口任意位置后把焦点还给根窗口，避免按钮抢走焦点。
        self.root.bind("<Button-1>", lambda _event: self.root.focus_force())

    @staticmethod
    def _format_key(event: tk.Event) -> str:
        """把 Tk 按键事件格式化为可读文本。

        Args:
            event: Tk 按键事件。

        Returns:
            包含 keysym 与 keycode 的字符串。
        """
        return f"{event.keysym} (keycode={event.keycode})"

    def _append_line(self, line: str) -> None:
        """向窗口和内存日志追加一行。

        Args:
            line: 要追加的文本。
        """
        timestamp = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
        full_line = f"{timestamp} {line}"
        self.lines.append(full_line)
        if len(self.lines) > MAX_DISPLAY_LINES:
            self.lines = self.lines[-MAX_DISPLAY_LINES:]
        self.raw_log.append(full_line)
        self.display_var.set("\n".join(self.lines))
        print(full_line)

    def on_key_press(self, event: tk.Event) -> str:
        """处理按键按下事件。

        Args:
            event: Tk 按键事件。

        Returns:
            "break"，阻止事件继续传播到默认控件。
        """
        now = time.perf_counter()
        self.press_count += 1

        interval_text = ""
        if self.last_press_at is not None:
            interval_text = f", 距上次 {(now - self.last_press_at) * 1000:+.2f} ms"
        self.last_press_at = now

        if event.keysym in self.pressed_at:
            interval_text += " [自动重复]"
        self.pressed_at[event.keysym] = now

        self._append_line(f"DOWN {self._format_key(event)}{interval_text}")
        self.status_var.set(
            f"按下 {self.press_count} 次，抬起 {self.release_count} 次，"
            f"最近按键: {event.keysym}"
        )
        return "break"

    def on_key_release(self, event: tk.Event) -> str:
        """处理按键抬起事件。

        Args:
            event: Tk 按键事件。

        Returns:
            "break"，阻止事件继续传播到默认控件。
        """
        now = time.perf_counter()
        self.release_count += 1

        held_text = ""
        pressed_at = self.pressed_at.pop(event.keysym, None)
        if pressed_at is not None:
            held_text = f", 按住 {(now - pressed_at) * 1000:.2f} ms"

        self._append_line(f"UP   {self._format_key(event)}{held_text}")
        self.status_var.set(
            f"按下 {self.press_count} 次，抬起 {self.release_count} 次，"
            f"最近按键: {event.keysym}"
        )
        return "break"

    def clear(self) -> None:
        """清空窗口显示，但保留内存中的完整日志。"""
        self.lines.clear()
        self.display_var.set("")
        self.status_var.set("显示已清空，内存日志仍保留，可点击保存日志。")

    def save_log(self) -> None:
        """把完整按键日志写入文件。"""
        if not self.raw_log:
            self.status_var.set("没有可保存的按键记录。")
            return

        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            filename = f"key_probe_{datetime.datetime.now():%Y%m%d_%H%M%S}.log"
            path = self.log_dir / filename
            path.write_text("\n".join(self.raw_log) + "\n", encoding="utf-8")
        except OSError as exc:
            self.status_var.set(f"保存失败: {exc}")
            print(f"[错误] 保存日志失败: {exc}", file=sys.stderr)
            return

        self.status_var.set(f"已保存: {path}")


def build_argument_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器。

    Returns:
        配置完成的 ArgumentParser。
    """
    parser = argparse.ArgumentParser(description="M0 按键接收探针")
    parser.add_argument(
        "--log-dir",
        type=Path,
        default=Path("logs"),
        help="日志保存目录，默认 logs",
    )
    return parser


def main() -> int:
    """脚本入口。

    Returns:
        进程退出码。
    """
    if sys.platform != "win32":
        print("错误: 本脚本只支持 Windows。", file=sys.stderr)
        return 1

    args = build_argument_parser().parse_args()
    root = tk.Tk()
    KeyProbeApp(root, args.log_dir)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())