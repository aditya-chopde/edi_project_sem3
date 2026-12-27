"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, LoaderCircle } from "lucide-react";
import { api } from "@/lib/api";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "register") {
        await api.auth.register(username, password);
      } else {
        await api.auth.login(username, password);
      }
      router.replace("/workspace");
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Authentication failed. Please try again.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={submit}>
      <label htmlFor="auth-username">
        Username
        <input
          id="auth-username"
          autoComplete="username"
          autoCapitalize="none"
          minLength={3}
          maxLength={32}
          pattern="[A-Za-z0-9_.-]+"
          placeholder="Your username"
          required
          type="text"
          value={username}
          onChange={(event) => setUsername(event.target.value)}
        />
      </label>
      <label htmlFor="auth-password">
        Password
        <input
          id="auth-password"
          autoComplete={mode === "register" ? "new-password" : "current-password"}
          minLength={8}
          maxLength={128}
          placeholder="At least 8 characters"
          required
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
      </label>
      {error && <p className="auth-error" role="alert">{error}</p>}
      <button className="auth-submit" disabled={submitting} type="submit">
        {submitting ? (
          <>
            <LoaderCircle className="auth-spinner" aria-hidden="true" size={16} />
            {mode === "register" ? "Creating account…" : "Signing in…"}
          </>
        ) : (
          <>
            {mode === "register" ? "Create account" : "Sign in"}
            <ArrowRight data-icon="inline-end" />
          </>
        )}
      </button>
    </form>
  );
}
