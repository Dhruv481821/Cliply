from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
CLIPS_DIR = DATA_DIR / "clips"


def get_ffmpeg_path() -> str:
    """Return bundled imageio-ffmpeg binary or system ffmpeg."""
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        system_ffmpeg = shutil.which("ffmpeg")
        if system_ffmpeg:
            return system_ffmpeg
        raise RuntimeError("FFmpeg binary not found. Please install imageio-ffmpeg.")


def ensure_media_dirs() -> None:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)


def fetch_youtube_source(youtube_url: str, video_id: str) -> Path:
    """Download and cache a YouTube video locally via yt-dlp for clipping."""
    import yt_dlp

    ensure_media_dirs()
    cached_path = UPLOADS_DIR / f"yt_{video_id}.mp4"
    if cached_path.exists() and cached_path.stat().st_size > 10_000:
        return cached_path

    ffmpeg_exe = get_ffmpeg_path()
    out_template = str(UPLOADS_DIR / f"yt_{video_id}.%(ext)s")
    ydl_opts = {
        "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "merge_output_format": "mp4",
        "outtmpl": out_template,
        "ffmpeg_location": ffmpeg_exe,
        "quiet": True,
        "no_warnings": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([youtube_url])

    if cached_path.exists():
        return cached_path

    # Fallback if yt-dlp saved under another extension before merge
    matches = list(UPLOADS_DIR.glob(f"yt_{video_id}.*"))
    if matches:
        return matches[0]
    raise RuntimeError("Could not download YouTube video for clipping.")


def cut_vertical_reel(
    source_path: Path,
    start_seconds: int,
    duration_seconds: int = 30,
    quality: str = "hd_plus",
    framing: str = "crop",
    speed: float = 1.0,
    mute_audio: bool = False,
) -> dict[str, str]:
    """Cut a segment from source_path and convert it into a 9:16 vertical MP4 with HD++ & editing options."""
    ensure_media_dirs()
    ffmpeg_exe = get_ffmpeg_path()

    clip_id = str(uuid4())[:8]
    output_filename = f"reel_{clip_id}.mp4"
    output_path = CLIPS_DIR / output_filename

    safe_start = max(0, int(start_seconds))
    safe_duration = max(5, min(int(duration_seconds), 90))
    safe_speed = max(0.75, min(float(speed), 1.5))

    if quality == "4k":
        target_w, target_h, crf, audio_bitrate = 2160, 3840, "18", "192k"
    elif quality == "hd_plus":
        target_w, target_h, crf, audio_bitrate = 1080, 1920, "17", "192k"
    else:
        target_w, target_h, crf, audio_bitrate = 1080, 1920, "22", "128k"

    enhance_chain = (
        ",unsharp=5:5:0.8:3:3:0.4,eq=contrast=1.05:saturation=1.08"
        if quality in ("hd_plus", "4k")
        else ""
    )
    pts_chain = f",setpts=PTS/{safe_speed:.2f}" if abs(safe_speed - 1.0) > 0.01 else ""

    cmd: list[str] = [
        ffmpeg_exe,
        "-y",
        "-ss",
        str(safe_start),
        "-i",
        str(source_path),
        "-t",
        str(safe_duration),
    ]

    if framing == "blur":
        filter_complex = (
            f"[0:v]scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
            f"crop={target_w}:{target_h},boxblur=25:4,eq=brightness=-0.08[bg];"
            f"[0:v]scale={target_w}:-2:force_original_aspect_ratio=decrease{enhance_chain}[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2{pts_chain}[v]"
        )
        cmd.extend(["-filter_complex", filter_complex, "-map", "[v]"])
        if not mute_audio:
            cmd.extend(["-map", "0:a?"])
    else:
        vf_filter = (
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
            f"crop={target_w}:{target_h}{enhance_chain}{pts_chain}"
        )
        cmd.extend(["-vf", vf_filter])

    if mute_audio:
        cmd.append("-an")
    else:
        if abs(safe_speed - 1.0) > 0.01:
            cmd.extend(["-af", f"atempo={safe_speed:.2f}"])
        cmd.extend(["-c:a", "aac", "-b:a", audio_bitrate])

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            crf,
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
    )

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if result.returncode != 0 or not output_path.exists():
        raise RuntimeError(f"FFmpeg failed: {result.stderr[-400:]}")

    return {"clip_id": clip_id, "filename": output_filename, "path": str(output_path)}
