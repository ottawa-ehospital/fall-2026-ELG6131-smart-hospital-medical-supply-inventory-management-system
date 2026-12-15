"use client";

/**
 * Voice chat (browser speech version).
 *
 * The original version used OpenAI's beta Realtime API, which no longer accepts
 * the old request format. This version uses the browser's built-in speech
 * recognition (Chrome) to turn speech into text, sends the text to the same
 * /chatbot endpoint as text chat (so knowledge-base search works for voice too),
 * then reads the answer aloud with the browser's speech synthesis.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { Avatar } from "./avatar";
import { appConfig } from "@/config/env";
import { assistantInstructions } from "@/config/assistant";
import { Language, Rating, SPEECH_LANG, UI_TEXT, languageInstruction, sendFeedback } from "@/config/language";
import { FeedbackButtons } from "./chat/message";
import { apiFetch } from "@/config/auth";

interface VoiceCaptureProps {
  onClose: () => void;
  language: Language;
}

type Status = "idle" | "listening" | "thinking" | "speaking" | "unsupported";

interface VoiceMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: { label: string; url: string | null }[];
  // For clinician feedback on answers.
  question?: string;
  responseId?: string | null;
  rating?: Rating | null;
}


// Backend text-to-speech endpoints, next to /chatbot.
const TTS_BASE_URL = appConfig.chatbotApiUrl.replace(/\/chatbot\/?$/, "/tts");

function voiceInstructions(language: Language): string {
  return `${assistantInstructions}${languageInstruction(language)}
- This answer will be read aloud to the user. Keep it under 50 words, in at most three short sentences, and do not use markdown, lists or symbols.`;
}

// Remove citation markers and hidden characters left by the model.
function stripMarkers(text: string): string {
  return text
    .replace(/【[^】]*】/g, "")
    .replace(/[\uE000-\uF8FF]/g, "")
    .replace(/[ \t]+([.,;:!?])/g, "$1");
}

// Remove markdown and citation markers so they are not read aloud.
function cleanForSpeech(text: string): string {
  return stripMarkers(text)
    .replace(/\[[^\]]*\]\([^)]*\)/g, "")
    .replace(/[*_#`>]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export default function VoiceCapture({ onClose, language }: VoiceCaptureProps) {
  const t = UI_TEXT[language];

  const [status, setStatus] = useState<Status>("idle");
  const [messages, setMessages] = useState<VoiceMessage[]>([]);
  const [interim, setInterim] = useState("");
  const [autoListen, setAutoListen] = useState(true);
  const [errorText, setErrorText] = useState("");
  const [naturalVoice, setNaturalVoice] = useState(true);

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const recognitionRef = useRef<any>(null);
  const autoListenRef = useRef(true);
  const activeRef = useRef(true);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  // ID of the last answer, sent with the next question so follow-ups keep context.
  const lastResponseIdRef = useRef<string | null>(null);
  // Natural-voice playback state.
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const speakTokenRef = useRef(0);
  const naturalVoiceRef = useRef(true);
  // Current language for callbacks created once (speech recognition handlers).
  const languageRef = useRef<Language>(language);
  useEffect(() => {
    languageRef.current = language;
    if (recognitionRef.current) recognitionRef.current.lang = SPEECH_LANG[language];
  }, [language]);

  useEffect(() => {
    autoListenRef.current = autoListen;
  }, [autoListen]);

  useEffect(() => {
    naturalVoiceRef.current = naturalVoice;
  }, [naturalVoice]);

  // Stop any answer that is playing (natural voice or browser voice).
  const stopAudio = useCallback(() => {
    const audio = audioRef.current;
    if (audio) {
      audioRef.current = null;
      audio.pause();
      // Let the playback loop finish; it sees the speak token changed and stops.
      audio.dispatchEvent(new Event("ended"));
    }
    if (typeof window !== "undefined") window.speechSynthesis?.cancel();
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, interim]);

  const startListening = useCallback(() => {
    const recognition = recognitionRef.current;
    if (!recognition || !activeRef.current) return;
    setErrorText("");
    setInterim("");
    try {
      recognition.start();
      setStatus("listening");
    } catch {
      // start() throws if recognition is already running; ignore.
    }
  }, []);

  // Called when an answer has finished playing.
  const finishSpeaking = useCallback(() => {
    if (!activeRef.current) return;
    setStatus("idle");
    if (autoListenRef.current) startListening();
  }, [startListening]);

  // Backup: the browser's built-in voice.
  const speakWithBrowser = useCallback(
    (text: string) => {
      if (typeof window === "undefined" || !window.speechSynthesis) {
        setStatus("idle");
        return;
      }
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = SPEECH_LANG[languageRef.current];
      utterance.rate = 1;
      utterance.onend = finishSpeaking;
      utterance.onerror = () => {
        if (activeRef.current) setStatus("idle");
      };
      setStatus("speaking");
      window.speechSynthesis.speak(utterance);
    },
    [finishSpeaking]
  );

  // Main voice: natural speech from OpenAI, streamed so it starts playing as soon as
  // the first audio arrives. Falls back to the browser voice if anything fails.
  // onStart is called when the voice actually begins (used to show the text in sync).
  const speak = useCallback(
    async (rawText: string, onStart?: () => void) => {
      const text = cleanForSpeech(rawText);
      const token = ++speakTokenRef.current;
      stopAudio();
      const stillCurrent = () => token === speakTokenRef.current && activeRef.current;
      const fallback = () => {
        onStart?.();
        speakWithBrowser(text);
      };

      if (!naturalVoiceRef.current) {
        fallback();
        return;
      }

      try {
        const prep = await apiFetch(`${TTS_BASE_URL}/prepare`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
        });
        if (!prep.ok) throw new Error(`TTS prepare failed (${prep.status})`);
        const { id } = await prep.json();
        if (!stillCurrent()) return;

        const audio = new Audio(`${TTS_BASE_URL}/stream/${encodeURIComponent(id)}`);
        audioRef.current = audio;
        let started = false;
        audio.onplaying = () => {
          if (started) return;
          started = true;
          setStatus("speaking");
          onStart?.();
        };
        const result = await new Promise<"done" | "failed">((resolve) => {
          audio.onended = () => resolve("done");
          audio.onerror = () => resolve(started ? "done" : "failed");
          audio.play().catch(() => resolve(started ? "done" : "failed"));
        });
        if (!stillCurrent()) return;
        audioRef.current = null;
        if (result === "failed") throw new Error("Audio playback failed");
        finishSpeaking();
      } catch (error) {
        console.warn("Natural voice unavailable, using browser voice:", error);
        if (stillCurrent()) fallback();
      }
    },
    [finishSpeaking, speakWithBrowser, stopAudio]
  );

  const askChatbot = useCallback(
    async (question: string) => {
      setStatus("thinking");
      try {
        const response = await apiFetch(appConfig.chatbotApiUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            message: question,
            instructions: voiceInstructions(languageRef.current),
            language: languageRef.current,
            mode: "voice",
            ...(lastResponseIdRef.current
              ? { previous_response_id: lastResponseIdRef.current }
              : {}),
          }),
        });
        const data = await response.json();
        if (!response.ok) {
          throw new Error(data?.error || `Request failed (${response.status})`);
        }
        const answer: string = data.response || UI_TEXT[languageRef.current].noAnswer;
        if (typeof data.response_id === "string") {
          lastResponseIdRef.current = data.response_id;
        }
        const sources: { label: string; url: string | null }[] = Array.isArray(data.source_links)
          ? data.source_links
          : (Array.isArray(data.sources) ? data.sources : []).map((label: string) => ({ label, url: null }));
        if (!activeRef.current) return;
        // Show the text when the voice starts, so reading and listening stay in sync
        // (or after 4 seconds at the latest, if the audio is slow).
        let shown = false;
        const showAnswer = () => {
          if (shown || !activeRef.current) return;
          shown = true;
          setMessages((prev) => [
            ...prev,
            {
              id: `a-${Date.now()}`,
              role: "assistant",
              content: stripMarkers(answer),
              sources,
              question,
              responseId: typeof data.response_id === "string" ? data.response_id : null,
              rating: null,
            },
          ]);
        };
        setTimeout(showAnswer, 4000);
        speak(answer, showAnswer);
      } catch (error) {
        console.error("Voice chatbot error:", error);
        if (!activeRef.current) return;
        setErrorText(UI_TEXT[languageRef.current].backendDown);
        setStatus("idle");
      }
    },
    [speak]
  );

  // Set up speech recognition once.
  useEffect(() => {
    activeRef.current = true;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const w = window as any;
    const SpeechRecognitionImpl = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!SpeechRecognitionImpl) {
      setStatus("unsupported");
      return;
    }

    const recognition = new SpeechRecognitionImpl();
    recognition.lang = SPEECH_LANG[languageRef.current];
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;

    let finalText = "";

    recognition.onstart = () => {
      finalText = "";
    };

    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    recognition.onresult = (event: any) => {
      let interimText = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const transcript = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          finalText += transcript;
        } else {
          interimText += transcript;
        }
      }
      setInterim(interimText);
    };

    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    recognition.onerror = (event: any) => {
      // Ignore events from an earlier recognizer that has been replaced.
      if (recognitionRef.current !== recognition) return;
      if (event.error === "no-speech" || event.error === "aborted") return;
      if (event.error === "not-allowed") {
        setErrorText(UI_TEXT[languageRef.current].micBlocked);
      } else {
        setErrorText(`${UI_TEXT[languageRef.current].speechError}: ${event.error}`);
      }
    };

    recognition.onend = () => {
      if (!activeRef.current || recognitionRef.current !== recognition) return;
      setInterim("");
      const question = finalText.trim();
      if (question) {
        setMessages((prev) => [
          ...prev,
          { id: `u-${Date.now()}`, role: "user", content: question },
        ]);
        askChatbot(question);
      } else {
        setStatus("idle");
      }
    };

    recognitionRef.current = recognition;
    startListening();

    return () => {
      activeRef.current = false;
      try {
        recognition.abort();
      } catch {
        // ignore
      }
      speakTokenRef.current++;
      stopAudio();
    };
  }, [askChatbot, startListening, stopAudio]);

  const stopAll = useCallback(() => {
    try {
      recognitionRef.current?.stop();
    } catch {
      // ignore
    }
    speakTokenRef.current++;
    stopAudio();
    setStatus("idle");
  }, [stopAudio]);

  const handleBack = useCallback(() => {
    activeRef.current = false;
    try {
      recognitionRef.current?.abort();
    } catch {
      // ignore
    }
    speakTokenRef.current++;
    stopAudio();
    onClose();
  }, [onClose, stopAudio]);

  // Thumbs up / down on a spoken answer.
  const rateAnswer = (message: VoiceMessage, rating: Rating) => {
    setMessages((prev) => prev.map((m) => (m.id === message.id ? { ...m, rating } : m)));
    sendFeedback(appConfig.chatbotApiUrl, {
      feedback_id: message.id,
      rating,
      mode: "voice",
      language,
      question: message.question,
      answer: message.content,
      sources: (message.sources || []).map((s) => s.label),
      response_id: message.responseId,
    });
  };

  const statusLabel: Record<Status, string> = {
    idle: t.statusIdle,
    listening: t.statusListening,
    thinking: t.statusThinking,
    speaking: t.statusSpeaking,
    unsupported: t.statusUnsupported,
  };

  const mainButton = (() => {
    if (status === "listening") {
      return { label: t.stopListening, onClick: stopAll };
    }
    if (status === "speaking") {
      return { label: t.stopSpeaking, onClick: stopAll };
    }
    return { label: t.tapToSpeak, onClick: startListening };
  })();

  return (
    <div className="flex flex-col h-[550px] sm:h-[750px]">
      <div className="flex-grow overflow-y-auto p-2 sm:p-4">
        <div className="space-y-6 py-2">
          {messages.length === 0 && !interim && (
            <div className="text-gray-500 text-sm">
              {t.voiceExample}
            </div>
          )}

          {messages.map((message) => (
            <div className="flex gap-3 my-4 text-gray-600 text-sm" key={message.id}>
              <Avatar className="w-8 h-8">
                <div className="rounded-full bg-gray-100 border w-8 h-8 flex items-center justify-center text-xs font-semibold">
                  {message.role === "assistant" ? "AI" : t.you}
                </div>
              </Avatar>
              <div className="flex-1">
                <div className="font-semibold mb-1">
                  {message.role === "user" ? t.you : "AI"}
                </div>
                <div className="whitespace-pre-wrap break-words leading-relaxed">
                  {message.content}
                </div>
                {message.sources && message.sources.length > 0 && (
                  <div className="mt-2 text-xs italic text-gray-500">
                    Sources:{" "}
                    {message.sources.map((src, i) => (
                      <span key={src.label}>
                        {i > 0 && "; "}
                        {src.url ? (
                          <a href={src.url} target="_blank" rel="noopener noreferrer" className="underline">
                            {src.label}
                          </a>
                        ) : (
                          src.label
                        )}
                      </span>
                    ))}
                  </div>
                )}
                {message.role === "assistant" && (
                  <FeedbackButtons
                    rating={message.rating ?? null}
                    onRate={(rating) => rateAnswer(message, rating)}
                    helpfulLabel={t.helpful}
                    notHelpfulLabel={t.notHelpful}
                    thanksLabel={t.thanks}
                  />
                )}
              </div>
            </div>
          ))}

          {interim && (
            <div className="flex gap-3 my-4 text-gray-400 text-sm italic">
              <div className="w-8" />
              <div className="flex-1">{interim}</div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>
      </div>

      <div className="p-4 border-t text-center space-y-3">
        <div
          className={`text-sm ${
            status === "listening" ? "text-blue-600 font-semibold" : "text-gray-600"
          }`}
        >
          {statusLabel[status]}
        </div>
        {errorText && <div className="text-sm text-red-600">{errorText}</div>}

        {status !== "unsupported" && (
          <button
            onClick={mainButton.onClick}
            disabled={status === "thinking"}
            className={`w-full font-semibold py-3 px-4 rounded text-white ${
              status === "listening"
                ? "bg-red-500 hover:bg-red-600"
                : "bg-blue-600 hover:bg-blue-700"
            } disabled:opacity-50`}
          >
            {status === "thinking" ? t.thinking : mainButton.label}
          </button>
        )}

        <label className="flex items-center justify-center gap-2 text-xs text-gray-500">
          <input
            type="checkbox"
            checked={autoListen}
            onChange={(e) => setAutoListen(e.target.checked)}
          />
          {t.keepListening}
        </label>
        <label className="flex items-center justify-center gap-2 text-xs text-gray-500">
          <input
            type="checkbox"
            checked={naturalVoice}
            onChange={(e) => setNaturalVoice(e.target.checked)}
          />
          {t.naturalVoice}
        </label>
      </div>

      <div className="p-4 border-t mt-auto">
        <button
          onClick={handleBack}
          className="w-full bg-gray-100 hover:bg-gray-200 text-gray-800 font-semibold py-2 px-4 rounded"
        >
          {t.backToChat}
        </button>
      </div>
    </div>
  );
}
