"""PySide6 主窗口。

整合曲谱列表、乐器预设、播放控制、参数设置、音阶校准和日志。
MIDI 处理与播放由后台 worker 完成，界面线程只负责交互。
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSettings, QThread, QTimer, Qt
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from core.adapt_analysis import (
    analyze_adaptation,
    analyze_tracks,
    format_report,
    format_track_report,
)
from core.arranger import ArrangeError, ArrangeSettings
from core.errors import SongLoadError
from core.gw2mb_parser import instrument_display_name, suggest_profile_id
from core.instrument import InstrumentProfile
from core.key_log import default_key_log_path
from core.keybinds import KeyBindings, KeyBindingsError, default_profile_path
from core.midi_parser import ParsedMidi
from core.pipeline import PipelineResult, PipelineSettings
from core.preview import MidiPreviewPlayer, PreviewError, build_preview_score
from core.song_loader import load_song
from core.playback import PlaybackError, PlaybackSettings
from core.player import PlayerConfig, PlayerError
from input.sendinput import SendInputBackend
from ui.gw2mb_import_dialog import Gw2mbImportDialog
from ui.hotkey_manager import HotkeyManager
from ui.keybind_editor import KeybindEditorWindow
from ui.library_panel import LibraryPanel
from ui.log_panel import LogPanel
from ui.options_panel import OptionsPanel
from ui.pipeline_log import pipeline_log_lines
from ui.playback_panel import PlaybackPanel
from ui.playback_worker import (
    BackendFactory,
    PlaybackRequest,
    PlaybackWorker,
    ScaleTestRequest,
    ScaleTestWorker,
)
from ui.settings_store import WindowSettings
from ui.style import MAIN_WINDOW_STYLESHEET

# gw2mb 导入文件名中的乐器标记，例如 “Title - [harp] [gw2mb-10629].abc”。
_GW2MB_FILENAME_PATTERN = re.compile(
    r"\[(harp|lute|flute|bell2|bell|bass|horn)\] \[gw2mb-\d+\]",
    re.IGNORECASE,
)


class MainWindow(QMainWindow):
    """GW2 Music 主窗口。"""

    def __init__(
        self,
        profiles: dict[str, InstrumentProfile],
        keybinds_path: Path | None = None,
        settings: QSettings | None = None,
        backend_factory: BackendFactory | None = None,
        parent: QWidget | None = None,
        enable_global_hotkeys: bool = True,
        preview_factory: Callable[[], MidiPreviewPlayer] | None = None,
    ) -> None:
        """初始化主窗口。

        Args:
            profiles: 乐器配置字典。
            keybinds_path: 键位配置文件路径。
            settings: QSettings；测试时可传入临时 INI。
            backend_factory: 输入后端工厂；测试时可注入假后端。
            parent: 父窗口。
            enable_global_hotkeys: 是否注册真实全局热键；测试时关闭。
            preview_factory: 本地试听播放器工厂；测试时可注入假实现。
        """
        super().__init__(parent)
        if not profiles:
            raise ValueError("没有可用的乐器配置")

        self._profiles = dict(profiles)
        self._keybinds_path = keybinds_path or default_profile_path()
        self._settings = settings or QSettings("GW2Music", "MainWindow")
        self._settings_store = WindowSettings(self._settings)
        self._backend_factory = backend_factory or SendInputBackend
        self._enable_global_hotkeys = enable_global_hotkeys
        self._hotkey_manager: HotkeyManager | None = None
        self._preview_factory = preview_factory or MidiPreviewPlayer
        self._preview_player = self._preview_factory()
        self._preview_active = False
        self._preview_timer = QTimer(self)
        self._preview_timer.setInterval(500)
        self._preview_timer.timeout.connect(self._update_preview_state)

        self._thread: QThread | None = None
        self._worker: PlaybackWorker | ScaleTestWorker | None = None
        self._session_active = False
        self._session_kind = ""
        self._parsed_info: ParsedMidi | None = None
        self._selected_path: Path | None = None
        self._last_dir = str(Path.home())
        self._keybind_status_ok = True
        self._keybind_editor: KeybindEditorWindow | None = None
        self._input_widgets: list[QWidget] = []
        self._input_actions: list[QAction] = []

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(200)
        self._poll_timer.timeout.connect(self._on_poll)

        self._build_ui()
        self._create_aliases()
        self._populate_instruments()
        self._restore_settings()
        self._connect_panels()
        self._init_hotkeys()
        self._load_playlist()
        self._refresh_keybind_status(silent=True)
        self._update_transport_state()
        self._log("就绪。添加 MIDI/ABC 曲谱后即可播放。")

    # ------------------------------------------------------------------
    # 界面搭建
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        """创建主窗口骨架。"""
        self.setWindowTitle("GW2 Music")
        self.resize(1240, 860)
        self.setMinimumSize(1020, 720)
        self.setStyleSheet(MAIN_WINDOW_STYLESHEET)
        self._build_menu()

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        title = QLabel("GW2 Music")
        title.setObjectName("appTitle")
        subtitle = QLabel("激战2 乐器演奏辅助 · 不注入、不读取、不修改游戏进程")
        subtitle.setObjectName("muted")
        root.addWidget(title)
        root.addWidget(subtitle)

        self._main_splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(self._main_splitter, 1)

        self._library = LibraryPanel()
        self._main_splitter.addWidget(self._library)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        self._build_right_panel(right_layout)
        self._main_splitter.addWidget(right)
        self._main_splitter.setSizes([350, 850])
        self.statusBar().showMessage("就绪")

    def _build_right_panel(self, layout: QVBoxLayout) -> None:
        """创建右侧控制区和日志区。

        Args:
            layout: 右侧布局。
        """
        self._right_splitter = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(self._right_splitter, 1)

        top = QWidget()
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(10)
        self._playback_panel = PlaybackPanel()
        top_layout.addWidget(self._playback_panel)
        self._options = OptionsPanel()
        top_layout.addWidget(self._options)
        top_layout.addStretch(1)

        self._right_splitter.addWidget(top)
        self._log_panel = LogPanel()
        self._right_splitter.addWidget(self._log_panel)
        self._right_splitter.setSizes([580, 220])

    def _build_menu(self) -> None:
        """创建菜单栏。"""
        menu = self.menuBar()

        file_menu = menu.addMenu("文件")
        add_action = QAction("添加曲谱...", self)
        add_action.setShortcut(QKeySequence("Ctrl+O"))
        add_action.triggered.connect(self._on_add_songs)
        file_menu.addAction(add_action)
        gw2mb_action = QAction("从 GW2MB 归档导入...", self)
        gw2mb_action.setShortcut(QKeySequence("Ctrl+Shift+O"))
        gw2mb_action.triggered.connect(self._on_import_gw2mb)
        file_menu.addAction(gw2mb_action)
        file_menu.addSeparator()
        exit_action = QAction("退出", self)
        exit_action.setShortcut(QKeySequence("Ctrl+Q"))
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        settings_menu = menu.addMenu("设置")
        edit_action = QAction("编辑键位...", self)
        edit_action.triggered.connect(self._open_keybind_editor)
        settings_menu.addAction(edit_action)
        reload_action = QAction("重新加载键位", self)
        reload_action.triggered.connect(self._on_reload_keybinds)
        settings_menu.addAction(reload_action)
        self._hotkey_action = QAction("快捷键...", self)
        self._hotkey_action.triggered.connect(self._open_hotkey_dialog)
        settings_menu.addAction(self._hotkey_action)

        help_menu = menu.addMenu("帮助")
        about_action = QAction("关于", self)
        about_action.triggered.connect(self._on_about)
        help_menu.addAction(about_action)

        self._input_actions.extend(
            [add_action, gw2mb_action, edit_action, reload_action, self._hotkey_action]
        )

    def _create_aliases(self) -> None:
        """为面板控件创建短别名。"""
        self._playlist = self._library.playlist
        self._instrument_combo = self._library.instrument_combo
        self._keybind_status_label = self._library.keybind_status_label
        self._tempo_spin = self._options.tempo_spin
        self._transpose_spin = self._options.transpose_spin
        self._min_interval_spin = self._options.min_interval_spin
        self._hold_spin = self._options.hold_spin
        self._polyphony_spin = self._options.polyphony_spin
        self._countdown_spin = self._options.countdown_spin
        self._latency_spin = self._options.latency_spin
        self._auto_transpose_check = self._options.auto_transpose_check
        self._fold_check = self._options.fold_check
        self._single_octave_check = self._options.single_octave_check
        self._melody_check = self._options.melody_check
        self._octave_reset_check = self._options.octave_reset_check
        self._allow_any_check = self._options.allow_any_check
        self._hotkeys_check = self._options.hotkeys_check
        self._test_scale_button = self._options.test_scale_button
        self._play_button = self._playback_panel.play_button
        self._track_combo = self._playback_panel.track_combo
        self._song_info_label = self._playback_panel.song_info_label
        self._input_widgets.append(self._track_combo)
        self._input_widgets.append(self._library)
        self._input_widgets.append(self._options)

    def _connect_panels(self) -> None:
        """连接面板信号。"""
        self._library.song_selected.connect(self._on_song_selected_path)
        self._library.playlist_changed.connect(self._on_playlist_changed)
        self._library.instrument_changed.connect(self._on_instrument_changed)
        self._library.add_requested.connect(self._on_add_songs)
        self._library.gw2mb_import_requested.connect(self._on_import_gw2mb)
        self._library.edit_keybinds_requested.connect(self._open_keybind_editor)
        self._library.reload_keybinds_requested.connect(self._on_reload_keybinds)
        self._library.log.connect(self._log)
        self._options.test_scale_requested.connect(self._start_scale_test)
        self._options.hotkey_requested.connect(self._open_hotkey_dialog)
        self._playback_panel.play_clicked.connect(self._start_playback)
        self._playback_panel.pause_clicked.connect(self._on_pause_clicked)
        self._playback_panel.stop_clicked.connect(self._on_stop_clicked)
        self._playback_panel.preview_clicked.connect(self._on_preview_clicked)
        self._playback_panel.preview_stop_clicked.connect(
            self._on_preview_stop_clicked
        )
        self._playback_panel.analyze_clicked.connect(self._on_analyze_clicked)
        self._playback_panel.recommend_clicked.connect(self._on_recommend_tracks)

    # ------------------------------------------------------------------
    # 全局快捷键
    # ------------------------------------------------------------------

    def _init_hotkeys(self) -> None:
        """创建快捷键管理器并连接信号。"""
        self._hotkey_manager = HotkeyManager(
            self._settings,
            self._hotkeys_check,
            self._enable_global_hotkeys,
            parent=self,
        )
        self._hotkey_manager.play_requested.connect(self._on_global_play)
        self._hotkey_manager.pause_requested.connect(self._on_pause_clicked)
        self._hotkey_manager.stop_requested.connect(self._on_stop_clicked)
        self._hotkey_manager.log.connect(self._log)
        self._hotkey_manager.start()

    def _open_hotkey_dialog(self) -> None:
        """打开快捷键设置对话框。"""
        if self._session_active or self._hotkey_manager is None:
            return
        self._hotkey_manager.open_dialog(self)

    def _on_global_play(self) -> None:
        """响应全局播放热键。"""
        if self._session_active:
            return
        if (
            self._selected_path is None
            or self._parsed_info is None
            or not self._parsed_info.notes
        ):
            self._log("[提示] 全局播放热键：没有可播放的曲谱。")
            return
        if not self._keybind_status_ok:
            self._log("[提示] 全局播放热键：键位配置有错误。")
            return
        self._log("收到全局播放热键。")
        self._start_playback()

    # ------------------------------------------------------------------
    # 本地试听
    # ------------------------------------------------------------------

    def _on_preview_clicked(self) -> None:
        """使用系统 MIDI 合成器本地试听当前曲谱。"""
        if self._session_active:
            return
        if (
            self._selected_path is None
            or self._parsed_info is None
            or not self._parsed_info.notes
        ):
            self._log("[提示] 没有可试听的曲谱。")
            return
        try:
            parsed = load_song(
                self._selected_path,
                track=self._current_track(),
                allow_empty=True,
            )
            title = self._selected_path.stem
            if (
                self._selected_path.suffix.lower() in {".abc", ".json"}
                and parsed.tracks
            ):
                title = parsed.tracks[0].name or title
            score = build_preview_score(parsed.notes, title)
            self._preview_player.play_score(score)
        except (SongLoadError, PreviewError) as exc:
            self._preview_active = False
            self._preview_timer.stop()
            self._update_transport_state()
            self._log(f"[错误] 本地试听失败: {exc}")
            if self.isVisible():
                QMessageBox.warning(self, "本地试听失败", str(exc))
            return

        self._preview_active = True
        self._preview_timer.start()
        self._update_transport_state()
        self._log(f"本地试听开始：{title}（不发送按键）。")

    def _on_preview_stop_clicked(self) -> None:
        """停止本地试听。"""
        self._stop_preview()

    def _on_analyze_clicked(self) -> None:
        """分析当前曲谱在所选乐器上的适配情况，结果写入日志。"""
        if self._session_active:
            return
        if self._selected_path is None:
            self._log("[提示] 请先选择曲谱。")
            return
        profile = self._current_profile()
        try:
            parsed = load_song(
                self._selected_path,
                track=self._current_track(),
                allow_empty=True,
            )
        except SongLoadError as exc:
            self._log(f"[错误] 适配分析失败: {exc}")
            return
        if not parsed.notes:
            self._log("[提示] 当前轨道没有可分析的音符。")
            return

        try:
            report = analyze_adaptation(
                parsed.notes,
                profile,
                melody_only=self._melody_check.isChecked(),
            )
        except ValueError as exc:
            self._log(f"[错误] 适配分析失败: {exc}")
            return

        self._log(f"适配分析：{self._selected_path.name}")
        self._log(format_report(report))
        suggested = report.suggested.shift
        current = self._transpose_spin.value()
        if current != suggested:
            self._log(
                f"[提示] 建议把移调设为 {suggested:+d} 半音"
                f"（当前 {current:+d}），并关闭自动移调。"
            )
        self.statusBar().showMessage("适配分析完成，结果见日志")

    def _on_recommend_tracks(self) -> None:
        """逐条轨道分析并推荐最适合当前乐器的一条。"""
        if self._session_active:
            return
        if self._selected_path is None:
            self._log("[提示] 请先选择曲谱。")
            return
        profile = self._current_profile()
        try:
            overview = load_song(self._selected_path, allow_empty=True)
        except SongLoadError as exc:
            self._log(f"[错误] 轨道推荐失败: {exc}")
            return

        track_inputs = []
        for info in overview.tracks:
            if info.note_count <= 0:
                continue
            try:
                track_parsed = load_song(
                    self._selected_path,
                    track=info.index,
                    allow_empty=True,
                )
            except SongLoadError as exc:
                self._log(f"[提示] 轨道 {info.index} 解析失败: {exc}")
                continue
            track_inputs.append((info.index, info.name, track_parsed.notes))

        if not track_inputs:
            self._log("[提示] 没有可分析的轨道。")
            return

        melody_only = self._melody_check.isChecked()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            results = analyze_tracks(
                track_inputs,
                profile,
                melody_only=melody_only,
            )
        finally:
            QApplication.restoreOverrideCursor()

        self._log(f"轨道推荐：{self._selected_path.name}")
        self._log(format_track_report(results, profile.name))
        self.statusBar().showMessage("轨道推荐完成，结果见日志")

    def _stop_preview(self, silent: bool = False) -> None:
        """停止试听并清理状态。

        Args:
            silent: 是否抑制日志。
        """
        was_active = self._preview_active
        self._preview_player.close()
        self._preview_timer.stop()
        self._preview_active = False
        self._update_transport_state()
        if was_active and not silent:
            self._log("本地试听已停止。")

    def _update_preview_state(self) -> None:
        """轮询试听是否自然结束。"""
        if not self._preview_active:
            return
        if self._preview_player.is_playing():
            return
        self._preview_player.close()
        self._preview_active = False
        self._preview_timer.stop()
        self._update_transport_state()
        self._log("本地试听结束。")

    # ------------------------------------------------------------------
    # 乐器与设置
    # ------------------------------------------------------------------

    def _populate_instruments(self) -> None:
        """填充乐器下拉框。"""
        saved_id = str(self._settings.value("instrument/id", "c_major"))
        items: list[tuple[str, str, str]] = []
        for profile in self._profiles.values():
            tooltip = (
                f"{profile.description}\n"
                f"{profile.range_description}；{profile.octave_range_description}"
            )
            items.append((profile.instrument_id, profile.name, tooltip))
        self._library.set_instrument_items(items, saved_id)
        self._update_instrument_info()

    def _current_profile(self) -> InstrumentProfile:
        """返回当前乐器配置。

        Returns:
            当前选中的乐器。
        """
        profile_id = self._library.current_instrument_id()
        return self._profiles.get(profile_id) or next(iter(self._profiles.values()))

    def _on_instrument_changed(self, profile_id: str) -> None:
        """乐器选择变化时更新信息和设置。

        Args:
            profile_id: 新乐器 ID。
        """
        self._update_instrument_info()
        self._settings.setValue("instrument/id", profile_id)

    def _update_instrument_info(self) -> None:
        """刷新乐器说明。"""
        profile = self._current_profile()
        flags = ["支持变化音" if profile.accidentals else "无变化音"]
        if profile.mono:
            flags.append("单音")
        if profile.supports_sustain:
            flags.append("持续音")
        if profile.octave_mode == "toggle":
            flags.append("单键八度")
        if profile.has_stop_key:
            flags.append("带停止键")
        if profile.note_interval_ms:
            flags.append(f"建议间隔 {profile.note_interval_ms} ms")
        text = (
            f"{profile.range_description}；{profile.octave_range_description}\n"
            + "；".join(flags)
        )
        self._library.set_instrument_info(text, profile.description)

    def _restore_settings(self) -> None:
        """恢复窗口布局和参数。"""
        self._last_dir, saved_id = self._settings_store.restore(
            self,
            self._main_splitter,
            self._right_splitter,
            self._options,
        )
        self._library.select_instrument(saved_id)
        self._update_instrument_info()

    def _save_settings(self) -> None:
        """保存窗口布局和参数。"""
        self._settings_store.save(
            self,
            self._main_splitter,
            self._right_splitter,
            self._options,
            self._library.current_instrument_id(),
            self._library.playlist_paths(),
            self._last_dir,
        )
        if self._hotkey_manager is not None:
            self._hotkey_manager.save_settings()

    # ------------------------------------------------------------------
    # 曲谱列表
    # ------------------------------------------------------------------

    def _load_playlist(self) -> None:
        """从设置恢复曲谱列表。"""
        raw = self._settings.value("playlist/paths", [])
        if isinstance(raw, str):
            paths = [raw]
        elif isinstance(raw, list):
            paths = [str(item) for item in raw]
        else:
            paths = []
        if paths:
            self._library.load_paths([Path(path) for path in paths])
        else:
            self._clear_song_info()

    def _add_playlist_paths(self, paths: list[Path], save: bool = True) -> None:
        """向列表添加曲谱。

        Args:
            paths: 文件路径列表。
            save: 保留参数以兼容调用方；保存由 playlist_changed 触发。
        """
        _ = save
        self._library.add_paths(paths)

    def _on_add_songs(self) -> None:
        """打开文件对话框添加 MIDI。"""
        files, _selected_filter = QFileDialog.getOpenFileNames(
            self,
            "添加 MIDI",
            self._last_dir,
            "曲谱文件 (*.mid *.midi *.abc *.json);;"
            "MIDI (*.mid *.midi);;ABC (*.abc);;曲谱 JSON (*.json);;所有文件 (*)",
        )
        if not files:
            return
        self._last_dir = str(Path(files[0]).parent)
        self._library.add_paths([Path(filename) for filename in files])
        self._save_settings()

    def _on_import_gw2mb(self) -> None:
        """打开 gw2mb 归档并选择导入曲谱。"""
        if self._session_active:
            self._log("[提示] 播放中不能导入曲谱。")
            return
        file_path, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "选择 gw2mb 归档页面",
            self._last_dir,
            "gw2mb 归档 (*.html *.htm);;所有文件 (*)",
        )
        if not file_path:
            return
        self._last_dir = str(Path(file_path).parent)
        dialog = Gw2mbImportDialog(Path(file_path), self)
        dialog.songs_imported.connect(self._on_gw2mb_songs_imported)
        dialog.exec()

    def _on_gw2mb_songs_imported(
        self,
        paths: object,
        source_instrument: str,
    ) -> None:
        """把 gw2mb 导入结果加入播放列表，并按来源乐器切换配置。

        Args:
            paths: 导入的文件路径列表。
            source_instrument: 本次导入共有的来源乐器；空字符串表示混合。
        """
        imported_paths = [Path(str(path)) for path in paths]  # type: ignore[union-attr]
        added = self._library.add_paths(imported_paths)
        self._save_settings()
        self._log(
            f"[GW2MB] 导入 {len(imported_paths)} 首曲谱，"
            f"播放列表新增 {added} 首。"
        )

        if not source_instrument:
            self._log("[GW2MB] 本次导入包含多种乐器，未自动切换乐器配置。")
            return
        profile_id = suggest_profile_id(source_instrument)
        profile = self._profiles.get(profile_id) if profile_id else None
        if profile is None:
            self._log(
                f"[GW2MB] 来源乐器 {source_instrument} 没有匹配的乐器配置，"
                "请手动选择。"
            )
            return
        self._library.select_instrument(profile.instrument_id)
        self._on_instrument_changed(profile.instrument_id)
        self._log(
            f"[GW2MB] 检测到来源乐器 {source_instrument}，"
            f"已切换到 {profile.name}。"
        )

    def _on_playlist_changed(self) -> None:
        """曲谱列表变化时保存并刷新状态。"""
        self._save_settings()
        self._update_transport_state()

    def _on_song_selected_path(self, path_text: str) -> None:
        """处理曲谱选择。

        Args:
            path_text: 路径字符串；空字符串表示清空选择。
        """
        if not path_text:
            self._clear_song_info()
            return
        self._selected_path = Path(path_text)
        self._load_song_info(self._selected_path)

    def _load_song_info(self, path: Path) -> None:
        """解析 MIDI 元信息并填充轨道下拉框。

        Args:
            path: MIDI 文件路径。
        """
        self._stop_preview(silent=True)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            parsed = load_song(path, allow_empty=True)
        except SongLoadError as exc:
            self._log(f"[错误] 无法解析 {path.name}: {exc}")
            self._clear_song_info()
            self._playback_panel.set_error(path.name, f"解析失败：{exc}")
            return
        finally:
            QApplication.restoreOverrideCursor()

        self._parsed_info = parsed
        display_title = path.name
        if (
            path.suffix.lower() in {".abc", ".json"}
            and parsed.tracks
            and parsed.tracks[0].name
        ):
            display_title = parsed.tracks[0].name
        instrument_note = ""
        instrument_match = _GW2MB_FILENAME_PATTERN.search(path.name)
        if instrument_match is not None:
            instrument_note = (
                f"来源乐器 {instrument_display_name(instrument_match.group(1))} · "
            )
        self._playback_panel.set_song(
            display_title,
            f"{instrument_note}时长 {parsed.duration:.1f}s · "
            f"音符 {len(parsed.notes)} · 轨道 {len(parsed.tracks)} · "
            f"速度变化 {parsed.tempo_changes}",
            str(path),
        )
        self._playback_panel.set_tracks(
            [
                (track.index, track.name, track.note_count, track.drum_note_count)
                for track in parsed.tracks
            ]
        )
        self._playback_panel.set_total(parsed.duration)
        for warning in parsed.warnings:
            self._log(f"[曲谱提示] {warning}")
        self._log(f"已加载 {display_title}: {len(parsed.notes)} 个音符。")
        self._update_transport_state()

    def _clear_song_info(self) -> None:
        """清空当前曲谱信息。"""
        self._stop_preview(silent=True)
        self._parsed_info = None
        self._selected_path = None
        self._playback_panel.clear_song()
        self._update_transport_state()

    def _current_track(self) -> int | None:
        """返回当前选择的轨道。

        Returns:
            轨道编号；合并全部轨道时返回 None。
        """
        return self._playback_panel.current_track()

    # ------------------------------------------------------------------
    # 键位
    # ------------------------------------------------------------------

    def _refresh_keybind_status(self, silent: bool = True) -> None:
        """刷新键位配置状态。

        Args:
            silent: 是否抑制日志输出。
        """
        try:
            display_path = self._keybinds_path.resolve().relative_to(
                Path.cwd().resolve()
            )
        except (OSError, ValueError):
            display_path = self._keybinds_path
        path_text = f"配置：{display_path}"
        missing = not self._keybinds_path.exists()
        try:
            bindings = KeyBindings.load(self._keybinds_path)
        except KeyBindingsError as exc:
            self._keybind_status_ok = False
            self._library.set_keybind_texts(
                path_text, f"读取失败：{exc}", "#B00020"
            )
            if not silent:
                self._log(f"[错误] 键位配置读取失败: {exc}")
            self._update_transport_state()
            return

        issues = bindings.validate()
        errors = [issue for issue in issues if issue.is_error]
        warnings = [issue for issue in issues if not issue.is_error]
        self._keybind_status_ok = not errors

        if errors:
            text = f"存在 {len(errors)} 项错误，请编辑键位。"
            color = "#B00020"
        elif warnings:
            text = f"正常，{len(warnings)} 条提示。"
            color = "#B26A00"
        elif missing:
            text = "未找到配置，使用内置默认键位。"
            color = "#6B7280"
        else:
            text = "正常。"
            color = "#6B7280"

        self._library.set_keybind_texts(path_text, text, color)
        if not silent:
            for issue in issues[:5]:
                self._log(f"[键位] {issue.message}")
        self._update_transport_state()

    def _load_keybinds_or_raise(self) -> KeyBindings:
        """加载并校验键位，失败时抛出 ValueError。

        Returns:
            键位配置。

        Raises:
            ValueError: 配置存在错误级问题。
        """
        missing = not self._keybinds_path.exists()
        try:
            bindings = KeyBindings.load(self._keybinds_path)
        except KeyBindingsError as exc:
            raise ValueError(f"键位配置读取失败: {exc}") from exc
        if missing:
            self._log("提示：键位配置不存在，使用内置默认键位。")
        errors = [issue.message for issue in bindings.validate() if issue.is_error]
        if errors:
            raise ValueError("键位配置存在错误：\n" + "\n".join(errors[:5]))
        return bindings

    def _open_keybind_editor(self) -> None:
        """打开键位设置窗口。"""
        if self._session_active:
            return
        if self._keybind_editor is not None:
            self._keybind_editor.showNormal()
            self._keybind_editor.raise_()
            self._keybind_editor.activateWindow()
            return
        editor = KeybindEditorWindow(self._keybinds_path, parent=self)
        editor.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        editor.destroyed.connect(self._on_keybind_editor_closed)
        editor.show()
        self._keybind_editor = editor

    def _on_keybind_editor_closed(self, _obj: object = None) -> None:
        """键位窗口关闭后刷新状态。

        Args:
            _obj: destroyed 信号传入的对象。
        """
        self._keybind_editor = None
        self._refresh_keybind_status(silent=False)

    def _on_reload_keybinds(self) -> None:
        """重新读取键位配置。"""
        self._refresh_keybind_status(silent=False)
        self._log("键位配置已重新加载。")

    # ------------------------------------------------------------------
    # 播放流程
    # ------------------------------------------------------------------

    def _build_playback_request(self) -> PlaybackRequest:
        """根据界面状态构造播放请求。

        Returns:
            播放请求。

        Raises:
            ValueError: 曲谱、键位或参数不合法。
        """
        if self._selected_path is None or self._parsed_info is None:
            raise ValueError("请先选择可播放的 MIDI 文件")
        if not self._parsed_info.notes:
            raise ValueError("当前 MIDI 没有可播放的音符")

        profile = self._current_profile()
        keybinds = self._load_keybinds_or_raise()
        min_interval = max(
            self._min_interval_spin.value(), profile.note_interval_ms
        )
        if min_interval > self._min_interval_spin.value():
            self._log(
                f"提示：{profile.name} 建议最小间隔 "
                f"{profile.note_interval_ms} ms，已自动调整。"
            )
        hold = self._hold_spin.value()
        if hold >= min_interval:
            raise ValueError("按住时长必须小于最小间隔")

        arrange = ArrangeSettings(
            transpose_semitones=self._transpose_spin.value(),
            auto_transpose=self._auto_transpose_check.isChecked(),
            fold_out_of_range=self._fold_check.isChecked(),
            quantize_ms=10,
            chord_window_ms=20,
            max_polyphony=self._polyphony_spin.value(),
            single_octave=self._single_octave_check.isChecked(),
            melody_only=self._melody_check.isChecked(),
        )
        playback = PlaybackSettings(
            min_interval_ms=min_interval,
            hold_ms=hold,
            tempo_scale=self._tempo_spin.value(),
            latency_offset_ms=self._latency_spin.value(),
        )
        pipeline = PipelineSettings(
            track=self._current_track(),
            include_drums=False,
            initial_octave=(
                profile.start_octave
                if profile.octave_mode == "toggle"
                else (
                    0
                    if self._octave_reset_check.isChecked()
                    else profile.start_octave
                )
            ),
            arrange=arrange,
            split_gap_ms=100,
            mono_gap_ms=80,
            playback=playback,
        )
        player_config = PlayerConfig(
            countdown_seconds=self._countdown_spin.value(),
            startup_delay_ms=300,
            reset_octave=self._octave_reset_check.isChecked(),
            allow_any_window=self._allow_any_check.isChecked(),
            verbose=False,
        )
        return PlaybackRequest(
            midi_path=self._selected_path,
            profile=profile,
            keybinds=keybinds,
            pipeline_settings=pipeline,
            player_config=player_config,
            enable_hotkeys=False,
            key_log_path=default_key_log_path(),
        )

    def _start_playback(self) -> None:
        """开始播放当前曲谱。"""
        if self._session_active:
            return
        self._stop_preview(silent=True)
        try:
            request = self._build_playback_request()
        except (ValueError, ArrangeError, PlaybackError, PlayerError) as exc:
            self._show_error("无法播放", str(exc))
            return

        worker = PlaybackWorker(request, backend_factory=self._backend_factory)
        self._start_session(worker, "播放")
        self._log(f"准备播放：{self._selected_path.name}")
        self._save_settings()

    def _start_scale_test(self) -> None:
        """测试音阶，用于校准间隔和按住时长。"""
        if self._session_active:
            return
        self._stop_preview(silent=True)
        profile = self._current_profile()
        try:
            keybinds = self._load_keybinds_or_raise()
            min_interval = max(
                self._min_interval_spin.value(), profile.note_interval_ms
            )
            hold = self._hold_spin.value()
            if hold >= min_interval:
                raise ValueError("按住时长必须小于最小间隔")
            player_config = PlayerConfig(
                countdown_seconds=self._countdown_spin.value(),
                startup_delay_ms=300,
                reset_octave=self._octave_reset_check.isChecked(),
                allow_any_window=self._allow_any_check.isChecked(),
                verbose=False,
            )
        except (ValueError, PlayerError) as exc:
            self._show_error("无法测试", str(exc))
            return

        request = ScaleTestRequest(
            profile=profile,
            keybinds=keybinds,
            player_config=player_config,
            min_interval_ms=min_interval,
            hold_ms=hold,
            enable_hotkeys=False,
            key_log_path=default_key_log_path(),
        )
        worker = ScaleTestWorker(request, backend_factory=self._backend_factory)
        self._start_session(worker, "音阶测试")
        self._log("准备测试音阶 1-8。")

    def _start_session(
        self,
        worker: PlaybackWorker | ScaleTestWorker,
        kind: str,
    ) -> None:
        """启动后台 worker。

        Args:
            worker: 已配置的 worker。
            kind: 动作名称。
        """
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.log.connect(self._on_worker_log)
        worker.progress.connect(self._on_worker_progress)
        worker.finished.connect(self._on_worker_finished)
        worker.failed.connect(self._on_worker_failed)
        if isinstance(worker, PlaybackWorker):
            worker.prepared.connect(self._on_worker_prepared)
        worker.finished.connect(thread.quit, Qt.ConnectionType.DirectConnection)
        worker.failed.connect(thread.quit, Qt.ConnectionType.DirectConnection)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_thread_finished)

        self._thread = thread
        self._worker = worker
        self._session_active = True
        self._session_kind = kind
        self._poll_timer.start()
        self._set_controls_enabled(False)
        self._reset_progress()
        self._update_transport_state()
        self.statusBar().showMessage(f"{kind}准备中...")
        thread.start()

    def _reset_progress(self) -> None:
        """重置进度显示。"""
        self._playback_panel.reset_progress()

    def _on_worker_log(self, message: str) -> None:
        """记录后台日志。

        Args:
            message: 日志内容。
        """
        self._append_log(f"[{self._session_kind or '后台'}] {message}")

    def _on_worker_prepared(self, result: PipelineResult) -> None:
        """记录管线结果并更新总时长。

        Args:
            result: 管线结果。
        """
        self._playback_panel.set_total(result.plan.duration)
        self._log_pipeline_result(result)

    def _log_pipeline_result(self, result: PipelineResult) -> None:
        """把管线统计写入日志。

        Args:
            result: 管线结果。
        """
        for line in pipeline_log_lines(result, self._current_profile()):
            self._log(line)

    def _on_worker_progress(
        self,
        current: float,
        total: float,
        played: int,
    ) -> None:
        """更新进度条和时间。

        Args:
            current: 当前时间。
            total: 总时长。
            played: 已演奏音符数。
        """
        self._playback_panel.set_progress(current, total)
        _ = played

    def _on_worker_finished(self, report: object) -> None:
        """处理播放结束。

        Args:
            report: PlaybackReport。
        """
        played = getattr(report, "played", 0)
        stopped = getattr(report, "stopped", False)
        errors = getattr(report, "errors", [])
        elapsed = getattr(report, "elapsed", 0.0)
        max_late = getattr(report, "max_late_ms", 0.0)
        self._log(
            f"结束：{played} 个音符，用时 {elapsed:.1f}s，"
            f"最大延后 {max_late:.1f}ms。"
        )
        if stopped:
            self.statusBar().showMessage("已停止")
        else:
            if played > 0:
                self._playback_panel.complete()
            self.statusBar().showMessage("完成")
        for error in errors:
            self._log(f"[错误] {error}")
        if errors and self.isVisible():
            QMessageBox.warning(self, "播放结束", "\n".join(str(e) for e in errors))
        self._update_pause_button()

    def _on_worker_failed(self, message: str) -> None:
        """处理 worker 异常。

        Args:
            message: 错误信息。
        """
        self._log(f"[错误] {message}")
        self.statusBar().showMessage("失败")
        if self.isVisible():
            QMessageBox.critical(self, "操作失败", message)

    def _on_thread_finished(self) -> None:
        """线程结束时恢复界面。"""
        self._thread = None
        self._worker = None
        self._session_active = False
        self._session_kind = ""
        self._poll_timer.stop()
        self._set_controls_enabled(True)
        self._update_transport_state()
        self._update_pause_button()
        self.statusBar().showMessage("就绪")

    def _on_pause_clicked(self) -> None:
        """暂停/继续按钮。"""
        if self._worker is not None:
            self._worker.request_pause_toggle()
            QTimer.singleShot(80, self._update_pause_button)

    def _on_stop_clicked(self) -> None:
        """停止按钮。"""
        if self._worker is not None:
            self._worker.request_stop()
            self.statusBar().showMessage("正在停止...")

    def _on_poll(self) -> None:
        """定时刷新暂停状态。"""
        if not self._session_active or self._worker is None:
            return
        self._update_pause_button()
        if self._worker.is_paused:
            self.statusBar().showMessage("已暂停")
        elif self._worker.is_playing:
            self.statusBar().showMessage(f"{self._session_kind}中...")
        else:
            self.statusBar().showMessage(f"{self._session_kind}准备中...")

    def _update_pause_button(self) -> None:
        """更新暂停按钮文本。"""
        paused = bool(
            self._session_active
            and self._worker is not None
            and self._worker.is_paused
        )
        self._playback_panel.set_pause_text(paused)

    def _set_controls_enabled(self, enabled: bool) -> None:
        """启用或禁用设置区域。

        Args:
            enabled: 是否启用。
        """
        for widget in self._input_widgets:
            widget.setEnabled(enabled)
        for action in self._input_actions:
            action.setEnabled(enabled)
        self._update_transport_state()

    def _update_transport_state(self) -> None:
        """刷新播放按钮和轨道选择状态。"""
        active = self._session_active
        has_song = (
            self._selected_path is not None
            and self._parsed_info is not None
            and bool(self._parsed_info.notes)
        )
        self._playback_panel.set_state(active, has_song, self._keybind_status_ok)
        self._playback_panel.set_preview_state(
            self._preview_active,
            has_song and not active,
        )
        self._test_scale_button.setEnabled(not active and self._keybind_status_ok)

    # ------------------------------------------------------------------
    # 工具与日志
    # ------------------------------------------------------------------

    def _show_error(self, title: str, message: str) -> None:
        """记录并显示错误。

        Args:
            title: 对话框标题。
            message: 错误内容。
        """
        self._log(f"[错误] {message}")
        self.statusBar().showMessage("操作失败")
        if self.isVisible():
            QMessageBox.critical(self, title, message)

    def _log(self, message: str) -> None:
        """写入日志。

        Args:
            message: 日志内容。
        """
        self._append_log(message)

    def _append_log(self, message: str) -> None:
        """追加日志。

        Args:
            message: 日志内容。
        """
        self._log_panel.append(message)

    def _on_about(self) -> None:
        """显示关于对话框。"""
        QMessageBox.about(
            self,
            "关于 GW2 Music",
            "GW2 Music\n\n"
            "激战2 乐器演奏辅助工具。\n"
            "仅用于乐器演奏和作曲，播放时玩家必须在场。\n"
            "工具不注入、不读取、不修改游戏进程。",
        )

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        """关闭窗口前停止播放并保存设置。

        Args:
            event: 关闭事件。
        """
        if self._session_active and self._worker is not None:
            answer = QMessageBox.question(
                self,
                "正在播放",
                "正在播放或准备中，停止并退出？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._worker.request_stop()
            if self._thread is not None:
                self._thread.quit()
                if not self._thread.wait(5000):
                    QMessageBox.warning(
                        self,
                        "正在停止",
                        "播放线程未能及时停止，请稍后再试。",
                    )
                    event.ignore()
                    return

        if self._keybind_editor is not None:
            if not self._keybind_editor.close():
                event.ignore()
                return
            self._keybind_editor = None

        self._preview_timer.stop()
        self._preview_player.close()
        if self._hotkey_manager is not None:
            self._hotkey_manager.shutdown()
        self._save_settings()
        event.accept()