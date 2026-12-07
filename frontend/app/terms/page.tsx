import Link from "next/link";

export default function TermsPage() {
  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-200 px-4 sm:px-6 py-12">
      <div className="max-w-3xl mx-auto space-y-8">
        <div className="flex items-center justify-between border-b border-zinc-800 pb-4">
          <Link href="/" className="text-sm font-semibold text-violet-400 hover:text-violet-300">
            ← Back to Cliply
          </Link>
          <Link href="/policy" className="text-xs text-zinc-400 hover:text-white">
            Privacy Policy
          </Link>
        </div>

        <div className="space-y-2">
          <h1 className="text-3xl font-bold text-white">Terms &amp; Conditions</h1>
          <p className="text-xs text-zinc-400">Last updated: December 2026 • Cliply</p>
        </div>

        <div className="space-y-6 text-sm leading-relaxed text-zinc-300">
          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-white">1. Acceptance of Terms</h2>
            <p>
              By accessing or using Cliply, you agree to be bound by these Terms &amp; Conditions.
              If you do not agree, please do not use our platform.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-white">2. User Content &amp; Copyright</h2>
            <p>
              You confirm that you own or have permission to repurpose, clip, and distribute any video,
              audio, or transcript you submit to Cliply. You retain full ownership of your generated
              scripts, social posts, and exported MP4 clips.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-white">3. Credits, Plans &amp; Fair Use</h2>
            <p>
              New creator accounts receive 2 free generation credits. Additional credits and Creator Plans
              are subject to plan limits. Automated abuse, scraping, or bypassing credit limits may result
              in account suspension.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-white">4. AI Output Disclaimer</h2>
            <p>
              AI-generated scripts, posts, and clips are provided as creative drafts. You are responsible
              for reviewing all outputs for accuracy and platform compliance before publishing.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-white">5. Limitation of Liability</h2>
            <p>
              Cliply is provided &quot;as is&quot; without warranties of any kind. We are not liable for
              third-party API outages, YouTube rate limits, or indirect damages.
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
