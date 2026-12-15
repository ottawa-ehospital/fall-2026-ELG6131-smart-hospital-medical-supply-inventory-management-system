"use client";

import Chat from "@/components/chat";
import { Suspense, useEffect, useState } from 'react';
import VoiceCapture from "@/components/voice-capture";
import Login from "@/components/login";
import Link from "next/link";
import { appConfig } from "@/config/env";
import { Language, UI_TEXT, backendUrl, readSavedLanguage, saveLanguage } from "@/config/language";
import { SIGNED_OUT_EVENT, apiFetch, setToken } from "@/config/auth";

type AuthState =
  | { status: "checking" }
  | { status: "signedOut" }
  | { status: "signedIn"; user: string; authEnabled: boolean };

export default function Home() {
  const [showVoiceCapture, setShowVoiceCapture] = useState(false);
  const [language, setLanguage] = useState<Language>("en");
  const [auth, setAuth] = useState<AuthState>({ status: "checking" });
  const t = UI_TEXT[language];
  const base = backendUrl(appConfig.chatbotApiUrl);

  // Restore the last language choice.
  useEffect(() => {
    setLanguage(readSavedLanguage());
  }, []);

  // Check whether sign-in is on and whether this browser is already signed in.
  useEffect(() => {
    apiFetch(`${base}/auth/me`)
      .then((res) => res.json())
      .then((data) => {
        if (!data.authEnabled) setAuth({ status: "signedIn", user: "anonymous", authEnabled: false });
        else if (data.user) setAuth({ status: "signedIn", user: data.user, authEnabled: true });
        else setAuth({ status: "signedOut" });
      })
      .catch(() => setAuth({ status: "signedOut" }));

    const onSignedOut = () => {
      setShowVoiceCapture(false);
      setAuth({ status: "signedOut" });
    };
    window.addEventListener(SIGNED_OUT_EVENT, onSignedOut);
    return () => window.removeEventListener(SIGNED_OUT_EVENT, onSignedOut);
  }, [base]);

  const chooseLanguage = (next: Language) => {
    setLanguage(next);
    saveLanguage(next);
  };

  const signOut = async () => {
    try {
      await apiFetch(`${base}/auth/logout`, { method: "POST" });
    } catch {
      // Sign out locally anyway.
    }
    setToken(null);
    setShowVoiceCapture(false);
    setAuth({ status: "signedOut" });
  };

  const signedIn = auth.status === "signedIn";

  return (
    <div className="bg-gray-50 min-h-screen flex flex-col items-center justify-center p-4">
      <div className="w-[440px] flex items-center justify-end gap-1 text-xs">
        {signedIn && (
          <div className="mr-auto flex gap-3">
            <Link href="/feedback" className="text-gray-500 underline hover:text-blue-600">
              {t.feedbackSummary}
            </Link>
            <Link href="/audit" className="text-gray-500 underline hover:text-blue-600">
              {t.auditLog}
            </Link>
          </div>
        )}
        {(["en", "fr"] as Language[]).map((code) => (
          <button
            key={code}
            onClick={() => chooseLanguage(code)}
            className={`px-3 py-1 rounded border ${
              language === code
                ? "bg-blue-600 text-white border-blue-600"
                : "bg-white text-gray-600 hover:bg-gray-100"
            }`}
          >
            {code === "en" ? "English" : "Français"}
          </button>
        ))}
      </div>

      {auth.status === "signedIn" && auth.authEnabled && (
        <div className="w-[440px] flex justify-end items-center gap-2 text-xs text-gray-500 mt-1">
          <span>
            {t.signedInAs} <span className="font-semibold">{auth.user}</span>
          </span>
          <button onClick={signOut} className="underline hover:text-blue-600">
            {t.signOut}
          </button>
        </div>
      )}

      <div className="w-[440px] shadow-lg border rounded-md bg-white m-4 mt-2">
        {auth.status === "checking" && <div className="p-6 text-sm text-gray-400">{t.checking}</div>}
        {auth.status === "signedOut" && (
          <Login
            language={language}
            onSignedIn={(user) => setAuth({ status: "signedIn", user, authEnabled: true })}
          />
        )}
        {signedIn && (
          <Suspense fallback={<div>Loading chat...</div>}>
            {showVoiceCapture ? (
              <VoiceCapture language={language} onClose={() => setShowVoiceCapture(false)} />
            ) : (
              <Chat language={language} onMicClick={() => setShowVoiceCapture(true)} />
            )}
          </Suspense>
        )}
      </div>
    </div>
  );
}
