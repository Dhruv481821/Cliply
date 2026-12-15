"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { isSupabaseConfigured, supabase } from "@/lib/supabase";

interface ViralClip {
  title: string;
  start_time: string;
  end_time: string;
  start_seconds: number;
  virality_score?: number;
  hook: string;
  why_viral: string;
  script: string;
}

interface LinkedInPost {
  format: string;
  title: string;
  virality_score?: number;
  content: string;
  hashtags: string[];
}

interface XThread {
  hook_tweet: string;
  tweets: string[];
}

interface RepurposePack {
  summary: string;
  voice_profile: string;
  viral_clips: ViralClip[];
  linkedin_posts: LinkedInPost[];
  x_thread: XThread;
}

interface SavedPackRecord {
  id: string;
  created_at: string;
  youtube_url: string | null;
  video_id: string | null;
  duration_seconds: number;
  tone_preset: string;
  mode: string;
  provider: string;
  remaining_credits?: number;
  pack: RepurposePack;
}

interface UserProfile {
  id: number;
  name: string;
  email: string;
  credits: number;
  plan: string;
  role?: "user" | "admin" | "head_admin";
}

interface HealthResponse {
  status: string;
  has_env_key: boolean;
  default_provider: string;
  tone_presets: string[];
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TONE_OPTIONS = [
  "Hinglish Punchy",
  "Storytelling",
  "Professional",
  "Contrarian",
];

export default function Home() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "signup">("signup");
  const [authName, setAuthName] = useState("");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);
  const [authLoading, setAuthLoading] = useState(false);

  const [inputMode, setInputMode] = useState<"url" | "transcript">("url");
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [rawTranscript, setRawTranscript] = useState("");
  const [tonePreset, setTonePreset] = useState("Hinglish Punchy");
  const [brandVoiceSamples, setBrandVoiceSamples] = useState("");
  const [showVoiceBox, setShowVoiceBox] = useState(false);

  const [provider, setProvider] = useState("gemini");
  const [apiKey, setApiKey] = useState("");
  const [showSettings, setShowSettings] = useState(false);
  const [testAiStatus, setTestAiStatus] = useState<string | null>(null);
  const [testingAi, setTestingAi] = useState(false);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [currentRecord, setCurrentRecord] = useState<SavedPackRecord | null>(null);
  const [history, setHistory] = useState<SavedPackRecord[]>([]);
  const [showHistory, setShowHistory] = useState(false);

  const [activeTab, setActiveTab] = useState<"reels" | "linkedin" | "x">("reels");
  const [playerStart, setPlayerStart] = useState(0);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Target 3: 9:16 Video Clipper state
  const [uploadedVideoId, setUploadedVideoId] = useState<string | null>(null);
  const [uploadedVideoName, setUploadedVideoName] = useState<string | null>(null);
  const [uploadingVideo, setUploadingVideo] = useState(false);
  const [cuttingClipIdx, setCuttingClipIdx] = useState<number | null>(null);
  const [autoCuttingAll, setAutoCuttingAll] = useState(false);
  const [autoCutOnGenerate, setAutoCutOnGenerate] = useState(true);
  const [cutClipUrls, setCutClipUrls] = useState<Record<number, string>>({});
  const [clipQuality, setClipQuality] = useState<"hd_plus" | "standard" | "4k">("hd_plus");
  const [clipFraming, setClipFraming] = useState<"crop" | "blur">("crop");
  const [clipDuration, setClipDuration] = useState<number>(30);
  const [clipSpeed, setClipSpeed] = useState<number>(1.0);
  const [clipMute, setClipMute] = useState<boolean>(false);
  const [clipCaptions, setClipCaptions] = useState<boolean>(true);
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [rewritingKey, setRewritingKey] = useState<string | null>(null);

  function fetchUserPacks(jwtToken: string) {
    fetch(`${API_BASE}/api/packs`, {
      headers: { Authorization: `Bearer ${jwtToken}` },
    })
      .then((res) => (res.ok ? res.json() : []))
      .then((data: SavedPackRecord[]) => {
        if (Array.isArray(data)) {
          setHistory(data);
        }
      })
      .catch(() => {});
  }

  useEffect(() => {
    const savedProvider = window.localStorage.getItem("clipforge_provider");
    const savedKey = window.localStorage.getItem("clipforge_api_key");
    if (savedProvider) setProvider(savedProvider);
    if (savedKey) setApiKey(savedKey);

    const savedToken = window.localStorage.getItem("clipforge_token");
    if (savedToken) {
      setToken(savedToken);
      fetch(`${API_BASE}/api/auth/me`, {
        headers: { Authorization: `Bearer ${savedToken}` },
      })
        .then((res) => (res.ok ? res.json() : null))
        .then((data) => {
          if (data?.user) {
            setUser(data.user);
            fetchUserPacks(savedToken);
          } else {
            window.localStorage.removeItem("clipforge_token");
            setToken(null);
          }
        })
        .catch(() => {});
    }

    fetch(`${API_BASE}/health`)
      .then((res) => res.json())
      .then((data: HealthResponse) => {
        setHealth(data);
        if (!savedProvider) {
          if (!data.has_env_key) {
            setProvider("demo");
          } else if (data.default_provider) {
            setProvider(data.default_provider);
          }
        }
      })
      .catch(() => setHealth(null));

    if (supabase) {
      let oauthSyncInFlight = false;
      const syncOAuthSession = async (session: { user?: { email?: string; user_metadata?: Record<string, unknown> } } | null) => {
        const email = session?.user?.email;
        if (!email || oauthSyncInFlight || window.localStorage.getItem("clipforge_token")) return;
        oauthSyncInFlight = true;
        const name =
          (session?.user?.user_metadata?.full_name as string) ||
          (session?.user?.user_metadata?.name as string) ||
          email.split("@")[0];

        try {
          const syncRes = await fetch(`${API_BASE}/api/auth/oauth-sync`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name, email }),
          });
          const syncData = await syncRes.json();
          if (syncRes.ok && syncData.token) {
            window.localStorage.setItem("clipforge_token", syncData.token);
            setToken(syncData.token);
            setUser(syncData.user);
            setShowAuthModal(false);
            fetchUserPacks(syncData.token);
            if (window.location.search.includes("code=")) {
              window.history.replaceState({}, "", window.location.pathname);
            }
            return;
          }
          setError(syncData.detail || "Google login sync failed on backend.");
        } catch {
          // Backend unreachable (e.g. live Vercel without deployed backend) — keep Google session visible
          setUser((prev) =>
            prev || {
              id: 0,
              name,
              email,
              credits: 2,
              plan: "free",
              role: "user",
            }
          );
          setShowAuthModal(false);
          setError("Google login successful, par backend server offline/unreachable hai (localhost:8000 check karo).");
        }
      };

      supabase.auth.getSession().then(({ data }) => {
        if (data.session) {
          syncOAuthSession(data.session);
        }
      });

      const { data: sub } = supabase.auth.onAuthStateChange((event, session) => {
        if ((event === "SIGNED_IN" || event === "INITIAL_SESSION") && session) {
          syncOAuthSession(session);
        }
      });
      return () => sub.subscription.unsubscribe();
    }
  }, []);

  async function handleAuthSubmit(e: React.FormEvent) {
    e.preventDefault();
    setAuthError(null);
    setAuthLoading(true);
    try {
      const endpoint = authMode === "signup" ? "/api/auth/signup" : "/api/auth/login";
      const body =
        authMode === "signup"
          ? { name: authName, email: authEmail, password: authPassword }
          : { email: authEmail, password: authPassword };

      const res = await fetch(`${API_BASE}${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Authentication failed.");
      }
      window.localStorage.setItem("clipforge_token", data.token);
      setToken(data.token);
      setUser(data.user);
      setShowAuthModal(false);
      setAuthPassword("");
      fetchUserPacks(data.token);
    } catch (err: unknown) {
      setAuthError(err instanceof Error ? err.message : "Auth failed.");
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleGoogleAuth() {
    if (!supabase || !isSupabaseConfigured) {
      setAuthError(
        "Google Auth requires NEXT_PUBLIC_SUPABASE_URL & NEXT_PUBLIC_SUPABASE_ANON_KEY in frontend/.env.local."
      );
      return;
    }
    setAuthError(null);
    const { error: oauthErr } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: window.location.origin },
    });
    if (oauthErr) {
      setAuthError(oauthErr.message);
    }
  }

  async function handleTestAI() {
    setTestingAi(true);
    setTestAiStatus(null);
    try {
      const res = await fetch(`${API_BASE}/api/ai/test`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider, api_key: apiKey.trim() || null }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Connection failed.");
      setTestAiStatus(`Connected (${data.provider} • ${data.mode} mode)`);
    } catch (err: unknown) {
      setTestAiStatus(`Error: ${err instanceof Error ? err.message : "Failed"}`);
    } finally {
      setTestingAi(false);
    }
  }

  async function handleLogout() {
    if (supabase) {
      await supabase.auth.signOut().catch(() => {});
    }
    window.localStorage.removeItem("clipforge_token");
    setToken(null);
    setUser(null);
    setHistory([]);
    setCurrentRecord(null);
  }

  async function handleUpgrade() {
    if (!token) {
      setShowAuthModal(true);
      return;
    }
    try {
      const res = await fetch(`${API_BASE}/api/auth/upgrade`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await res.json();
      if (res.ok && data.user) {
        setUser(data.user);
        setError(null);
      }
    } catch {
      // ignore
    }
  }

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (!token) {
      setShowAuthModal(true);
      return;
    }

    setLoading(true);
    try {
      const payload = {
        youtube_url: inputMode === "url" ? youtubeUrl.trim() : null,
        raw_transcript: inputMode === "transcript" ? rawTranscript.trim() : null,
        tone_preset: tonePreset,
        brand_voice_samples: brandVoiceSamples.trim() || null,
        provider,
        api_key: apiKey.trim() || null,
        target_duration: clipDuration,
      };

      const res = await fetch(`${API_BASE}/api/generate`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(payload),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Failed to generate content pack.");
      }

      setCurrentRecord(data);
      setPlayerStart(0);
      setActiveTab("reels");
      setCutClipUrls({});
      setHistory((prev) => [data, ...prev.filter((p) => p.id !== data.id)]);
      if (typeof data.remaining_credits === "number") {
        setUser((prev) => (prev ? { ...prev, credits: data.remaining_credits } : prev));
      }

      if (autoCutOnGenerate && (uploadedVideoId || data.youtube_url) && data.pack?.viral_clips?.length) {
        await handleAutoCutAll(
          data.pack.viral_clips,
          uploadedVideoId || undefined,
          data.youtube_url || undefined
        );
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  async function handleVideoUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!token) {
      setShowAuthModal(true);
      return;
    }
    setUploadingVideo(true);
    setError(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await fetch(`${API_BASE}/api/clips/upload`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: formData,
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Video upload failed.");
      }
      setUploadedVideoId(data.video_file_id);
      setUploadedVideoName(data.original_name || file.name);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Video upload failed.");
    } finally {
      setUploadingVideo(false);
    }
  }

  async function handleCutClip(
    clip: ViralClip,
    idx: number,
    overrideVideoId?: string,
    overrideYoutubeUrl?: string
  ) {
    const vidId = overrideVideoId || uploadedVideoId;
    const ytUrl = overrideYoutubeUrl || currentRecord?.youtube_url || undefined;
    if (!token) {
      setShowAuthModal(true);
      return;
    }
    if (!vidId && !ytUrl) {
      setError("Koi YouTube URL enter karo ya apni .mp4 video upload karo!");
      return;
    }
    setCuttingClipIdx(idx);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/clips/cut`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          video_file_id: vidId || null,
          youtube_url: vidId ? null : ytUrl || null,
          start_seconds: clip.start_seconds || 0,
          duration_seconds: clipDuration,
          quality: clipQuality,
          framing: clipFraming,
          speed: clipSpeed,
          mute_audio: clipMute,
          auto_captions: clipCaptions,
          provider,
          api_key: apiKey.trim() || null,
          fallback_script: clip.script,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Could not cut vertical reel.");
      }
      setCutClipUrls((prev) => ({ ...prev, [idx]: `${API_BASE}${data.url}` }));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Video clipping failed.");
    } finally {
      setCuttingClipIdx(null);
    }
  }

  async function handleAutoCutAll(
    clips: ViralClip[],
    overrideVideoId?: string,
    overrideYoutubeUrl?: string
  ) {
    const vidId = overrideVideoId || uploadedVideoId;
    const ytUrl = overrideYoutubeUrl || currentRecord?.youtube_url || undefined;
    if ((!vidId && !ytUrl) || !token) return;
    setAutoCuttingAll(true);
    for (let i = 0; i < clips.length; i++) {
      await handleCutClip(clips[i], i, vidId || undefined, ytUrl);
    }
    setAutoCuttingAll(false);
  }

  async function handleCopy(text: string, id: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 1800);
    } catch {
      // Clipboard blocked in non-HTTPS contexts
    }
  }

  async function handleRewrite(
    key: string,
    text: string,
    instruction: "shorter" | "hinglish" | "stronger_hook",
    onApply: (nextText: string) => void
  ) {
    if (!token) {
      setShowAuthModal(true);
      return;
    }
    setRewritingKey(key);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/ai/rewrite`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          text,
          instruction,
          provider,
          api_key: apiKey.trim() || null,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Rewrite failed.");
      onApply(data.rewritten_text);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Rewrite failed.");
    } finally {
      setRewritingKey(null);
    }
  }

  function handleExportPack() {
    if (!currentRecord?.pack) return;
    const p = currentRecord.pack;
    const lines = [
      `# Cliply Content Pack`,
      ``,
      `## Summary`,
      p.summary,
      ``,
      `## Voice Profile`,
      p.voice_profile,
      ``,
      `## Viral Reels / Shorts`,
      ...p.viral_clips.flatMap((c, i) => [
        `### ${i + 1}. ${c.title} (${c.start_time} - ${c.end_time}) [Virality: ${c.virality_score ?? 88}/100]`,
        `**Hook:** ${c.hook}`,
        ``,
        c.script,
        ``,
      ]),
      `## LinkedIn Posts`,
      ...p.linkedin_posts.flatMap((l, i) => [
        `### ${i + 1}. [${l.format}] ${l.title} [Virality: ${l.virality_score ?? 86}/100]`,
        l.content,
        l.hashtags.join(" "),
        ``,
      ]),
      `## X / Twitter Thread`,
      `1/ ${p.x_thread.hook_tweet}`,
      ...p.x_thread.tweets.map((t, i) => `${i + 2}/ ${t}`),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `cliply-pack-${currentRecord.id}.md`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function handleDeletePack(id: string) {
    if (!token) return;
    try {
      await fetch(`${API_BASE}/api/packs/${id}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      setHistory((prev) => prev.filter((p) => p.id !== id));
      if (currentRecord?.id === id) {
        setCurrentRecord(null);
      }
    } catch {
      // ignore
    }
  }

  const activePack = currentRecord?.pack;

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100 flex flex-col">
      {/* Top Navbar */}
      <header className="border-b border-zinc-800/80 bg-zinc-950/80 backdrop-blur sticky top-0 z-20">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-violet-500 to-fuchsia-500 flex items-center justify-center font-bold text-white shadow-lg shadow-violet-500/20">
              CL
            </div>
            <div>
              <h1 className="font-semibold text-base tracking-tight text-white">
                Cliply
              </h1>
              <p className="text-xs text-zinc-400">
                1 Video → Viral Shorts, LinkedIn &amp; X Threads
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {user ? (
              <>
                <span className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full border border-violet-500/30 bg-violet-500/10 text-violet-200">
                  <strong>{user.credits}</strong> credits
                </span>
                {user.credits <= 1 && (
                  <button
                    type="button"
                    onClick={handleUpgrade}
                    className="px-2.5 py-1 text-xs font-medium rounded-lg bg-gradient-to-r from-amber-500 to-orange-500 text-zinc-950 hover:opacity-90 transition"
                  >
                    +25 Credits (Upgrade)
                  </button>
                )}
                {(user.role === "admin" || user.role === "head_admin") && (
                  <Link
                    href="/admin"
                    className="px-3 py-1.5 text-xs font-medium rounded-lg border border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 text-amber-300 transition"
                  >
                    Admin
                  </Link>
                )}
                <button
                  type="button"
                  onClick={() => setShowHistory((v) => !v)}
                  className="px-3 py-1.5 text-xs font-medium rounded-lg border border-zinc-800 bg-zinc-900 hover:bg-zinc-800 text-zinc-200 transition"
                >
                  History ({history.length})
                </button>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="px-3 py-1.5 text-xs font-medium rounded-lg border border-zinc-800 bg-zinc-900 hover:bg-zinc-800 text-zinc-400 hover:text-white transition"
                >
                  Logout
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={() => setShowAuthModal(true)}
                className="px-3.5 py-1.5 text-xs font-medium rounded-lg bg-violet-600 hover:bg-violet-500 text-white transition"
              >
                Login / Sign Up (2 Free Credits)
              </button>
            )}

            <button
              type="button"
              onClick={() => setShowSettings(true)}
              className="px-3 py-1.5 text-xs font-medium rounded-lg border border-zinc-800 bg-zinc-900 hover:bg-zinc-800 text-zinc-200 transition"
            >
              AI Settings
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-7xl w-full mx-auto px-4 sm:px-6 py-6 flex-1 space-y-6">
        {/* Input Studio */}
        <section className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-5 sm:p-6 shadow-xl">
          <form onSubmit={handleGenerate} className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="inline-flex rounded-lg bg-zinc-950 p-1 border border-zinc-800">
                <button
                  type="button"
                  onClick={() => setInputMode("url")}
                  className={`px-3 py-1.5 text-xs font-medium rounded-md transition ${
                    inputMode === "url"
                      ? "bg-violet-600 text-white"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  YouTube URL
                </button>
                <button
                  type="button"
                  onClick={() => setInputMode("transcript")}
                  className={`px-3 py-1.5 text-xs font-medium rounded-md transition ${
                    inputMode === "transcript"
                      ? "bg-violet-600 text-white"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  Paste Transcript / Script
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <label className="text-xs text-zinc-400">Tone:</label>
                <select
                  value={tonePreset}
                  onChange={(e) => setTonePreset(e.target.value)}
                  className="bg-zinc-950 border border-zinc-800 rounded-lg px-3 py-1.5 text-xs text-zinc-100 focus:outline-none focus:border-violet-500"
                >
                  {TONE_OPTIONS.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>

                <label className="text-xs text-zinc-400">Clip:</label>
                <select
                  value={clipDuration}
                  onChange={(e) => setClipDuration(Number(e.target.value))}
                  className="bg-zinc-950 border border-zinc-800 rounded-lg px-2.5 py-1.5 text-xs text-zinc-100 focus:outline-none focus:border-violet-500"
                >
                  <option value={15}>15 sec</option>
                  <option value={30}>30 sec</option>
                  <option value={45}>45 sec</option>
                  <option value={60}>60 sec</option>
                </select>

                <button
                  type="button"
                  onClick={() => setShowVoiceBox((v) => !v)}
                  className="text-xs px-3 py-1.5 rounded-lg border border-zinc-800 bg-zinc-950 hover:bg-zinc-800 text-zinc-300 transition"
                >
                  {showVoiceBox ? "Hide Brand Voice" : "+ Clone Brand Voice"}
                </button>
              </div>
            </div>

            {inputMode === "url" ? (
              <div className="flex flex-col sm:flex-row gap-3">
                <input
                  type="text"
                  value={youtubeUrl}
                  onChange={(e) => setYoutubeUrl(e.target.value)}
                  placeholder="Paste YouTube link (e.g. https://www.youtube.com/watch?v=...)"
                  className="flex-1 bg-zinc-950 border border-zinc-800 rounded-xl px-4 py-3 text-sm text-white placeholder:text-zinc-500 focus:outline-none focus:border-violet-500"
                />
                <button
                  type="submit"
                  disabled={loading}
                  className="px-6 py-3 rounded-xl bg-gradient-to-r from-violet-600 to-fuchsia-600 hover:from-violet-500 hover:to-fuchsia-500 disabled:opacity-50 font-medium text-sm text-white shadow-lg shadow-violet-600/20 transition whitespace-nowrap"
                >
                  {loading ? "AI Brain Running..." : "Generate Content Pack"}
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                <textarea
                  rows={4}
                  value={rawTranscript}
                  onChange={(e) => setRawTranscript(e.target.value)}
                  placeholder="Paste your podcast transcript, video script, or rough notes here..."
                  className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-4 py-3 text-sm text-white placeholder:text-zinc-500 focus:outline-none focus:border-violet-500"
                />
                <div className="flex justify-end">
                  <button
                    type="submit"
                    disabled={loading}
                    className="px-6 py-2.5 rounded-xl bg-gradient-to-r from-violet-600 to-fuchsia-600 hover:from-violet-500 hover:to-fuchsia-500 disabled:opacity-50 font-medium text-sm text-white shadow-lg shadow-violet-600/20 transition"
                  >
                    {loading ? "AI Brain Running..." : "Generate Content Pack"}
                  </button>
                </div>
              </div>
            )}

            {showVoiceBox && (
              <div className="pt-2">
                <label className="block text-xs text-zinc-400 mb-1.5">
                  Paste 1–2 of your past posts so the AI clones your exact writing style:
                </label>
                <textarea
                  rows={3}
                  value={brandVoiceSamples}
                  onChange={(e) => setBrandVoiceSamples(e.target.value)}
                  placeholder="Example: Aaj maine ek AI bot banaya jo 1 ghante ka kaam 2 minute mein karta hai..."
                  className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2.5 text-xs text-zinc-100 placeholder:text-zinc-600 focus:outline-none focus:border-violet-500"
                />
              </div>
            )}

            {/* Prominent Auto-Clip Video Upload Bar */}
            <div className="rounded-xl border border-zinc-800/90 bg-zinc-950/70 px-4 py-3 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-3">
                <label className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-lg bg-fuchsia-600/20 border border-fuchsia-500/40 hover:bg-fuchsia-600/30 text-xs font-medium text-fuchsia-200 cursor-pointer transition">
                  <span>
                    {uploadingVideo
                      ? "Uploading Video..."
                      : uploadedVideoId
                      ? "Change Video (.mp4)"
                      : "Upload Video for Auto 9:16 Clips"}
                  </span>
                  <input
                    type="file"
                    accept=".mp4,.mov,.webm,.mkv"
                    onChange={handleVideoUpload}
                    className="hidden"
                  />
                </label>
                {uploadedVideoName ? (
                  <span className="text-xs text-emerald-400">
                    Ready: <strong>{uploadedVideoName}</strong>
                  </span>
                ) : (
                  <span className="text-xs text-zinc-500">
                    Optional: .mp4 / .mov upload karo toh AI khud HD++ 9:16 Reels cut kar dega
                  </span>
                )}
              </div>

              <label className="inline-flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={autoCutOnGenerate}
                  onChange={(e) => setAutoCutOnGenerate(e.target.checked)}
                  className="accent-fuchsia-500 rounded"
                />
                Auto-cut all viral clips after generate
              </label>
            </div>

            {error && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200 flex items-center justify-between gap-3">
                <span>{error}</span>
                {error.includes("0 credits") && (
                  <button
                    type="button"
                    onClick={handleUpgrade}
                    className="px-3 py-1 rounded-lg bg-amber-500 text-zinc-950 font-semibold shrink-0"
                  >
                    Upgrade Now
                  </button>
                )}
              </div>
            )}
          </form>
        </section>

        {/* History Drawer */}
        {showHistory && (
          <section className="rounded-2xl border border-zinc-800 bg-zinc-900/60 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Saved Content Packs</h2>
              <button
                type="button"
                onClick={() => setShowHistory(false)}
                className="text-xs text-zinc-400 hover:text-white"
              >
                Close
              </button>
            </div>
            {history.length === 0 ? (
              <p className="text-xs text-zinc-500">No saved packs yet. Generate your first pack above!</p>
            ) : (
              <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {history.map((item) => (
                  <div
                    key={item.id}
                    className={`p-3 rounded-xl border transition cursor-pointer flex flex-col justify-between gap-2 ${
                      currentRecord?.id === item.id
                        ? "border-violet-500 bg-violet-500/10"
                        : "border-zinc-800 bg-zinc-950 hover:border-zinc-700"
                    }`}
                    onClick={() => {
                      setCurrentRecord(item);
                      setPlayerStart(0);
                      setShowHistory(false);
                    }}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2 text-[11px] text-zinc-400 mb-1">
                        <span>{item.tone_preset}</span>
                        <span className="uppercase">{item.mode}</span>
                      </div>
                      <p className="text-xs text-zinc-200 line-clamp-2">
                        {item.pack.summary}
                      </p>
                    </div>
                    <div className="flex items-center justify-between pt-1">
                      <span className="text-[11px] text-zinc-500">
                        {item.video_id ? `YT: ${item.video_id}` : "Custom Script"}
                      </span>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDeletePack(item.id);
                        }}
                        className="text-[11px] text-rose-400 hover:text-rose-300"
                      >
                        Delete
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* Split-Screen Workspace */}
        {activePack ? (
          <section className="grid lg:grid-cols-12 gap-6 items-start">
            {/* Left Panel: Video + Clipper Upload + Viral Timestamps */}
            <div className="lg:col-span-5 space-y-4">
              {currentRecord?.video_id && (
                <div className="rounded-2xl overflow-hidden border border-zinc-800 bg-black aspect-video shadow-lg">
                  <iframe
                    key={`${currentRecord.video_id}-${playerStart}`}
                    src={`https://www.youtube.com/embed/${currentRecord.video_id}?start=${playerStart}${
                      playerStart > 0 ? "&autoplay=1" : ""
                    }`}
                    title="YouTube video player"
                    className="w-full h-full"
                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                    allowFullScreen
                  />
                </div>
              )}

              {/* Target 3: Source Video Upload for 9:16 FFmpeg Clipping */}
              <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-4 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-fuchsia-400">
                    9:16 Reel Video Cutter (FFmpeg)
                  </span>
                  {uploadedVideoName && (
                    <span className="text-[11px] text-emerald-400 truncate max-w-[160px]">
                      Ready: {uploadedVideoName}
                    </span>
                  )}
                </div>
                <p className="text-xs text-zinc-400">
                  Apna raw video (.mp4 / .mov) upload karo, phir kisi bhi Viral Clip par{" "}
                  <strong className="text-zinc-200">&quot;Cut 9:16 MP4&quot;</strong> dabao.
                </p>
                <label className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-zinc-700 bg-zinc-950 hover:bg-zinc-800 text-xs font-medium text-zinc-200 cursor-pointer transition">
                  <span>{uploadingVideo ? "Uploading..." : uploadedVideoId ? "Change Source Video" : "Upload Video (.mp4)"}</span>
                  <input
                    type="file"
                    accept=".mp4,.mov,.webm,.mkv"
                    onChange={handleVideoUpload}
                    className="hidden"
                  />
                </label>
              </div>

              <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-4 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-violet-400">
                    AI Brain Summary
                  </span>
                  <span className="text-[11px] px-2 py-0.5 rounded-full bg-zinc-800 text-zinc-300">
                    {currentRecord?.mode === "demo" ? "Demo Preview" : `Live: ${currentRecord?.provider}`}
                  </span>
                </div>
                <p className="text-sm text-zinc-200 leading-relaxed">{activePack.summary}</p>
                <p className="text-xs text-zinc-400 pt-1">
                  <strong className="text-zinc-300">Voice:</strong> {activePack.voice_profile}
                </p>
              </div>

              <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-4 space-y-3">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                  Clickable Viral Moments
                </h3>
                <div className="space-y-2.5">
                  {activePack.viral_clips.map((clip, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => {
                        setPlayerStart(clip.start_seconds || 0);
                        setActiveTab("reels");
                      }}
                      className="w-full text-left p-3 rounded-xl border border-zinc-800 bg-zinc-950 hover:border-violet-500/60 transition group"
                    >
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <span className="text-xs font-semibold text-white group-hover:text-violet-300">
                          {clip.title}
                        </span>
                        <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-violet-500/15 text-violet-300">
                          {clip.start_time} – {clip.end_time}
                        </span>
                      </div>
                      <p className="text-xs text-zinc-400 line-clamp-2">{clip.why_viral}</p>
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Right Panel: Generated Content Tabs */}
            <div className="lg:col-span-7 rounded-2xl border border-zinc-800 bg-zinc-900/50 p-4 sm:p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-800 pb-3">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setActiveTab("reels")}
                    className={`px-3.5 py-1.5 rounded-lg text-xs font-medium transition ${
                      activeTab === "reels"
                        ? "bg-violet-600 text-white"
                        : "bg-zinc-950 text-zinc-400 hover:text-zinc-200"
                    }`}
                  >
                    Reels / Shorts ({activePack.viral_clips.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveTab("linkedin")}
                    className={`px-3.5 py-1.5 rounded-lg text-xs font-medium transition ${
                      activeTab === "linkedin"
                        ? "bg-violet-600 text-white"
                        : "bg-zinc-950 text-zinc-400 hover:text-zinc-200"
                    }`}
                  >
                    LinkedIn Posts ({activePack.linkedin_posts.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveTab("x")}
                    className={`px-3.5 py-1.5 rounded-lg text-xs font-medium transition ${
                      activeTab === "x"
                        ? "bg-violet-600 text-white"
                        : "bg-zinc-950 text-zinc-400 hover:text-zinc-200"
                    }`}
                  >
                    X Thread ({activePack.x_thread.tweets.length + 1} tweets)
                  </button>
                </div>

                <button
                  type="button"
                  onClick={handleExportPack}
                  className="px-3 py-1.5 rounded-lg border border-zinc-700 bg-zinc-950 hover:bg-zinc-800 text-xs font-medium text-zinc-200 transition"
                >
                  Export Pack (.md)
                </button>
              </div>

              {activeTab === "reels" && (
                <div className="space-y-4">
                  {/* Little Editing Settings & Auto-Cut All Bar */}
                  <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-3.5 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold uppercase tracking-wider text-fuchsia-400">
                        Clip Editing Settings (9:16 Vertical)
                      </span>
                      <button
                        type="button"
                        disabled={autoCuttingAll || (!uploadedVideoId && !currentRecord?.youtube_url)}
                        onClick={() => handleAutoCutAll(activePack.viral_clips)}
                        className="px-3.5 py-1.5 rounded-lg bg-gradient-to-r from-fuchsia-600 to-violet-600 hover:opacity-90 disabled:opacity-40 text-xs font-medium text-white transition"
                      >
                        {autoCuttingAll
                          ? "Auto-Cutting All Clips..."
                          : uploadedVideoId || currentRecord?.youtube_url
                          ? `Auto-Cut All (${activePack.viral_clips.length}) HD++ Clips`
                          : "Enter YouTube URL or Upload Video"}
                      </button>
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 text-xs">
                      <div>
                        <label className="block text-[11px] text-zinc-400 mb-1">Quality</label>
                        <select
                          value={clipQuality}
                          onChange={(e) =>
                            setClipQuality(e.target.value as "hd_plus" | "standard" | "4k")
                          }
                          className="w-full bg-zinc-900 border border-zinc-800 rounded-lg px-2.5 py-1.5 text-xs text-zinc-100"
                        >
                          <option value="hd_plus">HD++ (1080p Crisp)</option>
                          <option value="standard">Standard (1080p)</option>
                          <option value="4k">4K Vertical</option>
                        </select>
                      </div>

                      <div>
                        <label className="block text-[11px] text-zinc-400 mb-1">Framing</label>
                        <select
                          value={clipFraming}
                          onChange={(e) => setClipFraming(e.target.value as "crop" | "blur")}
                          className="w-full bg-zinc-900 border border-zinc-800 rounded-lg px-2.5 py-1.5 text-xs text-zinc-100"
                        >
                          <option value="crop">9:16 Center Crop</option>
                          <option value="blur">9:16 Blur BG</option>
                        </select>
                      </div>

                      <div>
                        <label className="block text-[11px] text-zinc-400 mb-1">Duration</label>
                        <select
                          value={clipDuration}
                          onChange={(e) => setClipDuration(Number(e.target.value))}
                          className="w-full bg-zinc-900 border border-zinc-800 rounded-lg px-2.5 py-1.5 text-xs text-zinc-100"
                        >
                          <option value={15}>15 sec</option>
                          <option value={30}>30 sec</option>
                          <option value={45}>45 sec</option>
                          <option value={60}>60 sec</option>
                        </select>
                      </div>

                      <div>
                        <label className="block text-[11px] text-zinc-400 mb-1">Speed</label>
                        <select
                          value={clipSpeed}
                          onChange={(e) => setClipSpeed(Number(e.target.value))}
                          className="w-full bg-zinc-900 border border-zinc-800 rounded-lg px-2.5 py-1.5 text-xs text-zinc-100"
                        >
                          <option value={1.0}>1.0x Normal</option>
                          <option value={1.1}>1.1x Fast</option>
                          <option value={1.25}>1.25x Energetic</option>
                        </select>
                      </div>

                      <div className="flex flex-col justify-end gap-1.5 pb-1">
                        <label className="inline-flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={clipCaptions}
                            onChange={(e) => setClipCaptions(e.target.checked)}
                            className="accent-fuchsia-500 rounded"
                          />
                          Auto Captions
                        </label>
                        <label className="inline-flex items-center gap-2 text-xs text-zinc-400 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={clipMute}
                            onChange={(e) => setClipMute(e.target.checked)}
                            className="accent-fuchsia-500 rounded"
                          />
                          Mute Audio
                        </label>
                      </div>
                    </div>
                  </div>

                  {activePack.viral_clips.map((clip, idx) => (
                    <div
                      key={idx}
                      className="rounded-xl border border-zinc-800 bg-zinc-950 p-4 space-y-3"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="text-[11px] font-mono text-violet-400">
                              CLIP #{idx + 1} • {clip.start_time} – {clip.end_time}
                            </span>
                            <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                              Virality {clip.virality_score ?? 88}/100
                            </span>
                          </div>
                          <h4 className="text-sm font-semibold text-white mt-0.5">
                            {clip.title}
                          </h4>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <button
                            type="button"
                            disabled={cuttingClipIdx === idx}
                            onClick={() => handleCutClip(clip, idx)}
                            className="px-3 py-1 rounded-lg bg-fuchsia-600 hover:bg-fuchsia-500 disabled:opacity-50 text-xs font-medium text-white"
                          >
                            {cuttingClipIdx === idx ? "Cutting 9:16..." : "Cut 9:16 MP4"}
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              setEditingKey(editingKey === `clip-${idx}` ? null : `clip-${idx}`)
                            }
                            className="px-2.5 py-1 rounded-lg bg-zinc-900 border border-zinc-700 hover:bg-zinc-800 text-xs text-zinc-300"
                          >
                            {editingKey === `clip-${idx}` ? "Done" : "Edit"}
                          </button>
                          <button
                            type="button"
                            onClick={() => handleCopy(clip.script, `clip-${idx}`)}
                            className="px-3 py-1 rounded-lg bg-zinc-900 border border-zinc-700 hover:bg-zinc-800 text-xs text-zinc-200"
                          >
                            {copiedId === `clip-${idx}` ? "Copied!" : "Copy Script"}
                          </button>
                        </div>
                      </div>

                      <div className="rounded-lg bg-violet-500/10 border border-violet-500/20 px-3 py-2 text-xs text-violet-200">
                        <strong>3-Sec Hook:</strong> {clip.hook}
                      </div>

                      {editingKey === `clip-${idx}` ? (
                        <textarea
                          rows={5}
                          value={clip.script}
                          onChange={(e) => {
                            const val = e.target.value;
                            setCurrentRecord((prev) => {
                              if (!prev) return prev;
                              const clips = prev.pack.viral_clips.map((c, i) =>
                                i === idx ? { ...c, script: val } : c
                              );
                              return { ...prev, pack: { ...prev.pack, viral_clips: clips } };
                            });
                          }}
                          className="w-full bg-zinc-900 border border-violet-500/50 rounded-xl p-3 text-sm text-zinc-100"
                        />
                      ) : (
                        <pre className="whitespace-pre-wrap font-sans text-sm text-zinc-200 leading-relaxed">
                          {clip.script}
                        </pre>
                      )}

                      <div className="flex flex-wrap items-center gap-1.5 pt-1">
                        <span className="text-[11px] text-zinc-500 mr-1">AI Rewrite:</span>
                        {(
                          [
                            ["shorter", "Shorter"],
                            ["hinglish", "More Hinglish"],
                            ["stronger_hook", "Stronger Hook"],
                          ] as const
                        ).map(([inst, label]) => (
                          <button
                            key={inst}
                            type="button"
                            disabled={rewritingKey === `clip-${idx}`}
                            onClick={() =>
                              handleRewrite(`clip-${idx}`, clip.script, inst, (next) => {
                                setCurrentRecord((prev) => {
                                  if (!prev) return prev;
                                  const clips = prev.pack.viral_clips.map((c, i) =>
                                    i === idx ? { ...c, script: next } : c
                                  );
                                  return { ...prev, pack: { ...prev.pack, viral_clips: clips } };
                                });
                              })
                            }
                            className="px-2.5 py-1 rounded-md border border-zinc-800 bg-zinc-900 hover:border-violet-500/50 text-[11px] text-zinc-300 disabled:opacity-50"
                          >
                            {rewritingKey === `clip-${idx}` ? "Rewriting..." : label}
                          </button>
                        ))}
                      </div>

                      {cutClipUrls[idx] && (
                        <div className="pt-2 border-t border-zinc-800 flex flex-col sm:flex-row items-center gap-4">
                          <video
                            src={cutClipUrls[idx]}
                            controls
                            className="w-40 aspect-[9/16] rounded-xl border border-zinc-700 bg-black"
                          />
                          <div className="space-y-2">
                            <p className="text-xs text-emerald-300 font-medium">
                              9:16 Vertical Reel Ready!
                            </p>
                            <a
                              href={cutClipUrls[idx]}
                              download={`reel_${idx + 1}.mp4`}
                              className="inline-block px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
                            >
                              Download MP4
                            </a>
                          </div>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {activeTab === "linkedin" && (
                <div className="space-y-4">
                  {activePack.linkedin_posts.map((post, idx) => {
                    const fullPost = `${post.content}\n\n${post.hashtags.join(" ")}`.trim();
                    return (
                      <div
                        key={idx}
                        className="rounded-xl border border-zinc-800 bg-zinc-950 p-4 space-y-3"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-[11px] px-2 py-0.5 rounded bg-sky-500/15 text-sky-300 font-medium">
                              {post.format}
                            </span>
                            <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                              {post.virality_score ?? 86}/100
                            </span>
                            <h4 className="text-sm font-semibold text-white">{post.title}</h4>
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            <button
                              type="button"
                              onClick={() =>
                                setEditingKey(editingKey === `li-${idx}` ? null : `li-${idx}`)
                              }
                              className="px-2.5 py-1 rounded-lg bg-zinc-900 border border-zinc-700 hover:bg-zinc-800 text-xs text-zinc-300"
                            >
                              {editingKey === `li-${idx}` ? "Done" : "Edit"}
                            </button>
                            <a
                              href={`https://www.linkedin.com/feed/?shareActive=true&mini=true&text=${encodeURIComponent(fullPost)}`}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="px-2.5 py-1 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-medium text-white"
                            >
                              Post on LinkedIn
                            </a>
                            <button
                              type="button"
                              onClick={() => handleCopy(fullPost, `li-${idx}`)}
                              className="px-3 py-1 rounded-lg bg-zinc-900 border border-zinc-700 hover:bg-zinc-800 text-xs text-zinc-200"
                            >
                              {copiedId === `li-${idx}` ? "Copied!" : "Copy"}
                            </button>
                          </div>
                        </div>

                        {editingKey === `li-${idx}` ? (
                          <textarea
                            rows={6}
                            value={post.content}
                            onChange={(e) => {
                              const val = e.target.value;
                              setCurrentRecord((prev) => {
                                if (!prev) return prev;
                                const posts = prev.pack.linkedin_posts.map((p, i) =>
                                  i === idx ? { ...p, content: val } : p
                                );
                                return { ...prev, pack: { ...prev.pack, linkedin_posts: posts } };
                              });
                            }}
                            className="w-full bg-zinc-900 border border-violet-500/50 rounded-xl p-3 text-sm text-zinc-100"
                          />
                        ) : (
                          <pre className="whitespace-pre-wrap font-sans text-sm text-zinc-200 leading-relaxed">
                            {post.content}
                          </pre>
                        )}

                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[11px] text-zinc-500 mr-1">AI Rewrite:</span>
                          {(
                            [
                              ["shorter", "Shorter"],
                              ["hinglish", "More Hinglish"],
                              ["stronger_hook", "Stronger Hook"],
                            ] as const
                          ).map(([inst, label]) => (
                            <button
                              key={inst}
                              type="button"
                              disabled={rewritingKey === `li-${idx}`}
                              onClick={() =>
                                handleRewrite(`li-${idx}`, post.content, inst, (next) => {
                                  setCurrentRecord((prev) => {
                                    if (!prev) return prev;
                                    const posts = prev.pack.linkedin_posts.map((p, i) =>
                                      i === idx ? { ...p, content: next } : p
                                    );
                                    return {
                                      ...prev,
                                      pack: { ...prev.pack, linkedin_posts: posts },
                                    };
                                  });
                                })
                              }
                              className="px-2.5 py-1 rounded-md border border-zinc-800 bg-zinc-900 hover:border-violet-500/50 text-[11px] text-zinc-300 disabled:opacity-50"
                            >
                              {rewritingKey === `li-${idx}` ? "Rewriting..." : label}
                            </button>
                          ))}
                        </div>
                        {post.hashtags.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 pt-1">
                            {post.hashtags.map((tag, tIdx) => (
                              <span key={tIdx} className="text-xs text-sky-400">
                                {tag}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              {activeTab === "x" && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-zinc-400">
                      Ready-to-post X / Twitter Thread
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        const fullThread = [
                          activePack.x_thread.hook_tweet,
                          ...activePack.x_thread.tweets,
                        ].join("\n\n---\n\n");
                        handleCopy(fullThread, "x-all");
                      }}
                      className="px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-xs font-medium text-white"
                    >
                      {copiedId === "x-all" ? "Copied Full Thread!" : "Copy Full Thread"}
                    </button>
                  </div>

                  <div className="rounded-xl border border-violet-500/30 bg-violet-500/5 p-4 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold text-violet-300">
                        TWEET 1 (HOOK)
                      </span>
                      <div className="flex items-center gap-2">
                        <a
                          href={`https://twitter.com/intent/tweet?text=${encodeURIComponent(
                            activePack.x_thread.hook_tweet
                          )}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="px-2.5 py-1 rounded bg-zinc-900 border border-zinc-700 hover:bg-zinc-800 text-[11px] text-white"
                        >
                          Post on X
                        </a>
                        <button
                          type="button"
                          onClick={() =>
                            setEditingKey(editingKey === "x-hook" ? null : "x-hook")
                          }
                          className="px-2 py-1 rounded bg-zinc-900 border border-zinc-700 text-[11px] text-zinc-300"
                        >
                          {editingKey === "x-hook" ? "Done" : "Edit"}
                        </button>
                      </div>
                    </div>
                    {editingKey === "x-hook" ? (
                      <textarea
                        rows={3}
                        value={activePack.x_thread.hook_tweet}
                        onChange={(e) => {
                          const val = e.target.value;
                          setCurrentRecord((prev) =>
                            prev
                              ? {
                                  ...prev,
                                  pack: {
                                    ...prev.pack,
                                    x_thread: { ...prev.pack.x_thread, hook_tweet: val },
                                  },
                                }
                              : prev
                          );
                        }}
                        className="w-full bg-zinc-900 border border-violet-500/50 rounded-xl p-2.5 text-sm text-white"
                      />
                    ) : (
                      <p className="text-sm text-white whitespace-pre-wrap leading-relaxed">
                        {activePack.x_thread.hook_tweet}
                      </p>
                    )}
                  </div>

                  {activePack.x_thread.tweets.map((tweet, idx) => (
                    <div
                      key={idx}
                      className="rounded-xl border border-zinc-800 bg-zinc-950 p-4 space-y-2"
                    >
                      <div className="flex items-start justify-between gap-3">
                        {editingKey === `tw-${idx}` ? (
                          <textarea
                            rows={3}
                            value={tweet}
                            onChange={(e) => {
                              const val = e.target.value;
                              setCurrentRecord((prev) => {
                                if (!prev) return prev;
                                const tweets = prev.pack.x_thread.tweets.map((t, i) =>
                                  i === idx ? val : t
                                );
                                return {
                                  ...prev,
                                  pack: {
                                    ...prev.pack,
                                    x_thread: { ...prev.pack.x_thread, tweets },
                                  },
                                };
                              });
                            }}
                            className="w-full bg-zinc-900 border border-violet-500/50 rounded-xl p-2.5 text-sm text-white"
                          />
                        ) : (
                          <p className="text-sm text-zinc-200 whitespace-pre-wrap leading-relaxed">
                            {tweet}
                          </p>
                        )}
                        <div className="flex items-center gap-1.5 shrink-0">
                          <button
                            type="button"
                            onClick={() =>
                              setEditingKey(editingKey === `tw-${idx}` ? null : `tw-${idx}`)
                            }
                            className="px-2 py-1 rounded bg-zinc-900 border border-zinc-700 hover:bg-zinc-800 text-[11px] text-zinc-300"
                          >
                            {editingKey === `tw-${idx}` ? "Done" : "Edit"}
                          </button>
                          <button
                            type="button"
                            onClick={() => handleCopy(tweet, `tw-${idx}`)}
                            className="px-2.5 py-1 rounded bg-zinc-900 border border-zinc-700 hover:bg-zinc-800 text-[11px] text-zinc-300"
                          >
                            {copiedId === `tw-${idx}` ? "Copied!" : "Copy"}
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>
        ) : !user ? (
          <section className="space-y-8 pt-2">
            {/* SaaS Landing Hero */}
            <div className="rounded-3xl border border-zinc-800 bg-gradient-to-br from-violet-950/40 via-zinc-900/70 to-fuchsia-950/30 p-7 sm:p-10 text-center space-y-5">
              <span className="inline-block text-[11px] font-semibold uppercase tracking-widest px-3 py-1 rounded-full border border-violet-500/40 bg-violet-500/10 text-violet-300">
                AI Content Repurposing &amp; Auto 9:16 Studio
              </span>
              <h2 className="text-2xl sm:text-4xl font-bold tracking-tight text-white max-w-2xl mx-auto">
                Turn 1 Long Video into 10+ Viral Reels, LinkedIn Posts &amp; X Threads
              </h2>
              <p className="text-sm text-zinc-400 max-w-xl mx-auto">
                Paste a YouTube link or upload your raw video. Cliply clones your brand voice, finds
                high-retention moments, and cuts HD++ 9:16 clips with burned-in captions.
              </p>
              <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
                <button
                  type="button"
                  onClick={() => {
                    setAuthMode("signup");
                    setShowAuthModal(true);
                  }}
                  className="px-6 py-3 rounded-xl bg-gradient-to-r from-violet-600 to-fuchsia-600 hover:opacity-90 text-sm font-semibold text-white shadow-lg shadow-violet-600/25"
                >
                  Start Free (2 Credits)
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setAuthMode("login");
                    setShowAuthModal(true);
                  }}
                  className="px-5 py-3 rounded-xl border border-zinc-700 bg-zinc-900 hover:bg-zinc-800 text-sm font-medium text-zinc-200"
                >
                  Sign In
                </button>
              </div>
            </div>

            {/* Pricing Section */}
            <div className="space-y-4">
              <div className="text-center">
                <h3 className="text-lg font-semibold text-white">Simple Creator Pricing</h3>
                <p className="text-xs text-zinc-400">Start free, upgrade only when you grow.</p>
              </div>
              <div className="grid md:grid-cols-3 gap-4">
                <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-5 flex flex-col justify-between space-y-4">
                  <div className="space-y-2">
                    <span className="text-xs font-semibold text-zinc-400">FREE STARTER</span>
                    <div className="text-2xl font-bold text-white">₹0</div>
                    <ul className="text-xs text-zinc-400 space-y-1.5 pt-2">
                      <li>• 2 Full Content Packs</li>
                      <li>• 9:16 HD++ Reel Cutter</li>
                      <li>• LinkedIn + X Thread Generator</li>
                    </ul>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowAuthModal(true)}
                    className="w-full py-2 rounded-xl border border-zinc-700 bg-zinc-950 hover:bg-zinc-800 text-xs font-medium text-white"
                  >
                    Get Started Free
                  </button>
                </div>

                <div className="rounded-2xl border border-violet-500/60 bg-violet-950/20 p-5 flex flex-col justify-between space-y-4 shadow-lg shadow-violet-500/10">
                  <div className="space-y-2">
                    <span className="text-xs font-semibold text-violet-300">CREATOR PRO</span>
                    <div className="text-2xl font-bold text-white">
                      ₹799 <span className="text-xs font-normal text-zinc-400">/ month</span>
                    </div>
                    <ul className="text-xs text-zinc-300 space-y-1.5 pt-2">
                      <li>• 25 Video Packs / month</li>
                      <li>• Hormozi Auto Burned-in Captions</li>
                      <li>• Brand Voice Cloning + AI Rewrite</li>
                    </ul>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowAuthModal(true)}
                    className="w-full py-2 rounded-xl bg-violet-600 hover:bg-violet-500 text-xs font-semibold text-white"
                  >
                    Start Creator Plan
                  </button>
                </div>

                <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-5 flex flex-col justify-between space-y-4">
                  <div className="space-y-2">
                    <span className="text-xs font-semibold text-fuchsia-300">AGENCY</span>
                    <div className="text-2xl font-bold text-white">
                      ₹2,499 <span className="text-xs font-normal text-zinc-400">/ month</span>
                    </div>
                    <ul className="text-xs text-zinc-400 space-y-1.5 pt-2">
                      <li>• 100 Video Packs + 4K Vertical</li>
                      <li>• 15-Min Long Podcast Chunking</li>
                      <li>• Multi-Client Brand Voices</li>
                    </ul>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowAuthModal(true)}
                    className="w-full py-2 rounded-xl border border-zinc-700 bg-zinc-950 hover:bg-zinc-800 text-xs font-medium text-white"
                  >
                    Choose Agency
                  </button>
                </div>
              </div>
            </div>
          </section>
        ) : (
          <section className="rounded-2xl border border-dashed border-zinc-800 bg-zinc-900/20 p-10 text-center space-y-2">
            <h3 className="text-base font-medium text-zinc-200">
              Ready to Repurpose Your First Video
            </h3>
            <p className="text-xs text-zinc-400 max-w-md mx-auto">
              Upar YouTube URL ya apna transcript paste karo, tone select karo, aur 1 click mein
              Viral Shorts scripts, LinkedIn posts, aur X thread pao.
            </p>
          </section>
        )}
      </main>

      {/* Auth Modal (Target 1) */}
      {showAuthModal && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl border border-zinc-800 bg-zinc-900 p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-white">
                {authMode === "signup" ? "Create Creator Account" : "Welcome Back"}
              </h2>
              <button
                type="button"
                onClick={() => setShowAuthModal(false)}
                className="text-xs text-zinc-400 hover:text-white"
              >
                Close
              </button>
            </div>

            <div className="inline-flex rounded-lg bg-zinc-950 p-1 border border-zinc-800 w-full">
              <button
                type="button"
                onClick={() => setAuthMode("signup")}
                className={`flex-1 py-1.5 text-xs font-medium rounded-md ${
                  authMode === "signup" ? "bg-violet-600 text-white" : "text-zinc-400"
                }`}
              >
                Sign Up (2 Free Credits)
              </button>
              <button
                type="button"
                onClick={() => setAuthMode("login")}
                className={`flex-1 py-1.5 text-xs font-medium rounded-md ${
                  authMode === "login" ? "bg-violet-600 text-white" : "text-zinc-400"
                }`}
              >
                Login
              </button>
            </div>

            <form onSubmit={handleAuthSubmit} className="space-y-3">
              {authMode === "signup" && (
                <input
                  type="text"
                  value={authName}
                  onChange={(e) => setAuthName(e.target.value)}
                  placeholder="Your Name"
                  required
                  className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2.5 text-sm text-white"
                />
              )}
              <input
                type="email"
                value={authEmail}
                onChange={(e) => setAuthEmail(e.target.value)}
                placeholder="Email Address"
                required
                className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2.5 text-sm text-white"
              />
              <input
                type="password"
                value={authPassword}
                onChange={(e) => setAuthPassword(e.target.value)}
                placeholder="Password (min 6 chars)"
                required
                className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2.5 text-sm text-white"
              />
              {authError && <p className="text-xs text-rose-400">{authError}</p>}
              <button
                type="submit"
                disabled={authLoading}
                className="w-full py-2.5 rounded-xl bg-violet-600 hover:bg-violet-500 text-sm font-medium text-white"
              >
                {authLoading
                  ? "Please wait..."
                  : authMode === "signup"
                  ? "Create Account & Get 2 Credits"
                  : "Login"}
              </button>
            </form>

            <div className="relative flex items-center py-1">
              <div className="flex-grow border-t border-zinc-800" />
              <span className="mx-3 text-[11px] text-zinc-500">OR</span>
              <div className="flex-grow border-t border-zinc-800" />
            </div>

            <button
              type="button"
              onClick={handleGoogleAuth}
              className="w-full py-2.5 rounded-xl border border-zinc-700 bg-zinc-950 hover:bg-zinc-800 text-xs font-medium text-white flex items-center justify-center gap-2 transition"
            >
              <span>Continue with Google (Supabase)</span>
            </button>

            <p className="text-[11px] text-center text-zinc-500">
              By continuing, you agree to our{" "}
              <Link href="/terms" className="text-violet-400 hover:underline">
                Terms
              </Link>{" "}
              &amp;{" "}
              <Link href="/policy" className="text-violet-400 hover:underline">
                Privacy Policy
              </Link>
              .
            </p>
          </div>
        </div>
      )}

      {/* Smart AI Settings Modal */}
      {showSettings && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl border border-zinc-800 bg-zinc-900 p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-base font-semibold text-white">Smart AI Settings</h2>
                <p className="text-[11px] text-zinc-400">
                  Auto-detects provider from your API key prefix
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowSettings(false)}
                className="text-xs text-zinc-400 hover:text-white"
              >
                Close
              </button>
            </div>

            <div className="space-y-3">
              <div>
                <label className="block text-xs text-zinc-400 mb-1">AI Provider</label>
                <select
                  value={provider}
                  onChange={(e) => setProvider(e.target.value)}
                  className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-sm text-white"
                >
                  <option value="groq">Groq (Ultra-Fast • Auto Model Rotation)</option>
                  <option value="gemini">Google Gemini</option>
                  <option value="openai">OpenAI (GPT-4o-mini)</option>
                  <option value="demo">Demo Mode (No API Key Needed)</option>
                </select>
              </div>

              {provider !== "demo" && (
                <div>
                  <label className="block text-xs text-zinc-400 mb-1">
                    API Key (gsk_ / AIza / sk- auto-detected)
                  </label>
                  <input
                    type="password"
                    value={apiKey}
                    onChange={(e) => {
                      const val = e.target.value;
                      setApiKey(val);
                      const trimmed = val.trim();
                      if (trimmed.startsWith("gsk_")) setProvider("groq");
                      else if (trimmed.startsWith("AIza")) setProvider("gemini");
                      else if (trimmed.startsWith("sk-")) setProvider("openai");
                    }}
                    placeholder="Paste your API key here..."
                    className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-sm text-white"
                  />
                </div>
              )}

              {testAiStatus && (
                <div
                  className={`rounded-xl px-3 py-2 text-xs ${
                    testAiStatus.startsWith("Error")
                      ? "bg-rose-500/10 border border-rose-500/30 text-rose-300"
                      : "bg-emerald-500/10 border border-emerald-500/30 text-emerald-300"
                  }`}
                >
                  {testAiStatus}
                </div>
              )}
            </div>

            <div className="flex items-center justify-between pt-2">
              <button
                type="button"
                disabled={testingAi}
                onClick={handleTestAI}
                className="px-3.5 py-2 rounded-xl border border-zinc-700 bg-zinc-950 hover:bg-zinc-800 text-xs font-medium text-zinc-200"
              >
                {testingAi ? "Testing..." : "Test Connection"}
              </button>
              <button
                type="button"
                onClick={() => {
                  window.localStorage.setItem("clipforge_provider", provider);
                  window.localStorage.setItem("clipforge_api_key", apiKey);
                  setShowSettings(false);
                }}
                className="px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-500 text-xs font-medium text-white"
              >
                Save &amp; Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Footer */}
      <footer className="border-t border-zinc-800/80 py-5 px-4 sm:px-6 text-xs text-zinc-500">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3">
          <span>© 2026 Cliply. All rights reserved.</span>
          <div className="flex items-center gap-4">
            <Link href="/terms" className="hover:text-zinc-200 transition">
              Terms &amp; Conditions
            </Link>
            <Link href="/policy" className="hover:text-zinc-200 transition">
              Privacy Policy
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
