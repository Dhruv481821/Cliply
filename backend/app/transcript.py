import re
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests
from youtube_transcript_api import YouTubeTranscriptApi


def extract_video_id(url: str) -> str | None:
    """Extract the 11-character YouTube video ID from common YouTube URL formats."""
    url = url.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url):
        return url

    parsed = urlparse(url)
    host = parsed.netloc.lower()

    if "youtu.be" in host:
        candidate = parsed.path.lstrip("/").split("/")[0]
        return candidate if re.fullmatch(r"[A-Za-z0-9_-]{11}", candidate) else None

    if "youtube.com" in host or "youtube-nocookie.com" in host:
        if parsed.path == "/watch":
            vid = parse_qs(parsed.query).get("v", [None])[0]
            return vid if vid and re.fullmatch(r"[A-Za-z0-9_-]{11}", vid) else None
        for prefix in ("/shorts/", "/embed/", "/live/", "/v/"):
            if parsed.path.startswith(prefix):
                candidate = parsed.path[len(prefix) :].split("/")[0]
                return candidate if re.fullmatch(r"[A-Za-z0-9_-]{11}", candidate) else None

    return None


def format_timestamp(seconds: float) -> str:
    """Format seconds into MM:SS or HH:MM:SS."""
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _fetch_via_transcript_api(video_id: str) -> list[dict[str, Any]]:
    if hasattr(YouTubeTranscriptApi, "get_transcript"):
        return YouTubeTranscriptApi.get_transcript(video_id, languages=["en", "hi", "en-IN"])
    api = YouTubeTranscriptApi()
    fetched = api.fetch(video_id, languages=["en", "hi", "en-IN"])
    return [{"text": s.text, "start": s.start, "duration": s.duration} for s in fetched]


def _fetch_via_yt_dlp(video_id: str) -> list[dict[str, Any]]:
    import yt_dlp

    ydl_opts = {
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "quiet": True,
        "no_warnings": True,
    }
    url = f"https://www.youtube.com/watch?v={video_id}"
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    subtitles = info.get("subtitles") or {}
    auto_captions = info.get("automatic_captions") or {}

    track_list = None
    for lang in ("en", "en-IN", "en-US", "hi"):
        track_list = subtitles.get(lang) or auto_captions.get(lang)
        if track_list:
            break
    if not track_list:
        for source in (subtitles, auto_captions):
            if source:
                track_list = next(iter(source.values()))
                break
    if not track_list:
        raise ValueError("No subtitles or auto-captions available for this video.")

    json3_url = next((t["url"] for t in track_list if t.get("ext") == "json3" and t.get("url")), None)
    if not json3_url:
        raise ValueError("Could not find json3 subtitle track.")

    resp = requests.get(json3_url, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    segments: list[dict[str, Any]] = []
    for event in data.get("events", []):
        segs = event.get("segs")
        if not segs:
            continue
        text = "".join(s.get("utf8", "") for s in segs).replace("\n", " ").strip()
        if not text:
            continue
        start_ms = float(event.get("tStartMs", 0))
        dur_ms = float(event.get("dDurationMs", 0))
        segments.append({"text": text, "start": start_ms / 1000.0, "duration": dur_ms / 1000.0})
    return segments


def _fetch_via_whisper(video_id: str, provider: str | None, api_key: str | None) -> list[dict[str, Any]]:
    import os
    import tempfile
    import yt_dlp
    from app.clipper import get_ffmpeg_path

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

    if prov not in ("groq", "openai") or not key:
        raise ValueError("No subtitles or auto-captions available for this video.")

    ffmpeg_exe = get_ffmpeg_path()
    with tempfile.TemporaryDirectory() as tmpdir:
        out_tmpl = f"{tmpdir}/audio.%(ext)s"
        ydl_opts = {
            "format": "worstaudio/bestaudio",
            "outtmpl": out_tmpl,
            "ffmpeg_location": ffmpeg_exe,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "64",
                }
            ],
            "quiet": True,
            "no_warnings": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([f"https://www.youtube.com/watch?v={video_id}"])

        audio_files = list(Path(tmpdir).glob("audio.*")) if "Path" in globals() else []
        if not audio_files:
            from pathlib import Path as _P
            audio_files = list(_P(tmpdir).glob("audio.*"))
        if not audio_files:
            raise ValueError("Could not extract audio for Whisper transcription.")

        from openai import OpenAI
        client = (
            OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1")
            if prov == "groq"
            else OpenAI(api_key=key)
        )
        model = "whisper-large-v3-turbo" if prov == "groq" else "whisper-1"
        with audio_files[0].open("rb") as f:
            resp = client.audio.transcriptions.create(
                file=f,
                model=model,
                response_format="verbose_json",
            )
        segs = getattr(resp, "segments", None) or []
        if segs:
            return [
                {
                    "text": getattr(s, "text", "") if not isinstance(s, dict) else s.get("text", ""),
                    "start": getattr(s, "start", 0.0) if not isinstance(s, dict) else s.get("start", 0.0),
                    "duration": 0.0,
                }
                for s in segs
            ]
        text = getattr(resp, "text", "") or ""
        return [{"text": text, "start": 0.0, "duration": 0.0}] if text.strip() else []


def _fetch_via_supadata(video_id: str) -> list[dict[str, Any]]:
    import os
    import time

    supadata_key = os.getenv("SUPADATA_API_KEY", "").strip()
    if not supadata_key:
        raise ValueError("SUPADATA_API_KEY not configured")

    headers = {"x-api-key": supadata_key}
    resp = requests.get(
        "https://api.supadata.ai/v1/youtube/transcript",
        params={"videoId": video_id, "text": "false"},
        headers=headers,
        timeout=45,
    )
    resp.raise_for_status()
    data = resp.json()

    # Long videos (2hr+ podcasts) return HTTP 202 with a jobId for async processing
    if resp.status_code == 202 or (isinstance(data, dict) and data.get("jobId") and not data.get("content")):
        job_id = data["jobId"]
        poll_url = f"https://api.supadata.ai/v1/transcript/{job_id}"
        for _ in range(25):
            time.sleep(3)
            poll_resp = requests.get(poll_url, headers=headers, timeout=30)
            if poll_resp.status_code == 404:
                poll_url = f"https://api.supadata.ai/v1/youtube/transcript/{job_id}"
                poll_resp = requests.get(poll_url, headers=headers, timeout=30)
            poll_resp.raise_for_status()
            poll_data = poll_resp.json()
            status = str(poll_data.get("status", "")).lower()
            if status == "completed" or poll_data.get("content"):
                data = poll_data
                break
            if status == "failed":
                raise ValueError(f"Supadata job failed: {poll_data.get('error', 'unknown error')}")

    content = data.get("content") or []
    segments: list[dict[str, Any]] = []
    for item in content:
        text = str(item.get("text", "")).replace("\n", " ").strip()
        if not text:
            continue
        offset_ms = float(item.get("offset", 0.0))
        dur_ms = float(item.get("duration", 0.0))
        segments.append({"text": text, "start": offset_ms / 1000.0, "duration": dur_ms / 1000.0})
    if not segments:
        raise ValueError("Supadata returned empty transcript.")
    return segments


def fetch_youtube_transcript(
    youtube_url: str,
    provider: str | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    """Fetch and format transcript segments with timestamps for a YouTube video."""
    video_id = extract_video_id(youtube_url)
    if not video_id:
        raise ValueError("Invalid YouTube URL. Please provide a valid watch, shorts, or youtu.be link.")

    raw_segments: list[dict[str, Any]] | None = None
    last_err: Exception | None = None

    for fetcher in (
        lambda: _fetch_via_supadata(video_id),
        lambda: _fetch_via_transcript_api(video_id),
        lambda: _fetch_via_yt_dlp(video_id),
        lambda: _fetch_via_whisper(video_id, provider, api_key),
    ):
        try:
            raw_segments = fetcher()
            if raw_segments:
                break
        except Exception as exc:
            last_err = exc
            continue

    if not raw_segments:
        raise ValueError(
            f"YouTube blocked automated transcript fetch from cloud IP ({last_err}). "
            "Add free SUPADATA_API_KEY in Render (supadata.ai) for 100% cloud YouTube support, or paste transcript manually."
        )

    formatted_lines: list[str] = []
    segments: list[dict[str, Any]] = []
    max_end = 0.0

    for seg in raw_segments:
        text = str(seg.get("text", "")).replace("\n", " ").strip()
        if not text:
            continue
        start = float(seg.get("start", 0.0))
        duration = float(seg.get("duration", 0.0))
        max_end = max(max_end, start + duration)
        ts = format_timestamp(start)
        formatted_lines.append(f"[{ts}] {text}")
        segments.append({"start": int(start), "timestamp": ts, "text": text})

    if not formatted_lines:
        raise ValueError("No spoken transcript found for this video.")

    return {
        "video_id": video_id,
        "transcript_text": "\n".join(formatted_lines),
        "duration_seconds": int(max_end),
        "segments_count": len(segments),
    }
