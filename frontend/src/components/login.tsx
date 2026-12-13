"use client";

// Sign-in form shown before the chatbot.

import { useState } from "react";
import { appConfig } from "@/config/env";
import { Language, UI_TEXT, backendUrl } from "@/config/language";
import { setToken } from "@/config/auth";

interface LoginProps {
  language: Language;
  onSignedIn: (user: string) => void;
}

export default function Login({ language, onSignedIn }: LoginProps) {
  const t = UI_TEXT[language];
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await fetch(`${backendUrl(appConfig.chatbotApiUrl)}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(t.wrongPassword);
        return;
      }
      setToken(data.token);
      setPassword("");
      onSignedIn(data.user);
    } catch {
      setError(t.backendDown);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="p-6 space-y-4 text-sm text-gray-700">
      <div>
        <div className="text-lg font-semibold">{t.title}</div>
        <div className="text-gray-500">{t.subtitle}</div>
      </div>
      <label className="block">
        <span className="block mb-1">{t.username}</span>
        <input
          className="w-full border rounded px-3 py-2"
          autoComplete="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          required
        />
      </label>
      <label className="block">
        <span className="block mb-1">{t.password}</span>
        <input
          className="w-full border rounded px-3 py-2"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
      </label>
      {error && <div className="text-red-600">{error}</div>}
      <button
        type="submit"
        disabled={busy}
        className="w-full bg-blue-600 hover:bg-blue-700 text-white font-semibold py-2 rounded disabled:opacity-50"
      >
        {busy ? t.checking : t.signIn}
      </button>
      <div className="text-xs text-gray-400">{t.signInNote}</div>
    </form>
  );
}
