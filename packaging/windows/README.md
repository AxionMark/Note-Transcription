# Windows 桌面包（工单 #9）

产出一个普通用户能自己装、自己开、自己卸的 `帧记-<版本>-win64.exe`。
路线：**PyInstaller onedir**（不是 onefile：桌面版要随叫随到，onefile 每次启动都往临时目录解压一遍）+
**Inno Setup 6** 做安装包。构建时只多装 PyInstaller 这一个包，运行时仍是纯标准库。

## 一次性准备

| 需要什么 | 怎么装 |
| --- | --- |
| Python 3.10+（构建机） | 装机版即可，构建用的虚拟环境建在 `build\venv-build`，不进 Git |
| Edge 或 Chrome（构建机） | 使用本机浏览器无头渲染图标，无需联网 |
| Inno Setup 6 | `winget install --id JRSoftware.InnoSetup`（可加 `--scope user`，不需要管理员） |
| 安装向导中文 | 可选。把 Inno Setup Translations 的 `ChineseSimplified.isl` 放进本目录再构建，向导自动多出中文；不放就是英文向导，装完的界面照样听帧记自己的语言设置 |

## 构建

在仓库根目录跑：

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
```

脚本按顺序做五件事：

1. `build\venv-build` 里装 PyInstaller（`-Fresh` 可以删掉重来）。
2. 用 `desktop.spec` 打出 `build\dist\帧记\`，入口是 `entry.py`，窗口化（不带黑框）。
3. 扫一遍构建产物：出现媒体文件、`.env`、`source.json` / `transcript.json` / `note.md` / `desktop.json`，
   或者文件里出现 `sk-` 开头的 key 值、`NT_ASR_API_KEY=<真值>` 这类赋值，直接判失败停住。
4. 找到了 ISCC 就编出 `build\installer\帧记-<版本>-win64.exe`；没找到就停在 onedir 并告诉你装什么。
5. 同目录生成 `-安装包.zip` 和 `-绿色版.zip`。前者只含安装程序，后者完整解压后运行 `帧记\帧记.exe`。

只要 onedir、暂时不做安装包：`... build.ps1 -SkipInstaller`。

## 包里有什么，没有什么

- **有**：Python 运行时、`note_transcription` 的代码和 `web\` 下的脚本及样式表。
- **图标**：编辑 `note_transcription/brand.py` 中的书签图形。浏览器直接使用矢量图，构建脚本从同一图形生成 `build/app.ico`，供程序、快捷方式和安装器使用。
- **没有 ffmpeg**：按定下的方案不内置。装好后应用先认 PATH，再翻 winget / scoop / choco / `Program Files` 这些
  常见安装目录，最后翻 `<数据目录>\tools`。都没有就在首页顶部提示，并写出可以把 `ffmpeg.exe` / `ffprobe.exe`
  丢进哪个目录（`winget install Gyan.FFmpeg` 也写在提示里）。
- **没有用户数据**：数据目录固定在 `%USERPROFILE%\.note-transcription`（可用 `NT_DATA_DIR` 覆盖），
  装、卸、升级都不碰它，所以老项目在桌面版里直接就能重新打开。
- **没有密钥**：API key 只在运行时从环境变量或 `<数据目录>\.env` 读，构建路径压根不经过那儿。第 3 步的扫描是保险。

## 装完之后

- 双击桌面 / 开始菜单的「帧记」→ 起本机服务并打开浏览器。再点一次不会起第二个服务，只会把页面再开一次。
- 退出用页面右上角的「退出桌面应用」。令牌只发给本机页面，不写盘。
- 起不来（端口被占、目录没权限）时，`<数据目录>\desktop.log` 有堆栈，Windows 上还会弹一个框。
- 卸载走「控制面板 / 设置」的正常卸载；数据目录留着。真要清空，删掉 `%USERPROFILE%\.note-transcription`。

## 常见坑

- 重新构建前先在页面右上角退出正在跑的帧记。exe 还在跑时会占住 `build\dist\帧记\_internal\*.dll`，
  PyInstaller 覆盖不了就报 `WinError 5 拒绝访问`。
- 构建用的虚拟环境是 `build\venv-build`，删掉这个目录就把 PyInstaller 一并清干净了，仓库里没有残留。
- 杀毒软件可能会盯着新解出来的 `帧记.exe`：真被误杀要加白，或者走签名那条路（见下）。

## 还没解决的

- 安装包没有数字签名，首次运行会撞 SmartScreen 的「Windows 已保护你的电脑 → 更多信息 → 仍要运行」。
  要消除它得买代码签名证书，或者发到 GitHub Releases 让人知道来源。
- 卸载时不会自动关掉正在跑的服务；先点页面右上角的退出再卸载。
