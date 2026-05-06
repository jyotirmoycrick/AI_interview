"use client";

import { useState } from "react";
import LocalVoiceInterview from "@/components/LocalVoiceInterview";
import { TranscriptEntry } from "@/lib/local-voice-engine";

// Demo interview for testing
const DEMO_INTERVIEW = {
  id: "demo",
  role: "Software Engineer",
  level: "Mid-level",
  type: "Technical",
  techstack: ["JavaScript", "React", "Node.js"],
  questions: [
    "Can you explain the difference between let, const, and var in JavaScript?",
    "What are React hooks and why are they useful?",
    "How would you optimize the performance of a React application?",
    "Explain the event loop in Node.js.",
    "What is your experience with asynchronous programming in JavaScript?",
  ],
};

export default function InterviewPage() {
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);

  const handleComplete = (finalTranscript: TranscriptEntry[]) => {
    setTranscript(finalTranscript);
    console.log("Interview complete. Transcript:", finalTranscript);
  };

  return (
    <main className="flex flex-col items-center justify-center min-h-screen bg-gray-900 p-6">
      <div className="w-full max-w-4xl space-y-6">
        <div className="text-center space-y-2">
          <h1 className="text-3xl font-bold text-white">
            Local Voice AI Interview Demo
          </h1>
          <p className="text-gray-400">
            Powered by your local TTS/STT models + Groq LLM
          </p>
        </div>

        <LocalVoiceInterview
          interview={DEMO_INTERVIEW}
          onComplete={handleComplete}
        />

        {transcript.length > 0 && (
          <div className="mt-8 p-6 bg-gray-800 rounded-xl border border-gray-700">
            <h3 className="text-lg font-semibold text-white mb-4">
              Final Transcript ({transcript.length} messages)
            </h3>
            <pre className="text-xs text-gray-300 overflow-auto max-h-64">
              {JSON.stringify(transcript, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </main>
  );
}
