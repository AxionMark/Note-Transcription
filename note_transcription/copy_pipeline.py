COPY: dict[str, tuple[str, str]] = {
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
}
