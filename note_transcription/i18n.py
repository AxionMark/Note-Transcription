"""中英双语文案。界面文字按语言取键，笔记正文和转写内容不翻译（工单 #8 / #11）。

- `COPY` 一个键对应 `(中文, 英文)`，两种语言并排放，改一处就能看到另一处没跟上。
- 产品名「帧记」不翻，工单明确要求保留。
- 以 `js.` 开头的键是给 `web/app.js` 用的，`workbench._shell` 只把这批塞进页面。
- 格式化用 `str.format`，所以值里的花括号都是占位符，别写裸花括号。
"""

from __future__ import annotations

LANGS = ("zh", "en")
DEFAULT = "zh"
COOKIE = "nt-lang"
BRAND = "帧记"

COPY: dict[str, tuple[str, str]] = {
    # ------------------------------------------------------------ 首页
    "index.title": ("我的笔记", "My notes"),
    "index.search": ("搜索历史笔记", "Search notes"),
    "index.empty": (
        "还没有笔记。把视频拖进上面的框，或点「选择文件」。",
        "No notes yet. Drop a video into the box above, or choose a file.",
    ),
    "index.drop": ("把视频拖到这里", "Drop a video here"),
    "index.drop_note": (
        "只在本机转码，导入和转码这一步不会把原始视频传到远端。",
        "Transcoding runs locally on this machine; the import and transcode step does not send your original video anywhere.",
    ),
    "import.choose_hint": (
        "或点击选择文件（键盘 Enter / 空格也可选择）",
        "or click to choose a file (keyboard Enter / Space also work)",
    ),
    "import.formats": (
        "支持格式：{formats}（单个不超过 {mb} MB）",
        "Supported formats: {formats} (up to {mb} MB per file)",
    ),
    "import.cloud_note": (
        "选择或拖入后会自动在本机完成导入与转码，再打开新项目。之后的「转写」和「生成笔记」才会把音频切片或文本发送到你配置的云服务，可能产生费用；导入本身不会发起这些付费步骤。",
        "Choosing or dropping a file imports and transcodes it on this machine, then opens the new project. Only the later Transcribe and Generate note steps send audio chunks or text to your configured cloud service (which may incur charges); importing never starts those paid steps.",
    ),
    "import.close": ("关闭导入弹窗", "Close import dialog"),
    "import.stage_upload": ("文件传输", "File transfer"),
    "import.retry": ("重试", "Retry"),
    "import.reselect": ("重新选择", "Choose another file"),
    "nav.label": ("导航", "Navigation"),
    "nav.recent": ("最近打开", "Recently opened"),
    "nav.videos": ("全部视频", "All videos"),
    "nav.settings": ("设置", "Settings"),
    "nav.import": ("导入视频", "Import video"),
    "sidebar.history_label": ("历史笔记", "History notes"),
    "sidebar.no_match": ("没有匹配的笔记", "No matching notes"),
    "sidebar.empty": ("还没有历史笔记，先导入视频", "No history yet — import a video first"),
    "history.today": ("今天", "Today"),
    "history.yesterday": ("昨天", "Yesterday"),
    "history.week": ("过去 7 天", "Past 7 days"),
    "leave.title": ("有未保存的修改", "Unsaved changes"),
    "leave.message": (
        "当前笔记有未保存的修改，现在切换会丢失这些修改。要继续离开还是留下？",
        "Your changes have not been saved. Leaving now will discard them. Leave or stay?",
    ),
    "leave.stay": ("留下继续编辑", "Stay and keep editing"),
    "leave.go": ("放弃修改并切换", "Discard changes and switch"),
    # ------------------------------------------------------------ 项目页
    "step.prepare": ("准备素材", "Prepare media"),
    "step.import": ("导入素材", "Import media"),
    "guide.next_prepare": (
        "下一步：准备素材（在本机生成播放视频与音频，不上传任何内容）。",
        "Next: prepare media locally (creates playback video and audio on this machine; nothing is uploaded).",
    ),
    "guide.next_transcribe": (
        "下一步：转写。确认后会把音频切片发送给配置的转写服务。",
        "Next: transcribe. Audio chunks are sent to your configured transcription service after confirmation.",
    ),
    "guide.next_note": (
        "下一步：生成笔记。确认后会把转写文本发送给配置的笔记生成服务。",
        "Next: generate note. Transcript text is sent to your configured note service after confirmation.",
    ),
    "guide.all_done": (
        "笔记已生成，可直接回看、搜索原文或编辑导出；如需重做可在下方勾选覆盖重做。",
        "Note is ready — review, search the transcript, or edit and export below. Use Overwrite below to redo.",
    ),
    "guide.tag_next": ("下一步", "Next step"),
    "guide.tag_ready": ("可运行", "Ready"),
    "guide.tag_done": ("已有产物", "Done"),
    "guide.tag_blocked": ("缺前置产物", "Missing prerequisite"),
    "guide.why_prepare": ("只在本机运行 ffmpeg，在本机生成音频。", "Runs ffmpeg locally to create playback and audio."),
    "guide.next_why_transcribe": (
        "音频已就绪，确认用量后即可上传音频切片转写。",
        "Audio is ready; confirm usage to upload audio chunks and transcribe.",
    ),
    "guide.next_why_note": (
        "转写文本已就绪，确认用量后即可生成笔记。",
        "Transcript text is ready; confirm usage to generate the note.",
    ),
    "guide.why_done": ("本地已有该步骤产物；未勾选覆盖重做时直接复用。", "Output for this step exists locally; reused unless Overwrite is ticked."),
    "guide.why_need_audio": (
        "缺少准备素材生成的音频：先运行「准备素材」，再启动转写。",
        "Audio from Prepare media is missing: run Prepare media first, then Transcribe.",
    ),
    "guide.why_need_transcript": (
        "缺少转写文本（transcript.json）：先完成「转写」，再生成笔记。",
        "Transcript text (transcript.json) is missing: run Transcribe first, then Generate note.",
    ),
    "step.transcribe": ("转写", "Transcribe"),
    "step.note": ("生成笔记", "Generate note"),
    "project.reprocess": ("重新处理", "Reprocess"),
    "project.process_tools": ("处理工具", "Processing tools"),
    "project.force": ("覆盖重做（忽略缓存、重写已有结果）", "Overwrite (ignore cache and redo)"),
    "project.reuse_hint": (
        "默认使用已有结果：转写复用缓存片段，已有笔记不重复生成；勾选「覆盖重做」后忽略缓存重跑并替换旧文件。",
        "Reuse by default: cached transcript chunks are reused and an existing note is kept."
        " Tick Overwrite to ignore the cache and replace existing files.",
    ),
    "project.spend": (
        "转写与生成笔记会调用云端服务，花你 key 的额度；准备素材只在本机跑 ffmpeg。",
        "Transcribing and generating notes call a cloud service and spend your key's quota;"
        " preparing media only runs ffmpeg locally.",
    ),
    "project.source": ("转写原文", "Transcript"),
    "project.find": ("在原文里找关键词", "Search the transcript"),
    "project.no_transcript_match": (
        "没有匹配的原句。清空搜索框或按 Esc 即可恢复全文。",
        "No matching transcript lines. Clear the search box or press Escape to restore all lines.",
    ),
    "project.empty_note": (
        '还没有 note.md。运行 <code>nt note "视频路径"</code> 生成。',
        'No note.md yet. Run <code>nt note "path to video"</code> to create one.',
    ),
    "project.empty_transcript": (
        '还没有 transcript.json。运行 <code>nt transcribe "视频路径"</code> 生成。',
        'No transcript.json yet. Run <code>nt transcribe "path to video"</code> to create one.',
    ),
    "project.empty_playback": (
        '还没有 playback.mp4。运行 <code>nt prepare "视频路径"</code> 生成。',
        'No playback.mp4 yet. Run <code>nt prepare "path to video"</code> to create one.',
    ),
    "tools.edit": ("编辑笔记", "Edit note"),
    "tools.save": ("保存", "Save"),
    "tools.export": ("下载 Markdown", "Download Markdown"),
    "tools.copy": ("复制 Markdown", "Copy Markdown"),
    "tools.speed": ("播放速度", "Playback speed"),
    "tools.mute": ("静音", "Mute"),
    "tools.fullscreen": ("全屏", "Fullscreen"),
    "tools.exit_fullscreen": ("退出全屏", "Exit fullscreen"),
    "tools.play": ("播放", "Play"),
    "tools.pause": ("暂停", "Pause"),
    "tools.unmute": ("取消静音", "Unmute"),
    "tools.seek": ("视频进度", "Video progress"),
    "tools.player_controls": ("播放控制", "Player controls"),
    "tools.bold": ("粗体", "Bold"),
    "tools.italic": ("斜体", "Italic"),
    "tools.focus": ("专注模式", "Focus mode"),
    "tools.edit_tip": (
        '保存只改 note.md，第一次保存会把原文留成 <code>{backup}</code>。时间标记写成 '
        '<code>[00:18](#s-7)</code>（句子）或 <code>[00:18](#seg-2)</code>（片段）这样才会变成能点的按钮。',
        "Saving only rewrites note.md; the first save keeps the original as <code>{backup}</code>."
        " Timestamps become clickable buttons when written as <code>[00:18](#s-7)</code> (sentence)"
        " or <code>[00:18](#seg-2)</code> (chunk).",
    ),
    "precision.chunk": (
        "跳转对齐到片段起点，一段大约 25 秒，不是逐字时间。",
        "Jumps land on the start of a chunk (about 25 seconds), not on individual words.",
    ),
    "precision.word": (
        "可点击原文中的词语回看，词级时间来自转写服务；未提供有效词级时间的内容回退到句子或片段起点。",
        "Click words in the transcript to replay them. Word times come from the transcription service;"
        " content without valid word times falls back to sentence or chunk starts.",
    ),
    "cfg.bad_word_timestamps": (
        "NT_ASR_WORD_TIMESTAMPS 只能填 0（关闭）或 1（开启）。",
        "NT_ASR_WORD_TIMESTAMPS must be 0 (off) or 1 (on).",
    ),
    "js.word_seek": ("从 {time} 回看此词", "Replay this word from {time}"),
    "precision.sentence": (
        "跳转对齐到句子起点，时间由本地按字数和静音点推算，一段里能落到具体某一句；"
        "没有句级结果时自动回到片段起点。",
        "Jumps land on the start of a sentence. Sentence times are derived locally from character"
        " position and detected pauses, so one chunk resolves to individual sentences;"
        " without sentence data it falls back to chunk starts.",
    ),
    "stage.done_note": ("已生成笔记", "Note ready"),
    "stage.transcribed": ("已转写，未生成笔记", "Transcribed, no note"),
    "stage.prepared": ("已准备素材，未转写", "Media ready, not transcribed"),
    "stage.imported": ("仅导入", "Imported only"),
    "stage.duration_unknown": ("时长未知", "length unknown"),
    # 切换按钮永远显示另一种语言的名字，这是惯例，也让用户切得回来。
    "lang.link": ("English", "中文"),
    # ------------------------------------------------------------ 工作台错误
    "title.index": ("帧记 · 我的笔记", "帧记 · My notes"),
    "err.route": ("没有这个地址。", "No such address."),
    "err.static": ("没有这个静态文件。", "No such static file."),
    "err.no_source_path": (
        "source.json 里没有源文件路径，重新导入一次。",
        "source.json has no path to the source file. Import the video again.",
    ),
    "err.no_ext": ("没有扩展名", "no extension"),
    "err.project": ("没有这个项目编号。", "No project with that id."),
    "err.media": ("没有这个文件。", "No such file."),
    "err.media_missing": ("还没生成 {file}。先运行 nt prepare。", "{file} hasn't been generated yet. Run nt prepare first."),
    "err.suffix": (
        "{suffix} 不是能处理的媒体，支持 mp4、mov、mkv、webm、mp3、wav 这些。",
        "{suffix} is not a media type we can handle. Supported: mp4, mov, mkv, webm, mp3, wav.",
    ),
    "err.no_length": (
        "浏览器没给出文件大小，换 Chrome 或 Edge 再传一次。",
        "The browser did not report a file size. Try uploading again in Chrome or Edge.",
    ),
    "err.too_large": (
        "文件超过 {mb} MB 上限，先剪短一些再传。",
        "The file is over the {mb} MB limit. Trim it before uploading.",
    ),
    "err.cut": (
        "连接断了，只收到 {got} / {total} 字节，重新传一次。",
        "Connection dropped after {got} / {total} bytes. Upload it again.",
    ),
    "err.disk": ("写到磁盘失败：{exc}", "Writing to disk failed: {exc}"),
    "err.body_too_long": (
        "笔记太长了（上限 {kb} KB），先切成几段再存。",
        "The note is too long ({kb} KB limit). Split it up before saving.",
    ),
    "err.not_json": ("请求体不是 JSON。", "The request body is not JSON."),
    "err.not_object": ("请求体要是一个对象。", "The request body must be an object."),
    "err.text_type": ("text 要是一段文本。", "text must be a string."),
    "err.note_too_long": ("笔记太长了（上限 {kb} KB）。", "The note is too long ({kb} KB limit)."),
    "err.save_mismatch": (
        "写完读回来的内容不一致，笔记没存住。",
        "The file read back differs from what was written; the note was not saved.",
    ),
    "err.no_note_export": (
        "还没有 note.md。先运行 nt note，或在页面上点「生成笔记」。",
        "There is no note.md yet. Run nt note, or press Generate note on the page.",
    ),
    "err.read_fail": ("读取失败：{exc}", "Reading failed: {exc}"),
    "err.no_job": ("没有这个任务，可能已经结束了。", "No such job; it may have finished."),
    "err.bad_token": ("退出令牌不对，没退出。", "That quit token doesn't match; nothing was stopped."),
    # ------------------------------------------------------------ 后台任务
    "job.queued": ("排队中", "Queued"),
    "job.running": ("运行中", "Running"),
    "job.done": ("完成", "Done"),
    "job.failed": ("失败", "Failed"),
    "job.error_prefix": ("错误：{text}", "Error: {text}"),
    "job.unexpected": ("未预期的错误：{exc}", "Unexpected error: {exc}"),
    "job.unknown_step": (
        "不认识的步骤 {step}，可选：{steps}",
        "Unknown step {step}. Options: {steps}",
    ),
    "job.busy": (
        "这个项目已经有一个 {step} 在跑，等它结束再试。",
        "A {step} job is already running for this project. Wait for it to finish.",
    ),
    # ------------------------------------------------------------ 流水线
    "pl.unknown_step": ("不认识的步骤 {step}", "Unknown step {step}"),
    "pl.unknown": ("未知", "unknown"),
    "pl.none": ("无", "none"),
    "err.file_missing": ("文件不存在：{path}", "File not found: {path}"),
    "err.not_file": ("这不是一个文件：{path}", "Not a file: {path}"),
    "err.no_source": (
        "项目目录已存在但没有可读取的 source.json：{root}",
        "The project folder exists but has no readable source.json: {root}",
    ),
    "err.mismatch": ("写入后读回的内容不一致：{file}", "The file read back differs from what was written: {file}"),
    "err.not_imported": (
        '这个视频还没导入。先运行：nt import "{video}"',
        'This video has not been imported yet. Run: nt import "{video}"',
    ),
    "err.no_audio_ready": (
        '音频素材没准备好，或源文件已换过。先运行：nt prepare "{video}"',
        'The audio is not ready, or the source file changed. Run: nt prepare "{video}"',
    ),
    "err.no_transcript": (
        '还没有转写结果。先运行：nt transcribe "{video}"',
        'No transcript yet. Run: nt transcribe "{video}"',
    ),
    "err.note_exists": ("笔记已存在：{file}。要重写加 --force。", "A note already exists: {file}. Add --force to rewrite it."),
    "err.transcode": ("转码失败：{exc}", "Transcoding failed: {exc}"),
    "err.note_failed": (
        "笔记生成失败：{exc}\n已有的笔记和转写原文都没有被动过。",
        "Note generation failed: {exc}\nYour existing note and transcript were left untouched.",
    ),
    "pl.imported": ("已导入 {name}", "Imported {name}"),
    "pl.reimported": ("重新导入 {name}", "Re-imported {name}"),
    "pl.id": ("  项目编号  {id}", "  Project     {id}"),
    "pl.duration": ("  时长      {value}", "  Length      {value}"),
    "pl.frame": ("  画面      {w}x{h} ({codec})", "  Video       {w}x{h} ({codec})"),
    "pl.frame_none": ("  画面      无视频尺寸 ({codec})", "  Video       no frame size ({codec})"),
    "pl.sound": ("  声音      {codec}", "  Audio       {codec}"),
    "pl.artifacts": ("  产物      {files}", "  Files       {files}"),
    "pl.artifacts_none": ("尚未转码", "nothing transcoded yet"),
    "pl.record": ("  记录      {path}", "  Record      {path}"),
    "pl.readback": ("  读回校验  一致", "  Read back   matches"),
    "pl.no_audio": (
        "  提示      该视频没有音频轨，后续转写会拿不到内容。",
        "  Note        this video has no audio track, so transcribing will find nothing.",
    ),
    "pl.skip_prepare": (
        "素材已准备好，跳过。要重新生成加 --force",
        "Media is already prepared, skipping. Add --force to rebuild it.",
    ),
    "pl.preparing": ("正在准备 {name} 的播放与转写素材…", "Preparing playback and transcription media for {name}…"),
    "pl.prepared": ("已准备 {name}（{secs} 秒）", "Prepared {name} ({secs} s)"),
    "pl.playback": (
        "  播放      {file}  {size}  视频 {vmode} / 音频 {amode}",
        "  Playback    {file}  {size}  video {vmode} / audio {amode}",
    ),
    "pl.audio": (
        "  转写      {file}  {size}  {rate} Hz 单声道",
        "  Speech      {file}  {size}  {rate} Hz mono",
    ),
    "pl.audio_none": ("  转写      无音频轨，没有生成 wav。", "  Speech      no audio track, so no wav was written."),
    "pl.dir": ("  目录      {root}", "  Folder      {root}"),
    "pl.provider": ("  服务商    {label}  {model}", "  Service     {label}  {model}"),
    "pl.upload_to": ("  上传到    {url}", "  Uploading   {url}"),
    "pl.audio_file": (
        "  音频      {file}  {duration}  {size}",
        "  Audio     {file}  {duration}  {size}",
    ),
    "pl.chunks": (
        "  切片      {count} 段  平均 {avg} 秒/段  静音点优先",
        "  Chunks    {count}, {avg} s each on average, cut at silences when possible",
    ),
    "pl.estimate": ("  预计上传  {size}  {describe}", "  Estimated {size}  {describe}"),
    "pl.cuts": ("  切点      {edges}", "  Cut points  {edges}"),
    "pl.dry_run": ("\n只出计划，没有联网。", "\nPlan only — nothing was sent."),
    "pl.transcribing": ("转写 {name}", "Transcribing {name}"),
    "pl.key": ("  API key   {desc}  来源 {src}", "  API key   {desc}  from {src}"),
    "pl.progress": (
        "  转写中 {done}/{total} 段  第 {index} 段 {mark}",
        "  Transcribing {done}/{total}  chunk {index} {mark}",
    ),
    "pl.uploaded": ("已上传", "uploaded"),
    "pl.from_cache": ("读缓存", "cached"),
    "pl.transcribed": ("\n已转写 {name}（{secs} 秒）", "\nTranscribed {name} ({secs} s)"),
    "pl.segments": (
        "  片段      {total} 段  新上传 {up}  复用缓存 {cached}  空白 {empty}",
        "  Segments  {total} chunks, {up} uploaded, {cached} cached, {empty} empty",
    ),
    "pl.sent": ("  实际上传  {size}", "  Uploaded    {size}"),
    "pl.file": ("  文件      {path}  {size}", "  Written     {path}  {size}"),
    "pl.head": ("  开头      {text}", "  Starts      {text}"),
    "pl.head_none": ("（没识别出文字）", "(nothing recognised)"),
    "pl.generating_note": ("生成笔记 {name}", "Generating a note for {name}"),
    "pl.send_to": ("  发送到    {url}", "  Sending to  {url}"),
    "pl.units_sentence": (
        "  引用单位  {count} 句子  跳转到句起点",
        "  Citations   {count} sentences, jumping to sentence starts",
    ),
    "pl.units_chunk": (
        "  引用单位  {count} 片段  跳转到片段起点",
        "  Citations   {count} chunks, jumping to chunk starts",
    ),
    "pl.chars": ("  送出字数  {count} 字", "  Sending     {count} characters"),
    "pl.note_done": ("已生成笔记 {name}", "Note written for {name}"),
    "pl.backup_note": ("  旧笔记备份  已存为 {name}", "  Previous note backed up to {name}"),
    "pl.stamps": ("  时间标记  {count} 处", "  Timestamps  {count}"),
    "pl.first_line": ("  首行      {text}", "  First line  {text}"),
    "pl.first_line_empty": ("（空）", "(empty)"),
    "pl.warning": ("  提示      {text}", "  Note        {text}"),
    "pl.no_asr_key": (
        "没找到转写用的 API key。{search}在数据目录的 {env} 里写一行 {name}=sk-你的key 最稳，"
        "在任何目录运行都读得到（完整示例见仓库里的 .env.example）；{where}。",
        "No API key for transcription. {search}The safest place is a line reading"
        " {name}=sk-your-key in {env} inside the data folder — it is read from any working"
        " directory (see .env.example in the repository); {where}.",
    ),
    "pl.create_at": ("去 {page} 建一个", "create one at {page}"),
    "pl.create_generic": ("在你配置的转写服务里建一个", "create one with your configured transcription service"),
    "pl.no_llm_key": (
        "没找到语言模型用的 API key。{search}在数据目录的 {env} 里写一行 {name}={example}{fallback}，{where}。",
        "No API key for the language model. {search}Write a line reading {name}={example}{fallback}"
        " into {env} inside the data folder, and {where}.",
    ),
    "pl.llm_fallback": (
        "，没有单独的模型 key 就复用转写那把（{name}）",
        " — if you have no separate model key, the transcription key is reused ({name})",
    ),
    "pl.llm_alt": ("（也可以写进 {name}）", " (or put it in {name})"),
    "pl.example.anthropic": ("sk-ant-你的key", "sk-ant-your-key"),
    "pl.example.openai": ("sk-你的key", "sk-your-key"),
    "pl.create_llm_generic": (
        "在你配置的语言模型服务里建一个",
        "create one with your configured language model service",
    ),
    # ------------------------------------------------------------ note.py
    "note.no_transcript": (
        "找不到 {file}，这个视频还没转写过。",
        "{file} is missing; this video has not been transcribed.",
    ),
    "note.no_segments": (
        "{file} 里没有 segments 列表，建议重跑一次转写。",
        "{file} has no segments list. Run transcription again.",
    ),
    "note.no_text": (
        "转写结果里一句有效文本都没有，没法生成笔记。",
        "The transcript has no usable text, so there is nothing to write a note from.",
    ),
    "note.unknown_ref": (
        "模型引用了不存在的{unit} {listed}，这些引用已删掉，笔记正文保留。",
        "The model cited {unit} references that do not exist: {listed}."
        " Those references were dropped and the note text was kept.",
    ),
    "note.no_citations": (
        "笔记里没有任何片段引用，这条笔记目前无法溯源，建议重跑或换个模型。",
        "The note cites nothing, so it cannot be traced back to the video."
        " Try generating it again, or with another model.",
    ),
    "list.sep": ("、", ", "),
    "unit.sentence": ("句子", "sentence"),
    "unit.chunk": ("片段", "chunk"),
    # ------------------------------------------------------------ 配置读取
    "cfg.dir.cwd": ("当前目录", "current folder"),
    "cfg.dir.data": ("数据目录", "data folder"),
    "cfg.env.no_var": ("文件里没有这个变量", "the file has no such variable"),
    "cfg.env.no_file": ("文件不存在", "the file does not exist"),
    "cfg.env.spot": ("{label} {path}（{state}）", "{label} {path} — {state}"),
    "cfg.name.or": (" 或 ", " or "),
    "cfg.env.searched": (
        "查过环境变量 {names}，以及 {spots}。",
        "Checked the environment variables {names} and {spots}.",
    ),
    "cfg.env.sep": ("、", ", "),
    "cfg.source.environ": ("环境变量", "environment variable"),
    "cfg.key.source": ("{source}（{name}）", "{source} ({name})"),
    "cfg.key.length": ("已配置（长度 {n}）", "configured ({n} characters)"),
    "cfg.key.tail": ("已配置（末 4 位 {tail}）", "configured (ends with {tail})"),
    "cfg.bad_llm_provider": (
        "NT_LLM_PROVIDER={value!r} 不认识，只能填 openai（默认）或 anthropic。",
        "NT_LLM_PROVIDER={value!r} is not recognised. Use openai (default) or anthropic.",
    ),
    # ------------------------------------------------------------ 本机工具
    "probe.no_ffprobe": (
        "找不到 ffprobe。请先安装 ffmpeg，并确认它在 PATH 里。",
        "ffprobe not found. Install ffmpeg and make sure it is on your PATH.",
    ),
    "probe.timeout": (
        "读取 {name} 超时，ffprobe 超过 120 秒没有返回。",
        "Reading {name} timed out: ffprobe did not answer within 120 seconds.",
    ),
    "probe.unreadable": (
        "{name} 不是可读取的视频文件：{detail}",
        "{name} is not a readable video file: {detail}",
    ),
    "probe.exit": ("ffprobe 退出码 {code}", "ffprobe exited with code {code}"),
    "probe.bad_json": (
        "{name} 的 ffprobe 输出不是合法 JSON。",
        "The ffprobe output for {name} is not valid JSON.",
    ),
    "probe.no_video": (
        "{name} 里没有视频轨道，帧记只接受本地视频文件。",
        "{name} has no video track; 帧记 only accepts local video files.",
    ),
    "probe.no_tracks": (
        "{name} 里既没有视频轨也没有音频轨。",
        "{name} has neither a video track nor an audio track.",
    ),
    "tc.no_ffmpeg": (
        "找不到 ffmpeg。请先安装 ffmpeg，并确认它在 PATH 里。",
        "ffmpeg not found. Install ffmpeg and make sure it is on your PATH.",
    ),
    "tc.exit": ("ffmpeg 退出码 {code}", "ffmpeg exited with code {code}"),
    "tc.no_output": ("ffmpeg 没有产出可用的 {name}。", "ffmpeg produced no usable {name}."),
    "tc.reread": (
        "{name} 生成后读不回：{exc}",
        "{name} could not be read back after being written: {exc}",
    ),
    "tc.bad_video_codec": (
        "{name} 的视频编码是 {codec}，浏览器播不了。",
        "{name} uses video codec {codec}, which browsers cannot play.",
    ),
    "tc.bad_audio_codec": (
        "{name} 的音频编码是 {codec}，不是 aac。",
        "{name} uses audio codec {codec} instead of aac.",
    ),
    "tc.interrupted": (
        "转码被中断，半成品已删除。",
        "Transcoding was interrupted and the half-written files were deleted.",
    ),
    "tr.no_ffmpeg": (
        "找不到 ffmpeg。请先运行 nt doctor 看怎么装。",
        "ffmpeg not found. Run nt doctor to see how to install it.",
    ),
    "tr.no_duration": (
        "音频时长读不出来，先重跑 nt prepare。",
        "The audio length could not be read. Run nt prepare again first.",
    ),
    "tr.failed_chunk": ("第 {index}/{total} 段：{exc}", "Chunk {index}/{total}: {exc}"),
    "tr.cut_fail": ("切第 {index} 段失败：{detail}", "Cutting chunk {index} failed: {detail}"),
    "tr.cut_empty": ("切第 {index} 段拿到 0 字节。", "Cutting chunk {index} returned 0 bytes."),
    "tr.cache_read": (
        "读取音频以校验转写缓存失败：{exc}",
        "Reading the audio to check the transcription cache failed: {exc}",
    ),
    "tr.no_audio": (
        "还没有 {file}，先运行 nt prepare。",
        "There is no {file} yet. Run nt prepare first.",
    ),
    "tr.audio_no_duration": (
        "{file} 读不出时长，先重跑 nt prepare --force。",
        "{file} has no readable length. Run nt prepare --force again.",
    ),
    "tr.partial": (
        "{first}（已完成 {done}/{total} 段，重跑会接着这里继续）",
        "{first} ({done}/{total} chunks are done; running again continues from here)",
    ),
    # ------------------------------------------------------------ 服务商往返
    "net.status": ("接口返回 {code}：{detail}", "The service answered {code}: {detail}"),
    "net.header": (
        "API key 里有 HTTP 头装不下的字符：{exc}",
        "The API key has characters that do not fit in an HTTP header: {exc}",
    ),
    "net.failed": ("请求没跑通：{exc}", "The request did not go through: {exc}"),
    "net.url": ("接口地址不合法：{url}", "Not a valid service URL: {url}"),
    "net.retry": ("重试 {attempts} 次仍失败：{exc}", "Still failing after {attempts} attempts: {exc}"),
    "asr.no_key": (
        "没有 API key，填进 .env 的 NT_ASR_API_KEY。",
        "No API key. Put it in NT_ASR_API_KEY inside .env.",
    ),
    "asr.no_text": (
        "响应里没有 text 字段，这个服务商可能不兼容（收到字段：{fields}）",
        "The response has no text field; this service may not be OpenAI-compatible (fields: {fields})",
    ),
    "asr.text_type": ("响应里的 text 不是字符串，而是 {type}", "The text field is not a string but {type}"),
    "llm.empty_reply": (
        "模型返回了空内容。多半是 NT_LLM_MODEL 指向的模型不接受这个请求，"
        "或者 max_tokens 太小，换一个模型再试。",
        "The model returned nothing. Usually NT_LLM_MODEL points at a model that will not take this"
        " request, or max_tokens is too small. Try another model.",
    ),
    "llm.bad_api": (
        "不认识的语言模型接口类型：{api}",
        "Unrecognised language model API type: {api}",
    ),
    "llm.no_key": (
        "没有语言模型 API key，填进 .env 的 {names}。",
        "No API key for the language model. Put it in {names} inside .env.",
    ),
    "llm.no_content": (
        "响应里没有 content，这个服务商可能不兼容（收到字段：{fields}）",
        "The response has no content field; this service may not be compatible (fields: {fields})",
    ),
    "llm.no_choices": (
        "响应里没有 choices，这个服务商可能不兼容（收到字段：{fields}）",
        "The response has no choices field; this service may not be compatible (fields: {fields})",
    ),
    "llm.not_object": (
        "响应不是一个 JSON 对象，而是 {type}",
        "The response is not a JSON object but {type}",
    ),
    "llm.content_type": (
        "choices[0].message.content 不是字符串，而是 {type}",
        "choices[0].message.content is not a string but {type}",
    ),
    # ------------------------------------------------------------ 客户端
    "js.plan_loading": ("正在本地估算用量…", "Estimating usage locally…"),
    "js.plan_failed": ("无法估算这一步", "Cannot estimate this step"),
    "js.spend_title": ("确认调用云端服务", "Confirm cloud service call"),
    "js.mode_reuse": ("方式：使用已有结果（不强制重跑）", "Mode: reuse existing results"),
    "js.mode_force": ("方式：覆盖重做（忽略已有缓存和结果）", "Mode: overwrite and redo"),
    "js.plan_service": ("服务商与模型：{label} · {model}", "Service & model: {label} · {model}"),
    "js.plan_url": ("发送地址：{url}", "Endpoint: {url}"),
    "js.plan_audio_reuse": (
        "发送内容：本地 {fmt} 音频切片共 {total} 段，复用缓存 {cached} 段，本次上传 {upload} 段（约 {size}）。",
        "Content: {total} local {fmt} audio chunks; {cached} from cache, {upload} to upload now (~{size}).",
    ),
    "js.plan_audio_force": (
        "发送内容：忽略转写缓存，全部 {total} 段本地 {fmt} 音频切片重新上传（约 {size}）。",
        "Content: ignore cache and re-upload all {total} local {fmt} audio chunks (~{size}).",
    ),
    "js.plan_note_sentence": (
        "发送内容：转写文本（按句子计 {count} 句，共 {chars} 字）。",
        "Content: transcript text ({count} sentences, {chars} characters).",
    ),
    "js.plan_note_chunk": (
        "发送内容：转写文本（按片段计 {count} 段，共 {chars} 字）。",
        "Content: transcript text ({count} chunks, {chars} characters).",
    ),
    "js.plan_note_new": ("本地将新建 note.md。", "This creates note.md locally."),
    "js.plan_note_keep": (
        "本地已有 note.md：使用已有结果不会重新生成或覆盖笔记。若要重做，请勾选「覆盖重做」后再点「生成笔记」。",
        "note.md already exists: reusing results will not regenerate or overwrite it."
        " Tick Overwrite before pressing Generate note if you want a fresh one.",
    ),
    "js.plan_note_overwrite": (
        "将替换现有 note.md（含你改过的内容），覆盖前自动备份到 {backup}。",
        "This replaces note.md (including your edits); the current file is backed up to {backup} first.",
    ),
    "js.spend_warning": (
        "继续后将调用上述云端服务，可能按用量产生费用（花你 key 的额度）。取消则不启动任务、不发送任何内容、不改动笔记。",
        "Continuing calls the cloud service above and may incur usage charges on your key's quota."
        " Cancel starts no job, sends nothing and leaves the note untouched.",
    ),
    "js.poll_retrying": (
        "进度查询暂时断开，正在重连（{n}/{max}）…",
        "Progress connection lost, reconnecting ({n}/{max})…",
    ),
    "js.poll_lost": ("进度查询中断", "Progress updates interrupted"),
    "js.poll_lost_detail": (
        "连续查询不到任务进度，已停止等待并放开按钮。服务器上的任务可能仍在运行或已完成，请先确认再手动重试；重试前仍会要求确认云端调用，不会静默重发。",
        "Could not reach task progress repeatedly; stopped waiting and re-enabled controls. The job on the server may still be running or already done — check before retrying. Retrying asks for cloud confirmation first and never resends silently.",
    ),
    "js.spend_cancel": ("取消", "Cancel"),
    "js.spend_ok": ("继续并调用云端", "Continue and call cloud"),
    "js.spend_close": ("知道了", "Got it"),
    "js.retry_step": ("重试这一步", "Retry this step"),
    "js.note_updated_on_disk": (
        "后台处理完成时你正在编辑笔记，已保留当前草稿，未刷新编辑器。",
        "A background job finished while you were editing; your draft was kept and the editor was not reloaded.",
    ),
    "js.no_server": ("连不上本地服务", "Cannot reach the local server"),
    "js.not_started": ("没能启动", "Could not start"),
    "js.queued": ("排队中", "Queued"),
    "js.job_gone": ("任务不在了", "Job is gone"),
    "js.job_gone_detail": ("本地服务可能重启过，再点一次。", "The local server may have restarted. Press again."),
    "js.not_json": ("服务端回的不是 JSON，传失败了。", "The server did not answer with JSON; the upload failed."),
    "js.upload_failed": ("上传失败。", "Upload failed."),
    "js.upload_cut": ("上传中断了，本地服务还开着吗？", "The upload was interrupted. Is the local server still running?"),
    "js.uploading": ("上传 {pct}%", "Uploading {pct}%"),
    "js.importing": ("正在导入 {name}，接着转码…", "Importing {name}, then transcoding…"),
    "js.opening": ("好了，正在打开笔记页…", "Done — opening the note…"),
    "js.import_failed": ("导入或转码失败了。", "Importing or transcoding failed."),
    "js.uploading_indeterminate": ("正在上传文件…", "Uploading file…"),
    "js.stage_with_detail": ("{stage}：{detail}", "{stage}: {detail}"),
    "js.import_failed_at": ("「{stage}」失败：{detail}", "Failed at “{stage}”: {detail}"),
    "js.import_saving_draft": ("正在先保存当前笔记草稿…", "Saving your current note draft first…"),
    "js.import_save_failed": (
        "新项目已导入到本地，但当前笔记的草稿保存失败，已留在本页没有跳转。请关闭此弹窗后检查或重新保存草稿：{error}",
        "The new video was imported locally, but saving your current draft failed, so we stayed on this note. Close this dialog to review or save your draft again: {error}",
    ),
    "js.not_saved": ("没存上", "Not saved"),
    "js.save_done": ("已在本地保存", "Saved locally"),
    "js.no_response": ("本地服务没响应。", "The local server did not answer."),
    "js.language_state_failed": (
        "浏览器无法保留此页面的状态，暂未切换语言。",
        "The browser could not preserve this page’s state, so the language stayed the same.",
    ),
    "js.copy_done": ("已复制 Markdown", "Markdown copied"),
    "js.copy_failed": ("复制失败，请使用下载 Markdown", "Copy failed. Use Download Markdown instead."),
    "js.export_done": ("已导出 Markdown", "Markdown exported"),
    "js.export_draft_done": ("已导出草稿（未保存）", "Draft exported (unsaved)"),
    "js.follow_on": ("关闭跟随", "Stop following"),
    "js.follow_off": ("跟随播放", "Follow playback"),
    "js.sidebar_expand": ("展开侧栏", "Expand sidebar"),
    "js.sidebar_collapse": ("收起侧栏", "Collapse sidebar"),
    "js.edit_close": ("关闭编辑", "Close editing"),
    "js.edit_open": ("编辑笔记", "Edit note"),
    "js.focus_on": ("退出专注", "Exit focus"),
    "js.focus_off": ("专注模式", "Focus mode"),
    "js.hits": ("命中 {found} / {total} {unit}", "{found} / {total} {unit} matched"),
    "js.hits_sentence": ("句", "sentences"),
    "js.hits_chunk": ("段", "chunks"),
    # ------------------------------------------------------------ 桌面端
    "desk.quit": ("退出桌面应用", "Quit the desktop app"),
    "desk.no_ffmpeg": (
        "没找到 ffmpeg，转码和转写跑不了。装一次（<code>winget install Gyan.FFmpeg</code>），"
        "或者把 ffmpeg.exe 和 ffprobe.exe 放进 <code>{dir}</code>，然后刷新这一页。",
        "ffmpeg isn't installed, so transcoding and transcription can't run. Install it once "
        "(<code>winget install Gyan.FFmpeg</code>), or drop ffmpeg.exe and ffprobe.exe into "
        "<code>{dir}</code> and reload this page.",
    ),
    "js.quitting": ("正在退出…", "Stopping…"),
    "js.quit_done": ("本地服务已退出，可以关掉这个标签页了。", "The local server has stopped. You can close this tab."),
    "js.quit_failed": ("退出没成功，从任务管理器结束帧记。", "Couldn't stop it. End 帧记 in Task Manager."),
    "settings.back": ("← 返回", "← Back"),
    "settings.title": ("设置", "Settings"),
    "settings.asr_section": ("转写服务", "Transcription service"),
    "settings.llm_note": (
        "本卡只配置转写服务（NT_ASR_*），不会改动下方笔记生成服务（NT_LLM_*）的配置。",
        "This card only configures transcription (NT_ASR_*) and never touches the note-generation settings (NT_LLM_*) below.",
    ),
    "settings.effective_title": ("当前生效配置与来源", "Active configuration and sources"),
    "settings.base_label": ("接口地址", "Base URL"),
    "settings.model_label": ("模型", "Model"),
    "settings.key_label": ("API 密钥", "API Key"),
    "settings.source_prefix": ("来源：", "Source: "),
    "settings.preset_label": ("服务商预设", "Provider preset"),
    "settings.preset_siliconflow": ("硅基流动（默认）", "SiliconFlow (default)"),
    "settings.preset_custom": ("OpenAI 兼容服务（自定义接口地址）", "OpenAI-compatible service (custom base URL)"),
    "settings.precedence_note": (
        "生效优先级：系统环境变量 > 当前目录 .env > 用户数据目录 .env > 内置默认。",
        "Precedence: system environment > current-folder .env > user-data .env > built-in defaults.",
    ),
    "settings.override_note": (
        "部分生效值来自环境变量或当前目录 .env（优先级高于数据目录 .env）。下方保存到数据目录 .env 后，若生效来源未变，是优先级所致。",
        "Some active values come from environment variables or the current-folder .env (higher priority than user-data .env). After saving, unchanged active sources reflect that precedence.",
    ),
    "settings.storage_note": (
        "密钥只保存在本机用户数据目录的 .env 中，不写入浏览器存储或日志，也不会回显完整密钥。变更接口地址时不会把旧地址密钥自动发往新地址。",
        "Your key is stored only in the local user-data .env file, never in browser storage or logs, and is never echoed back in full. Changing the base URL never automatically sends the old URL's key to the new one.",
    ),
    "settings.source_builtin": ("内置默认", "Built-in default"),
    "settings.source_none": ("未配置", "Not configured"),
    "settings.save_btn": ("保存转写设置", "Save transcription settings"),
    "settings.test_btn": ("测试连接", "Test connection"),
    "settings.err_config": (
        "配置错误：接口地址需以 http:// 或 https:// 开头，模型不能为空且字段不能含换行。",
        "Invalid configuration: Base URL must start with http:// or https://, model must not be empty, and fields must not contain line breaks.",
    ),
    "settings.err_key_required": (
        "请先填写该接口地址对应的 API Key（地址变更后不会自动沿用旧密钥）。",
        "Enter the API key for this base URL first (keys are not reused automatically after an address change).",
    ),
    "settings.err_auth": (
        "鉴权失败（HTTP {code}）：请检查 API Key 是否正确或是否有该模型的使用权限。{detail}",
        "Authentication failed (HTTP {code}): check that the API key is valid and has access to this model. {detail}",
    ),
    "settings.err_http": (
        "服务返回 HTTP {code}：{detail}（请核对模型名称与接口地址路径）",
        "Service returned HTTP {code}: {detail} (check the model name and base URL path)",
    ),
    "settings.err_timeout": (
        "连接超时：{seconds} 秒内未收到响应，请检查接口地址是否可达或网络是否需要代理。",
        "Connection timed out: no response within {seconds} seconds. Check that the base URL is reachable.",
    ),
    "settings.err_network": (
        "网络连接失败：{detail}（请检查接口地址是否可达）",
        "Network error: {detail} (check whether the base URL is reachable)",
    ),
    "settings.err_response": (
        "接口返回的内容不是预期的转写格式（缺少 text 字段），请确认这是 OpenAI 兼容转写接口地址。",
        "The service response is not a valid transcription payload (missing text field). Confirm this is an OpenAI-compatible transcription base URL.",
    ),
    "settings.empty_transcript": (
        "空文本（纯音测试音无台词，返回空文本属正常）",
        "empty text (normal for a pure tone test clip)",
    ),
    "settings.test_ok": (
        "连接成功！服务已接受测试音频并返回转写结果（{result}）。本次测试未保存任何配置。",
        "Connected! The service accepted the test audio and returned a result ({result}). This test did not save any settings.",
    ),
    "settings.err_change_needs_key": (
        "接口地址已变更：保存前请填写新地址的 API Key，旧地址密钥不会被带到新地址。",
        "The base URL changed: enter the API key for the new URL before saving. The old URL's key will not be carried over.",
    ),
    "settings.saved_ok": (
        "已保存到用户数据目录 .env。新发起的转写与重启后的工作台都会按优先级读取生效配置。",
        "Saved to the user-data .env. New transcription runs and restarted workbench instances read the active configuration by precedence.",
    ),
    "settings.save_failed": (
        "保存失败：写入本地 .env 出错，旧配置未被改动。{detail}",
        "Save failed: could not write the local .env file; the previous configuration is untouched. {detail}",
    ),
    "js.settings_test_plan": (
        "测试将向 {url} 发送一段本地合成的 {seconds} 秒正弦波测试音频（约 {kb} KB，不使用你的项目音频），模型 {model}；服务商可能按极短时长计入少量费用（具体以服务商计费规则为准）。",
        "Testing sends a locally synthesized {seconds}s sine-wave clip (~{kb} KB, never your project audio) to {url} with model {model}. The provider may charge a tiny amount for such a short clip (per its pricing rules).",
    ),
    "js.settings_ph_keep_key": (
        "留空则沿用已配置的密钥（不回显）",
        "Leave blank to keep the configured key (never shown)",
    ),
    "js.settings_ph_need_key": (
        "地址已变更：请填写新地址的密钥（不沿用旧密钥）",
        "Address changed: enter the key for the new URL (old key is not reused)",
    ),
    "js.settings_testing": (
        "正在测试连接（最多等待 {seconds} 秒）…",
        "Testing connection (up to {seconds}s)...",
    ),
    "js.settings_saving": ("正在保存到本地 .env…", "Saving to local .env..."),
    "settings.provider_name": ("服务商", "Provider"),
    "settings.source_env_var": ("环境变量 {name}", "Environment variable {name}"),
    "settings.source_data_env": ("数据目录 .env", "User-data .env"),
    "settings.source_cwd_env": ("当前目录 .env", "Current-folder .env"),
    "settings.err_forbidden": ("请求缺少本地设置校验头，已拒绝处理。", "Request missing the local settings verification header; refused."),
    "settings.llm_api_openai": ("OpenAI 兼容（/chat/completions）", "OpenAI-compatible (/chat/completions)"),
    "settings.llm_api_anthropic": ("Anthropic Messages（/messages）", "Anthropic Messages (/messages)"),
    "settings.llm_section": ("笔记生成服务（语言模型）", "Note generation service (LLM)"),
    "settings.llm_card_hint": (
        "本卡只写 NT_LLM_* 配置，不会改动上方转写服务或其密钥；上方转写卡也不会改动这里的笔记服务设置。",
        "This card only writes NT_LLM_* keys and never changes the transcription settings above (and vice versa).",
    ),
    "settings.llm_api_label": ("接入协议", "API protocol"),
    "settings.llm_save_btn": ("保存笔记服务设置", "Save note service settings"),
    "settings.llm_saved_ok": (
        "已保存笔记生成配置到用户数据目录 .env。下一次生成笔记与重启后的工作台会按生效协议和模型调用，转写配置保持不变。",
        "Note-generation settings saved to the user-data .env. The next note run and restarted workbench instances use the active protocol and model; transcription settings are unchanged.",
    ),
    "settings.llm_err_change_needs_key": (
        "接入协议或接口地址已变更：保存前请填写对应的 API Key，旧凭据不会自动带过去。",
        "Protocol or base URL changed: enter the matching API key before saving. Existing credentials are not carried over.",
    ),
    "settings.llm_fallback_note": (
        "现有回退规则不变：OpenAI 协议未单独配 NT_LLM_API_KEY 时可回退复用 NT_ASR_API_KEY 或 SILICONFLOW_API_KEY，Anthropic 用 NT_LLM_API_KEY 或 ANTHROPIC_API_KEY。表单留空仅在协议与地址都未变时才代用本地已存配置。",
        "Existing fallbacks stay unchanged: OpenAI may fall back to NT_ASR_API_KEY or SILICONFLOW_API_KEY when NT_LLM_API_KEY is unset; Anthropic uses NT_LLM_API_KEY or ANTHROPIC_API_KEY. Leaving the key blank only reuses stored settings when both protocol and URL are unchanged.",
    ),
    "llm_set.err_config": (
        "配置错误：协议需为 OpenAI 兼容或 Anthropic，接口地址以 http:// 或 https:// 开头、模型非空且字段不含换行。",
        "Invalid configuration: protocol must be openai or anthropic, base URL must start with http:// or https://, model must not be empty, and fields must not contain line breaks.",
    ),
    "llm_set.err_key_required": (
        "请先填写该协议与接口地址对应的 API Key（协议或地址变更后不会自动沿用旧凭据）。",
        "Enter the API key for this protocol and base URL first (old credentials are not reused automatically after a change).",
    ),
    "llm_set.err_auth": (
        "鉴权失败（HTTP {code}）：请检查 API Key 是否正确或是否有该模型的使用权限。{detail}",
        "Authentication failed (HTTP {code}): check that the API key is valid and allowed to use this model. {detail}",
    ),
    "llm_set.err_model": (
        "模型不可用或名称有误（{model}）：{detail}（请核对模型名称或账号是否已开通该模型）",
        "Model unavailable or invalid model name ({model}): {detail} (check the model name or whether your account has access)",
    ),
    "llm_set.err_http": (
        "服务返回 HTTP {code}：{detail}（请核对协议类型与接口地址路径）",
        "Service returned HTTP {code}: {detail} (check protocol type and base URL path)",
    ),
    "llm_set.err_timeout": (
        "连接超时：{seconds} 秒内未收到模型响应，请检查接口地址与网络后重试。",
        "Connection timed out: no model response within {seconds} seconds. Check the base URL and network.",
    ),
    "llm_set.err_network": (
        "网络连接失败：{detail}（请检查接口地址是否可达）",
        "Network error: {detail} (check whether the base URL is reachable)",
    ),
    "llm_set.err_protocol": (
        "服务返回的内容不符合所选协议的响应格式，请确认协议（OpenAI 兼容 / Anthropic）与接口地址匹配。",
        "The response does not match the selected protocol format. Confirm the protocol (OpenAI / Anthropic) matches the base URL.",
    ),
    "llm_set.test_ok": (
        "连接成功！已按 {api} 协议用模型 {model} 收到模型回复「{result}」。本次测试未保存任何配置。",
        "Connected! Received model reply '{result}' via {api} protocol with model {model}. This test did not save any settings.",
    ),
    "js.llm_test_plan": (
        "测试将向 {url} 发送一条最小测试文本（约 {chars} 字符：\"Reply with OK only.\"，不使用你的项目原文或转写），模型 {model}，回复上限 {maxTokens} tokens；服务商可能按 Token 收取极少量测试费用（以其计费规则为准）。",
        "Testing sends a minimal prompt (~{chars} chars: \"Reply with OK only.\", never your transcript) to {url} with model {model} and at most {maxTokens} output tokens. The provider may charge a tiny per-token fee (per its pricing rules).",
    ),
    "js.llm_ph_keep_key": (
        "留空则沿用当前生效的笔记服务密钥（不回显）",
        "Leave blank to keep the active note-service key (never shown)",
    ),
    "js.llm_ph_need_key": (
        "协议或地址已变更：请填写对应密钥（不沿用旧密钥）",
        "Protocol or URL changed: enter the matching key (old key not reused)",
    ),
    "note_tabs.label": ("笔记视图切换", "Note view switcher"),
    "note_tabs.note": ("智能笔记", "Smart Notes"),
    "note_tabs.outline": ("大纲", "Outline"),
    "js.note_tabs_empty": (
        "这篇笔记还没有标题章节，可直接阅读或编辑正文。",
        "This note has no section headings yet. You can read or edit the body directly.",
    ),
    "tools.retry_save": ("重试保存", "Retry save"),
    "tools.clear_format": ("清除格式", "Clear format"),
    "tools.format_toolbar": ("选中文字格式工具", "Selection formatting toolbar"),
    "js.autosave_unsaved": ("未保存", "Unsaved"),
    "js.autosave_saving": ("保存中…", "Saving..."),
    "js.autosave_failed": ("保存失败", "Save failed"),
    "js.autosave_error_hint": (
        "自动保存失败：{error}。最新内容仍保留在编辑器里，可点「重试保存」重试，继续输入也会自动再存。",
        "Autosave failed: {error}. Your latest draft is still in the editor. Click Retry save, or keep typing to retry automatically.",
    ),
    "cc.menu_title": ("字幕", "Subtitles"),
    "cc.close_label": ("关闭字幕菜单", "Close subtitle menu"),
    "cc.show_original": ("显示原文字幕", "Show transcript captions"),
    "cc.button_label": ("字幕菜单（CC）", "Captions menu (CC)"),
    "cc.no_transcript_hint": (
        "当前视频还没有转写结果。请先关闭菜单，在上方处理步骤点击「转写」，完成后再打开这里开启字幕；这里不会显示任何示例字幕。",
        "No transcript for this video yet. Close this menu and click \"Transcribe\" in the process steps above to generate one, then reopen to enable captions. No sample captions are shown here.",
    ),
    "cc.show_bilingual": ("显示译文（双语字幕）", "Translated captions"),
    "cc.target_lang_label": ("译文语言", "Caption language"),
    "cc.lang_en": ("英语", "English"),
    "cc.lang_zh": ("简体中文", "Simplified Chinese"),
    "trans.confirm_title": ("生成双语字幕确认", "Confirm translated captions"),
    "trans.confirm_ok": ("确认并生成", "Confirm & generate"),
    "trans.cost_line": (
        "可能费用：调用你当前配置的笔记生成服务（LLM），按 Token 用量计费，可能产生少量费用（以服务商计费规则为准）。",
        "Possible cost: calls your configured note-generation service (LLM); token usage may incur a small charge per provider pricing rules.",
    ),
    "trans.temp_line": (
        "临时保留规则：译文只存于本次页面打开的内存中，切换项目、刷新或关闭后立即清除；不写入笔记、转写文件、浏览器存储或导出文件。",
        "Temporary retention: translations live only in page memory while open and are cleared on project switch, refresh, or close; never written to notes, transcript files, browser storage, or exports.",
    ),
    "trans.retry_btn": ("重试翻译", "Retry translation"),
    "trans.err_missing_config": (
        "缺少笔记生成服务的 API Key 或有效配置。请先在侧栏「设置」里配置笔记生成服务并保存；本次未向任何服务发送文本。",
        "Missing API key or valid note-generation service configuration. Set it up and save in Settings first; no text was sent to any service.",
    ),
    "trans.err_bad_config": (
        "笔记生成服务配置无效：{detail}（未发送任何文本）",
        "Invalid note-generation service configuration: {detail} (no text was sent)",
    ),
    "trans.err_no_units": ("当前视频没有可翻译的本地转写文本。", "No local transcript text available to translate."),
    "trans.err_too_long": (
        "转写文本过长（{chars} 字，上限 {max}），暂不能一次性翻译。",
        "Transcript is too long ({chars} chars, limit {max}) to translate in one request.",
    ),
    "trans.err_incomplete": (
        "服务返回的译文不完整（缺少 {n} 条编号译文）。已保留原文且未缓存半成品，可重试。",
        "Service returned incomplete translations ({n} numbered items missing). Original text kept and partial output not cached; please retry.",
    ),
    "trans.err_format": (
        "服务返回的内容无法按编号解析为译文 JSON。已保留原文，可重试。",
        "Could not parse numbered JSON translations from the service reply. Original text kept; you can retry.",
    ),
    "trans.err_service": (
        "翻译服务调用失败：{error}。原文保持不变，可主动重试。",
        "Translation service call failed: {error}. Original text unchanged; you can retry.",
    ),
    "js.trans_line_service": (
        "目标服务：{provider}（模型 {model}，接口地址 {url}）",
        "Target service: {provider} (model {model}, endpoint {url})",
    ),
    "js.trans_line_content": (
        "发送内容：当前视频本地转写文本，共 {count} {unitLabel}、约 {chars} 字（只发送转写文本，不发送音视频；时间一律取自本地转写）。",
        "Text sent: current video's local transcript, {count} {unitLabel} (~{chars} chars). Only transcript text is sent, never audio/video; timing always comes from local transcript.",
    ),
    "js.trans_unit_sentence": ("句", "sentences"),
    "js.trans_unit_chunk": ("段", "segments"),
    "js.trans_line_lang": ("目标语言：{langLabel}", "Target language: {langLabel}"),
    "js.trans_generating": ("正在请求笔记生成服务生成临时译文…", "Requesting temporary translations from the note service..."),
    "js.trans_ready": ("译文已生成（只保留在本次页面打开期间）。", "Translations ready (kept only while this page stays open)."),
    "js.trans_cached": ("已复用本次打开已缓存的译文，未重新发送文本。", "Reused translations cached in this session; nothing was re-sent."),
    "settings.trans_pref_section": ("播放与字幕", "Playback & subtitles"),
    "settings.trans_pref_label": ("默认翻译语言", "Default caption language"),
    "settings.trans_pref_hint": (
        "开启双语字幕时使用此语言。在播放器 CC 菜单临时切换只影响当前视频，打开其他视频会恢复此默认值。",
        "Used when generating translated captions. Temporary switches in the player CC menu only affect the current video; opening another video restores this default.",
    ),
    "settings.trans_pref_storage_hint": (
        "只在此浏览器保存语言代码偏好，不保存任何译文。",
        "Only this language code preference is saved in this browser, never any translations.",
    ),
    "cc.set_default_lang": ("将当前语言设为默认", "Set current language as default"),
    "js.trans_pref_saved": ("已更新默认翻译语言", "Default caption language updated"),
    "js.trans_pref_failed": (
        "无法保存浏览器偏好，请检查浏览器存储权限；临时切换语言仍可用。",
        "Could not save browser preference (check browser storage permission). Temporary language switching still works.",
    ),
}


def resolve(raw: str | None) -> str:
    """只认明确给出的语言值，其它一律回落到默认语言。"""
    return raw if raw in LANGS else DEFAULT


def from_request(cookie: str | None, accept_language: str | None) -> str:
    """已选过语言就用 cookie，第一次打开跟浏览器首选语言。"""
    if cookie in LANGS:
        return cookie
    for tag in (accept_language or "").split(","):
        primary = tag.split(";")[0].strip().lower().split("-")[0]
        if primary:
            return "en" if primary == "en" else DEFAULT
    return DEFAULT


def t(key: str, lang: str = DEFAULT, **fmt) -> str:
    pair = COPY[key]
    text = pair[0] if resolve(lang) == "zh" else pair[1]
    return text.format(**fmt) if fmt else text


def client_copy(lang: str = DEFAULT) -> dict[str, str]:
    """只给页面要用的那批，服务端报表文案不进浏览器。"""
    chosen = resolve(lang)
    return {key: pair[0 if chosen == "zh" else 1] for key, pair in COPY.items() if key.startswith("js.")}
