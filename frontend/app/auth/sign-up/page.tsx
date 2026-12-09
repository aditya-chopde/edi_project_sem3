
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
  Clock3,
} from "lucide-react";

export default function SignUpPage() {
  return (
    <main className="itihasa-signup">

      {/* LEFT HERITAGE PANEL */}

      <section className="is-visual">

        <div className="is-pattern"></div>

        {/* BRAND */}

        <Link href="/" className="is-brand">
          <span className="is-brand-icon">
            <BookOpen size={29} />
          </span>

          <span>
            <strong>ITIHASA <em>AI</em></strong>
            <small>HISTORY • KNOWLEDGE • DISCOVERY</small>
          </span>
        </Link>

        {/* HERO CONTENT */}

        <div className="is-hero">

          <div className="is-eyebrow">
            <span></span>
            YOUR JOURNEY INTO HISTORY
          </div>

          <h1>
            Unlock the
            <br />
            stories of
            <br />
            <em>our past.</em>
          </h1>

          <p>
            Every manuscript preserves a memory.
            Every language carries a civilization.
            Begin exploring India's historical
            knowledge through one intelligent
            research experience.
          </p>

          <Link href="/workspace" className="is-explore">
            Explore the archive
            <ArrowRight size={17} />
          </Link>

        </div>

        {/* MANUSCRIPT ARTWORK */}

        <div className="is-artwork">

          <div className="is-artwork-glow"></div>

          <div className="is-manuscript">

            <div className="is-manuscript-head">
              <span>THE ANCIENT ARCHIVE</span>
              <span>VOL. I</span>
            </div>

            <div className="is-manuscript-inner">

              <div className="is-ornament">❧</div>

              <div className="is-manuscript-line"></div>

              <h2>इतिहास</h2>

              <p>THE STORY OF OUR CIVILIZATION</p>

              <div className="is-script-lines">
                <span></span>
                <span></span>
                <span></span>
                <span></span>
                <span></span>
              </div>

              <div className="is-manuscript-symbol">
                ✧
              </div>

              <div className="is-ornament is-bottom-ornament">
                ❧
              </div>

            </div>

            <div className="is-manuscript-foot">
              <span>ज्ञान • संस्कृति • इतिहास</span>
              <span>INDIA</span>
            </div>

          </div>

          <div className="is-floating-badge">
            <Sparkles size={17} />
            <span>
              DISCOVER
              <strong>HIDDEN HISTORIES</strong>
            </span>
          </div>

        </div>

        {/* BENEFITS */}

        <div className="is-benefits">

          <div className="is-benefit">
            <span><Globe2 /></span>
            <div>
              <strong>Cross-lingual discovery</strong>
              <small>Explore knowledge across languages</small>
            </div>
          </div>

          <div className="is-benefit">
            <span><ShieldCheck /></span>
            <div>
              <strong>Evidence you can inspect</strong>
              <small>Stay connected to historical sources</small>
            </div>
          </div>

          <div className="is-benefit">
            <span><Library /></span>
            <div>
              <strong>Your research library</strong>
              <small>Bring historical discoveries together</small>
            </div>
          </div>

        </div>

        {/* BOTTOM CAPTION */}

        <div className="is-visual-footer">
          <span>EXPLORE THE PAST.</span>
          <span>UNDERSTAND THE PRESENT.</span>
        </div>

      </section>


      {/* RIGHT SIGNUP PANEL */}

      <section className="is-panel">

        <div className="is-top-navigation">
          <Link href="/" className="is-back">
            <ArrowLeft size={17} />
            Back to home
          </Link>

          <span className="is-edition">
            <Landmark size={14} />
            A DIGITAL HERITAGE ARCHIVE
          </span>
        </div>


        {/* SIGNUP CARD */}

        <div className="is-card">

          <div className="is-card-decoration">
            <span>✧</span>
            <span>✧</span>
          </div>

          <div className="is-card-icon">
            <BookOpen size={29} />
          </div>

          <div className="is-card-eyebrow">
            <span></span>
            WELCOME, RESEARCHER
          </div>

          <h2>
            Begin your
            <br />
            <em>journey of discovery.</em>
          </h2>

          <p className="is-card-intro">
            Step into a world of historical knowledge.
            Explore manuscripts, connect ideas and
            uncover stories across centuries.
          </p>

          <div className="is-card-divider">
            <span>✧</span>
          </div>


          {/* INFORMATION NOTICE */}

          <div className="is-notice">

            <div className="is-notice-icon">
              <Sparkles size={18} />
            </div>

            <div>
              <strong>Explore in research mode</strong>

              <p>
                Account creation is not connected yet.
                You can enter the research workspace in
                testing mode. No account details are
                required or collected.
              </p>
            </div>

          </div>


          {/* WORKSPACE ACTION */}

          <Link
            href="/workspace"
            className="is-submit"
          >
            <span>Continue to workspace</span>
            <ArrowRight size={20} />
          </Link>


          {/* FEATURES */}

          <div className="is-mini-features">

            <div>
              <ScrollText size={17} />
              <span>Historical sources</span>
            </div>

            <div>
              <Globe2 size={17} />
              <span>Multiple languages</span>
            </div>

          </div>

          <div className="is-card-divider is-bottom-divider">
            <span>✧</span>
          </div>

          <p className="is-switch">
            Already have an account?
            <Link href="/auth/sign-in">Sign in <ArrowRight size={13} /></Link>
          </p>

        </div>


        {/* HISTORICAL QUOTE */}

        <div className="is-quote">
          <Feather size={19} />

          <p>
            "The roots of the present lie deep in the past."
          </p>

          <span>THE SPIRIT OF HISTORICAL DISCOVERY</span>
        </div>


        {/* FOOTER */}

        <div className="is-panel-footer">
          <span>ITIHASA AI</span>
          <span>•</span>
          <span>A JOURNEY THROUGH HISTORY</span>
        </div>

      </section>


      {/* DESIGN STYLES */}

      <style jsx global>{`

        /* =================================
           ITIHASA SIGNUP DESIGN
        ================================= */

        .itihasa-signup {
          --is-paper: #f5efdf;
          --is-paper-light: #fffdf7;
          --is-green: #1d2d22;
          --is-green-light: #293c2c;
          --is-gold: #c49b60;
          --is-gold-light: #e1c28b;
          --is-brown: #805b39;
          --is-muted: #777365;

          min-height: 100vh;
          display: grid;
          grid-template-columns: 49% 51%;
          background: var(--is-paper);
          color: #29291f;
          font-family: Georgia, "Times New Roman", serif;
          overflow: hidden;
        }

        .itihasa-signup * {
          box-sizing: border-box;
        }

        .itihasa-signup a {
          text-decoration: none;
        }

        /* LEFT PANEL */

        .is-visual {
          position: relative;
          min-height: 100vh;
          padding: 37px 8%;
          background:
            radial-gradient(
              circle at 85% 45%,
              rgba(184, 143, 82, .18),
              transparent 35%
            ),
            linear-gradient(
              145deg,
              #1a2a1e,
              #293a2a 60%,
              #17241b
            );
          color: #f8f0de;
          display: flex;
          flex-direction: column;
          justify-content: space-between;
          overflow: hidden;
        }

        .is-pattern {
          position: absolute;
          inset: 0;
          pointer-events: none;
          opacity: .12;
          background-image:
            repeating-linear-gradient(
              45deg,
              transparent,
              transparent 8px,
              rgba(213, 177, 116, .15) 9px
            );
        }

        .is-visual::before {
          content: "";
          position: absolute;
          width: 520px;
          height: 520px;
          border: 1px solid rgba(214, 176, 112, .2);
          border-radius: 50%;
          right: -250px;
          top: -160px;
          box-shadow:
            0 0 0 25px rgba(214,176,112,.025),
            0 0 0 55px rgba(214,176,112,.025);
        }

        .is-visual::after {
          content: "";
          position: absolute;
          width: 300px;
          height: 300px;
          border: 1px solid rgba(214,176,112,.17);
          border-radius: 50%;
          left: -190px;
          bottom: -120px;
        }

        /* BRAND */

        .is-brand {
          display: flex;
          align-items: center;
          gap: 13px;
          color: #fff8e9;
          position: relative;
          z-index: 2;
          width: fit-content;
        }

        .is-brand-icon {
          width: 47px;
          height: 47px;
          display: grid;
          place-items: center;
          color: var(--is-gold-light);
          border: 1px solid var(--is-gold);
          border-radius: 50%;
        }

        .is-brand strong {
          font-size: 27px;
          letter-spacing: 1px;
        }

        .is-brand em {
          color: var(--is-gold-light);
          font-style: normal;
        }

        .is-brand small {
          display: block;
          font: 8px Arial, sans-serif;
          letter-spacing: 2px;
          margin-top: 5px;
          color: #c4b89d;
        }

        /* HERO */

        .is-hero {
          max-width: 500px;
          position: relative;
          z-index: 2;
          margin-top: 55px;
        }

        .is-eyebrow {
          display: flex;
          align-items: center;
          gap: 12px;
          color: var(--is-gold-light);
          font: 10px Arial, sans-serif;
          letter-spacing: 2.5px;
          margin-bottom: 23px;
        }

        .is-eyebrow span {
          width: 26px;
          height: 1px;
          background: var(--is-gold);
        }

        .is-hero h1 {
          font-size: clamp(48px, 5vw, 69px);
          line-height: 1.06;
          font-weight: 400;
          letter-spacing: -2px;
          margin: 0 0 22px;
        }

        .is-hero h1 em {
          color: #d4ad70;
          font-weight: 400;
        }

        .is-hero > p {
          max-width: 430px;
          color: #d0d1c1;
          font: 13px/1.9 Arial, sans-serif;
        }

        .is-explore {
          display: inline-flex;
          align-items: center;
          gap: 13px;
          margin-top: 19px;
          padding-bottom: 8px;
          border-bottom: 1px solid var(--is-gold);
          color: #e6c28a;
          font: 11px Arial, sans-serif;
          letter-spacing: .5px;
          transition: .3s;
        }

        .is-explore:hover {
          gap: 19px;
          color: white;
        }

        /* MANUSCRIPT */

        .is-artwork {
          position: absolute;
          z-index: 1;
          top: 16%;
          right: 5%;
          width: 205px;
          height: 255px;
          opacity: .95;
        }

        .is-artwork-glow {
          position: absolute;
          inset: -35px;
          background: radial-gradient(
            circle,
            rgba(201,158,91,.2),
            transparent 70%
          );
        }

        .is-manuscript {
          position: relative;
          z-index: 1;
          height: 100%;
          padding: 10px;
          background: #e4d0a8;
          color: #62462d;
          border: 4px double #aa824c;
          box-shadow: 12px 17px 35px rgba(0,0,0,.3);
          transform: rotate(5deg);
        }

        .is-manuscript-head,
        .is-manuscript-foot {
          display: flex;
          justify-content: space-between;
          font: 6px Arial, sans-serif;
          letter-spacing: 1px;
        }

        .is-manuscript-inner {
          height: 180px;
          margin-top: 10px;
          border: 1px solid #b18b57;
          display: flex;
          align-items: center;
          flex-direction: column;
          justify-content: center;
          background: #f1e3c5;
        }

        .is-ornament {
          font-size: 27px;
          color: #9d7543;
        }

        .is-manuscript-line {
          height: 1px;
          width: 70%;
          background: #b18b57;
        }

        .is-manuscript-inner h2 {
          font-size: 40px;
          margin: 9px 0;
          font-weight: 400;
        }

        .is-manuscript-inner p {
          font: 6px Arial, sans-serif;
          letter-spacing: 1px;
        }

        .is-script-lines {
          width: 75%;
          display: flex;
          flex-direction: column;
          gap: 6px;
          margin-top: 8px;
        }

        .is-script-lines span {
          height: 1px;
          background: #b49a73;
        }

        .is-script-lines span:nth-child(2),
        .is-script-lines span:nth-child(4) {
          width: 85%;
          align-self: center;
        }

        .is-manuscript-symbol {
          color: #9d7543;
          margin-top: 5px;
        }

        .is-bottom-ornament {
          transform: rotate(180deg);
        }

        .is-manuscript-foot {
          margin-top: 10px;
        }

        .is-floating-badge {
          position: absolute;
          z-index: 3;
          bottom: 4px;
          left: -35px;
          display: flex;
          gap: 10px;
          align-items: center;
          padding: 13px;
          background: #b18a51;
          color: #fff7e8;
          box-shadow: 0 8px 20px #0004;
        }

        .is-floating-badge span {
          font: 7px/1.7 Arial, sans-serif;
          letter-spacing: 1px;
        }

        .is-floating-badge strong {
          display: block;
          font-size: 9px;
        }

        /* BENEFITS */

        .is-benefits {
          display: grid;
          gap: 14px;
          position: relative;
          z-index: 2;
          margin-top: 30px;
        }

        .is-benefit {
          display: flex;
          gap: 13px;
          align-items: center;
        }

        .is-benefit > span {
          width: 40px;
          height: 40px;
          flex-shrink: 0;
          display: grid;
          place-items: center;
          border: 1px solid rgba(212,173,112,.45);
          color: var(--is-gold-light);
          background: rgba(201,158,91,.1);
          border-radius: 50%;
        }

        .is-benefit svg {
          width: 18px;
        }

        .is-benefit strong {
          display: block;
          font-size: 12px;
          font-weight: 400;
        }

        .is-benefit small {
          display: block;
          font: 9px Arial, sans-serif;
          color: #bfc0b2;
          margin-top: 4px;
        }

        .is-visual-footer {
          display: flex;
          gap: 8px;
          position: relative;
          z-index: 2;
          font: 8px Arial, sans-serif;
          letter-spacing: 1.5px;
          color: #d5b77e;
          margin-top: 22px;
        }

        /* RIGHT PANEL */

        .is-panel {
          min-height: 100vh;
          padding: 32px 8%;
          background:
            radial-gradient(
              circle at 50% 50%,
              #fffdf7 0%,
              #f5efdf 100%
            );
          display: flex;
          flex-direction: column;
          justify-content: space-between;
          align-items: center;
        }

        .is-top-navigation {
          width: 100%;
          display: flex;
          justify-content: space-between;
          align-items: center;
        }

        .is-back {
          display: flex;
          align-items: center;
          gap: 9px;
          color: #68583e;
          font: 12px Arial, sans-serif;
          transition: .2s;
        }

        .is-back:hover {
          color: #a17a43;
        }

        .is-edition {
          display: flex;
          align-items: center;
          gap: 7px;
          color: #99815c;
          font: 8px Arial, sans-serif;
          letter-spacing: 1px;
        }

        /* CARD */

        .is-card {
          position: relative;
          width: 100%;
          max-width: 490px;
          padding: 43px 42px;
          background: var(--is-paper-light);
          border: 1px solid #e1d3b9;
          box-shadow:
            0 18px 50px rgba(79,59,34,.08),
            inset 0 0 0 5px rgba(198,165,113,.06);
          overflow: hidden;
        }

        .is-card::before {
          content: "";
          position: absolute;
          top: 0;
          left: 0;
          width: 100%;
          height: 4px;
          background: linear-gradient(
            90deg,
            #94703f,
            #d0ac73,
            #94703f
          );
        }

        .is-card-decoration {
          position: absolute;
          right: 20px;
          top: 18px;
          display: flex;
          gap: 10px;
          color: #c7a775;
          opacity: .7;
        }

        .is-card-icon {
          width: 55px;
          height: 55px;
          display: grid;
          place-items: center;
          color: #a17b49;
          background: #eee3ce;
          border: 1px solid #ddcba9;
          margin-bottom: 25px;
        }

        .is-card-eyebrow {
          display: flex;
          align-items: center;
          gap: 10px;
          color: #967044;
          font: 9px Arial, sans-serif;
          letter-spacing: 2px;
        }

        .is-card-eyebrow span {
          width: 20px;
          height: 1px;
          background: #b28c57;
        }

        .is-card h2 {
          color: #263628;
          font-size: clamp(32px, 3vw, 43px);
          font-weight: 400;
          line-height: 1.15;
          letter-spacing: -1px;
          margin: 18px 0;
        }

        .is-card h2 em {
          color: #9b7248;
          font-weight: 400;
        }

        .is-card-intro {
          color: #777365;
          font: 12px/1.9 Arial, sans-serif;
          margin: 0;
        }

        /* DIVIDER */

        .is-card-divider {
          height: 1px;
          background: #e7ddca;
          margin: 27px 0;
          position: relative;
          text-align: center;
        }

        .is-card-divider span {
          position: relative;
          top: -9px;
          padding: 0 12px;
          background: #fffdf7;
          color: #b28c57;
          font-size: 14px;
        }

        /* NOTICE */

        .is-notice {
          display: flex;
          gap: 13px;
          padding: 17px;
          background: #f1eadb;
          border: 1px solid #e2d4ba;
          margin-bottom: 23px;
        }

        .is-notice-icon {
          flex-shrink: 0;
          width: 34px;
          height: 34px;
          display: grid;
          place-items: center;
          color: #947044;
          background: #e5d5b6;
        }

        .is-notice strong {
          display: block;
          color: #4d4637;
          font-size: 12px;
          font-weight: 400;
          margin-bottom: 6px;
        }

        .is-notice p {
          color: #777365;
          font: 10px/1.8 Arial, sans-serif;
          margin: 0;
        }

        /* BUTTON */

        .is-submit {
          min-height: 57px;
          display: flex;
          justify-content: space-between;
          align-items: center;
          padding: 0 21px;
          background: linear-gradient(
            110deg,
            #263a29,
            #364d36
          );
          color: #fff8e8;
          font: 12px Arial, sans-serif;
          transition: .3s;
          border: 1px solid #425b40;
        }

        .is-submit:hover {
          background: #8d693d;
          border-color: #8d693d;
          transform: translateY(-2px);
          box-shadow: 0 8px 20px rgba(85,65,35,.15);
        }

        .is-submit svg {
          transition: transform .3s;
        }

        .is-submit:hover svg {
          transform: translateX(5px);
        }

        /* MINI FEATURES */

        .is-mini-features {
          display: flex;
          justify-content: center;
          gap: 24px;
          flex-wrap: wrap;
          margin-top: 21px;
        }

        .is-mini-features div {
          display: flex;
          align-items: center;
          gap: 7px;
          color: #88734f;
          font: 9px Arial, sans-serif;
        }

        .is-mini-features svg {
          color: #a27b49;
        }

        .is-bottom-divider {
          margin-bottom: 20px;
        }

        /* SIGN IN */

        .is-switch {
          display: flex;
          justify-content: center;
          align-items: center;
          flex-wrap: wrap;
          gap: 6px;
          color: #777365;
          font: 11px Arial, sans-serif;
          margin: 0;
        }

        .is-switch a {
          display: inline-flex;
          align-items: center;
          gap: 4px;
          color: #81603a;
          font-weight: bold;
          text-decoration: underline;
          text-underline-offset: 3px;
        }

        /* QUOTE */

        .is-quote {
          text-align: center;
          color: #96764b;
          margin: 15px 0;
        }

        .is-quote > svg {
          opacity: .7;
        }

        .is-quote p {
          font-size: 15px;
          font-style: italic;
          margin: 7px 0;
        }

        .is-quote span {
          color: #9b9586;
          font: 8px Arial, sans-serif;
          letter-spacing: 1.5px;
        }

        /* FOOTER */

        .is-panel-footer {
          display: flex;
          justify-content: center;
          align-items: center;
          gap: 9px;
          color: #a29a89;
          font: 8px Arial, sans-serif;
          letter-spacing: 1.4px;
        }

        /* RESPONSIVE */

        @media (min-width: 1450px) {
          .is-visual {
            padding-left: 10%;
            padding-right: 10%;
          }

          .is-hero {
            margin-top: 65px;
          }

          .is-artwork {
            width: 230px;
            height: 280px;
          }

          .is-manuscript-inner {
            height: 205px;
          }
        }

        @media (max-width: 1100px) {
          .itihasa-signup {
            grid-template-columns: 46% 54%;
          }

          .is-artwork {
            right: 1%;
            width: 155px;
            height: 205px;
          }

          .is-manuscript-inner {
            height: 135px;
          }

          .is-manuscript-inner h2 {
            font-size: 30px;
          }

          .is-hero h1 {
            font-size: 49px;
          }

          .is-hero {
            margin-top: 100px;
          }

          .is-panel {
            padding-left: 5%;
            padding-right: 5%;
          }

          .is-card {
            padding: 35px 28px;
          }
        }

        @media (max-width: 760px) {
          .itihasa-signup {
            grid-template-columns: 1fr;
          }

          .is-visual {
            min-height: auto;
            padding: 32px 7% 30px;
          }

          .is-hero {
            margin-top: 65px;
            max-width: 100%;
          }

          .is-hero h1 {
            font-size: 52px;
          }

          .is-artwork {
            position: relative;
            top: auto;
            right: auto;
            width: 190px;
            height: 235px;
            margin: 40px auto 20px;
          }

          .is-manuscript-inner {
            height: 160px;
          }

          .is-benefits {
            margin-top: 35px;
          }

          .is-visual-footer {
            margin-top: 30px;
          }

          .is-panel {
            min-height: 850px;
            padding: 30px 6%;
            gap: 45px;
          }

          .is-card {
            max-width: 520px;
          }

          .is-quote {
            margin: 0;
          }
        }

        @media (max-width: 450px) {
          .is-visual {
            padding: 28px 22px;
          }

          .is-brand strong {
            font-size: 23px;
          }

          .is-hero {
            margin-top: 55px;
          }

          .is-hero h1 {
            font-size: 46px;
          }

          .is-hero > p {
            font-size: 12px;
          }

          .is-panel {
            padding: 25px 17px;
          }

          .is-edition {
            font-size: 7px;
          }

          .is-card {
            padding: 35px 23px;
          }

          .is-card h2 {
            font-size: 33px;
          }

          .is-mini-features {
            gap: 13px;
          }

          .is-panel-footer {
            font-size: 7px;
          }
        }

        @media (prefers-reduced-motion: reduce) {
          .itihasa-signup *,
          .itihasa-signup *::before,
          .itihasa-signup *::after {
            transition: none !important;
            animation: none !important;
          }
        }

      `}</style>

    </main>
  );
}
