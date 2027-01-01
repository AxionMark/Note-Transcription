"""Encode only the six-second Blender preview. Run after audio.py and preview.py -a."""
import json
import subprocess
from pathlib import Path

folder = Path(__file__).resolve().parents[1] / "preview"
movie = folder / "帧记-随波预览.mp4"
assert all((folder / "drift" / f"room_{n:04}.png").is_file() for n in range(1,181))
subprocess.run([
    "ffmpeg", "-v", "error", "-y", "-framerate", "30", "-start_number", "1",
    "-i", str(folder/"drift"/"room_%04d.png"), "-i", str(folder/"original-ambience.wav"),
    "-t", "6", "-vf", "scale=out_color_matrix=bt709,format=yuv420p",
    "-c:v", "libx264", "-crf", "15", "-preset", "medium",
    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    "-c:a", "aac", "-b:a", "224k", "-af", "volume=-2dB",
    "-movflags", "+faststart", str(movie)
], check=True)
v, a = json.loads(subprocess.check_output([
    "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(movie)
]))["streams"]
assert (v["width"],v["height"],v["nb_frames"],v["avg_frame_rate"]) == (1920,1080,"180","30/1")
assert a["channels"] == 2 and float(a["duration"]) == float(v["duration"]) == 6
print(movie, v["codec_name"], a["codec_name"], movie.stat().st_size)
