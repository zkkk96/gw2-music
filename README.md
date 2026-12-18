# GW2 Music

激战2（Guild Wars 2）竖琴演奏辅助工具。通过模拟键盘按键在游戏内演奏竖琴，不注入、不读取、不修改游戏进程。

当前版本只支持竖琴（吟游诗人等使用同一 C 大调布局的乐器也按此处理）。曲谱来源为 gw2mb.com 的粘贴导入，不再读取 MIDI 文件。

## 功能

- **竖琴单乐器**：C 大调，三个八度，1-8 演奏音阶，F1-F5 演奏变化音，9/0 切换八度。
- **粘贴导入**：支持 gw2mb Export Song 生成的 BlishHUD XML，或直接粘贴 Music Box 记谱文本。
- **内置示例**：随程序提供 5 首 Rating 最高的竖琴曲谱。
- **本地试听**：用 Windows 自带 MIDI 合成器播放当前曲谱，不发送按键。
- **键位编辑**：所有竖琴功能键都可以按游戏内设置修改。
- **全局热键**：播放、暂停/继续、急停。
- **播放安全**：倒计时、失焦自动暂停、按键日志。

## 环境要求

- Windows 10/11。
- Python 3.10+。
- 运行依赖见 `requirements.txt`：
  - `PySide6-Essentials==6.9.0`
  - `mido==1.3.3`（只用于本地试听的临时 MIDI 导出）

## 安装与运行

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe ui\app.py
```

打包见 `PACKAGING.md`。

## 粘贴导入曲谱

### 从 BlishHUD XML 导入

1. 在浏览器打开 `http://gw2mb.com/archive.php`，找到竖琴曲谱。
2. 点击曲谱的 **Export Song...**。
3. 复制 **BlishHUD XML** 框中的全部内容。
4. 在程序中选择“文件 → 粘贴导入曲谱...”（`Ctrl+Shift+V`），粘贴后点击“解析预览”，确认信息后点击“导入”。

XML 自带标题、转录者、拍号和速度，程序会自动读取。乐器不是竖琴的 XML 会被拒绝。

### 从 Music Box 记谱导入

1. 在 Export Song 弹窗中复制 **Music Box notation** 内容。
2. 在粘贴导入对话框中粘贴，填写标题、拍号和速度。
3. 点击“解析预览”，确认音符数和时长后导入。

导入结果保存为 `.abc` 文件，默认目录为 `songs/gw2mb/`，并自动加入播放列表。

### 曲谱时值说明

gw2mb 的拍号不是 ABC 的默认时值。站点使用：

```text
默认时值 = 全音符 × 拍号分母 / 16
```

因此 `1/2` 会转换为 `L:1/8`，`1/8` 会转换为 `L:1/2`。程序已按此规则换算，导入后的时长与站点播放一致。

## 内置示例

首次运行且没有保存过播放列表时，会自动加载以下 5 首曲谱：

| gw2mb ID | 曲名 | Rating | 时长 |
|---|---|---|---|
| 553 | Time Boils the Rain | 469 | 约 4:00 |
| 117 | Game of Thrones - Full title theme | 224 | 约 2:25 |
| 949 | Numb - Linkin Park | 212 | 约 3:02 |
| 821 | River flows in you | 183 | 约 2:34 |
| 120 | Morrowind - Main Theme | 169 | 约 0:27 |

文件位于 `songs/gw2mb/`，可以直接删除或在列表中移除。

## 使用方法

1. 在游戏内装备竖琴，确认键位与程序中的键位设置一致。
2. 在左侧列表选择曲谱，或使用“粘贴导入”添加新曲谱。
3. 按需调整速度、最小间隔、按住时长、复音上限、倒计时和延迟偏移。
4. 点击“本地试听”确认曲谱内容，不会发送按键。
5. 点击“播放”，在倒计时内切回游戏窗口。窗口失焦时播放会自动暂停。
6. 使用“停止”或急停热键中止播放。

“播放前重置八度”会在开始前连按三次降八度（9），让竖琴回到最低八度。如果关闭该选项，程序会假设竖琴处于默认八度 1；手动切换过八度后请重新装备乐器。

## 项目结构

```text
gw2-music/
├── core/
│   ├── harp.py                # 竖琴固定音域与键位布局
│   ├── abc_parser.py          # ABC 解析
│   ├── score.py               # Score 模型、JSON、MIDI 导出（试听用）
│   ├── gw2mb_parser.py        # BlishHUD XML / Music Box 记谱导入
│   ├── song_loader.py         # ABC/JSON 统一加载
│   ├── chords.py              # 和弦分组
│   ├── mapper.py              # 音高 -> 竖琴功能键
│   ├── playback.py            # 演奏时间表
│   ├── player.py              # 演奏状态机
│   ├── preview.py             # 本地试听
│   ├── keybinds.py            # 键位模型与校验
│   ├── keys.py                # 键名与组合键
│   ├── key_log.py             # 按键日志
│   ├── hotkey_config.py       # 全局热键配置
│   └── models.py              # NoteEvent、Song
├── ui/
│   ├── app.py                 # 图形界面入口
│   ├── main_window.py         # 主窗口
│   ├── paste_import_dialog.py # 粘贴导入
│   ├── library_panel.py       # 曲谱列表与键位状态
│   ├── playback_panel.py      # 曲谱信息与播放控制
│   ├── options_panel.py       # 演奏参数
│   ├── playback_worker.py     # 后台解析与播放
│   ├── keybind_editor.py      # 键位编辑器
│   ├── hotkey_*.py            # 全局热键
│   ├── settings_store.py      # 窗口设置持久化
│   ├── pipeline_log.py        # 管线统计日志
│   └── style.py               # QSS
├── songs/gw2mb/               # 内置与粘贴导入的 ABC 曲谱
├── profiles/                  # 运行时生成 keybinds.json
├── input/                     # SendInput 后端
├── win/                       # 窗口检测与热键
├── tests/                     # 单元测试
└── tools/                     # 开发工具
```

## 测试

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

测试使用离屏 Qt 和假输入后端，不会发送真实按键。

## 已知限制

- 只支持 Windows。
- 只支持竖琴；其他乐器的曲谱请先在 gw2mb 上转换为竖琴版本。
- 音符时值暂未用于按键持续，播放按“按住时长”短按发送。
- 跨八度和弦会拆成先后发声。
- 曲谱版权归原作曲者和转录者所有，请仅用于个人学习和游戏内演奏。