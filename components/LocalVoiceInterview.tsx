"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Image from "next/image";
import {
  LocalVoiceEngine,
  EngineStatus,
  TranscriptEntry,
  InterviewContext,
} from "@/lib/local-voice-engine";

interface LocalVoiceInterviewProps {
  interview: InterviewContext & { id?: string };
  onComplete?: (transcript: TranscriptEntry[]) => void;
}

const STATUS_LABELS: Record<EngineStatus, string> = {
  idle: "Ready",
  starting: "Starting…",
  speaking: "Interviewer speaking…",
  listening: "Listening…",
  thinking: "Thinking…",
  ended: "Interview complete",
  error: "Error",
};

const STATUS_COLORS: Record<EngineStatus, string> = {
  idle: "text-gray-400",
  starting: "text-yellow-400",
  speaking: "text-blue-400",
  listening: "text-green-400",
  thinking: "text-purple-400",
  ended: "text-green-500",
  error: "text-red-400",
};

export default function LocalVoiceInterview({
  interview,
  onComplete,
}: LocalVoiceInterviewProps) {
  const engineRef = useRef<LocalVoiceEngine | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const [status, setStatus] = useState<EngineStatus>("idle");
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [errorMessage, setErrorMessage] = useState("");
  const [currentQuestion, setCurrentQuestion] = useState(0);
  const [typedAnswer, setTypedAnswer] = useState("");

  // Auto-scroll transcript
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [transcript]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      engineRef.current?.stop();
    };
  }, []);

  const handleStart = useCallback(async () => {
    setErrorMessage("");
    setTranscript([]);
    setCurrentQuestion(0);

    const engine = new LocalVoiceEngine();
    engineRef.current = engine;

    engine.setCallbacks({
      onStatusChange: (s) => setStatus(s),
      onTranscript: (entry) =>
        setTranscript((prev) => [...prev, entry]),
      onError: (msg) => {
        setErrorMessage(msg);
        setStatus("error");
      },
      onQuestionChange: (idx) => setCurrentQuestion(idx),
      onComplete: () => {
        const finalTranscript = engine.getTranscript();
        onComplete?.(finalTranscript);
      },
    });

    await engine.start(interview);
  }, [interview, onComplete]);

  const handleStop = useCallback(async () => {
    await engineRef.current?.stop();
    const finalTranscript = engineRef.current?.getTranscript() ?? transcript;
    onComplete?.(finalTranscript);
  }, [onComplete, transcript]);

  const handleTypedSubmit = useCallback(() => {
    if (!typedAnswer.trim()) return;
    // Inject typed answer into transcript as user message
    setTranscript((prev) => [
      ...prev,
      {
        role: "user",
        content: `[Typed]: ${typedAnswer.trim()}`,
        timestamp: new Date(),
      },
    ]);
    setTypedAnswer("");
  }, [typedAnswer]);

  const isActive =
    status === "speaking" ||
    status === "listening" ||
    status === "thinking" ||
    status === "starting";

  const totalQuestions = interview.questions.length;

  return (
    <div className="flex flex-col space-y-6 w-full max-w-3xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold">
            {interview.role} — {interview.level} {interview.type} Interview
          </h2>
          <p className="text-sm text-gray-400 mt-1">
            {interview.techstack.join(", ")}
          </p>
        </div>
        {isActive && (
          <div className="text-sm text-gray-400">
            Question {Math.min(currentQuestion + 1, totalQuestions)} /{" "}
            {totalQuestions}
          </div>
        )}
      </div>

      {/* Status indicator */}
      <div className="flex items-center gap-3 p-4 bg-gray-800/60 rounded-xl border border-gray-700">
        <StatusDot status={status} />
        <span className={`font-medium ${STATUS_COLORS[status]}`}>
          {STATUS_LABELS[status]}
        </span>
        {status === "listening" && (
          <span className="ml-auto text-xs text-gray-500 animate-pulse">
            🎙 Recording…
          </span>
        )}
        {status === "speaking" && (
          <span className="ml-auto text-xs text-gray-500 animate-pulse">
            🔊 Playing…
          </span>
        )}
      </div>

      {/* Error */}
      {errorMessage && (
        <div className="p-4 bg-red-900/30 border border-red-500 rounded-xl text-sm text-red-300">
          <strong>Error:</strong> {errorMessage}
          {errorMessage.includes("voice server") && (
            <p className="mt-2 text-xs text-red-400">
              Make sure the local voice server is running:{" "}
              <code className="bg-black/30 px-1 rounded">
                cd &quot;TTS - Copy&quot; &amp;&amp; uvicorn app:app --host 127.0.0.1 --port 7860
              </code>
            </p>
          )}
        </div>
      )}

      {/* Transcript */}
      {transcript.length > 0 && (
        <div className="bg-gray-800/50 rounded-xl border border-gray-700 p-4 max-h-80 overflow-y-auto space-y-4">
          <h3 className="text-sm font-semibold text-gray-400 uppercase tracking-wide">
            Conversation
          </h3>
          {transcript.map((entry, i) => (
            <div key={i} className="flex items-start gap-3">
              <Image
                src={entry.role === "user" ? "/user-avatar.png" : "/robot.png"}
                alt={entry.role === "user" ? "You" : "Interviewer"}
                width={36}
                height={36}
                className="rounded-full flex-shrink-0 mt-0.5"
              />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-xs font-semibold text-gray-300">
                    {entry.role === "user" ? "You" : "HireFlow Interviewer"}
                  </span>
                  <span className="text-xs text-gray-600">
                    {entry.timestamp.toLocaleTimeString()}
                  </span>
                </div>
                <div
                  className={`p-3 rounded-lg text-sm ${
                    entry.role === "user"
                      ? "bg-blue-600/80 text-white"
                      : "bg-gray-700 text-gray-100"
                  }`}
                >
                  {entry.content}
                </div>
              </div>
            </div>
          ))}
          <div ref={messagesEndRef} />
        </div>
      )}

      {/* Typed answer (available during listening) */}
      {status === "listening" && (
        <div className="bg-gray-800/40 border border-gray-700 rounded-xl p-4 space-y-3">
          <p className="text-sm text-gray-400">
            Speak your answer, or type it below for coding questions:
          </p>
          <textarea
            value={typedAnswer}
            onChange={(e) => setTypedAnswer(e.target.value)}
            placeholder="Type code or a detailed answer here…"
            className="w-full h-32 p-3 bg-gray-900 border border-gray-600 rounded-lg font-mono text-sm text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary resize-none"
            spellCheck={false}
          />
          <button
            onClick={handleTypedSubmit}
            disabled={!typedAnswer.trim()}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed text-white text-sm rounded-lg transition"
          >
            Submit typed answer
          </button>
        </div>
      )}

      {/* Controls */}
      <div className="flex justify-center gap-4">
        {(status === "idle" || status === "ended" || status === "error") && (
          <button
            onClick={handleStart}
            className="px-8 py-3 bg-green-600 hover:bg-green-700 text-white font-semibold rounded-xl shadow transition"
          >
            🎙️ Start Interview
          </button>
        )}

        {isActive && (
          <button
            onClick={handleStop}
            className="px-8 py-3 bg-red-600 hover:bg-red-700 text-white font-semibold rounded-xl shadow transition"
          >
            ⏹ End Interview
          </button>
        )}
      </div>

      {/* Info box when idle */}
      {status === "idle" && (
        <div className="p-4 bg-blue-900/20 border border-blue-700 rounded-xl text-sm text-blue-200 space-y-1">
          <p className="font-semibold text-blue-400">How it works</p>
          <ul className="list-disc list-inside space-y-1 text-blue-300">
            <li>The interviewer will speak each question aloud using local AI voice</li>
            <li>Answer by speaking — your mic is automatically detected</li>
            <li>Silence for ~2 seconds signals the end of your answer</li>
            <li>For coding questions, use the text box that appears while listening</li>
            <li>
              Requires the local voice server:{" "}
              <code className="bg-black/30 px-1 rounded text-xs">
                cd &quot;TTS - Copy&quot; → uvicorn app:app --port 7860
              </code>
            </li>
          </ul>
        </div>
      )}
    </div>
  );
}

// ─── Status dot animation ────────────────────────────────────────────────────

function StatusDot({ status }: { status: EngineStatus }) {
  const base = "w-3 h-3 rounded-full flex-shrink-0";
  const colors: Record<EngineStatus, string> = {
    idle: "bg-gray-500",
    starting: "bg-yellow-400 animate-pulse",
    speaking: "bg-blue-400 animate-pulse",
    listening: "bg-green-400 animate-ping",
    thinking: "bg-purple-400 animate-pulse",
    ended: "bg-green-500",
    error: "bg-red-500",
  };
  return <span className={`${base} ${colors[status]}`} />;
}
