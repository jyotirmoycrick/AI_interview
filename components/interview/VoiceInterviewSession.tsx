"use client";

/**
 * VoiceInterviewSession
 * Replaced Vapi with LocalVoiceEngine (local TTS/STT + Groq LLM).
 */

import React, { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Mic, MicOff, Phone, PhoneOff, Volume2 } from "lucide-react";
import {
  LocalVoiceEngine,
  EngineStatus,
  TranscriptEntry,
} from "@/lib/local-voice-engine";

interface VoiceInterviewSessionProps {
  driveId: string;
  studentId: string;
  role: string;
  level: string;
  techStack: string[];
  onComplete: (responses: unknown[]) => void;
}

const STATUS_LABELS: Record<EngineStatus, string> = {
  idle: "Ready to start",
  starting: "Starting…",
  speaking: "Interviewer speaking…",
  listening: "Listening to you…",
  thinking: "Processing…",
  ended: "Interview completed",
  error: "Error occurred",
};

export default function VoiceInterviewSession({
  driveId,
  studentId,
  role,
  level,
  techStack,
  onComplete,
}: VoiceInterviewSessionProps) {
  const [questions, setQuestions] = useState<string[]>([]);
  const [isGenerating, setIsGenerating] = useState(false);
  const [engineStatus, setEngineStatus] = useState<EngineStatus>("idle");
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [currentQuestion, setCurrentQuestion] = useState(0);
  const [isMuted, setIsMuted] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const engineRef = useRef<LocalVoiceEngine | null>(null);

  const isActive =
    engineStatus === "speaking" ||
    engineStatus === "listening" ||
    engineStatus === "thinking" ||
    engineStatus === "starting";

  // Generate questions from your HuggingFace Space
  const generateQuestions = async () => {
    setIsGenerating(true);
    setError(null);
    try {
      const response = await fetch("/api/ai/simple-generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          role,
          level,
          techstack: techStack,
          amount: 5,
          type: "technical",
        }),
      });

      const data = await response.json();

      if (data.questions) {
        setQuestions(data.questions as string[]);
      } else {
        throw new Error(data.error || "Failed to generate questions");
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to generate questions";
      setError(msg);
    } finally {
      setIsGenerating(false);
    }
  };

  const startVoiceInterview = async () => {
    if (questions.length === 0) {
      await generateQuestions();
      return;
    }

    setError(null);
    setTranscript([]);
    setCurrentQuestion(0);

    const engine = new LocalVoiceEngine();
    engineRef.current = engine;

    engine.setCallbacks({
      onStatusChange: (s) => setEngineStatus(s),
      onTranscript: (entry) => setTranscript((prev) => [...prev, entry]),
      onError: (msg) => {
        setError(msg);
        setEngineStatus("error");
      },
      onQuestionChange: (idx) => setCurrentQuestion(idx),
      onComplete: () => {
        const finalTranscript = engine.getTranscript();
        onComplete([
          {
            driveId,
            studentId,
            questions,
            transcript: finalTranscript,
            completedAt: new Date().toISOString(),
            status: "completed",
          },
        ]);
      },
    });

    await engine.start({
      role,
      level,
      type: "Technical",
      techstack: techStack,
      questions,
    });
  };

  const endVoiceInterview = async () => {
    await engineRef.current?.stop();
  };

  const toggleMute = () => {
    // Mute is handled at the browser MediaStream level
    // For now, toggle a visual indicator
    setIsMuted((prev) => !prev);
  };

  return (
    <div className="max-w-4xl mx-auto p-6 space-y-6">
      {/* Header */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Volume2 className="h-6 w-6" />
            Voice Interview Session
          </CardTitle>
          <div className="flex gap-2 flex-wrap">
            <Badge variant="outline">{role}</Badge>
            <Badge variant="outline">{level}</Badge>
            {techStack.map((tech) => (
              <Badge key={tech} variant="secondary">
                {tech}
              </Badge>
            ))}
          </div>
        </CardHeader>
      </Card>

      {/* Status */}
      <Card>
        <CardContent className="pt-6">
          <div className="text-center space-y-4">
            <div className="text-lg font-medium">{STATUS_LABELS[engineStatus]}</div>

            {error && (
              <p className="text-sm text-red-500">{error}</p>
            )}

            {!isActive && engineStatus !== "ended" && questions.length === 0 && (
              <Button
                onClick={generateQuestions}
                disabled={isGenerating}
                size="lg"
                className="w-full max-w-md"
              >
                {isGenerating
                  ? "Generating Questions…"
                  : "Generate Questions & Start Interview"}
              </Button>
            )}

            {!isActive && engineStatus !== "ended" && questions.length > 0 && (
              <Button
                onClick={startVoiceInterview}
                size="lg"
                className="w-full max-w-md bg-green-600 hover:bg-green-700"
              >
                <Phone className="h-5 w-5 mr-2" />
                Start Voice Interview
              </Button>
            )}

            {isActive && (
              <div className="flex gap-4 justify-center">
                <Button onClick={toggleMute} variant="outline" size="lg">
                  {isMuted ? (
                    <MicOff className="h-5 w-5" />
                  ) : (
                    <Mic className="h-5 w-5" />
                  )}
                  {isMuted ? "Unmute" : "Mute"}
                </Button>

                <Button onClick={endVoiceInterview} variant="destructive" size="lg">
                  <PhoneOff className="h-5 w-5 mr-2" />
                  End Interview
                </Button>
              </div>
            )}

            {engineStatus === "ended" && (
              <p className="text-green-600 font-medium">✅ Interview completed</p>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Transcript */}
      {transcript.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>
              Transcript
              {isActive && (
                <span className="ml-2 text-sm text-gray-500">
                  Q {Math.min(currentQuestion + 1, questions.length)}/{questions.length}
                </span>
              )}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3 max-h-64 overflow-y-auto">
              {transcript.map((entry, i) => (
                <div
                  key={i}
                  className={`flex ${
                    entry.role === "user" ? "justify-end" : "justify-start"
                  }`}
                >
                  <div
                    className={`max-w-[80%] p-3 rounded-lg text-sm ${
                      entry.role === "user"
                        ? "bg-blue-600 text-white"
                        : "bg-gray-100 dark:bg-gray-700 text-gray-900 dark:text-white"
                    }`}
                  >
                    <p className="font-medium mb-1 text-xs opacity-70">
                      {entry.role === "user" ? "You" : "Interviewer"}
                    </p>
                    {entry.content}
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Questions Preview */}
      {questions.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Interview Questions</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              {questions.map((question, index) => (
                <div
                  key={index}
                  className={`p-3 rounded-lg border transition-colors ${
                    isActive && index === currentQuestion
                      ? "bg-blue-50 dark:bg-blue-900/20 border-blue-300"
                      : "bg-gray-50 dark:bg-gray-700 border-transparent"
                  }`}
                >
                  <div className="font-medium text-sm text-gray-600 dark:text-gray-400 mb-1">
                    Question {index + 1}
                  </div>
                  <div className="text-gray-900 dark:text-gray-100">{question}</div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* How it works */}
      <Card>
        <CardHeader>
          <CardTitle>How it works</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-2 text-sm text-gray-600 dark:text-gray-400">
            <div>1. 🤖 Questions generated by your HuggingFace Space model</div>
            <div>2. 🔊 Interviewer speaks using local Coqui XTTS v2 (no cloud)</div>
            <div>3. 🎤 Your voice is transcribed locally with faster-whisper</div>
            <div>4. 🧠 Groq LLM drives the conversation flow</div>
            <div>5. 📊 Results saved for recruiter review</div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
