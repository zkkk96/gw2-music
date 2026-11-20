# 打包说明

## 产物

- `dist/GW2Music.exe`：单文件 Windows GUI 程序。
- `dist/GW2Music-portable.zip`：包含 exe、README 和本说明的便携包。

程序只支持 Windows 10/11。首次启动 onefile 版本会解压到临时目录，启动会比开发环境稍慢。

## 构建

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean GW2Music.spec
```

`GW2Music.spec` 会打包：

- `profiles/instruments.json`：只读乐器配置。
- `examples/*.mid`：内置自检/演示曲谱。
- mido 的元数据和文件解析模块。
- PySide6 的 Qt 插件。

## 自检

```powershell
$process = Start-Process -FilePath "dist\GW2Music.exe" -ArgumentList "--self-test" -Wait -PassThru
$process.ExitCode
```

退出码为 `0` 表示：

- Qt 平台插件加载成功。
- 乐器配置从打包资源读取成功。
- 主窗口构造成功。
- mido 能解析内置 MIDI。
- 试听临时 MIDI 能生成。

## 运行时配置

- 键位配置优先保存到 exe 同级的 `profiles/keybinds.json`；目录不可写时回退到 `%APPDATA%\GW2Music\profiles\keybinds.json`。
- 窗口状态、乐器、参数、播放列表和快捷键保存在 Windows QSettings（`HKCU\Software\GW2Music`）。
- 内置乐器配置是只读资源，不会在 exe 外生成副本。

## 分发注意事项

- 当前 exe 没有代码签名。Windows SmartScreen 可能提示“未知发布者”，需要用户选择“仍要运行”。
- 工具会模拟键盘输入，部分杀毒软件可能对这类程序给出误报。分发时应说明程序只用于乐器演奏，不读取或修改游戏进程。
- 不要在挂机、刷金、战斗循环或 Bell Choir 等竞争活动中使用。

## 清理构建产物

```powershell
Remove-Item -Recurse -Force build
Remove-Item -Recurse -Force dist
```

`.gitignore` 已忽略 `build/` 和 `dist/`。