# GW2 Music 设计说明

## 1. 目标

在 Windows 上把 gw2mb.com 的竖琴曲谱转换为游戏内可演奏的按键序列。工具只模拟键盘输入，不注入、不读取、不修改游戏进程。

当前范围：

- 只支持竖琴（以及使用同一 C 大调布局的吟游诗人等乐器）。
- 曲谱来源为 BlishHUD XML 或 Music Box 记谱的粘贴导入。
- 不再支持 MIDI 输入、多乐器配置、移调、轨道选择、适配分析和命令行播放器。

## 2. 合规边界

- 只发送普通键盘事件，不读写游戏内存。
- 播放时要求游戏窗口在前台；失焦自动暂停。
- 不提供挂机、刷金或竞争活动用途。
- 曲谱版权归原作曲者和转录者所有，仅用于个人学习。

## 3. 总体架构

```text
粘贴 BlishHUD XML / Music Box 记谱
        -> core.gw2mb_parser   解析与规范化
        -> 标准 ABC 文本       保存为 .abc
        -> core.abc_parser     解析为 Score
        -> core.song_loader    统一为 Song(NoteEvent)
        -> core.chords         按时间分组成和弦
        -> core.mapper         音高 -> 竖琴功能键 + 八度
        -> core.playback       生成演奏时间表
        -> core.player         发送按键
```

`ui.playback_worker` 把上述管线放到 QThread 中执行，界面线程只处理交互。

## 4. 模块职责

| 模块 | 职责 |
|---|---|
| `core/harp.py` | 竖琴固定参数：根音 C3、3 个八度、音阶、变化音、八度表示 |
| `core/gw2mb_parser.py` | 解析 BlishHUD XML / Music Box 记谱，转换成标准 ABC |
| `core/abc_parser.py` | ABC 文本解析为 `Score` |
| `core/score.py` | 可编辑曲谱模型、JSON、MIDI 导出（仅试听用） |
| `core/song_loader.py` | 加载 `.abc` / `.json`，统一为 `Song` |
| `core/chords.py` | 时间量化、和弦分组、复音限制 |
| `core/mapper.py` | 音高映射为功能键和八度，处理八度边界音与跨八度和弦 |
| `core/playback.py` | 把映射结果排成带最小间隔的时间表 |
| `core/player.py` | 倒计时、八度重置、按键发送、暂停/停止 |
| `core/preview.py` | 用 Windows MCI 试听临时 MIDI |
| `core/keybinds.py` | 键位模型、校验、JSON 读写 |
| `core/keys.py` | 键名、虚拟键码、组合键 |
| `core/key_log.py` | 按键日志 |
| `ui/paste_import_dialog.py` | 粘贴导入界面 |
| `ui/main_window.py` | 主窗口、播放列表、设置和键位状态 |
| `ui/playback_worker.py` | 后台解析与播放 worker |

## 5. 竖琴模型

```text
根音：MIDI 48（C3）
八度：3 个，范围 C3-C6
音阶键：1-8，对应 C 大调音级，第 8 级是下一八度根音
变化音键：F1-F5，对应 C#、D#、F#、G#、A#
八度键：9 降八度，0 升八度
复音：支持
持续音/停止键：无
```

八度边界音（每个八度的 C）有两种表示：

- 当前八度的 `1`；
- 上一个八度的 `8`。

映射器优先保持当前八度，并会向前看一个和弦：如果下一个音只能落在某个八度，边界音会提前切换到该八度，减少乐句内部的跳变。

跨八度和弦会按低八度到高八度拆成多个子时间点，子时间点之间保留 60ms 间隔。

## 6. 曲谱格式与导入

### 6.1 BlishHUD XML

站点 Export Song 生成的格式：

```xml
<song>
  <artist>GW2MB</artist>
  <title>曲名</title>
  <user>转录者</user>
  <instrument>harp</instrument>
  <tempo>100</tempo>
  <meter>1/4</meter>
  <algorithm>favor notes</algorithm>
  <melody>Music Box 记谱文本</melody>
</song>
```

`<melody>` 与 Music Box 记谱是同一段文本。解析时要求乐器为 `harp`，缺少旋律或包含 DOCTYPE 的内容会被拒绝。

### 6.2 Music Box 记谱

与站点播放器使用的格式一致，允许以下非标准写法：

- 时值前置：`2F`；
- 八度标记后置：`B8/7,`；
- 休止符带八度：`z'/5`；
- 和弦前置时值：`2[F,Cf]`。

规范化规则与站点 JS 一致：删除数字和斜杠得到音高，删除字母得到时值，再把时值移到音高之后。

### 6.3 拍号换算

站点的时值公式：

```text
默认时值 = 全音符 × 拍号分母 / 16
```

因此 gw2mb 拍号到 ABC 默认时值（`L`）的映射为：

| gw2mb 拍号 | ABC L |
|---|---|
| 1/1 | 1/16 |
| 1/2 | 1/8 |
| 1/4 | 1/4 |
| 1/8 | 1/2 |
| 1/16 | 1/1 |

直接照搬拍号会让 1/2 的曲谱慢 4 倍、1/8 的曲谱快 4 倍。

### 6.4 存储

导入结果保存为 `.abc` 文件，默认目录为 `songs/gw2mb/`。文件名格式：

```text
曲名 - [harp] [gw2mb-ID].abc
```

粘贴导入没有归档 ID 时省略 `[gw2mb-ID]`。

## 7. 输入与调度

- 使用 Windows `SendInput` 发送扫描码和虚拟键码。
- 主键发送失败时会释放已按下的修饰键。
- 时间表保证相邻音符满足最小间隔；按住时长必须小于最小间隔。
- 暂停时释放全部按键；继续后累计暂停时长，保持后续节奏。

## 8. 主界面

布局：

- 左侧：曲谱列表、导入按钮、键位状态。
- 右侧：当前曲谱、播放控制、演奏参数、日志。

线程模型：

- 界面线程只处理 Qt 控件和信号。
- `PlaybackWorker` 在工作线程中完成 ABC 解析、分组、映射和播放。
- 播放结束或失败后线程退出并恢复控件。

设置持久化（QSettings）：

- 窗口大小和分割条位置；
- 速度、最小间隔、按住时长、复音上限、倒计时、延迟偏移；
- 八度重置、允许非游戏窗口、全局热键；
- 播放列表路径、上次目录。

## 9. 测试

- `python -m unittest discover -s tests`
- 使用离屏 Qt（`QT_QPA_PLATFORM=offscreen`）和假输入后端。
- 覆盖：ABC 解析、粘贴导入、拍号换算、和弦分组、映射、时间表、播放器、键位、主窗口、后台 worker。

## 10. 风险与对策

| 风险 | 对策 |
|---|---|
| gw2mb 页面或导出格式变化 | XML 解析失败时给出明确错误；用固定样例测试 |
| 异常拍号/速度 | 回退到 1/4 和 100 BPM，并在预览中提示 |
| 音符超出竖琴音域 | 映射时丢弃并记录数量 |
| 一次播放大量音符 | 后台线程处理，界面显示进度 |
| 旧键位配置包含长笛功能 | 加载时忽略未知功能并提示 |
| 游戏窗口失焦 | 自动暂停，切回后继续 |