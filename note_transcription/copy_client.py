COPY: dict[str, tuple[str, str]] = {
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
    "js.import_unreadable_lead": ("无法读取视频「{name}」。", "Could not read video “{name}”."),
    "js.import_unreadable_hint": (
        "文件可能已损坏、不完整，或容器格式不受支持。请先在本地播放器中确认它能正常播放，或点击「重新选择」换一个视频文件。",
        "The file may be corrupted, incomplete, or in an unsupported format. Check that it plays normally in a local player first, or click “Choose another file” to pick a different video.",
    ),
    "js.import_error_details": ("查看原始诊断详情", "View raw diagnostic details"),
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
}
