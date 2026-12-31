COPY: dict[str, tuple[str, str]] = {
    # ------------------------------------------------------------ 首页
    "index.title": ("我的笔记", "My notes"),
    "index.search": ("搜索历史笔记", "Search notes"),
    "index.imported": ("导入于 {date}", "Imported on {date}"),
    "index.no_recent": ("还没有打开记录。", "No recently opened videos."),
    "index.no_videos": ("还没有导入视频。", "No videos imported yet."),
    "index.empty": (
        "还没有笔记。把视频拖进上面的框，或点「选择文件」。",
        "No notes yet. Drop a video into the box above, or choose a file.",
    ),
    "index.drop": ("把视频拖到这里", "Drop a video here"),
    "index.choose_file": ("选择文件", "Choose file"),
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
    "guide.no_audio_track": (
        "此视频没有音轨，无法转写。你可以继续播放观看画面，或点击「重新选择视频」换一个带音轨的视频。",
        "This video has no audio track and cannot be transcribed. You can keep watching the video, or click “Choose another video” to pick one with audio.",
    ),
    "guide.no_audio_why": (
        "此视频没有音轨，转写不可用，不会发起转写请求。",
        "This video has no audio track, so transcription is unavailable and no transcription request will be sent.",
    ),
    "guide.reselect_video": ("重新选择视频", "Choose another video"),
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
    "err.note_conflict": (
        "这篇笔记已在另一个窗口或页面更新过。本次内容没有写入，避免覆盖已保存的新版本。",
        "This note was updated in another window or page. Your version was not saved over it.",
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
}
