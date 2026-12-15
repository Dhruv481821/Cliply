from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.auth import (
    _sb_config,
    admin_add_credits,
    deduct_credit,
    get_current_user,
    list_all_users,
    login_user,
    oauth_sync_user,
    require_admin,
    require_head_admin,
    set_user_role,
    signup_user,
    upgrade_user_plan,
)
from app.brain import TONE_PRESETS, generate_repurpose_pack, rewrite_content
from app.clipper import (
    CLIPS_DIR,
    UPLOADS_DIR,
    cut_vertical_reel,
    ensure_media_dirs,
    fetch_youtube_source,
)
from app.storage import delete_pack, list_packs, save_pack
from app.transcript import extract_video_id, fetch_youtube_transcript

load_dotenv()

app = FastAPI(title="Cliply - Content Repurposing SaaS", version="0.3.0")

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,https://cliply-indol-sigma.vercel.app",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SignupRequest(BaseModel):
    name: str = "Creator"
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class GenerateRequest(BaseModel):
    youtube_url: str | None = None
    raw_transcript: str | None = None
    tone_preset: str = "Hinglish Punchy"
    brand_voice_samples: str | None = None
    provider: str | None = None
    api_key: str | None = None
    target_duration: int = 30


class CutClipRequest(BaseModel):
    video_file_id: str | None = None
    youtube_url: str | None = None
    start_seconds: int = 0
    duration_seconds: int = 30
    quality: str = "hd_plus"
    framing: str = "crop"
    speed: float = 1.0
    mute_audio: bool = False
    auto_captions: bool = False
    provider: str | None = None
    api_key: str | None = None
    fallback_script: str | None = None


class RewriteRequest(BaseModel):
    text: str
    instruction: str = "shorter"
    provider: str | None = None
    api_key: str | None = None


@app.get("/health")
def health() -> dict:
    has_env_key = any(
        bool(os.getenv(k, "").strip())
        for k in ("GEMINI_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY")
    )
    return {
        "status": "ok",
        "database": "supabase" if _sb_config() else "sqlite",
        "has_env_key": has_env_key,
        "default_provider": os.getenv("AI_PROVIDER", "gemini"),
        "tone_presets": list(TONE_PRESETS.keys()),
    }


# ── Target 1: Auth & Credits ──────────────────────────────────────────────────

@app.post("/api/auth/signup")
def api_signup(req: SignupRequest) -> dict:
    return signup_user(req.name, req.email, req.password)


@app.post("/api/auth/login")
def api_login(req: LoginRequest) -> dict:
    return login_user(req.email, req.password)


@app.get("/api/auth/me")
def api_me(user: dict = Depends(get_current_user)) -> dict:
    return {"user": user}


class OAuthSyncRequest(BaseModel):
    name: str = "Creator"
    email: str


class SetRoleRequest(BaseModel):
    user_id: int
    role: str


class AddCreditsRequest(BaseModel):
    user_id: int
    credits: int


class TestAIRequest(BaseModel):
    provider: str | None = None
    api_key: str | None = None


@app.post("/api/auth/oauth-sync")
def api_oauth_sync(req: OAuthSyncRequest) -> dict:
    return oauth_sync_user(req.name, req.email)


@app.get("/api/admin/users")
def api_admin_users(admin: dict = Depends(require_admin)) -> dict:
    return {"users": list_all_users(), "total_packs": len(list_packs())}


@app.post("/api/admin/set-role")
def api_admin_set_role(
    req: SetRoleRequest,
    head_admin: dict = Depends(require_head_admin),
) -> dict:
    updated = set_user_role(head_admin["id"], req.user_id, req.role)
    return {"user": updated}


@app.post("/api/admin/add-credits")
def api_admin_add_credits(
    req: AddCreditsRequest,
    admin: dict = Depends(require_admin),
) -> dict:
    updated = admin_add_credits(req.user_id, req.credits)
    return {"user": updated}


@app.post("/api/ai/rewrite")
def api_rewrite(
    req: RewriteRequest,
    user: dict = Depends(get_current_user),
) -> dict:
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Text cannot be empty.")
    try:
        rewritten = rewrite_content(
            text=req.text,
            instruction=req.instruction,
            provider=req.provider,
            api_key=req.api_key,
        )
        return {"rewritten_text": rewritten}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Rewrite failed: {exc}") from exc


@app.post("/api/ai/test")
def api_test_ai(req: TestAIRequest) -> dict:
    from app.brain import generate_repurpose_pack

    pack, mode, active_provider = generate_repurpose_pack(
        transcript_text="[00:05] Quick connection test for AI provider.",
        tone_preset="Professional",
        provider=req.provider,
        api_key=req.api_key,
    )
    return {"ok": True, "mode": mode, "provider": active_provider, "summary": pack.summary}


@app.post("/api/auth/upgrade")
def api_upgrade(user: dict = Depends(get_current_user)) -> dict:
    updated = upgrade_user_plan(user["id"], plan="creator", bonus_credits=25)
    return {"user": updated}


# ── Core AI Repurposing ───────────────────────────────────────────────────────

@app.post("/api/generate")
def generate_pack(
    req: GenerateRequest,
    user: dict = Depends(get_current_user),
) -> dict:
    if user["credits"] <= 0:
        raise HTTPException(
            status_code=402,
            detail="0 credits remaining! Upgrade to Creator Plan to generate more packs.",
        )

    youtube_url = (req.youtube_url or "").strip()
    raw_transcript = (req.raw_transcript or "").strip()

    if not youtube_url and not raw_transcript:
        raise HTTPException(
            status_code=400,
            detail="Please provide either a YouTube URL or a raw transcript/script.",
        )

    video_id: str | None = None
    transcript_text = raw_transcript
    duration_seconds = 0

    if youtube_url:
        video_id = extract_video_id(youtube_url)
        if not video_id:
            raise HTTPException(status_code=400, detail="Invalid YouTube URL.")
        if not transcript_text:
            try:
                transcript_data = fetch_youtube_transcript(
                    youtube_url,
                    provider=req.provider,
                    api_key=req.api_key,
                )
                transcript_text = transcript_data["transcript_text"]
                duration_seconds = transcript_data["duration_seconds"]
            except Exception as exc:
                err_msg = str(exc)
                if "IpBlocked" in err_msg or "not a bot" in err_msg or "RequestBlocked" in err_msg:
                    detail = (
                        "YouTube temporarily blocked automated transcript requests from this IP. "
                        "Switch to 'Paste Transcript / Script' tab (copy transcript from YouTube's 'Show transcript' button) and generate with Groq!"
                    )
                else:
                    detail = f"Could not fetch YouTube transcript ({err_msg}). Try 'Paste Transcript / Script' tab instead."
                raise HTTPException(status_code=422, detail=detail) from exc

    try:
        pack, mode, active_provider = generate_repurpose_pack(
            transcript_text=transcript_text,
            tone_preset=req.tone_preset,
            brand_voice_samples=req.brand_voice_samples,
            provider=req.provider,
            api_key=req.api_key,
            target_duration=req.target_duration,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"AI generation failed: {exc}") from exc

    remaining_credits = deduct_credit(user["id"])

    record = {
        "id": str(uuid4())[:8],
        "user_id": user["id"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "youtube_url": youtube_url or None,
        "video_id": video_id,
        "duration_seconds": duration_seconds,
        "tone_preset": req.tone_preset,
        "mode": mode,
        "provider": active_provider,
        "remaining_credits": remaining_credits,
        "pack": pack.model_dump(),
    }
    return save_pack(record)


@app.get("/api/packs")
def get_packs(user: dict = Depends(get_current_user)) -> list[dict]:
    return list_packs(user_id=user["id"])


@app.delete("/api/packs/{pack_id}")
def remove_pack(pack_id: str, user: dict = Depends(get_current_user)) -> dict:
    if not delete_pack(pack_id):
        raise HTTPException(status_code=404, detail="Pack not found.")
    return {"deleted": True, "id": pack_id}


# ── Target 3: Auto 9:16 Vertical Reel Video Clipper ───────────────────────────

@app.post("/api/clips/upload")
def upload_source_video(
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
) -> dict:
    ensure_media_dirs()
    ext = Path(file.filename or "video.mp4").suffix.lower()
    if ext not in {".mp4", ".mov", ".webm", ".mkv"}:
        raise HTTPException(status_code=400, detail="Unsupported format. Upload .mp4, .mov, .webm, or .mkv.")

    video_file_id = str(uuid4())[:10]
    dest = UPLOADS_DIR / f"{video_file_id}{ext}"
    with dest.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    return {"video_file_id": f"{video_file_id}{ext}", "original_name": file.filename}


@app.post("/api/clips/cut")
def cut_clip(
    req: CutClipRequest,
    user: dict = Depends(get_current_user),
) -> dict:
    source_path: Path | None = None

    if req.video_file_id:
        safe_name = Path(req.video_file_id).name
        candidate = UPLOADS_DIR / safe_name
        if not candidate.exists():
            raise HTTPException(status_code=404, detail="Uploaded source video not found. Please upload again.")
        source_path = candidate
    elif req.youtube_url:
        video_id = extract_video_id(req.youtube_url)
        if not video_id:
            raise HTTPException(status_code=400, detail="Invalid YouTube URL for video clipping.")
        try:
            source_path = fetch_youtube_source(req.youtube_url, video_id)
        except Exception as exc:
            err_msg = str(exc)
            if "not a bot" in err_msg or "Sign in" in err_msg or "player response" in err_msg:
                raise HTTPException(
                    status_code=422,
                    detail="YouTube blocked direct MP4 video download from Render's cloud IP. Use 'Upload Video for Auto 9:16 Clips' (.mp4/.mov) to cut HD++ 9:16 Reels!",
                ) from exc
            raise HTTPException(status_code=500, detail=f"YouTube video fetch failed: {err_msg}") from exc
    else:
        raise HTTPException(status_code=400, detail="Provide either a YouTube URL or an uploaded video file.")

    try:
        clip_info = cut_vertical_reel(
            source_path=source_path,
            start_seconds=req.start_seconds,
            duration_seconds=req.duration_seconds,
            quality=req.quality,
            framing=req.framing,
            speed=req.speed,
            mute_audio=req.mute_audio,
            auto_captions=req.auto_captions,
            provider=req.provider,
            api_key=req.api_key,
            fallback_script=req.fallback_script,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Video clipping failed: {exc}") from exc

    return {
        "clip_id": clip_info["clip_id"],
        "filename": clip_info["filename"],
        "url": f"/api/clips/file/{clip_info['filename']}",
    }


@app.get("/api/clips/file/{filename}")
def get_clip_file(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    clip_path = CLIPS_DIR / safe_name
    if not clip_path.exists():
        raise HTTPException(status_code=404, detail="Clip not found.")
    return FileResponse(path=clip_path, media_type="video/mp4", filename=safe_name)
