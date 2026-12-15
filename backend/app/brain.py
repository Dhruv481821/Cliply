import json
import os
import re
from typing import Any

from pydantic import BaseModel, Field


class ViralClip(BaseModel):
    title: str
    start_time: str
    end_time: str
    start_seconds: int = 0
    virality_score: int = 88
    hook: str
    why_viral: str
    script: str


class LinkedInPost(BaseModel):
    format: str
    title: str
    virality_score: int = 86
    content: str
    hashtags: list[str] = Field(default_factory=list)


class XThread(BaseModel):
    hook_tweet: str = ""
    tweets: list[str] = Field(default_factory=list)


class RepurposePack(BaseModel):
    summary: str = "Video insights repurposed into multi-platform content."
    voice_profile: str = "Creator Voice"
    viral_clips: list[ViralClip] = Field(default_factory=list)
    linkedin_posts: list[LinkedInPost] = Field(default_factory=list)
    x_thread: XThread = Field(default_factory=XThread)


TONE_PRESETS: dict[str, str] = {
    "Hinglish Punchy": (
        "Write in conversational, high-energy Hinglish (Hindi + English mix in Latin script) "
        "like top Indian tech/business creators. Short sentences, strong hooks, relatable examples, zero fluff."
    ),
    "Storytelling": (
        "Write with narrative tension, vivid real-world moments, short punchy lines, and an insightful takeaway at the end."
    ),
    "Professional": (
        "Write in clear, authoritative, executive English. Data-focused, practical frameworks, and crisp formatting."
    ),
    "Contrarian": (
        "Challenge common industry myths with bold, specific counter-arguments backed by insights from the transcript."
    ),
}

CLICHE_REPLACEMENTS: list[tuple[str, str]] = [
    (r"\bin today'?s fast-paced world,?\s*", ""),
    (r"\bgame-changer\b", "major shift"),
    (r"\bdelve into\b", "explore"),
    (r"\bdelve\b", "dig"),
    (r"\btestament to\b", "proof of"),
    (r"\bunleash\b", "unlock"),
    (r"\bmoreover,?\s*", ""),
]


def polish_text(text: str) -> str:
    """Remove common robotic AI clichés while preserving line breaks and formatting."""
    cleaned = text
    for pattern, replacement in CLICHE_REPLACEMENTS:
        cleaned = re.sub(pattern, replacement, cleaned, flags=re.IGNORECASE)
    return re.sub(r" {2,}", " ", cleaned).strip()


def _format_mmss(total_seconds: int) -> str:
    s = max(0, int(total_seconds))
    hrs, rem = divmod(s, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def polish_pack(pack: RepurposePack, target_duration: int = 30) -> RepurposePack:
    """Apply the polish filter and enforce target clip duration across generated fields."""
    pack.summary = polish_text(pack.summary)
    pack.voice_profile = polish_text(pack.voice_profile)
    safe_dur = max(10, min(int(target_duration), 90))
    for clip in pack.viral_clips:
        clip.hook = polish_text(clip.hook)
        clip.why_viral = polish_text(clip.why_viral)
        clip.script = polish_text(clip.script)
        clip.start_seconds = max(0, int(clip.start_seconds))
        clip.start_time = _format_mmss(clip.start_seconds)
        clip.end_time = _format_mmss(clip.start_seconds + safe_dur)
    for post in pack.linkedin_posts:
        post.content = polish_text(post.content)
    pack.x_thread.hook_tweet = polish_text(pack.x_thread.hook_tweet)
    pack.x_thread.tweets = [polish_text(t) for t in pack.x_thread.tweets]
    return pack


def _resolve_provider_and_key(
    requested_provider: str | None,
    requested_api_key: str | None,
) -> tuple[str, str | None]:
    provider = (requested_provider or os.getenv("AI_PROVIDER", "gemini")).strip().lower()
    if requested_api_key and requested_api_key.strip():
        clean_key = requested_api_key.strip()
        if clean_key.startswith("gsk_"):
            provider = "groq"
        elif clean_key.startswith("AIza"):
            provider = "gemini"
        elif clean_key.startswith("sk-"):
            provider = "openai"
        return provider, clean_key

    env_map = {
        "gemini": os.getenv("GEMINI_API_KEY", "").strip(),
        "openai": os.getenv("OPENAI_API_KEY", "").strip(),
        "groq": os.getenv("GROQ_API_KEY", "").strip(),
    }
    key = env_map.get(provider) or ""
    if key:
        return provider, key

    # Fallback: check if any other provider key is set in .env
    for fallback_provider, fallback_key in env_map.items():
        if fallback_key:
            return fallback_provider, fallback_key

    return provider, None


def _build_voice_instruction(
    tone_preset: str,
    brand_voice_samples: str | None,
    call_llm_fn: Any,
) -> str:
    preset_guide = TONE_PRESETS.get(tone_preset, TONE_PRESETS["Storytelling"])
    samples = (brand_voice_samples or "").strip()
    if not samples:
        return preset_guide

    voice_prompt = (
        "Analyze the creator's writing style from these sample posts. "
        "Describe their exact sentence length, vocabulary, hook style, emoji usage, and tone in 3 concise bullet points.\n\n"
        f"SAMPLES:\n{samples[:3000]}"
    )
    analyzed_style = call_llm_fn(voice_prompt, expect_json=False)
    return f"{preset_guide}\n\nCREATOR BRAND VOICE:\n{analyzed_style}"


def _split_transcript_chunks(transcript_text: str, max_chars: int = 10000) -> list[str]:
    """Split long transcripts into ~15-minute chunks along line boundaries."""
    text = transcript_text.strip()
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    current_lines: list[str] = []
    current_len = 0

    for line in text.splitlines():
        line_len = len(line) + 1
        if current_lines and current_len + line_len > max_chars:
            chunks.append("\n".join(current_lines))
            current_lines = [line]
            current_len = line_len
        else:
            current_lines.append(line)
            current_len += line_len

    if current_lines:
        chunks.append("\n".join(current_lines))
    return chunks


def _build_chunk_prompt(
    chunk_text: str,
    chunk_idx: int,
    total_chunks: int,
    voice_instruction: str,
    target_duration: int = 30,
) -> str:
    return f"""You are an elite Content Strategist analyzing Part {chunk_idx}/{total_chunks} of a long video transcript.
Voice style: {voice_instruction}

Extract the best takeaways and top 1-2 viral clip moments (~{target_duration} seconds each) from THIS part only.
Return ONLY valid JSON:
{{
  "chunk_summary": "2-sentence summary of key insights in this segment.",
  "viral_clips": [
    {{
      "title": "Short catchy clip title",
      "start_time": "MM:SS",
      "end_time": "MM:SS",
      "start_seconds": 120,
      "virality_score": 92,
      "hook": "Scroll-stopping first 3-second spoken hook",
      "why_viral": "1 sentence explaining why viewers will watch till the end",
      "script": "Concise 45-60s Reels/Shorts script under 60 words"
    }}
  ]
}}

TRANSCRIPT PART {chunk_idx}/{total_chunks}:
{chunk_text}
"""


def _build_generation_prompt(
    transcript_text: str,
    voice_instruction: str,
    target_duration: int = 30,
) -> str:
    clipped_transcript = transcript_text[:28000]
    return f"""You are an elite Content Strategist & Viral Scriptwriter.
Transform the video transcript below into a high-converting content pack matching this voice instruction:
{voice_instruction}

Return ONLY valid JSON matching this exact schema:
{{
  "summary": "2-sentence crisp summary of the video's core insight.",
  "voice_profile": "1-sentence description of the tone applied.",
  "viral_clips": [
    {{
      "title": "Short catchy clip title",
      "start_time": "MM:SS",
      "end_time": "MM:SS",
      "start_seconds": 120,
      "virality_score": 92,
      "hook": "Scroll-stopping first 3-second spoken hook",
      "why_viral": "1 sentence explaining why viewers will watch till the end",
      "script": "60-second ready-to-record Reels/Shorts script based on this segment"
    }}
  ],
  "linkedin_posts": [
    {{
      "format": "Storytelling | Listicle | Contrarian",
      "title": "Internal label for the post",
      "virality_score": 89,
      "content": "Full formatted LinkedIn post with short lines and strong hook",
      "hashtags": ["#tag1", "#tag2", "#tag3"]
    }}
  ],
  "x_thread": {{
    "hook_tweet": "Tweet 1: Bold hook under 260 chars",
    "tweets": ["Tweet 2...", "Tweet 3...", "Tweet 4...", "Tweet 5 (CTA)..."]
  }}
}}

Requirements:
- Generate 2 concise viral_clips using real timestamps from the transcript, each spanning ~{target_duration} seconds (keep each script under 75 words).
- Generate 2 concise linkedin_posts (one Storytelling, one Listicle).
- Generate 1 x_thread with 3 to 4 punchy tweets.
- Escape all newlines inside JSON strings as \\n and avoid unescaped double quotes.
- Avoid robotic clichés like "delve", "game-changer", or "in today's fast-paced world".

TRANSCRIPT:
{clipped_transcript}
"""


def _repair_truncated_json(text: str) -> str:
    """Close an unterminated string and balance open brackets if an LLM output was cut off."""
    in_string = False
    escaped = False
    stack: list[str] = []
    for ch in text:
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_string:
            escaped = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if not in_string:
            if ch in "{[":
                stack.append("}" if ch == "{" else "]")
            elif ch in "}]" and stack:
                stack.pop()

    repaired = text.rstrip().rstrip(",")
    if in_string:
        repaired += '"'
    repaired = re.sub(r",\s*$", "", repaired)
    while stack:
        repaired += stack.pop()
    return repaired


def _extract_json(raw: str) -> dict[str, Any]:
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    elif start != -1:
        text = text[start:]

    candidates = [
        text,
        re.sub(r",\s*([}\]])", r"\1", text),
        _repair_truncated_json(text),
    ]
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            try:
                return json.loads(candidate, strict=False)
            except json.JSONDecodeError:
                continue
    return json.loads(text)


def _demo_pack(transcript_text: str, tone_preset: str) -> RepurposePack:
    first_lines = [line.strip() for line in transcript_text.splitlines() if line.strip()][:3]
    snippet = " ".join(first_lines)[:180] or "AI automation and creator workflows."
    return RepurposePack(
        summary=(
            f"Demo Preview Mode (Add GEMINI_API_KEY / OPENAI_API_KEY for live AI). "
            f"Processed transcript starting with: \"{snippet}...\""
        ),
        voice_profile=f"{tone_preset} — High-retention hooks with short, scannable lines.",
        viral_clips=[
            ViralClip(
                title="The 80/20 Content Leverage Secret",
                start_time="00:15",
                end_time="01:05",
                start_seconds=15,
                virality_score=94,
                hook="Ek 30-minute video se poore mahine ka content kaise nikalein?",
                why_viral="Directly solves creator burnout with a fast, actionable workflow.",
                script=(
                    "Hook: Ek 30-minute video se poore mahine ka content kaise nikalein?\n\n"
                    "Body: Log galti karte hain ki har platform ke liye alag shoot karte hain. "
                    "Instead, ek deep-dive video banao, uske 3 sharpest moments cut karo, "
                    "aur unhi insights ko LinkedIn aur X par rewrite karo.\n\n"
                    "CTA: Save this workflow aur comment mein 'AI' likho agar template chahiye."
                ),
            ),
            ViralClip(
                title="Why Generic AI Posts Fail",
                start_time="01:30",
                end_time="02:20",
                start_seconds=90,
                virality_score=91,
                hook="ChatGPT se likhi posts par views kyun nahi aate?",
                why_viral="Contrarian take that calls out a relatable mistake.",
                script=(
                    "Hook: ChatGPT se likhi posts par views kyun nahi aate?\n\n"
                    "Body: Kyunki log bina apna tone aur real examples diye generic prompt daal dete hain. "
                    "Jab tak AI aapki voice copy nahi karega, audience scroll kar degi.\n\n"
                    "CTA: Follow for more creator systems."
                ),
            ),
            ViralClip(
                title="The 3-Second Hook Formula",
                start_time="02:45",
                end_time="03:35",
                start_seconds=165,
                virality_score=89,
                hook="Agar pehle 3 second boring hain, toh baaki video koi nahi dekhega.",
                why_viral="Clear tactical advice creators can apply immediately.",
                script=(
                    "Hook: Agar pehle 3 second boring hain, toh baaki video koi nahi dekhega.\n\n"
                    "Body: Hamesha bold claim, unexpected number, ya direct pain-point se start karo. "
                    "Intro aur 'Hi guys welcome back' skip karo.\n\n"
                    "CTA: Try this in your next Reel!"
                ),
            ),
        ],
        linkedin_posts=[
            LinkedInPost(
                format="Storytelling",
                title="How 1 Video Became 10 Pieces of Content",
                content=(
                    "Most creators don't have a talent problem.\n"
                    "They have a distribution problem.\n\n"
                    "You spend 5 hours recording one great video.\n"
                    "Post it once.\n"
                    "And move on to the next one.\n\n"
                    "Instead, treat every long-form video as a goldmine:\n"
                    "→ Pull 3 high-tension clips for Reels/Shorts\n"
                    "→ Turn the core lesson into a LinkedIn story\n"
                    "→ Break the framework into an X thread\n\n"
                    "Create once. Distribute everywhere."
                ),
                hashtags=["#CreatorEconomy", "#ContentStrategy", "#AIWorkflows"],
            ),
            LinkedInPost(
                format="Listicle",
                title="5 Steps to Repurpose Any Video Fast",
                content=(
                    "How to turn 1 YouTube video into a full week of content:\n\n"
                    "1. Extract the timestamped transcript\n"
                    "2. Identify 3 moments with strong opinions or numbers\n"
                    "3. Write a 3-second hook for each short clip\n"
                    "4. Match your brand voice (never sound robotic)\n"
                    "5. Schedule across LinkedIn, X, and Reels\n\n"
                    "Which platform drives your best leads right now?"
                ),
                hashtags=["#ContentMarketing", "#Productivity", "#BuildInPublic"],
            ),
            LinkedInPost(
                format="Contrarian",
                title="Stop Recording Daily",
                content=(
                    "Unpopular opinion: You don't need to record content every day.\n\n"
                    "Recording 1 focused 20-minute breakdown per week beats 7 rushed clips.\n\n"
                    "Depth builds trust.\n"
                    "Repurposing builds reach.\n\n"
                    "Combine both, and you never run out of ideas."
                ),
                hashtags=["#PersonalBranding", "#LinkedInGrowth", "#AI"],
            ),
        ],
        x_thread=XThread(
            hook_tweet="Most creators work 10x harder than they need to.\n\nHere is how to turn 1 long video into 10+ high-performing posts in minutes (Thread):",
            tweets=[
                "1/ Stop starting from a blank page every morning. Your best ideas are already inside your long-form videos and podcasts.",
                "2/ Step 1: Pull the timestamped transcript and scan for moments where you share a strong opinion, mistake, or framework.",
                "3/ Step 2: Cut those exact timestamps into 45-60s vertical clips with a bold 3-second hook.",
                "4/ Step 3: Rewrite the core takeaway in your own brand voice for LinkedIn and X. Never ship generic AI text.",
                "5/ Save this thread and test it on your last video today!",
            ],
        ),
    )


def generate_repurpose_pack(
    transcript_text: str,
    tone_preset: str = "Hinglish Punchy",
    brand_voice_samples: str | None = None,
    provider: str | None = None,
    api_key: str | None = None,
    target_duration: int = 30,
) -> tuple[RepurposePack, str, str]:
    """Run the multi-step AI Brain pipeline and return (pack, mode, active_provider)."""
    if (provider or "").strip().lower() == "demo":
        pack = polish_pack(_demo_pack(transcript_text, tone_preset), target_duration=target_duration)
        return pack, "demo", "demo"

    active_provider, resolved_key = _resolve_provider_and_key(provider, api_key)

    if not resolved_key:
        pack = polish_pack(_demo_pack(transcript_text, tone_preset), target_duration=target_duration)
        return pack, "demo", "demo"

    def call_llm(prompt: str, expect_json: bool = False) -> str:
        if active_provider == "gemini":
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=resolved_key)
            model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
            config = (
                types.GenerateContentConfig(response_mime_type="application/json")
                if expect_json
                else None
            )
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config,
            )
            return response.text or ""

        # OpenAI or Groq (OpenAI-compatible endpoint)
        from openai import OpenAI

        if active_provider == "groq":
            client = OpenAI(api_key=resolved_key, base_url="https://api.groq.com/openai/v1")
            model_name = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        else:
            client = OpenAI(api_key=resolved_key)
            model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

        kwargs: dict[str, Any] = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
        }
        if active_provider == "groq":
            kwargs["max_tokens"] = 1400
        if expect_json:
            kwargs["response_format"] = {"type": "json_object"}

        def _msg_text(comp: Any) -> str:
            msg = comp.choices[0].message
            txt = (msg.content or "").strip()
            if not txt:
                txt = (getattr(msg, "reasoning_content", None) or "").strip()
            return txt

        def _try_groq_models() -> str:
            all_models = [
                m.id
                for m in client.models.list().data
                if not any(skip in m.id.lower() for skip in ("whisper", "guard", "tts", "safeguard"))
            ]
            priority_keys = ("llama-3.1-8b", "llama-3.3", "gpt-oss", "llama", "mixtral", "qwen")
            ordered: list[str] = []
            for key in priority_keys:
                for m in all_models:
                    if key in m.lower() and m not in ordered:
                        ordered.append(m)
            for m in all_models:
                if m not in ordered:
                    ordered.append(m)

            last_err: Exception | None = None
            for candidate in ordered[:5]:
                kwargs["model"] = candidate
                kwargs["max_tokens"] = 950 if "qwen" in candidate.lower() else 1400
                try:
                    comp = client.chat.completions.create(**kwargs)
                    txt = _msg_text(comp)
                    if txt:
                        return txt
                except Exception as inner_exc:
                    last_err = inner_exc
                    if "json" in str(inner_exc).lower() and "response_format" in kwargs:
                        kwargs.pop("response_format", None)
                        try:
                            comp = client.chat.completions.create(**kwargs)
                            txt = _msg_text(comp)
                            if txt:
                                return txt
                        except Exception as inner_exc2:
                            last_err = inner_exc2
                    continue
            if last_err:
                raise last_err
            raise RuntimeError("No working Groq models returned a valid response.")

        try:
            completion = client.chat.completions.create(**kwargs)
            txt = _msg_text(completion)
            if txt:
                return txt
            if active_provider == "groq":
                return _try_groq_models()
            raise RuntimeError("AI model returned an empty response.")
        except Exception as exc:
            err_str = str(exc)
            if active_provider == "groq" and any(
                code in err_str.lower()
                for code in ("404", "does not exist", "429", "max_tokens", "otpm", "json", "too large", "empty")
            ):
                return _try_groq_models()
            if "json" in err_str.lower() and "response_format" in kwargs:
                kwargs.pop("response_format", None)
                completion = client.chat.completions.create(**kwargs)
                return _msg_text(completion)
            raise

    try:
        voice_instruction = _build_voice_instruction(tone_preset, brand_voice_samples, call_llm)
        chunks = _split_transcript_chunks(transcript_text, max_chars=10000)

        if len(chunks) == 1:
            generation_prompt = _build_generation_prompt(
                chunks[0], voice_instruction, target_duration=target_duration
            )
            raw_json = call_llm(generation_prompt, expect_json=True)
            parsed = _extract_json(raw_json)
            pack = RepurposePack.model_validate(parsed)
        else:
            # Map phase: extract viral clips & summaries from each ~15-min chunk
            chunk_summaries: list[str] = []
            collected_clips: list[ViralClip] = []
            for idx, chunk in enumerate(chunks[:8], start=1):
                chunk_prompt = _build_chunk_prompt(
                    chunk, idx, min(len(chunks), 8), voice_instruction, target_duration=target_duration
                )
                try:
                    c_raw = call_llm(chunk_prompt, expect_json=True)
                    c_parsed = _extract_json(c_raw)
                    if c_parsed.get("chunk_summary"):
                        chunk_summaries.append(f"Part {idx}: {c_parsed['chunk_summary']}")
                    for clip_data in c_parsed.get("viral_clips", [])[:2]:
                        collected_clips.append(ViralClip.model_validate(clip_data))
                except Exception:
                    continue

            combined_summary_input = "\n".join(chunk_summaries) or transcript_text[:6000]
            reduce_prompt = f"""Synthesize these {len(chunks)} video part summaries into a cohesive master pack in this voice:
{voice_instruction}

Return ONLY valid JSON:
{{
  "summary": "2-3 sentence crisp summary of the entire video.",
  "voice_profile": "1-sentence description of the tone applied.",
  "linkedin_posts": [
    {{"format": "Storytelling", "title": "Post 1", "content": "...", "hashtags": ["#AI", "#Creator"]}},
    {{"format": "Listicle", "title": "Post 2", "content": "...", "hashtags": ["#Growth", "#Tech"]}}
  ],
  "x_thread": {{
    "hook_tweet": "Bold hook under 240 chars",
    "tweets": ["Tweet 2...", "Tweet 3...", "Tweet 4..."]
  }}
}}

PART SUMMARIES:
{combined_summary_input}
"""
            r_raw = call_llm(reduce_prompt, expect_json=True)
            r_parsed = _extract_json(r_raw)
            pack = RepurposePack.model_validate(r_parsed)
            if collected_clips:
                pack.viral_clips = collected_clips[:4]

        # If a low-token model omitted linkedin_posts or x_thread, fetch them in a focused call
        if not pack.linkedin_posts or not pack.x_thread.hook_tweet:
            followup_prompt = f"""Based on this video summary and transcript excerpt, generate ONLY valid JSON with "linkedin_posts" and "x_thread" in this voice:
{voice_instruction}

Return ONLY JSON:
{{
  "linkedin_posts": [
    {{"format": "Storytelling", "title": "Post 1", "content": "...", "hashtags": ["#AI", "#Creator"]}},
    {{"format": "Listicle", "title": "Post 2", "content": "...", "hashtags": ["#Growth", "#Tech"]}}
  ],
  "x_thread": {{
    "hook_tweet": "Bold hook under 240 chars",
    "tweets": ["Tweet 2...", "Tweet 3...", "Tweet 4..."]
  }}
}}

SUMMARY: {pack.summary}
TRANSCRIPT EXCERPT:
{transcript_text[:6000]}
"""
            try:
                followup_raw = call_llm(followup_prompt, expect_json=True)
                followup_parsed = _extract_json(followup_raw)
                if not pack.linkedin_posts and followup_parsed.get("linkedin_posts"):
                    pack.linkedin_posts = [
                        LinkedInPost.model_validate(p) for p in followup_parsed["linkedin_posts"]
                    ]
                if not pack.x_thread.hook_tweet and followup_parsed.get("x_thread"):
                    pack.x_thread = XThread.model_validate(followup_parsed["x_thread"])
            except Exception:
                pass

        pack = polish_pack(pack, target_duration=target_duration)
        return pack, "live", active_provider
    except Exception as exc:
        if active_provider == "gemini" and not (api_key and api_key.strip()) and "429" in str(exc):
            pack = polish_pack(_demo_pack(transcript_text, tone_preset), target_duration=target_duration)
            return pack, "demo", "demo"
        raise


REWRITE_INSTRUCTIONS: dict[str, str] = {
    "shorter": "Make this much tighter, punchier, and 40% shorter while keeping the core hook and impact.",
    "hinglish": "Rewrite this in high-energy, conversational Hinglish (Hindi + English in Latin script) like top Indian creators.",
    "stronger_hook": "Keep the body similar, but rewrite the opening 1-2 lines into a scroll-stopping, curiosity-driven viral hook.",
}


def rewrite_content(
    text: str,
    instruction: str = "shorter",
    provider: str | None = None,
    api_key: str | None = None,
) -> str:
    """Rewrite a single post, script, or tweet according to a quick editing instruction."""
    if (provider or "").strip().lower() == "demo":
        if instruction == "shorter":
            return polish_text(text[:180].rstrip() + "...")
        if instruction == "hinglish":
            return polish_text(f"Sunno ek secret: {text}")
        return polish_text(f"Wait — most creators miss this:\n\n{text}")

    active_provider, resolved_key = _resolve_provider_and_key(provider, api_key)
    if not resolved_key:
        return polish_text(text)

    guide = REWRITE_INSTRUCTIONS.get(instruction, REWRITE_INSTRUCTIONS["shorter"])
    prompt = (
        f"You are an expert social media editor. {guide}\n"
        "Return ONLY the rewritten text (no quotes, no preamble, no explanation).\n\n"
        f"ORIGINAL:\n{text[:4000]}"
    )

    if active_provider == "gemini":
        from google import genai

        client = genai.Client(api_key=resolved_key)
        model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        resp = client.models.generate_content(model=model_name, contents=prompt)
        return polish_text(resp.text or text)

    from openai import OpenAI

    if active_provider == "groq":
        client = OpenAI(api_key=resolved_key, base_url="https://api.groq.com/openai/v1")
        model_name = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
    else:
        client = OpenAI(api_key=resolved_key)
        model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    try:
        comp = client.chat.completions.create(
            model=model_name,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=600,
        )
        return polish_text((comp.choices[0].message.content or "").strip() or text)
    except Exception:
        if active_provider == "groq":
            all_models = [
                m.id
                for m in client.models.list().data
                if not any(s in m.id.lower() for s in ("whisper", "guard", "tts", "safeguard"))
            ]
            for candidate in all_models[:3]:
                try:
                    comp = client.chat.completions.create(
                        model=candidate,
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.7,
                        max_tokens=600,
                    )
                    out = (comp.choices[0].message.content or "").strip()
                    if out:
                        return polish_text(out)
                except Exception:
                    continue
        raise
