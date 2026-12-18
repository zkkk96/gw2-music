# GW2 Music

激战2（Guild Wars 2）乐器演奏辅助工具。通过模拟键盘按键在游戏内演奏乐器，不注入、不读取、不修改游戏进程。

## 当前进度

- [x] M0：按键送达验证脚本（`spike/send_keys_spike.py`）
- [x] M0.5：自定义键位设置界面、JSON 配置、按配置发送验证
- [x] M0.6：键位设置界面迁移到 PySide6，保留 Tkinter 回退版
- [x] M1：MIDI 导入、音高映射、八度切换、命令行播放器
- [x] M2：PySide6 主窗口（播放列表、乐器预设、参数、音阶校准、日志、自定义快捷键）
- [x] M3.1：ABC 谱解析、Score JSON、统一曲谱加载和 MIDI 导出
- [x] M3.2：本地试听（Windows 系统 MIDI 合成器，不发送按键）
- [x] M3.3：gw2mb 归档选择性导入（按乐器过滤/搜索/勾选，ABC 或 JSON，来源乐器标识）
- [ ] M4：实时 MIDI 输入、可选的游戏内叠加界面

## 环境要求

- Windows 10/11
- Python 3.10 及以上

M0 验证脚本与 core 的纯逻辑只使用 Python 标准库。MIDI 播放需要 mido，主界面需要 PySide6，均锁定在 `requirements.txt`。Tkinter 版界面保留为零依赖回退。

主界面依赖安装在项目内虚拟环境中：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

![主界面](docs/ui-main-window.png)

## 目录结构

```
gw2-music/
├── core/
│   ├── keys.py                # 键名、虚拟键码、组合键模型
│   ├── keybinds.py            # 功能键位默认值、校验、JSON 持久化
│   ├── instrument.py          # 乐器根音、调式、八度与变化音配置
│   ├── midi_parser.py         # MIDI 解析、选轨、全局 tempo map
│   ├── arranger.py            # 移调、折返、量化、和弦归并
│   ├── mapper.py              # 音高 -> 功能键、八度表示与拆分
│   ├── playback.py            # 最小间隔与演奏时间表
│   ├── player.py              # 播放状态机、暂停/急停
│   ├── pipeline.py            # 共享的解析 -> 编曲 -> 映射 -> 时间表管线
│   ├── score.py               # 可编辑 Score 模型、JSON、MIDI 导出
│   ├── abc_parser.py          # ABC 谱解析
│   ├── gw2mb_parser.py        # gw2mb 归档解析、方言规范化与导入
│   ├── song_loader.py         # MIDI/ABC/JSON 统一加载
│   ├── preview.py             # 本地试听（Windows MCI）
│   ├── hotkey_config.py       # 播放/暂停/停止快捷键配置
│   ├── errors.py              # 曲谱加载错误类型
│   └── models.py              # NoteEvent 等共享数据
├── input/
│   ├── backend.py             # 输入后端协议
│   └── sendinput.py           # SendInput + 扫描码
├── win/
│   ├── window.py              # 前台窗口/进程检测
│   └── hotkeys.py             # 全局热键
├── cli/
│   └── play_midi.py           # MIDI 命令行播放器
├── ui/
│   ├── app.py                 # 图形界面入口
│   ├── main_window.py         # 主窗口
│   ├── library_panel.py       # 曲谱/乐器/键位面板
│   ├── playback_panel.py      # 曲谱信息与播放控制
│   ├── options_panel.py       # 演奏参数
│   ├── log_panel.py           # 日志面板
│   ├── playback_worker.py     # 后台播放 worker
│   ├── hotkey_manager.py      # 快捷键配置与生命周期
│   ├── hotkey_controller.py   # 全局热键 -> Qt 信号
│   ├── hotkey_dialog.py       # 快捷键设置对话框
│   ├── gw2mb_import_dialog.py # gw2mb 归档选择性导入对话框
│   ├── pipeline_log.py        # 管线统计日志格式化
│   ├── settings_store.py      # 窗口设置持久化
│   ├── style.py               # 主窗口样式
│   ├── keybind_editor.py      # 键位设置界面（PySide6）
│   └── keybind_editor_tk.py   # 键位设置界面（Tkinter，回退版）
├── spike/
│   ├── send_keys_spike.py     # M0：发送指定按键
│   ├── key_probe.py           # 按键接收探针
│   └── send_profile_spike.py  # 按自定义键位发送
├── tools/
│   ├── render_ui_screenshot.py # 文档截图渲染
│   └── make_demo_midi.py      # 生成演示 MIDI
├── examples/                  # demo_scale.mid、demo_twinkle.mid
├── tests/                     # 单元与集成测试
├── profiles/                  # instruments.json、运行时 keybinds.json
├── docs/                      # 设计文档与界面截图
├── GW2Music.spec              # PyInstaller 打包配置
├── requirements.txt           # 运行依赖
├── requirements-build.txt     # 打包依赖
├── PACKAGING.md               # 打包、自检和分发说明
└── dist/                      # 构建产物（已忽略）
```

运行全部测试：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

未安装 PySide6 或 mido 时，对应测试会自动跳过，其余测试仍可运行。

## GW2MB 曲谱导入

使用浏览器打开 `http://gw2mb.com/archive.php`，把页面保存到本地（例如 `downloads/Music Box _ Archive.html`）。程序只读取本地保存的 HTML，不联网抓取。

1. 点击主窗口左侧“GW2MB”按钮，或选择“文件 → 从 GW2MB 归档导入...”。
2. 选择保存好的 HTML 文件。
3. 在导入对话框中按乐器过滤、搜索标题/转录者/ID，勾选需要的曲谱。
4. 选择输出目录和格式（ABC 推荐，也可选带来源元数据的 Score JSON），点击“导入选中”。

导入文件会带来源标识：

- 文件名形如 `曲名 - [harp] [gw2mb-10629].abc`；
- ABC 头部包含 `O:gw2mb archive 10629` 和 `I:gw2mb-instrument=harp`；
- 主界面选中曲谱时会显示“来源乐器”；
- 若一次导入的曲谱来源乐器一致，会自动切换到对应的乐器配置。

曲谱版权归原作曲者和转录者所有，请仅用于个人学习和游戏内演奏。

## M0：验证按键能否送达游戏

### 测试步骤

1. 启动游戏，登录角色，进入安全区域（例如主城）。
2. 装备任意可自由演奏的乐器（鲁特琴、竖琴、钢琴等）。
3. 在终端运行：

   ```powershell
   py -3 spike/send_keys_spike.py
   ```

4. 看到倒计时后，立刻点击游戏窗口，确保游戏处于前台。
5. 脚本会依次按下 `1 2 3 4 5 6 7 8`，间隔 400 毫秒。
6. 观察游戏内是否听到 8 个清晰的音阶音，同时查看终端输出的偏差统计。

### 可选参数

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--keys` | `12345678` | 要发送的按键，空格或逗号分隔 |
| `--interval-ms` | `400` | 相邻音符间隔 |
| `--hold-ms` | `40` | 每个按键按住时长 |
| `--countdown` | `5` | 开始前倒计时秒数 |
| `--allow-any-window` | 关闭 | 不检查前台是否为激战2，可在记事本中测试 |
| `--dry-run` | 关闭 | 只打印计划，不发送按键 |

示例：

```powershell
py -3 spike/send_keys_spike.py --keys "1 2 3 4 5 6 7 8" --interval-ms 300
py -3 spike/send_keys_spike.py --dry-run --countdown 1
```

### 需要记录的结果

- 游戏内是否听到 8 个音，是否有漏音。
- 连续两个音之间是否出现粘连或明显延迟。
- 终端输出的平均绝对偏差、最大绝对偏差。
- 尝试把 `--interval-ms` 逐步降到 200、150、100、80，找出开始漏音的下限。
- 尝试发送 `--keys "1 3 5"` 同时按键的效果，确认和弦是否成立。

### 没有 GW2 时如何验证

没有安装游戏时，仍然可以验证 Windows 层是否成功接收并翻译了模拟按键，但无法验证游戏内行为。

#### 方式一：记事本

1. 打开记事本，把输入法切到英文模式，点击正文区域。
2. 另开一个终端运行：

   ```powershell
   py -3 spike/send_keys_spike.py --allow-any-window --countdown 5 --keys "12345678"
   ```

3. 倒计时结束前点回记事本，正文应出现 `12345678`。

记事本的局限：

- 只能验证会产生字符的按键，`F1` 到 `F5` 不会显示文字。
- 看不到按下和抬起的精确时间。
- 输入法处于中文候选状态时，数字可能被候选窗口吃掉。

#### 方式二：按键探针（推荐）

探针会显示每个按键的按下、抬起、按住时长和相邻按键间隔，也能识别 `F1` 到 `F5`。

终端 1：

```powershell
py -3 spike/key_probe.py
```

终端 2：

```powershell
py -3 spike/send_keys_spike.py --allow-any-window --countdown 5 --keys "1 2 3 4 5 6 7 8 F1 F2 F3 F4 F5"
```

倒计时结束前点回探针窗口，窗口中应出现类似记录：

```
10:58:28.721 DOWN 1 (keycode=49)
10:58:28.729 UP   1 (keycode=49), 按住 7.82 ms
10:58:28.747 DOWN F1 (keycode=112), 距上次 +25.19 ms
```

点击"保存日志"可将完整记录写入 `logs/key_probe_*.log`。

#### 哪些结论必须等有游戏后再验证

- 激战2是否接收这些模拟按键。
- 最小稳定音符间隔、按键按住时长的最佳值。
- 和弦是否按复音处理，同时按下的音符上限。
- 切换八度的按键在游戏中是否生效、切换耗时多少。

### 排障

- **游戏内没有声音**：确认乐器已装备、角色处于可自由演奏状态、游戏窗口在前台。
- **脚本报"前台窗口不是激战2"**：倒计时结束前点击游戏窗口；若游戏以管理员身份运行，脚本也需要用管理员终端运行，否则 `SendInput` 会被 UIPI 拦截。
- **想先验证发送逻辑**：用记事本测试：

  ```powershell
  py -3 spike/send_keys_spike.py --allow-any-window --countdown 3 --keys "12345678"
  ```

  切到记事本后应依次出现 `12345678`。注意不要在浏览器输入框等位置测试。
- **有漏音**：增大 `--interval-ms`，或增大 `--hold-ms`。把测试结果记录下来，M1 会据此设置默认参数。
- **按键卡住**：脚本正常退出会自动释放；若进程被强杀，按一次对应按键或使用急停热键（M1 提供）。

## M1：MIDI 播放

### 先做干跑预览

干跑不会发送任何按键，用来检查轨道、移调、八度切换和最终键位：

```powershell
.\.venv\Scripts\python.exe cli\play_midi.py examples\demo_scale.mid --dry-run --countdown 0
```

输出示例：

```
干跑预览（不会发送按键）：
  八度重置：9 x 3
  [   0.00s] 升八度 -> 1 [0]
  [   0.00s] 八度 1 | 音阶 1 (Do) [1]
  ...
```

### 在游戏中播放

1. 装备乐器，确认工具里的键位与游戏内设置一致。
2. 运行：

   ```powershell
   .\.venv\Scripts\python.exe cli\play_midi.py "D:\Music\song.mid"
   ```

3. 倒计时内切回游戏窗口。
4. 默认热键：`Ctrl+Alt+F8` 暂停/继续，`Ctrl+Alt+F10` 停止。
5. 播放中失焦会自动暂停，切回游戏后按暂停热键继续。

### 常用命令

```powershell
# 列出乐器配置
.\.venv\Scripts\python.exe cli\play_midi.py --list-instruments

# 查看 MIDI 轨道
.\.venv\Scripts\python.exe cli\play_midi.py "song.mid" --list-tracks

# 只播放第 1 轨（速度仍取全曲）
.\.venv\Scripts\python.exe cli\play_midi.py "song.mid" --track 1

# 单八度模式，避免切八度
.\.venv\Scripts\python.exe cli\play_midi.py "song.mid" --single-octave

# 放慢到 0.8 倍
.\.venv\Scripts\python.exe cli\play_midi.py "song.mid" --tempo 0.8

# 使用自定义键位
.\.venv\Scripts\python.exe cli\play_midi.py "song.mid" --keybinds profiles\keybinds.json

# 分析曲谱在长笛上的适配情况（不播放）
.\.venv\Scripts\python.exe cli\play_midi.py "song.mid" --instrument e_major_flute --analyze

# 逐条轨道分析，推荐最适合演奏的一条（不播放）
.\.venv\Scripts\python.exe cli\play_midi.py "song.mid" --instrument gw2_piano --recommend-tracks
```

`--analyze` 会列出各移调方案的可演奏音符数、丢音数、折返数和八度切换数，给出推荐移调；如果知道旋律在哪条轨道，先加 `--track N` 再分析，结果更准确。

### 主要参数

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--instrument` | `c_major` | 乐器配置 ID，见 `--list-instruments` |
| `--track` | 合并全部 | 只解析指定轨道，从 0 开始 |
| `--dry-run` | 关闭 | 只预览，不发送按键 |
| `--tempo` | `1.0` | 速度倍率，小于 1 变慢，大于 1 变快 |
| `--transpose` | `0` | 额外移调半音数 |
| `--no-auto-transpose` | 关闭 | 关闭自动移调，保留原调 |
| `--no-fold` | 关闭 | 禁止音域折返，超出音域的音符直接丢弃 |
| `--single-octave` | 关闭 | 强制同一八度，避免演奏中切换 |
| `--min-interval-ms` | `60` | 相邻音符最小间隔，游戏实测后调整 |
| `--hold-ms` | `40` | 每个键按住时长 |
| `--max-polyphony` | `5` | 单个和弦最多保留几个音 |
| `--melody` | 关闭 | 旋律提取：每个时刻只保留最高音，适合合并多轨后在单音乐器上演奏 |
| `--recommend-tracks` | 关闭 | 逐条轨道分析并推荐最适合演奏的一条，不播放 |
| `--countdown` | `5` | 开始前倒计时秒数 |
| `--no-octave-reset` | 关闭 | 不发送降八度重置，假设乐器处于默认八度 |
| `--allow-any-window` | 关闭 | 不检查前台是否为激战2 |
| `--no-hotkeys` | 关闭 | 不注册全局热键 |
| `--quiet` | 关闭 | 减少播放过程输出 |

### 映射规则

- C 大调乐器根音 C3，共 3 个八度，范围 C3-C6；
- 当前八度的 `1-8` 对应音阶 1-8 级，`F1-F5` 对应调外变化音；
- 钢琴、竖琴、鲁特琴、吟游诗人启用变化音；长笛、号角、钟等默认不启用；
- 支持变化音的乐器只做八度移调，保持原调；不支持变化音的乐器会按半音移调，把整首曲子移到能演奏的调式；
- 超出音域的音符可折返或丢弃；
- `--single-octave` 强制所有音符使用同一八度，彻底避免中途切换；
- 八度边界音优先使用当前八度的 `note_8`，减少切换；
- 跨八度和弦按低八度到高八度拆开；单音乐器（长笛、号角）把和弦拆成琶音；
- 八度切换次数会统计，过多时提示使用 `--track` 或 `--single-octave`。

### 演示文件

`examples/demo_scale.mid` 是音阶加和弦，`examples/demo_twinkle.mid` 包含旋律和低音两个轨道。需要重新生成时运行：

```powershell
.\.venv\Scripts\python.exe tools\make_demo_midi.py
```

### 在记事本中验证

没有游戏时，可以确认整条发送链路：

```powershell
.\.venv\Scripts\python.exe cli\play_midi.py examples\demo_scale.mid --allow-any-window --countdown 3 --no-hotkeys
```

倒计时内点击记事本，应该看到数字键依次输入。注意这会向当前前台窗口发送按键，不要在其他程序的输入框中使用。

### M1 已知限制

- 音符时值暂未使用，每个音按 `--hold-ms` 短按发送；长笛、号角、管风琴等持续音乐器会偏断奏。
- 八度重置假设游戏在最低八度会锁定；如果实际会循环，请使用 `--no-octave-reset` 并在播放前重新装备乐器。
- 不灭合唱钟的 D 多利亚映射为实验性配置，如实际音高不符请修改 `profiles/instruments.json`。
- 游戏内的最小音符间隔、按住时长、复音上限仍需要在有 GW2 的环境中实测调整。

## M2：图形界面

启动主界面：

```powershell
.\.venv\Scripts\python.exe ui\app.py
```

### 界面功能

- **曲谱列表**：添加、移除、上移、下移，列表会保存到 QSettings。
- **乐器预设**：C 大调三件套、钢琴（分层）、低音吉他、合唱钟、长笛、号角、维达拉赫、管风琴。
- **轨道选择**：合并全部轨道，或只播放某一条旋律轨。
- **播放控制**：播放、暂停/继续、停止，进度条和时间显示。
- **演奏参数**：速度、移调、最小间隔、按住时长、复音上限、倒计时、延迟偏移。
- **开关项**：自动移调、音域折返、单八度、只保留旋律、播放前重置八度、允许非游戏窗口、全局热键。
- **自定义快捷键**：播放、暂停/继续、停止均可改键，并保存到设置。
- **本地试听**：用 Windows 自带 MIDI 合成器播放当前曲谱/轨道，不发送按键。
- **适配分析**：分析当前曲谱在各移调下能演奏多少音符、丢多少音、切换几次八度，结果写入日志并给出推荐移调。
- **推荐轨道**：逐条轨道分析音符数、和弦、折返和八度切换，推荐最适合当前乐器演奏的轨道。
- **音阶测试**：按当前间隔和按住时长发送 1-8，用于听是否有漏音。
- **键位设置**：直接打开 PySide6 键位编辑器，保存后可重新加载。
- **日志**：解析统计、映射统计、警告、暂停和错误都会记录。
- **窗口状态**：窗口大小、分割条位置、乐器、参数和曲谱列表都会保存。

### 使用流程

1. 点击“添加”或 `Ctrl+O` 添加 MIDI，选中曲谱。
2. 选择乐器和轨道。不确定时先用“合并全部轨道”。长笛用户请选择“长笛（E 大调）”预设，八度切换和停止演奏会自动使用长笛键位。
3. 需要时调整参数；先用“测试音阶”确认游戏能稳定接收按键。
4. 点击“播放”，在倒计时内切回游戏窗口。
5. 默认热键：`Ctrl+Alt+F7` 播放，`Ctrl+Alt+F8` 暂停/继续，`Ctrl+Alt+F10` 停止。
6. 播放中失焦会自动暂停，切回游戏后按暂停热键继续。
7. 需要改键时，点击参数区的“快捷键...”或菜单“设置 → 快捷键...”。

### 自定义快捷键

- 默认值：`Ctrl+Alt+F7` 播放、`Ctrl+Alt+F8` 暂停/继续、`Ctrl+Alt+F10` 停止。
- 点击某个快捷键按钮后按下新组合键，`Esc` 取消；点击“恢复默认”可还原。
- 三个功能不能使用相同快捷键；`Alt+Tab`、`Alt+F4`、`Ctrl+Esc` 等系统保留组合会阻止保存。
- 单键快捷键会给出警告，因为它会拦截游戏内同名按键；建议使用 `Ctrl`/`Alt` 组合。
- 不勾选“全局热键”时，界面上的播放/暂停/停止按钮仍可用，但不会在游戏窗口前台触发。
- 全局“播放”热键在窗口后台也有效；如果没有选中曲谱或键位配置有错误，日志会给出提示。

### 校准建议

- 游戏里出现漏音：提高“最小间隔”，例如从 60ms 提高到 80ms 或 100ms。
- 音符粘连或卡键：降低“按住时长”，它必须小于“最小间隔”。
- 整体偏早或偏晚：调整“延迟偏移”，正数延后，负数提前。
- 和弦太挤：降低“复音上限”，或使用单轨播放。
- 八度切换太多：尝试“单八度”，或只选择旋律轨。

界面解析和播放都在后台线程中执行，播放时窗口不会卡死。M2 与命令行共用同一套 `core/pipeline.py`，所以参数含义和结果一致。

## M3：ABC 谱与本地试听

### 曲谱格式

曲谱列表现在支持：

- `.mid` / `.midi`：标准 MIDI。
- `.abc`：ABC 记谱，支持头字段、调号、升降号、时值、和弦、休止和简单重复段。
- `.json`：本项目 Score 格式，包含音高、起始时间、时长和力度。

主界面和命令行共用 `core/song_loader.py`，所以 ABC/JSON 也能直接干跑和播放。ABC 中暂不支持的复杂特性会在日志中给出提示。

### 本地试听

- 在“播放控制”区域点击“本地试听”，会播放当前曲谱的当前轨道。
- 使用 Windows MCI 和系统自带的 MIDI 合成器播放临时 MIDI，不依赖游戏、不发送按键。
- 点击“停止试听”停止；切换曲谱、开始游戏播放或关闭窗口时会自动停止。
- 试听只反映原始曲谱，不应用游戏乐器的移调、八度折叠和键位映射。
- 本功能不做本地编辑；按照当前需求，只使用现成 MIDI/ABC 曲谱，不提供钢琴卷帘编辑器。

## 自定义键位设置

![键位设置界面](docs/ui-keybind-editor.png)

游戏内乐器默认使用 `1` 到 `8`，但玩家可以在游戏设置中改键。工具必须按用户实际键位发送，因此提供键位设置界面。

### 使用步骤

1. 在游戏设置中确认或修改乐器按键。
2. 启动 PySide6 键位设置界面：

   ```powershell
   .\.venv\Scripts\python.exe ui/keybind_editor.py
   ```

   不想安装 PySide6 时，可以使用零依赖回退版：

   ```powershell
   py -3 ui/keybind_editor_tk.py
   ```

3. 点击某个键位按钮，然后按下游戏内对应的键。按 `Esc` 取消。
4. 重复键位会被拒绝，但标准八度组和长笛八度组之间允许共用键位；`Alt+F4`、`Ctrl+Esc` 等系统组合禁止使用；带修饰键的组合会显示风险提示。
5. 点击“保存”，配置写入 `profiles/keybinds.json`。
6. 用按键探针验证自定义键位：

   ```powershell
   # 终端 1
   py -3 spike/key_probe.py

   # 终端 2：发送全部音阶
   py -3 spike/send_profile_spike.py --allow-any-window --functions notes
   ```

   探针窗口中应显示你设置的按键。使用 `--functions all` 可以测试全部 17 个功能。

### 可配置的功能

| 分组 | 功能 | 默认值 |
|---|---|---|
| 音阶 | 音阶 1 到 8 | `1` 到 `8` |
| 变化音 | 变化音 1 到 5 | `F1` 到 `F5` |
| 标准八度 | 降八度、升八度 | `9`、`0` |
| 长笛八度 | 八度切换、停止演奏 | `9`、`0` |

默认值只是起点，请以游戏内实际设置为准。

**长笛用户注意：**

- 游戏内长笛的 `9` 键同时承担升八度和降八度，`0` 键用于停止演奏。
- 在主界面选择“长笛（E 大调）”预设；在键位设置里把“八度切换（长笛）”设为 `9`，“停止演奏（长笛）”设为 `0`。
- 标准八度组和长笛八度组可以共用相同键位，这两组之间的重复不会被拒绝。
- 工具无法向长笛发送独立的“降八度重置”。播放前请重新装备长笛，确保它处于默认八度；播放器会在日志中提示。
- 其他乐器仍使用“降八度/升八度”标准组；没有实测过的乐器请不要随意套用长笛行为。

**钢琴（分层乐器）注意：**

- 钢琴默认处于“大和弦”层，`1-7` 是和弦；播放前会自动连按 4 次 `9` 进入最低的单音音阶层。
- 单音层共三层：`9` 向下降层，`0` 向上提升层；最高单音层再按 `0` 会退回小和弦层，播放器不会在那里发送 `0`。
- `8` 在单音层是下一个八度的 `C`，`F1-F5` 是 `C#/Eb/F#/Ab/Bb`。
- 预设默认三层是 C3-C6；如果实际试听整体偏高或偏低一个八度，调整 `profiles/instruments.json` 中 `gw2_piano` 的 `root_midi_note`。
- 键位使用 `profiles/keybinds.json`，需要和游戏内钢琴的绑定完全一致（包括 `F2-F5` 对应的 `Ctrl+C/Ctrl+V/Ctrl+X/Ctrl+D`）。

### 按键日志（诊断）

如果播放时出现突然升/降八度、丢音或节奏异常，可以让播放器记录实际发送的每个按键，便于比对：

- 图形界面：每次播放和音阶测试都会自动写入 `logs/play-YYYYmmdd-HHMMSS.log`，播放开始后日志面板会显示具体路径。
- 命令行：加 `--key-log logs/my-play.log`。

日志每行依次是相对秒、墙钟时间、事件类型和详情。常见事件：

| 类型 | 含义 |
| --- | --- |
| `PLAY_START` / `PLAY_END` | 时间表开始和结束 |
| `PREPARE_OCTAVE` | 播放前重置或假设的八度 |
| `OCTAVE` | 八度切换，含切换前后八度和目标八度 |
| `NOTE` | 计划时间、目标八度、功能键和反推的 MIDI 音高 |
| `PRESS` / `RELEASE` / `TAP` | 实际发送的物理按键 |
| `STOP_KEY` | 长笛停止演奏键 |
| `PAUSE` / `RESUME` | 暂停与继续 |

`NOTE` 的计划时间与后续 `PRESS` 的相对秒之差就是实际发送延迟；`OCTAVE` 事件与 `TAP` 交替出现的节奏可以对照原曲判断切换是否多余。

### 配置文件

首次保存会创建 `profiles/keybinds.json`。格式示例：

```json
{
  "schema_version": 1,
  "profile_name": "default",
  "bindings": {
    "note_1": {"key": "1", "modifiers": []},
    "note_2": {"key": "2", "modifiers": []},
    "accidental_1": {"key": "F1", "modifiers": []},
    "octave_down": {"key": "9", "modifiers": []},
    "octave_toggle": {"key": "9", "modifiers": []},
    "stop_playing": {"key": "0", "modifiers": []}
  }
}
```

界面支持导入和导出配置，方便备份或分享。配置缺少功能时自动补默认值；JSON 损坏时载入默认键位并提示，不会静默覆盖原文件。

### 交互规则

- 点击键位按钮后进入捕获状态，窗口标题下方显示当前等待的功能。
- 按 `Esc` 取消修改，原键位不变。
- 按住 `Ctrl`、`Alt` 或 `Shift` 再按主键，可以录入组合键。
- 同一组合键已分配给其他功能时拒绝绑定；标准八度组和长笛八度组之间是例外，可以共用 `9`/`0`。
- 保存按钮在有错误级冲突时禁用；警告级提示不阻止保存。
- 存在未保存修改时关闭窗口会询问是否保存。

### 设计说明

主界面已迁移到 PySide6（`ui/keybind_editor.py`），使用应用内事件过滤器捕获按键，支持原生虚拟键码和修饰键。Tkinter 版保留为 `ui/keybind_editor_tk.py`，在未安装 PySide6 或需要零依赖运行时使用。

键位模型、校验和持久化位于 `core/keys.py` 与 `core/keybinds.py`，与 UI 完全解耦。两套界面共享同一份配置和同一套校验规则。

## 打包

已生成 Windows 单文件程序：

- `dist/GW2Music.exe`（约 42.7 MB）
- `dist/GW2Music-portable.zip`（exe + README + 打包说明）

重新构建：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean GW2Music.spec
```

自检：

```powershell
$process = Start-Process -FilePath "dist\GW2Music.exe" -ArgumentList "--self-test" -Wait -PassThru
$process.ExitCode
```

退出码 `0` 表示 Qt 插件、乐器配置、mido MIDI 解析和试听临时 MIDI 生成均正常。

详细说明见 [PACKAGING.md](PACKAGING.md)。exe 未签名，首次运行可能触发 SmartScreen“未知发布者”提示；键盘模拟工具也可能被杀毒软件误报，分发前请说明用途。

## 合规说明

ArenaNet 官方政策明确允许音乐宏：

> You may use music macros to compose or perform in-game music. As long as the macro is used solely for the composition or performance of in-game music and the account is actively attended by a player, we do not place restrictions on its use.

来源：[Policy: Macros and Macro Use](https://help.guildwars2.com/hc/en-us/articles/360013762153-Policy-Macros-and-Macro-Use)

本项目遵守以下边界：

- 只用于演奏和作曲。
- 不用于挂机、战斗循环、采集、刷金。
- 不参加 Bell Choir 等使用宏受限的活动。
- 播放期间必须由玩家在场操作。

## 设计文档

详见 [docs/design.md](docs/design.md)。