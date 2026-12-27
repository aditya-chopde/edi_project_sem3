
"use client";

import Link from "next/link";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Globe2,
  ShieldCheck,
  Library,
  Landmark,
  ScrollText,
  Feather,
  Sparkles,
} from "lucide-react";

export default function SignInPage() {
  return (
    <main className="auth-shell">

      {/* LEFT HISTORICAL PANEL */}

      <section className="auth-visual">

        <div className="auth-pattern" />

        <Link href="/" className="auth-brand">
          <span className="auth-brand-icon">
            <BookOpen size={28} />
          </span>

          <span>
            <strong>ITIHASA <em>AI</em></strong>
            <small>HISTORY • KNOWLEDGE • DISCOVERY</small>
          </span>
        </Link>

        <div className="auth-hero">

          <div className="auth-eyebrow">
            <span />
            RETURN TO THE ARCHIVE
          </div>

          <h1>
            Your next
            <br />
            question
            <br />
            starts <em>here.</em>
          </h1>

          <p>
            Continue your journey through India's
            remarkable past. Discover forgotten
            stories, explore ancient manuscripts,
            and connect historical knowledge
            across languages and centuries.
          </p>

          <Link href="/workspace" className="auth-explore">
            Continue exploring
            <ArrowRight size={17} />
          </Link>

        </div>

        {/* MANUSCRIPT */}

        <div className="auth-artwork">

          <div className="auth-manuscript">

            <div className="auth-manuscript-top">
              <span>THE HISTORICAL COLLECTION</span>
              <span>EST. INDIA</span>
            </div>

            <div className="auth-manuscript-inner">

              <div className="auth-flower">❧</div>

              <div className="auth-manuscript-rule" />

              <h2>इतिहास</h2>

              <p>THE MEMORY OF CIVILIZATIONS</p>

              <div className="auth-manuscript-lines">
                <span />
                <span />
                <span />
                <span />
                <span />
              </div>

              <div className="auth-manuscript-star">✧</div>

              <div className="auth-flower auth-flower-bottom">
                ❧
              </div>

            </div>

            <div className="auth-manuscript-bottom">
              <span>ज्ञान • संस्कृति • इतिहास</span>
              <span>VOL. 01</span>
            </div>

          </div>

          <div className="auth-artwork-badge">
            <Sparkles size={17} />
            <span>
              EXPLORE
              <strong>THE ANCIENT WORLD</strong>
            </span>
          </div>

        </div>

        {/* FEATURES */}

        <div className="auth-benefits">

          <div className="auth-benefit">
            <span><Globe2 /></span>
            <div>
              <strong>Cross-lingual discovery</strong>
              <small>Explore Sanskrit, Marathi, Persian and more</small>
            </div>
          </div>

          <div className="auth-benefit">
            <span><ShieldCheck /></span>
            <div>
              <strong>Evidence you can inspect</strong>
              <small>Research with historical sources</small>
            </div>
          </div>

          <div className="auth-benefit">
            <span><Library /></span>
            <div>
              <strong>Your research journey</strong>
              <small>Connect ideas across centuries</small>
            </div>
          </div>

        </div>

        <div className="auth-caption">
          EXPLORE THE PAST. UNDERSTAND THE PRESENT.
        </div>

      </section>


      {/* RIGHT SIGN IN PANEL */}

      <section className="auth-panel">

        <div className="auth-topbar">

          <Link href="/" className="auth-back">
            <ArrowLeft size={17} />
            Back to home
          </Link>

          <span className="auth-edition">
            <Landmark size={14} />
            DIGITAL HERITAGE ARCHIVE
          </span>

        </div>


        {/* SIGN IN CARD */}

        <div className="auth-card">

          <div className="auth-card-decoration">
            ✧ &nbsp; ✧
          </div>

          <div className="auth-card-icon">
            <BookOpen size={29} />
          </div>

          <div className="auth-card-eyebrow">
            <span />
            WELCOME BACK, RESEARCHER
          </div>

          <h2>
            Continue your
            <br />
            <em>journey through history.</em>
          </h2>

          <p className="auth-intro">
            Your next discovery is waiting.
            Return to your research workspace
            and explore the stories of our past.
          </p>


          <div className="auth-divider">
            <span>✧</span>
          </div>


          {/* TESTING MODE NOTICE */}

          <div className="auth-notice">

            <div className="auth-notice-icon">
              <Sparkles size={18} />
            </div>

            <div>
              <strong>Research workspace is ready</strong>

              <p>
                Authentication is not connected yet.
                You can continue in testing mode to
                explore the workspace. No credentials
                are needed or collected.
              </p>
            </div>

          </div>


          {/* CONTINUE BUTTON */}

          <Link href="/workspace" className="auth-submit">
            <span>Continue to workspace</span>
            <ArrowRight size={20} />
          </Link>


          {/* FEATURES */}

          <div className="auth-mini-features">

            <div>
              <ScrollText size={17} />
              <span>Historical sources</span>
            </div>

            <div>
              <Globe2 size={17} />
              <span>Multiple languages</span>
            </div>

          </div>


          <div className="auth-divider auth-bottom-divider">
            <span>✧</span>
          </div>


          <p className="auth-switch">
            New to Itihasa?

            <Link href="/auth/sign-up">
              Create an account
              <ArrowRight size={13} />
            </Link>
          </p>

        </div>


        {/* HISTORICAL QUOTE */}

        <div className="auth-quote">

          <Feather size={19} />

          <p>
            "The past is not behind us. It is beneath us."
          </p>

          <span>
            THE SPIRIT OF HISTORICAL DISCOVERY
          </span>

        </div>


        {/* FOOTER */}

        <div className="auth-footer">
          <span>ITIHASA AI</span>
          <span>•</span>
          <span>A JOURNEY THROUGH HISTORY</span>
        </div>

      </section>

    </main>
  );
}
