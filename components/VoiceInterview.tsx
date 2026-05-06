"use client";

/**
 * VoiceInterview — Vapi replacement using local TTS/STT models.
 * This is a thin wrapper around LocalVoiceInterview for backward compatibility.
 */

import LocalVoiceInterview from "@/components/LocalVoiceInterview";
import { TranscriptEntry } from "@/lib/local-voice-engine";

const DEFAULT_INTERVIEW = {
  id: "default",
  role: "Software Engineer",
  level: "Mid-level",
  type: "Technical",
  techstack: ["JavaScript", "React", "Node.js", "TypeScript"],
  questions: [
    "Tell me about yourself and your background in software engineering.",
    "What is your experience with React and modern JavaScript frameworks?",
    "How do you approach debugging a complex issue in production?",
    "Describe a challenging project you worked on and how you overcame obstacles.",
    "Where do you see yourself in the next few years?",
  ],
};

export default function VoiceInterview() {
  const handleComplete = (transcript: TranscriptEntry[]) => {
    console.log("Interview complete:", transcript);
  };

  return (
    <div className="min-h-screen flex flex-col items-center justify-center p-6 max-w-4xl mx-auto w-full">
      <h2 className="text-2xl font-semibold text-white mb-6">
        AI Voice Interview
      </h2>
      <LocalVoiceInterview
        interview={DEFAULT_INTERVIEW}
        onComplete={handleComplete}
      />
    </div>
  );
}
