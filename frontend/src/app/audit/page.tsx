"use client";

// Audit log: who asked what and when, which patient records were looked up,
// whether the crisis check fired, and which sources were cited.

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { appConfig } from "@/config/env";
import { backendUrl } from "@/config/language";
import { apiFetch } from "@/config/auth";

type AuditEntry = {
  time: string;
  event: "question" | "patient_summary" | "login" | "login_failed" | "logout";
  user: string;
  mode?: string;
  language?: string;
  question?: string;
  outcome?: "answered" | "crisis" | "error" | "not_found";
  answer_preview?: string;
  patient_lookups?: { tool: string; args: Record<string, unknown> }[];
  used_knowledge_base?: boolean;
  sources?: string[];
  scope_note?: boolean;
  error?: string;
};

type Filter = "all" | "patients" | "crisis" | "signins";

const EVENT_LABELS: Record<string, string> = {
  question: "Question",
  patient_summary: "Patient summary",
  login: "Signed in",
  login_failed: "Failed sign-in",
  logout: "Signed out",
};

function describeLookup(lookup: { tool: string; args: Record<string, unknown> }) {
  const args = Object.entries(lookup.args || {})
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]) => `${k}=${v}`)
    .join(", ");
  return `${lookup.tool}(${args})`;
}

export default function AuditPage() {
  const [entries, setEntries] = useState<AuditEntry[] | null>(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState<Filter>("all");

  useEffect(() => {
    apiFetch(`${backendUrl(appConfig.chatbotApiUrl)}/audit?limit=300`)
      .then((res) => {
        if (res.status === 401) throw new Error("signed-out");
        return res.ok ? res.json() : Promise.reject(new Error(`HTTP ${res.status}`));
      })
      .then((data) => setEntries(data.entries || []))
      .catch((e) =>
        setError(
          e?.message === "signed-out"
            ? "Please sign in on the chatbot page first."
            : "Could not load the audit log. Is the backend running?"
        )
      );
  }, []);

  const shown = useMemo(() => {
    if (!entries) return [];
    switch (filter) {
      case "patients":
        return entries.filter((e) => (e.patient_lookups || []).length > 0);
      case "crisis":
        return entries.filter((e) => e.outcome === "crisis");
      case "signins":
        return entries.filter((e) => e.event === "login" || e.event === "login_failed" || e.event === "logout");
      default:
        return entries;
    }
  }, [entries, filter]);

  const filters: { key: Filter; label: string }[] = [
    { key: "all", label: "All" },
    { key: "patients", label: "Patient lookups" },
    { key: "crisis", label: "Crisis check" },
    { key: "signins", label: "Sign-ins" },
  ];

  return (
    <div className="bg-gray-50 min-h-screen flex justify-center p-4">
      <div className="w-full max-w-4xl bg-white border rounded-md shadow-lg p-6 text-sm text-gray-700 space-y-4">
        <div className="flex items-center justify-between">
          <h1 className="text-lg font-bold">Audit log</h1>
          <Link href="/" className="text-blue-600 underline">
            Back to chatbot
          </Link>
        </div>
        <p className="text-xs text-gray-500">
          Every question, patient record lookup and sign-in is recorded with the time and the signed-in user.
        </p>

        <div className="flex gap-2">
          {filters.map((f) => (
            <button
              key={f.key}
              onClick={() => setFilter(f.key)}
              className={`px-3 py-1 rounded border text-xs ${
                filter === f.key ? "bg-blue-600 text-white border-blue-600" : "bg-white hover:bg-gray-100"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        {error && <div className="text-red-600">{error}</div>}
        {!entries && !error && <div className="text-gray-400">Loading…</div>}
        {entries && shown.length === 0 && <div className="text-gray-400">No entries</div>}

        {shown.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-gray-500 border-b">
                <tr>
                  <th className="py-2 pr-3 font-normal">Time</th>
                  <th className="py-2 pr-3 font-normal">User</th>
                  <th className="py-2 pr-3 font-normal">Event</th>
                  <th className="py-2 pr-3 font-normal">Question</th>
                  <th className="py-2 pr-3 font-normal">Patient lookups</th>
                  <th className="py-2 pr-3 font-normal">Evidence</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((e, i) => (
                  <tr key={`${e.time}-${i}`} className="border-b align-top">
                    <td className="py-2 pr-3 whitespace-nowrap">{new Date(e.time).toLocaleString()}</td>
                    <td className="py-2 pr-3">{e.user}</td>
                    <td className="py-2 pr-3">
                      {e.event === "question" ? (
                        <>
                          <span
                            className={
                              e.outcome === "crisis"
                                ? "text-red-600 font-semibold"
                                : e.outcome === "error"
                                ? "text-orange-600"
                                : ""
                            }
                          >
                            {e.outcome === "crisis" ? "Crisis check" : e.outcome === "error" ? "Error" : "Answered"}
                          </span>
                          <div className="text-gray-400">
                            {e.mode === "voice" ? "Voice" : "Text"} · {e.language === "fr" ? "FR" : "EN"}
                          </div>
                        </>
                      ) : e.event === "patient_summary" ? (
                        <>
                          <span className={e.outcome === "error" ? "text-orange-600" : "text-blue-700"}>
                            Patient summary
                          </span>
                          <div className="text-gray-400">
                            {e.outcome === "not_found" ? "Not found" : e.outcome === "error" ? "Error" : "Answered"} ·{" "}
                            {e.language === "fr" ? "FR" : "EN"}
                          </div>
                        </>
                      ) : (
                        <span className={e.event === "login_failed" ? "text-orange-600" : ""}>
                          {EVENT_LABELS[e.event] || e.event}
                        </span>
                      )}
                    </td>
                    <td className="py-2 pr-3 max-w-xs">{e.question || ""}</td>
                    <td className="py-2 pr-3">
                      {(e.patient_lookups || []).map((l, j) => (
                        <div key={j} className="font-mono">
                          {describeLookup(l)}
                        </div>
                      ))}
                    </td>
                    <td className="py-2 pr-3 max-w-xs text-gray-500">
                      {(e.sources || []).map((s) => s.split(":")[0]).join(", ")}
                      {e.scope_note && <div>+ adult-scope note</div>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
