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

浏览器打开 <http://127.0.0.1:8765>，把视频拖进虚线框。上传完成后自动跑导入和转码，页面会显示阶段进度。素材就绪后点「转写」再点「生成笔记」，出来的笔记就在右半边，点时间戳回看，点「编辑笔记」改完保存，点「下载 Markdown」拿走。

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

- **音频会上传到你配置的第三方服务。** `prepare` 在本地抽出 16 kHz 单声道 wav，`transcribe` 按静音点切成约 25 秒的 mp3 分段上传。一小时视频大约 21 MB。
- **生成笔记时只发文字**，不再传音频；发出去的是 `transcript.json` 里的分段原文。
- 第三方服务可能收费，用多少由你的服务商账号结算。页面和命令行在会花钱的步骤前都会提示。
- 原视频不动，所有产物在 `~/.note-transcription/videos/<12 位编号>/`。编号由视频路径算出，换机器可能不同。
- `nt serve` 只监听 `127.0.0.1`，拖进页面的视频留在数据目录里，不会传到任何远端。
- key 只从 `.env` 或环境变量读。日志、报错、`source.json`、`transcript.json` 里最多出现末 4 位。

## 换服务商

改 `.env` 里两行，不用改代码：

```
NT_ASR_BASE_URL=https://api.siliconflow.cn/v1
NT_ASR_MODEL=FunAudioLLM/SenseVoiceSmall
```

生成笔记默认复用同一把 key 和同一家服务，要分开就设 `NT_LLM_BASE_URL` / `NT_LLM_MODEL` / `NT_LLM_API_KEY`。时间标记由程序按切片位置算出来，不依赖服务商返回时间戳，换服务不会让时间点失效。

要换成 Anthropic 官方接口，设 `NT_LLM_PROVIDER=anthropic`（默认 `openai`），key 填 `NT_LLM_API_KEY` 或 `ANTHROPIC_API_KEY`，模型默认 `claude-sonnet-5-6`，可用 `NT_LLM_MODEL` 改。两条路径都用标准库直接发请求，不用装 SDK。

## 已知边界

- 时间标记对齐到片段起点（一段约 25 秒），不是逐字对齐。
- 视频没有音轨时 `prepare` 会说明原因，后面的转写拿不到内容。
- 长素材（5 分钟以上中文讲话）的切片粒度还在实测；断网续传有单测覆盖，真实网络中断没测过。
- 界面只做了中文，没做深色模式。

## 开发

```bash
python -m unittest discover -s tests    # 121 项，全标准库，跑约 90 秒
```

`demo/index.html` 是最早的静态交互稿，现在的行为以本文档和代码为准。设计取舍见 [docs/决策记录.md](docs/决策记录.md)，接手须知见 [docs/交接文档.md](docs/交接文档.md)。

## 许可

MIT，见 [LICENSE](LICENSE)。
