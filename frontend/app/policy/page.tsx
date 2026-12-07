import Link from "next/link";

export default function PolicyPage() {
  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-200 px-4 sm:px-6 py-12">
      <div className="max-w-3xl mx-auto space-y-8">
        <div className="flex items-center justify-between border-b border-zinc-800 pb-4">
          <Link href="/" className="text-sm font-semibold text-violet-400 hover:text-violet-300">
            ← Back to Cliply
          </Link>
          <Link href="/terms" className="text-xs text-zinc-400 hover:text-white">
            Terms &amp; Conditions
          </Link>
        </div>

        <div className="space-y-2">
          <h1 className="text-3xl font-bold text-white">Privacy &amp; Data Policy</h1>
          <p className="text-xs text-zinc-400">Last updated: December 2026 • Cliply</p>
        </div>

        <div className="space-y-6 text-sm leading-relaxed text-zinc-300">
          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-white">1. Information We Collect</h2>
            <p>
              We collect your account details (name, email, and authentication method including Google OAuth
              via Supabase) as well as your credit balance, role, and saved content packs.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-white">2. How We Process Videos &amp; API Keys</h2>
            <p>
              Uploaded videos and transcripts are processed solely to generate your requested social posts
              and 9:16 vertical clips. Optional custom AI API keys entered in AI Settings are stored locally
              in your browser (`localStorage`) and forwarded only to your selected AI provider.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-white">3. Data Retention &amp; Deletion</h2>
            <p>
              You can delete any saved content pack from your History at any time. To request full account
              deletion, contact the platform Head Admin.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-white">4. Security</h2>
            <p>
              Passwords are salted and hashed with PBKDF2-SHA256, sessions use signed JWT tokens, and
              role-based access control protects Admin and Head Admin operations.
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
