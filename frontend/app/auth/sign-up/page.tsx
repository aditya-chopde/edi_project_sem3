'use client'

import Link from 'next/link'
import { ArrowLeft, BookOpen } from 'lucide-react'
import { AuthForm } from '@/components/auth-form'
import { ThemeToggle } from '@/components/theme-toggle'

export default function SignUpPage() {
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
          <span className="section-kicker">MAKE A CONNECTION</span>
          <h1>Give your research room to <em>grow.</em></h1>
          <p>
            Save questions, inspect primary sources, and return to the
            historical threads that matter.
          </p>
        </div>
        <div className="auth-feature-list">
          <span>Cross-lingual discovery</span>
          <span>Evidence you can inspect</span>
          <span>A workspace for long-form research</span>
        </div>
      </div>

      <section className="auth-panel">
        <div className="auth-panel-top">
          <Link href="/" className="back-link">
            <ArrowLeft /> Back to home
          </Link>
          <ThemeToggle />
        </div>

        <div className="auth-form-wrap">
          <span className="section-kicker">GET STARTED</span>
          <h2>Create your account</h2>
          <p className="auth-intro">
            Join a quieter, deeper way to search the past.
          </p>
          <AuthForm mode="register" />
          <p className="auth-switch">
            Already have an account? <Link href="/auth/sign-in">Sign in</Link>
          </p>
        </div>
      </section>
    </main>
  )
}
