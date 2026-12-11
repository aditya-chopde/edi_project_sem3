'use client'

import Link from 'next/link'
import { ArrowLeft, BookOpen } from 'lucide-react'
import { AuthForm } from '@/components/auth-form'
import { ThemeToggle } from '@/components/theme-toggle'

export default function SignInPage() {
  return (
    <main className="auth-shell">
      <div className="auth-visual">
        <Link href="/" className="brand">
          <span className="brand-mark"><BookOpen /></span>
          <span className="brand-text">
            <span className="brand-title">ITIHASA <em>AI</em></span>
            <span className="brand-subtitle">HISTORY · KNOWLEDGE · DISCOVERY</span>
          </span>
        </Link>
        <div className="auth-visual-copy">
          <span className="section-kicker">RETURN TO THE ARCHIVE</span>
          <h1>Your next question starts <em>here.</em></h1>
          <p>
            Continue exploring historical knowledge across languages, scripts,
            and centuries with evidence-grounded citations.
          </p>
        </div>
        <span className="auth-caption">
          “The past is not behind us. It is beneath us.”
        </span>
      </div>

      <section className="auth-panel">
        <div className="auth-panel-top">
          <Link href="/" className="back-link">
            <ArrowLeft /> Back to home
          </Link>
          <ThemeToggle />
        </div>

        <div className="auth-form-wrap">
          <span className="section-kicker">WELCOME BACK</span>
          <h2>Sign in to Itihasa</h2>
          <p className="auth-intro">Pick up your research where you left off.</p>
          <AuthForm mode="login" />
          <p className="auth-switch">
            New to Itihasa? <Link href="/auth/sign-up">Create an account</Link>
          </p>
        </div>
      </section>
    </main>
  )
}
