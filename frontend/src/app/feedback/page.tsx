"use client";

// Feedback summary: totals of clinicians' thumbs up / down and the latest
// answers marked "not helpful", so the team can review and improve them.

import Link from "next/link";
import { useEffect, useState } from "react";
import { appConfig } from "@/config/env";
import { backendUrl } from "@/config/language";
import { apiFetch } from "@/config/auth";

type Counts = { up: number; down: number };

type Summary = {
  total: number;
  up: number;
  down: number;
  satisfaction: number | null;
  byMode: Record<string, Counts>;
  byLanguage: Record<string, Counts>;
  recentDown: {
    time: string;
    question: string;
    answer: string;
    mode: string;
    language: string;
    sources: string[];
  }[];
};

const LABELS: Record<string, string> = {
  text: "Text",
  voice: "Voice",
  en: "English",
  fr: "French",
};

function CountTable({ title, data }: { title: string; data: Record<string, Counts> }) {
  const rows = Object.entries(data);
  return (
    <div className="border rounded p-3">
      <div className="font-semibold mb-2">{title}</div>
      {rows.length === 0 ? (
        <div className="text-gray-400">No data yet</div>
      ) : (
        <table className="w-full text-left">
          <thead>
            <tr className="text-gray-500">
              <th className="font-normal"></th>
              <th className="font-normal">👍</th>
              <th className="font-normal">👎</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([key, c]) => (
              <tr key={key}>
                <td>{LABELS[key] || key}</td>
                <td>{c.up}</td>
                <td>{c.down}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

export default function FeedbackPage() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch(`${backendUrl(appConfig.chatbotApiUrl)}/feedback/summary`)
      .then((res) => {
        if (res.status === 401) throw new Error("signed-out");
        return res.ok ? res.json() : Promise.reject(new Error(`HTTP ${res.status}`));
      })
      .then(setSummary)
      .catch((e) =>
        setError(
          e?.message === "signed-out"
            ? "Please sign in on the chatbot page first."
            : "Could not load feedback. Is the backend running?"
        )
      );
  }, []);

  return (
    <div className="bg-gray-50 min-h-screen flex justify-center p-4">
      <div className="w-full max-w-2xl bg-white border rounded-md shadow-lg p-6 text-sm text-gray-700 space-y-4">
        <div className="flex items-center justify-between">
          <h1 className="text-lg font-bold">Clinician feedback summary</h1>
          <Link href="/" className="text-blue-600 underline">
            Back to chatbot
          </Link>
        </div>

        {error && <div className="text-red-600">{error}</div>}
        {!summary && !error && <div className="text-gray-400">Loading…</div>}

        {summary && (
          <>
            <div className="grid grid-cols-3 gap-3 text-center">
              <div className="border rounded p-3">
                <div className="text-2xl font-bold">{summary.total}</div>
                <div className="text-gray-500">Rated answers</div>
              </div>
              <div className="border rounded p-3">
                <div className="text-2xl font-bold">
                  {summary.satisfaction === null ? "–" : `${summary.satisfaction}%`}
                </div>
                <div className="text-gray-500">Rated helpful</div>
              </div>
              <div className="border rounded p-3">
                <div className="text-2xl font-bold">
                  {summary.up} / {summary.down}
                </div>
                <div className="text-gray-500">👍 / 👎</div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <CountTable title="By mode" data={summary.byMode} />
              <CountTable title="By language" data={summary.byLanguage} />
            </div>

            <div>
              <div className="font-semibold mb-2">Latest answers marked not helpful</div>
              {summary.recentDown.length === 0 ? (
                <div className="text-gray-400">None yet</div>
              ) : (
                <div className="space-y-3">
                  {summary.recentDown.map((item, i) => (
                    <div key={`${item.time}-${i}`} className="border rounded p-3 space-y-1">
                      <div className="text-xs text-gray-400">
                        {new Date(item.time).toLocaleString()} · {LABELS[item.mode] || item.mode} ·{" "}
                        {LABELS[item.language] || item.language}
                      </div>
                      <div>
                        <span className="font-semibold">Q: </span>
                        {item.question || "(not recorded)"}
                      </div>
                      <div>
                        <span className="font-semibold">A: </span>
                        {item.answer}
                      </div>
                      {item.sources.length > 0 && (
                        <div className="text-xs text-gray-500">Sources: {item.sources.join("; ")}</div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
