import os
from pathlib import Path
import shutil
import subprocess
import tempfile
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

    # Try multiple yt-dlp player clients (android_vr / ios / default) for cloud compatibility
    client_configs = [
        {"youtube": {"player_client": ["android_vr", "ios"]}},
        {"youtube": {"player_client": ["tv", "web"]}},
        {},
    ]
    last_err: Exception | None = None
    for extractor_args in client_configs:
        ydl_opts: dict = {
            "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "merge_output_format": "mp4",
            "outtmpl": out_template,
            "ffmpeg_location": ffmpeg_exe,
            "quiet": True,
            "no_warnings": True,
        }
        if extractor_args:
            ydl_opts["extractor_args"] = extractor_args
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([youtube_url])
            break
        except Exception as exc:
            last_err = exc
            continue
    else:
        if last_err:
            raise last_err

    if cached_path.exists():
        return cached_path

    matches = list(UPLOADS_DIR.glob(f"yt_{video_id}.*"))
    if matches:
        return matches[0]
    raise RuntimeError("Could not download YouTube video for clipping.")


def _ass_time(seconds: float) -> str:
    s = max(0.0, seconds)
    hrs = int(s // 3600)
    mins = int((s % 3600) // 60)
    secs = s % 60
    return f"{hrs}:{mins:02d}:{secs:05.2f}"


def _build_ass_from_segments(
    segments: list[tuple[float, float, str]],
    target_w: int,
    target_h: int,
) -> str:
    font_size = 76 if target_w >= 2000 else 56
    margin_v = 480 if target_w >= 2000 else 260
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {target_w}
PlayResY: {target_h}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Hormozi,Arial,{font_size},&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for start, end, text in segments:
        clean = text.replace("\n", " ").replace("{", "").replace("}", "").strip().upper()
        if not clean:
            continue
        lines.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Hormozi,,0,0,0,,{clean}"
        )
    return "\n".join(lines)


def _generate_caption_segments(
    ffmpeg_exe: str,
    source_path: Path,
    start_seconds: int,
    duration_seconds: int,
    provider: str | None,
    api_key: str | None,
    fallback_script: str | None,
) -> list[tuple[float, float, str]]:
    key = (api_key or "").strip()
    prov = (provider or os.getenv("AI_PROVIDER", "")).strip().lower()
    if key.startswith("gsk_"):
        prov = "groq"
    elif key.startswith("sk-"):
        prov = "openai"

    if not key:
        if os.getenv("GROQ_API_KEY", "").strip():
            prov, key = "groq", os.getenv("GROQ_API_KEY", "").strip()
        elif os.getenv("OPENAI_API_KEY", "").strip():
            prov, key = "openai", os.getenv("OPENAI_API_KEY", "").strip()

    if prov in ("groq", "openai") and key:
        try:
            with tempfile.TemporaryDirectory() as audio_tmp:
                audio_file = Path(audio_tmp) / "seg.mp3"
                subprocess.run(
                    [
                        ffmpeg_exe,
                        "-y",
                        "-ss",
                        str(start_seconds),
                        "-i",
                        str(source_path),
                        "-t",
                        str(duration_seconds),
                        "-vn",
                        "-acodec",
                        "libmp3lame",
                        "-b:a",
                        "64k",
                        str(audio_file),
                    ],
                    capture_output=True,
                    timeout=60,
                )
                if audio_file.exists() and audio_file.stat().st_size > 500:
                    from openai import OpenAI

                    client = (
                        OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1")
                        if prov == "groq"
                        else OpenAI(api_key=key)
                    )
                    model = "whisper-large-v3-turbo" if prov == "groq" else "whisper-1"
                    with audio_file.open("rb") as f:
                        resp = client.audio.transcriptions.create(
                            file=f,
                            model=model,
                            response_format="verbose_json",
                        )
                    segs = getattr(resp, "segments", None) or []
                    out: list[tuple[float, float, str]] = []
                    for s in segs:
                        st = float(getattr(s, "start", 0.0) if not isinstance(s, dict) else s.get("start", 0.0))
                        en = float(getattr(s, "end", st + 2.0) if not isinstance(s, dict) else s.get("end", st + 2.0))
                        tx = str(getattr(s, "text", "") if not isinstance(s, dict) else s.get("text", "")).strip()
                        if tx:
                            # Split long segments into punchy 4-word caption chunks
                            words = tx.split()
                            if len(words) <= 5:
                                out.append((st, max(st + 0.5, en), tx))
                            else:
                                chunk_cnt = (len(words) + 3) // 4
                                step = max(0.5, (en - st) / chunk_cnt)
                                for i in range(chunk_cnt):
                                    part = " ".join(words[i * 4 : (i + 1) * 4])
                                    out.append((st + i * step, st + (i + 1) * step, part))
                    if out:
                        return out
        except Exception:
            pass

    # Fallback: split fallback_script into timed 4-word chunks
    text = (fallback_script or "").strip()
    if not text:
        return []
    words = text.replace("\n", " ").split()
    chunks = [" ".join(words[i : i + 4]) for i in range(0, min(len(words), 48), 4)]
    if not chunks:
        return []
    step = max(1.0, duration_seconds / len(chunks))
    return [(i * step, min(duration_seconds, (i + 1) * step), ch) for i, ch in enumerate(chunks)]


def cut_vertical_reel(
    source_path: Path,
    start_seconds: int,
    duration_seconds: int = 30,
    quality: str = "hd_plus",
    framing: str = "crop",
    speed: float = 1.0,
    mute_audio: bool = False,
    auto_captions: bool = False,
    provider: str | None = None,
    api_key: str | None = None,
    fallback_script: str | None = None,
) -> dict[str, str]:
    """Cut a segment from source_path and convert it into a 9:16 vertical MP4 with HD++, captions & editing options."""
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

    with tempfile.TemporaryDirectory() as work_tmp:
        ass_chain = ""
        if auto_captions:
            cap_segs = _generate_caption_segments(
                ffmpeg_exe=ffmpeg_exe,
                source_path=source_path.resolve(),
                start_seconds=safe_start,
                duration_seconds=safe_duration,
                provider=provider,
                api_key=api_key,
                fallback_script=fallback_script,
            )
            if cap_segs:
                ass_path = Path(work_tmp) / "captions.ass"
                ass_path.write_text(
                    _build_ass_from_segments(cap_segs, target_w, target_h),
                    encoding="utf-8",
                )
                ass_chain = ",ass=captions.ass"

        cmd: list[str] = [
            ffmpeg_exe,
            "-y",
            "-ss",
            str(safe_start),
            "-i",
            str(source_path.resolve()),
            "-t",
            str(safe_duration),
        ]

        if framing == "blur":
            filter_complex = (
                f"[0:v]scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
                f"crop={target_w}:{target_h},boxblur=25:4,eq=brightness=-0.08[bg];"
                f"[0:v]scale={target_w}:-2:force_original_aspect_ratio=decrease{enhance_chain}[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2{pts_chain}{ass_chain}[v]"
            )
            cmd.extend(["-filter_complex", filter_complex, "-map", "[v]"])
            if not mute_audio:
                cmd.extend(["-map", "0:a?"])
        else:
            vf_filter = (
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
                f"crop={target_w}:{target_h}{enhance_chain}{pts_chain}{ass_chain}"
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
                str(output_path.resolve()),
            ]
        )

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180, cwd=work_tmp)
        if result.returncode != 0 or not output_path.exists():
            raise RuntimeError(f"FFmpeg failed: {result.stderr[-400:]}")

    return {"clip_id": clip_id, "filename": output_filename, "path": str(output_path)}
