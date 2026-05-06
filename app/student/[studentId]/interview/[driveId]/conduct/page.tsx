"use client";

import { use, useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { LocalVoiceEngine, TranscriptEntry } from "@/lib/local-voice-engine";

interface Question {
  text: string;
  order: number;
  generatedBy: string;
}

interface InterviewDrive {
  id: string;
  name: string;
  description: string;
  role: string;
  questions: Question[];
}

type EngineStatus = "idle" | "starting" | "speaking" | "listening" | "thinking" | "ended" | "error";

const STATUS_LABELS: Record<EngineStatus, string> = {
  idle: "Ready",
  starting: "Starting…",
  speaking: "Interviewer speaking…",
  listening: "Listening…",
  thinking: "Thinking…",
  ended: "Interview complete",
  error: "Error",
};

export default function ConductInterviewPage({
  params,
}: {
  params: Promise<{ studentId: string; driveId: string }>;
}) {
  const { studentId, driveId } = use(params);
  const router = useRouter();

  const [drive, setDrive] = useState<InterviewDrive | null>(null);
  const [loading, setLoading] = useState(true);
  const [engineStatus, setEngineStatus] = useState<EngineStatus>("idle");
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [currentQuestion, setCurrentQuestion] = useState(0);

  const engineRef = useRef<LocalVoiceEngine | null>(null);
  const transcriptEndRef = useRef<HTMLDivElement>(null);

  // Auto-scroll transcript
  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [transcript]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      engineRef.current?.stop();
    };
  }, []);

  useEffect(() => {
    checkInterviewStatus();
    fetchInterviewDrive();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [driveId, studentId]);

  const checkInterviewStatus = async () => {
    try {
      const sessionsResponse = await fetch(
        `/api/students/${studentId}/assigned-interviews`
      );
      if (sessionsResponse.ok) {
        const { interviews } = await sessionsResponse.json();
        const thisInterview = interviews?.find(
          (i: { driveId: string; status: string }) => i.driveId === driveId
        );
        if (thisInterview?.status === "completed") {
          router.push(`/student/${studentId}/interview/${driveId}/complete`);
          return;
        }
      }
    } catch (err) {
      console.error("Error checking interview status:", err);
    }
  };

  const fetchInterviewDrive = async () => {
    try {
      setLoading(true);
      const response = await fetch(`/api/interview-drives/${driveId}`);
      if (!response.ok) throw new Error("Failed to fetch interview drive");
      const data = await response.json();
      setDrive(data);
    } catch (err) {
      console.error("Error fetching interview drive:", err);
      setError("Failed to load interview details");
    } finally {
      setLoading(false);
    }
  };

  const createInterviewSession = async () => {
    try {
      const response = await fetch("/api/interview-sessions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ driveId, studentId, status: "in-progress" }),
      });
      if (response.ok) {
        const data = await response.json();
        setSessionId(data.sessionId);
        return data.sessionId as string;
      }
    } catch (err) {
      console.error("Error creating session:", err);
    }
    return null;
  };

  const startInterview = async () => {
    if (!drive || !drive.questions?.length) {
      setError("No questions available for this interview");
      return;
    }

    setError(null);
    setTranscript([]);
    setCurrentQuestion(0);

    const sid = await createInterviewSession();

    const sortedQuestions = [...drive.questions]
      .sort((a, b) => a.order - b.order)
      .map((q) => q.text);

    const engine = new LocalVoiceEngine();
    engineRef.current = engine;

    engine.setCallbacks({
      onStatusChange: (s) => setEngineStatus(s as EngineStatus),
      onTranscript: (entry) => setTranscript((prev) => [...prev, entry]),
      onError: (msg) => {
        setError(msg);
        setEngineStatus("error");
      },
      onQuestionChange: (idx) => setCurrentQuestion(idx),
      onComplete: () => handleInterviewEnd(sid),
    });

    await engine.start({
      role: drive.role,
      level: "Mid-level",
      type: "Technical",
      techstack: [],
      questions: sortedQuestions,
    });
  };

  const handleEndInterview = async () => {
    await engineRef.current?.stop();
    await handleInterviewEnd(sessionId);
  };

  const handleInterviewEnd = async (sid: string | null) => {
    if (!sid) {
      router.push(`/student/${studentId}/interview/${driveId}/complete`);
      return;
    }

    try {
      const finalTranscript = engineRef.current?.getTranscript() ?? transcript;
      await fetch(`/api/interview-sessions/${sid}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          transcript: finalTranscript.map((t) => ({
            role: t.role,
            content: t.content,
          })),
          status: "completed",
          completedAt: new Date(),
        }),
      });
      router.push(`/student/${studentId}/interview/${driveId}/complete`);
    } catch (err) {
      console.error("Error saving interview:", err);
      setError("Failed to save interview. Please try again.");
    }
  };

  const isActive =
    engineStatus === "speaking" ||
    engineStatus === "listening" ||
    engineStatus === "thinking" ||
    engineStatus === "starting";

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600 mx-auto mb-4" />
          <p className="text-gray-600 dark:text-gray-400">Loading interview…</p>
        </div>
      </div>
    );
  }

  if (error && !drive) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="text-center">
          <p className="text-red-500 mb-4">{error}</p>
          <Link href={`/student/${studentId}/interview/${driveId}`}>
            <Button variant="outline">← Back</Button>
          </Link>
        </div>
      </div>
    );
  }

  if (!drive) return null;

  const sortedQuestions = [...(drive.questions ?? [])].sort(
    (a, b) => a.order - b.order
  );

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
      <div className="max-w-6xl mx-auto">
        {/* Header */}
        <div className="mb-6 flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold">{drive.name}</h1>
            <p className="text-gray-600 dark:text-gray-400">Role: {drive.role}</p>
          </div>
          <div className="flex items-center gap-3">
            {isActive && (
              <div className="flex items-center gap-2 px-4 py-2 bg-red-100 dark:bg-red-900/20 rounded-lg">
                <div className="w-3 h-3 bg-red-500 rounded-full animate-pulse" />
                <span className="text-red-700 dark:text-red-300 font-medium">
                  {STATUS_LABELS[engineStatus]}
                </span>
              </div>
            )}
            {isActive && (
              <span className="text-sm text-gray-500">
                Q {Math.min(currentQuestion + 1, sortedQuestions.length)}/{sortedQuestions.length}
              </span>
            )}
          </div>
        </div>

        {/* Error */}
        {error && (
          <div className="mb-4 p-4 bg-red-50 dark:bg-red-900/20 border border-red-300 rounded-lg text-red-700 dark:text-red-300 text-sm">
            {error}
            {error.includes("voice server") && (
              <p className="mt-1 text-xs">
                Start the local server:{" "}
                <code className="bg-black/10 px-1 rounded">
                  cd &quot;TTS - Copy&quot; &amp;&amp; uvicorn app:app --host 127.0.0.1 --port 7860
                </code>
              </p>
            )}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Transcript Panel */}
          <div className="lg:col-span-2">
            <div className="bg-white dark:bg-gray-800 rounded-lg shadow-lg p-6 h-[600px] flex flex-col">
              <h2 className="text-xl font-semibold mb-4">Interview Transcript</h2>

              <div className="flex-1 overflow-y-auto space-y-4 mb-4">
                {transcript.length === 0 ? (
                  <div className="text-center text-gray-500 py-12">
                    <p>Click &quot;Start Interview&quot; to begin</p>
                    <p className="text-xs mt-2 text-gray-400">
                      Powered by local TTS/STT — no cloud required
                    </p>
                  </div>
                ) : (
                  transcript.map((message, index) => (
                    <div
                      key={index}
                      className={`flex ${
                        message.role === "user" ? "justify-end" : "justify-start"
                      }`}
                    >
                      <div
                        className={`max-w-[80%] p-3 rounded-lg ${
                          message.role === "user"
                            ? "bg-blue-600 text-white"
                            : "bg-gray-200 dark:bg-gray-700 text-gray-900 dark:text-white"
                        }`}
                      >
                        <p className="text-sm font-medium mb-1">
                          {message.role === "user" ? "You" : "Interviewer"}
                        </p>
                        <p>{message.content}</p>
                        <p className="text-xs opacity-70 mt-1">
                          {message.timestamp.toLocaleTimeString()}
                        </p>
                      </div>
                    </div>
                  ))
                )}
                <div ref={transcriptEndRef} />
              </div>

              {/* Controls */}
              <div className="border-t pt-4">
                {!isActive && engineStatus !== "ended" ? (
                  <Button onClick={startInterview} size="lg" className="w-full">
                    🎤 Start Interview
                  </Button>
                ) : isActive ? (
                  <Button
                    onClick={handleEndInterview}
                    size="lg"
                    variant="destructive"
                    className="w-full"
                  >
                    ⏹️ End Interview
                  </Button>
                ) : (
                  <p className="text-center text-green-600 font-medium">
                    ✅ Interview completed
                  </p>
                )}
              </div>
            </div>
          </div>

          {/* Questions Panel */}
          <div className="lg:col-span-1">
            <div className="bg-white dark:bg-gray-800 rounded-lg shadow-lg p-6 sticky top-6">
              <h2 className="text-xl font-semibold mb-4">Interview Questions</h2>
              <div className="space-y-3 max-h-[500px] overflow-y-auto">
                {sortedQuestions.map((question, index) => (
                  <div
                    key={index}
                    className={`p-3 rounded-lg border transition-colors ${
                      isActive && index === currentQuestion
                        ? "bg-blue-50 dark:bg-blue-900/20 border-blue-300"
                        : "bg-gray-50 dark:bg-gray-700 border-transparent"
                    }`}
                  >
                    <span className="font-medium text-blue-600 dark:text-blue-400">
                      Q{index + 1}.
                    </span>
                    <p className="text-sm mt-1">{question.text}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
