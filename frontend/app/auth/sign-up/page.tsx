
'use client'

import Link from 'next/link'
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Globe2,
  ShieldCheck,
  Library
} from 'lucide-react'

export default function SignUpPage() {
  return (
    <main className="auth-shell signup-page">

      {/* LEFT VISUAL SECTION */}
      <div className="auth-visual signup-visual">

        <Link href="/" className="brand">
          <span className="brand-mark">
            <BookOpen size={34} />
          </span>
          <span>Itihasa <em>AI</em></span>
        </Link>

        <div className="signup-hero">

          <div className="eyebrow accent-label">
            BEGIN YOUR JOURNEY
          </div>

          <h1>
            Every discovery begins with a question.
          </h1>

          <p>
            Explore forgotten stories, uncover historical
            connections, and discover knowledge across
            languages, cultures, and centuries.
          </p>

        </div>

        {/* FEATURES */}
        <div className="auth-feature-list">

          <div className="feature-item">
            <Globe2 />
            <span>Cross-lingual discovery</span>
          </div>

          <div className="feature-item">
            <ShieldCheck />
            <span>Evidence you can inspect</span>
          </div>

          <div className="feature-item">
            <Library />
            <span>A workspace for long-form research</span>
          </div>

        </div>

        <div className="signup-caption">
          EXPLORE THE PAST. UNDERSTAND THE PRESENT.
        </div>

      </div>

      {/* RIGHT SIGNUP SECTION */}
      <section className="auth-panel">

        <Link href="/" className="back-link">
          <ArrowLeft size={18} />
          Back to home
        </Link>

        <div className="auth-form-wrap">

          <div className="signup-icon">
            <BookOpen size={29} />
          </div>

          <div className="eyebrow accent-label">
            GET STARTED
          </div>

          <h2>Create your account</h2>

          <p className="auth-intro">
            Join a quieter, deeper way to explore
            the stories of our past.
          </p>

          <div className="signup-divider"></div>

          {/* INFORMATION NOTICE */}
          <div className="signup-notice">
            <span className="notice-symbol">i</span>

            <p>
              Account creation is not connected yet.
              You can still explore the workspace in
              testing mode. No account details are
              needed or collected.
            </p>
          </div>

          {/* WORKSPACE BUTTON */}
          <Link
            href="/workspace"
            className="auth-submit signup-submit"
          >
            Continue to workspace
            <ArrowRight size={20} />
          </Link>

          <div className="signup-divider bottom-divider"></div>

          <p className="auth-switch">
            Already have an account?{' '}
            <Link href="/auth/sign-in">
              Sign in
            </Link>
          </p>

        </div>

        <div className="signup-footer">
          ITIHASA AI · A JOURNEY THROUGH HISTORY
        </div>

      </section>

      <style jsx global>{`

        /* MAIN LAYOUT */

        .signup-page {
          min-height: 100vh;
          display: grid;
          grid-template-columns: 48% 52%;
          background: #f8f3eb;
          font-family: Georgia, serif;
        }

        /* LEFT PANEL */

        .signup-visual {
          background:
            radial-gradient(
              circle at 75% 15%,
              rgba(148, 104, 166, 0.35),
              transparent 40%
            ),
            linear-gradient(
              145deg,
              #30203e,
              #493052,
              #252039
            );

          color: #fffaf2;
          padding: 55px 65px;
          display: flex;
          flex-direction: column;
          justify-content: space-between;
          position: relative;
          overflow: hidden;
        }

        .signup-visual::before {
          content: "";
          position: absolute;
          width: 550px;
          height: 550px;
          border: 1px solid rgba(224, 181, 105, 0.15);
          border-radius: 50%;
          top: -170px;
          right: -180px;
          box-shadow:
            0 0 0 30px rgba(224, 181, 105, 0.025),
            0 0 0 65px rgba(224, 181, 105, 0.025);
        }

        .signup-visual::after {
          content: "";
          position: absolute;
          width: 350px;
          height: 350px;
          border: 1px solid rgba(224, 181, 105, 0.12);
          border-radius: 50%;
          bottom: -190px;
          left: -130px;
        }

        /* BRAND */

        .brand {
          display: flex;
          align-items: center;
          gap: 14px;
          color: #fffaf2;
          text-decoration: none;
          font-size: 34px;
          font-weight: bold;
          position: relative;
          z-index: 1;
        }

        .brand em {
          color: #e5b967;
          font-style: normal;
        }

        .brand-mark {
          color: #e5b967;
          display: flex;
          align-items: center;
        }

        /* HERO CONTENT */

        .signup-hero {
          max-width: 570px;
          position: relative;
          z-index: 1;
        }

        .eyebrow {
          font-family: Arial, sans-serif;
          font-size: 12px;
          font-weight: bold;
          letter-spacing: 2px;
        }

        .accent-label {
          color: #e5b967;
        }

        .signup-hero h1 {
          font-size: clamp(42px, 4.5vw, 62px);
          line-height: 1.14;
          font-weight: normal;
          margin: 25px 0;
        }

        .signup-hero p {
          color: #e0d6df;
          font-size: 17px;
          line-height: 1.8;
          max-width: 470px;
        }

        /* FEATURES */

        .auth-feature-list {
          display: flex;
          flex-direction: column;
          gap: 23px;
          position: relative;
          z-index: 1;
        }

        .feature-item {
          display: flex;
          align-items: center;
          gap: 17px;
          font-size: 16px;
        }

        .feature-item svg {
          width: 42px;
          height: 42px;
          padding: 10px;
          color: #ffce72;
          background: rgba(226, 182, 105, 0.16);
          border-radius: 50%;
          flex-shrink: 0;
        }

        .signup-caption {
          font-family: Arial, sans-serif;
          font-size: 10px;
          letter-spacing: 2px;
          color: #d6b77e;
          position: relative;
          z-index: 1;
        }

        /* RIGHT PANEL */

        .auth-panel {
          background: #faf6ef;
          padding: 45px 9%;
          display: flex;
          flex-direction: column;
          justify-content: space-between;
          align-items: center;
        }

        .back-link {
          align-self: flex-start;
          display: flex;
          align-items: center;
          gap: 10px;
          color: #493078;
          font-size: 15px;
          text-decoration: none;
          font-family: Arial, sans-serif;
        }

        .back-link:hover {
          color: #b58a46;
        }

        /* SIGNUP CARD */

        .auth-form-wrap {
          width: 100%;
          max-width: 510px;
          padding: 45px;
          background: #fffdf9;
          border: 1px solid #eee3d6;
          border-radius: 15px;
          box-shadow:
            0 20px 60px rgba(54, 37, 61, 0.09);
        }

        .signup-icon {
          width: 58px;
          height: 58px;
          display: flex;
          justify-content: center;
          align-items: center;
          background: #eee2f0;
          color: #583681;
          border-radius: 12px;
          margin-bottom: 25px;
        }

        .auth-form-wrap .eyebrow {
          color: #76549a;
        }

        .auth-form-wrap h2 {
          font-size: 37px;
          color: #251d38;
          font-weight: normal;
          line-height: 1.2;
          margin: 17px 0;
        }

        .auth-intro {
          color: #71677a;
          font-size: 15px;
          line-height: 1.8;
          margin-bottom: 25px;
        }

        /* DIVIDER */

        .signup-divider {
          height: 1px;
          background: #e9dfd5;
          margin: 28px 0;
        }

        /* NOTICE */

        .signup-notice {
          display: flex;
          align-items: flex-start;
          gap: 15px;
          margin-bottom: 30px;
        }

        .notice-symbol {
          width: 25px;
          height: 25px;
          border: 1px solid #9670ae;
          color: #68438b;
          border-radius: 50%;
          display: flex;
          align-items: center;
          justify-content: center;
          font-family: Arial, sans-serif;
          font-size: 14px;
          flex-shrink: 0;
        }

        .signup-notice p {
          font-family: Arial, sans-serif;
          color: #746b79;
          font-size: 13px;
          line-height: 1.8;
          margin: 0;
        }

        /* BUTTON */

        .auth-submit {
          width: 100%;
          min-height: 60px;
          background: linear-gradient(
            100deg,
            #56327e,
            #493078
          );
          color: #fff;
          border-radius: 10px;
          display: flex;
          justify-content: center;
          align-items: center;
          gap: 14px;
          text-decoration: none;
          font-family: Arial, sans-serif;
          font-size: 15px;
          font-weight: bold;
          transition: all 0.3s ease;
        }

        .auth-submit:hover {
          background: linear-gradient(
            100deg,
            #69468f,
            #583681
          );
          transform: translateY(-2px);
          box-shadow: 0 8px 20px rgba(73, 48, 120, 0.2);
        }

        /* BOTTOM LINKS */

        .bottom-divider {
          margin-bottom: 22px;
        }

        .auth-switch {
          text-align: center;
          color: #665d6e;
          font-size: 14px;
          margin: 0;
        }

        .auth-switch a {
          color: #593681;
          font-weight: bold;
          text-decoration: underline;
          text-underline-offset: 3px;
        }

        .auth-switch a:hover {
          color: #b58a46;
        }

        .signup-footer {
          font-family: Arial, sans-serif;
          font-size: 10px;
          letter-spacing: 1.5px;
          color: #a59aa8;
          text-align: center;
        }

        /* RESPONSIVE DESIGN */

        @media (max-width: 900px) {

          .signup-page {
            grid-template-columns: 1fr;
          }

          .signup-visual {
            min-height: 650px;
            padding: 40px;
          }

          .auth-panel {
            min-height: 700px;
            padding: 35px 25px;
          }

        }

        @media (max-width: 500px) {

          .signup-visual {
            min-height: 600px;
            padding: 28px 23px;
          }

          .brand {
            font-size: 26px;
          }

          .signup-hero h1 {
            font-size: 42px;
          }

          .signup-hero p {
            font-size: 14px;
          }

          .auth-panel {
            padding: 28px 17px;
            gap: 40px;
          }

          .auth-form-wrap {
            padding: 30px 23px;
          }

          .auth-form-wrap h2 {
            font-size: 30px;
          }

        }

      `}</style>

    </main>
  )
}
