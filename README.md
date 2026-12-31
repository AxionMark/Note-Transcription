# 帧记 / Note-Transcription

把本地视频变成带时间点、能点回去看、还能改的 Markdown 笔记。

一条视频进去，数据目录里多出四样东西：浏览器能播的 `playback.mp4`、抽出来的 `audio.wav`、分段原文 `transcript.json`、笔记 `note.md`。笔记里每条要点后面挂一个 `[00:18](#seg-2)` 这样的时间标记，`nt serve` 打开的页面把它变成能点的按钮——点一下就从那一段重播。

输出长什么样见 [examples/样例笔记.md](examples/样例笔记.md)。

## 装之前

- Python 3.10 以上（`python --version` 能出号就行）
- ffmpeg 和 ffprobe，要在 PATH 里。Windows：`winget install Gyan.FFmpeg`；macOS：`brew install ffmpeg`
- 一个 OpenAI 兼容的语音转写服务 key。默认配硅基流动的 SenseVoiceSmall，国内直连能用，注册有免费额度：<https://cloud.siliconflow.cn/account/ak>

## 安装

```bash
git clone https://github.com/AxionMark/Note-Transcription.git
cd Note-Transcription
pip install .
```

只装标准库，没有第三方依赖。装完会有 `nt` 命令；没装到 PATH 上就用 `python -m note_transcription` 代替下面所有的 `nt`。

### 不想装 Python：Windows 桌面版

双击就能用的安装包（`帧记-<版本>-win64.exe`），构建方式见 [packaging/windows/README.md](packaging/windows/README.md)。

- 装完从桌面或开始菜单打开「帧记」，它自己在后台起本机服务并弹出浏览器；再点一次不会起第二个。
- 数据目录和命令行版是同一个（`C:\Users\你\.note-transcription`），用命令行导入过的视频在桌面版里直接能重新打开；卸载不会删这些。
- 退出用页面右上角的「退出桌面应用」。
- ffmpeg 仍然要自己装（`winget install Gyan.FFmpeg`）。没装时页面顶部会提示，也可以把 `ffmpeg.exe` 和 `ffprobe.exe` 丢进 `C:\Users\你\.note-transcription\tools`。
- 安装包没有数字签名，第一次运行会撞 SmartScreen：点「更多信息」→「仍要运行」。

## 配 key

```bash
mkdir -p ~/.note-transcription          # Windows 上数据目录同样是 C:\Users\你\.note-transcription
copy .env.example ~/.note-transcription\.env   # macOS/Linux 用 cp
notepad ~/.note-transcription/.env      # 填 NT_ASR_API_KEY=sk-...
nt doctor
```

`doctor` 会把环境一项项列出来，缺什么直接说什么缺：

```
  ✓ Python          3.15.0（CPython）
  ✓ ffmpeg          9.1-full_build  C:\...\bin\ffmpeg.EXE
  ✓ 编码器 libx264  可用
  ✓ 切片上传格式    mp3 48k 压缩  预计 21 MB/小时
  ✓ 数据目录        C:\Users\Axion\.note-transcription（已导入 2 个视频）
  ✓ 转写服务        硅基流动  FunAudioLLM/SenseVoiceSmall  单次上限 50 MB/60 分钟
  ✓ 转写 API key    已配置（末 4 位 brkv）  来源 数据目录 .env
```

key 放 `<数据目录>/.env` 最省事，换任何目录运行都读得到；放当前目录的 `.env` 只在那个工作目录下有效。环境变量优先于文件。

## 用页面跑

```bash
nt serve
```

浏览器打开 <http://127.0.0.1:8765>，把视频拖进虚线框。上传完成后自动跑导入和转码，页面会显示阶段进度。素材就绪后点「转写」再点「生成笔记」，出来的笔记就在右半边，点时间戳回看，点「编辑笔记」改完保存，点「下载 Markdown」拿走。右上角「English / 中文」切换界面语言，选一次会记住；笔记正文和转写内容不跟着翻译。

拖动进度条能正常定位（服务端实现了 Range 请求），关掉重开数据还在。

## 用命令行跑

```bash
nt import    "D:\讲座.mp4"
nt prepare   "D:\讲座.mp4"      # 转码 + 抽音轨，只在本机跑 ffmpeg
nt transcribe "D:\讲座.mp4"     # 分段上传转写，写出 transcript.json
nt note      "D:\讲座.mp4"      # 把原文交给语言模型，写出 note.md
nt serve                        # 看结果
```

`prepare` 有 `--force`；`transcribe` 和 `note` 有 `--force` 和 `--dry-run`（只打印将要上传的切片计划和发送的文字，不联网）。所有命令都能 `--data-dir` 换数据目录。转写中途断了不用重来：已完成的段记在 `.transcribe-cache.json` 里，重跑只补没做完的段，加 `--force` 才会全部重传。

## 数据与花费

- **音频会上传到 `NT_ASR_BASE_URL` 指向的服务**。默认是硅基流动的 `https://api.siliconflow.cn/v1/audio/transcriptions`，模型 `FunAudioLLM/SenseVoiceSmall`。`prepare` 在本地抽出 16 kHz 单声道 wav，`transcribe` 按静音点切成约 25 秒的 mp3 分段上传，一小时视频大约 21 MB。
- **生成笔记时只发文字**，发到 `NT_LLM_BASE_URL` 指向的服务：默认还是硅基流动的 `https://api.siliconflow.cn/v1/chat/completions`（模型 `deepseek-ai/DeepSeek-V3`）；设了 `NT_LLM_PROVIDER=anthropic` 则发到 Anthropic 的 `/v1/messages`。发出去的是 `transcript.json` 里的分段原文，不再传音频。
- 默认转写模型 SenseVoiceSmall 在硅基流动价格页标为免费（2026-12-28 核对），单次上传上限 50 MB / 60 分钟；DeepSeek-V3 等其他模型按服务商价格计费。实际费用以你配置的服务商页面为准，页面和命令行在会花钱的步骤前都会提示。
- 原视频不动，所有产物在 `~/.note-transcription/videos/<12 位编号>/`。编号由视频路径算出，换机器可能不同。
- `nt serve` 只监听 `127.0.0.1`，拖进页面的视频留在数据目录里，不会传到任何远端。
- key 只从 `.env` 或环境变量读。日志、报错、`source.json`、`transcript.json` 里最多出现末 4 位。

## 换服务商

改 `.env` 里两行，不用改代码：

```
NT_ASR_BASE_URL=https://api.siliconflow.cn/v1
NT_ASR_MODEL=FunAudioLLM/SenseVoiceSmall
```

生成笔记默认复用同一把 key 和同一家服务，要分开就设 `NT_LLM_BASE_URL` / `NT_LLM_MODEL` / `NT_LLM_API_KEY`。时间标记全部由程序算：先按切片位置定出每段的起止，再按句子在段内的字符位置和检测到的说话停顿推出每句的起点，不依赖服务商返回时间戳，换服务也不会让时间点失效。

要换成 Anthropic 官方接口，设 `NT_LLM_PROVIDER=anthropic`（默认 `openai`），key 填 `NT_LLM_API_KEY` 或 `ANTHROPIC_API_KEY`，模型默认 `claude-sonnet-5-6`，可用 `NT_LLM_MODEL` 改。两条路径都用标准库直接发请求，不用装 SDK。

### 可选词级对齐（工单 #12）

如果你已配置的转写服务支持 `response_format=verbose_json` 和 `timestamp_granularities[]=word`，
可在同一份 `.env` 中设置 `NT_ASR_WORD_TIMESTAMPS=1`，然后运行 `nt transcribe`。
默认 SenseVoice 只返回文本，不支持这套参数，请保持关闭；本功能不会自动切换服务商或下载模型。

启用后，服务返回的词时间按本地切片起点换算为全片时间。展开「转写原文」后，可用鼠标或键盘选择词语回看，播放时当前词高亮。
缺少时间、时间越界或词序无法与原文对应的片段，仍使用原来的句级推导，不会编造逐字时间。
时间精度和一个「词」包含几个汉字取决于服务商，没有承诺每个汉字都有独立时间。

有有效词时间时 `transcript.json` 使用 `schema_version: 3`，在原有 `segments[].sentences[]` 上增加
`words: [{start, end, text}]`（时间为全片秒数）。句子编号、`#s-N`、`#seg-N` 和 Markdown 导出保持兼容，v1/v2 项目无需迁移。
关闭时仍写 v2，默认流程和旧缓存照常使用。**切换此开关会使该项目的转写缓存失效，重跑会重新上传并按服务商规则计费**；
同一设置下重跑会连同词级时间一起复用缓存。

## 常见错误

- `nt doctor` 报「转写 API key 没找到」：照它列出的位置确认是不是写错了文件，推荐放 `<数据目录>/.env` 里一行 `NT_ASR_API_KEY=...`；改完重开终端或重新运行。
- 报找不到 `ffmpeg` / `ffprobe`：先装 ffmpeg 并确认 `ffmpeg -version`、`ffprobe -version` 在当前终端能跑；Windows 装完要重开终端让 PATH 生效。
- `prepare` 说视频没有音轨：这个文件没有声音，后面的转写拿不到内容，需要换带音轨的文件。
- `transcribe` / `note` 报 401、403 或「没有 API key」：key 不对或没填到当前读的 `.env` 里；报 402/429 或「重试 3 次仍失败」：检查服务商余额、限流和 `NT_ASR_BASE_URL` / `NT_LLM_BASE_URL` 指到了哪家，网络恢复后直接重跑。
- 转写中途失败：直接再跑同一条 `transcribe`，已经成功的切片会复用缓存，只补没传的段；加 `--force` 才会全部重传。
- 页面打不开：确认 `nt serve` 的终端还开着，默认地址是 <http://127.0.0.1:8765>，只监听本机。

## 已知边界

- 默认时间标记对齐到推算的句子起点（误差在 1 秒上下）；支持词时间的服务可选择启用上面的词级对齐。没有句级标记的旧项目自动回到片段起点（一段约 25 秒）。
- 视频没有音轨时 `prepare` 会说明原因，后面的转写拿不到内容。
- 长素材已实测到 18 分 34 秒：切成 45 段、平均 24.8 秒，切点不会被远处静音拉成超长段；这 45 段拆出 212 句，每句中位 4.7 秒。多片段失败恢复已验证，失败后重跑会复用已完成片段并补传剩余片段。真实拔网线和服务商限流仍未在生产网络中演练。
- Windows 安装包只在 x64 上构建和验收过，没做 macOS / Linux；安装包未签名，首次运行要过 SmartScreen。
- 界面支持中文和英文，没做深色模式。第一次打开跟浏览器语言，点右上角「English / 中文」切换后会记住；笔记正文和转写内容跟着视频语言走，不跟着界面翻译。命令行输出目前只有中文。

## 发布状态

当前版本是 `0.1.0`，产品名称为“帧记”。本版本已经验收本地视频导入、转码、切片转写、带时间标记的笔记生成、浏览器工作台、编辑保存、重新打开和 Markdown 导出。

发布前请确认：

- 使用你自己的 API key，并确认服务商价格和限额。
- 音频会上传到你配置的第三方转写服务，笔记生成会上传转写文字。
- 不要把 `.env`、视频、音频或输出目录提交到 Git。


## 开发

首次克隆后，在仓库根目录执行 `git config --local core.hooksPath .githooks` 启用本地提交检查。

```bash
python -m unittest discover -s tests -v
```

`demo/index.html` 是最早的静态交互稿，现在的行为以本文档和代码为准。设计取舍见 [docs/决策记录.md](docs/决策记录.md)，接手须知见 [docs/交接文档.md](docs/交接文档.md)。

## 许可

MIT，见 [LICENSE](LICENSE)。
