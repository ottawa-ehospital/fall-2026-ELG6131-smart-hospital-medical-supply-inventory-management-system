"use client";

import { useEnsureRegeneratorRuntime } from "@/app/hook/useEnsureRegeneratorRuntime";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/card";
import { ScrollArea } from "@/components/scroll-area";
import { useSearchParams } from "next/navigation";
import { assistantInstructions } from "@/config/assistant";
import { Language, Rating, UI_TEXT, languageInstruction, sendFeedback } from "@/config/language";
import { apiFetch } from "@/config/auth";
import { appConfig } from "@/config/env";
import { useEffect, useRef, useState } from "react";
import Bubble from "./chat/message";
import SendForm from "./chat/chat-form";
import LZString from "lz-string";

// A chat message; answers also keep what is needed for clinician feedback.
interface ChatMessage {
  id: string;
  role: string;
  content: string;
  question?: string;
  answer?: string;
  sources?: string[];
  responseId?: string | null;
  rating?: Rating | null;
}

// Record returned by the backend for a patient summary (straight from the database).
type DbRow = Record<string, string | number | boolean | null>;
interface PatientRecord {
  patient: { patient_id: number; name: string; dob?: string | null; gender?: string | null };
  medicalHistory: DbRow[];
  diagnoses: DbRow[];
  familyHistory: DbRow[];
}

type Text = (typeof UI_TEXT)[Language];

function day(value: unknown): string {
  return typeof value === "string" ? value.slice(0, 10) : String(value ?? "");
}

// Build the patient summary message: database facts first, then the cited evidence.
function formatPatientSummary(
  record: PatientRecord,
  summary: string,
  sourceText: string,
  t: Text
): string {
  const p = record.patient;
  const list = (rows: DbRow[], format: (r: DbRow) => string) =>
    rows.length ? rows.map(format).join("; ") : t.noneRecorded;
  const history = list(record.medicalHistory, (r) => {
    const details = [r.severity, r.status, r.diagnosis_date ? `${t.since} ${day(r.diagnosis_date)}` : null]
      .filter(Boolean)
      .join(", ");
    const followUp = r.followup_required === true || r.followup_required === 1 ? `, ${t.followUp}` : "";
    return `${r.condition}${details ? ` (${details}${followUp})` : ""}`;
  });
  const diagnoses = list(record.diagnoses, (r) =>
    `${r.diagnosis_description || r.diagnosis_code} (${r.diagnosis_code}${r.diagnosis_date ? `, ${day(r.diagnosis_date)}` : ""})`
  );
  const family = list(record.familyHistory, (r) => `${r.relation}: ${r.condition}`);
  return [
    `**${t.recordHeading}** _(${t.fromDatabase})_`,
    `- **${t.name}:** ${p.name} (ID ${p.patient_id}) · **${t.dob}:** ${day(p.dob)} · **${t.gender}:** ${p.gender ?? ""}`,
    `- **${t.medicalHistory}:** ${history}`,
    `- **${t.diagnoses}:** ${diagnoses}`,
    `- **${t.familyHistory}:** ${family}`,
    "",
    `**${t.evidenceHeading}** _(${t.fromKnowledgeBase})_`,
    summary,
    ...(sourceText ? ["", `_${t.sources}: ${sourceText}_`] : []),
  ].join("\n");
}

interface ChatProps {
  onMicClick: () => void;
  language: Language;
}

export default function Chat({ onMicClick, language }: ChatProps) {
  const t = UI_TEXT[language];
  const searchParams = useSearchParams();
  const share = searchParams.get("share");

  const [messages, setMessages] = useState<ChatMessage[]>(
    share
      ? JSON.parse(LZString.decompressFromEncodedURIComponent(share) || "[]")
      : [
          {
            id: "initialai",
            role: "assistant",
            content:
              "Hi, I'm the eHospital mental health assistant. Ask me about depression, or look up a patient record. How can I help?",
          },
        ]
  );

  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  // Patient summary panel.
  const [summaryOpen, setSummaryOpen] = useState(false);
  const [summaryQuery, setSummaryQuery] = useState("");
  const scrollAreaRef = useRef<HTMLDivElement | null>(null);
  // ID of the last answer, sent with the next question so follow-ups keep context.
  const lastResponseIdRef = useRef<string | null>(null);

  useEnsureRegeneratorRuntime();

  useEffect(() => {
    if (scrollAreaRef.current) {
      scrollAreaRef.current.scrollTo({
        top: scrollAreaRef.current.scrollHeight,
        behavior: "smooth",
      });
    }
  }, [messages]);

  useEffect(() => {
    const voiceResponse = localStorage.getItem("voice-chatbot-response");
    if (voiceResponse) {
      const botMessage = {
        id: Date.now().toString(),
        role: "assistant",
        content: voiceResponse,
      };
      setMessages((prev) => [...prev, botMessage]);
      localStorage.removeItem("voice-chatbot-response");
    }
  }, []);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!input.trim()) return;

    const userMessage = {
      id: Date.now().toString(),
      role: "user",
      content: input,
    };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setIsLoading(true);

    try {
      const response = await apiFetch(appConfig.chatbotApiUrl,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            message: input,
            instructions: assistantInstructions + languageInstruction(language),
            language,
            mode: "text",
            ...(lastResponseIdRef.current
              ? { previous_response_id: lastResponseIdRef.current }
              : {}),
          }),
        }
      );

      const data = await response.json();
      if (typeof data.response_id === "string") {
        lastResponseIdRef.current = data.response_id;
      }
      const links: { label: string; url: string | null }[] = Array.isArray(data.source_links)
        ? data.source_links
        : (Array.isArray(data.sources) ? data.sources : []).map((label: string) => ({ label, url: null }));
      const sourceText = links
        .map((s) => (s.url ? `[${s.label}](${s.url})` : s.label))
        .join("; ");
      const answer: string =
        data.response || data.error || t.error;
      const botMessage: ChatMessage = {
        id: Date.now().toString(),
        role: "assistant",
        content: links.length ? `${answer}\n\n_${t.sources}: ${sourceText}_` : answer,
        question: userMessage.content,
        answer,
        sources: links.map((s) => s.label),
        responseId: typeof data.response_id === "string" ? data.response_id : null,
        rating: null,
      };
      setMessages((prev) => [...prev, botMessage]);
    } catch (error) {
      console.error("Chatbot API Error:", error);
    } finally {
      setIsLoading(false);
    }
  }

  // Evidence-linked patient summary: database record + cited evidence.
  async function handlePatientSummary(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = summaryQuery.trim();
    if (!query || isLoading) return;
    const isId = /^\d+$/.test(query);
    const request = `${t.summaryRequest} ${query}`;
    setMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: "user", content: request }]);
    setSummaryQuery("");
    setSummaryOpen(false);
    setIsLoading(true);
    try {
      const res = await apiFetch(appConfig.chatbotApiUrl.replace(/\/chatbot\/?$/, "/patient-summary"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...(isId ? { patient_id: Number(query) } : { patient_name: query }),
          language,
        }),
      });
      const data = await res.json();
      let content: string;
      let answer: string | undefined;
      let sources: string[] = [];
      if (!res.ok) {
        content = data.error || t.error;
      } else if (!data.found) {
        const candidates: { patient_id: number; name: string }[] = data.candidates || [];
        content = candidates.length
          ? `${t.multipleMatches}\n${candidates.map((c) => `- ${c.name} (ID ${c.patient_id})`).join("\n")}`
          : t.notFoundPatient;
      } else {
        const links: { label: string; url: string | null }[] = data.source_links || [];
        const sourceText = links.map((l) => (l.url ? `[${l.label}](${l.url})` : l.label)).join("; ");
        content = formatPatientSummary(
          data.record,
          data.under_18 ? `**⚠ ${data.summary}**` : data.summary,
          sourceText,
          t
        );
        answer = data.summary;
        sources = links.map((l) => l.label);
      }
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content,
          question: request,
          answer,
          sources,
          responseId: data.response_id ?? null,
          rating: null,
        },
      ]);
    } catch (error) {
      console.error("Patient summary error:", error);
      setMessages((prev) => [...prev, { id: `a-${Date.now()}`, role: "assistant", content: t.error }]);
    } finally {
      setIsLoading(false);
    }
  }

  // Thumbs up / down on an answer: update the screen and send it to the backend.
  function rateAnswer(message: ChatMessage, rating: Rating) {
    setMessages((prev) => prev.map((m) => (m.id === message.id ? { ...m, rating } : m)));
    sendFeedback(appConfig.chatbotApiUrl, {
      feedback_id: message.id,
      rating,
      mode: "text",
      language,
      question: message.question,
      answer: message.answer,
      sources: message.sources,
      response_id: message.responseId,
    });
  }

  return (
    <Card className="w-full max-w-md md:max-w-lg lg:max-w-xl h-[550px] sm:h-[750px] flex flex-col">
      <CardHeader className="py-2 sm:py-3 shrink-0">
        <div className="flex flex-row items-start justify-between max-w-[100%]">
          <CardTitle className="text-lg">{t.title}</CardTitle>
          <button
            type="button"
            onClick={() => setSummaryOpen((open) => !open)}
            className="text-xs border rounded px-2 py-1 text-gray-600 hover:bg-gray-100 whitespace-nowrap"
          >
            {t.patientSummary}
          </button>
        </div>
        <CardDescription className="leading-snug">
          {t.subtitle}
        </CardDescription>
        {summaryOpen && (
          <form onSubmit={handlePatientSummary} className="flex gap-2 pt-2">
            <input
              autoFocus
              value={summaryQuery}
              onChange={(e) => setSummaryQuery(e.target.value)}
              placeholder={t.summaryPlaceholder}
              className="flex-1 border rounded px-2 py-1 text-sm"
            />
            <button
              type="submit"
              disabled={isLoading || !summaryQuery.trim()}
              className="text-sm bg-blue-600 hover:bg-blue-700 text-white rounded px-3 py-1 disabled:opacity-50"
            >
              {t.generate}
            </button>
          </form>
        )}
      </CardHeader>
      <CardContent className="flex-grow min-h-0 overflow-hidden p-0">
        <ScrollArea
          ref={scrollAreaRef}
          className="h-full overflow-y-auto w-full space-y-4 px-4"
        >
          {messages.map((message) => (
            <Bubble
              key={message.id}
              message={
                message.id === "initialai" ? { ...message, content: t.greeting } : message
              }
              youLabel={t.you}
              feedback={
                message.role === "assistant" && message.answer
                  ? {
                      rating: message.rating ?? null,
                      onRate: (rating) => rateAnswer(message, rating),
                      helpfulLabel: t.helpful,
                      notHelpfulLabel: t.notHelpful,
                      thanksLabel: t.thanks,
                    }
                  : undefined
              }
            />
          ))}
        </ScrollArea>
      </CardContent>
      <CardFooter className="mt-auto shrink-0 border-t p-4">
        <SendForm
          input={input}
          handleSubmit={handleSubmit}
          isLoading={isLoading}
          handleInputChange={(e) => setInput(e.target.value)}
          onMicClick={onMicClick}
          placeholder={t.placeholder}
          sendLabel={t.send}
          loadingLabel={t.loading}
        />
      </CardFooter>
    </Card>
  );
}
