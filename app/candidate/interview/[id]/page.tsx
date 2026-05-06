"use client";

import { use, useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { onAuthStateChanged } from "firebase/auth";
import { auth } from "@/firebase/client";
import LocalVoiceInterview from "@/components/LocalVoiceInterview";
import { TranscriptEntry } from "@/lib/local-voice-engine";

interface Interview {
  id: string;
  role: string;
  level: string;
  type: string;
  techstack: string[];
  questions: string[];
}

export default function CandidateInterviewPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id: interviewId } = use(params);
  const router = useRouter();

  const [interview, setInterview] = useState<Interview | null>(null);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [isCheckingAuth, setIsCheckingAuth] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // ── Auth check ──────────────────────────────────────────────────────────────
  useEffect(() => {
    const unsubscribe = onAuthStateChanged(auth, (user) => {
      if (user) {
        setIsAuthenticated(true);
        setIsCheckingAuth(false);
      } else {
        setIsCheckingAuth(false);
        toast.error("Please sign in to access this interview");
        router.push(`/auth/sign-in?redirect=/candidate/interview/${interviewId}`);
      }
    });
    return () => unsubscribe();
  }, [interviewId, router]);

  // ── Load interview ──────────────────────────────────────────────────────────
  useEffect(() => {
    if (!isAuthenticated) return;

    fetch(`/api/candidate/interview/${interviewId}`)
      .then((res) => res.json())
      .then((data) => {
        if (data.success) {
          setInterview(data.interview);
        } else {
          toast.error(data.error || "Interview not found");
          router.push("/candidate/dashboard");
        }
      })
      .catch(() => {
        toast.error("Failed to load interview");
        router.push("/candidate/dashboard");
      });
  }, [interviewId, isAuthenticated, router]);

  // ── Submit transcript after interview ends ──────────────────────────────────
  const handleComplete = useCallback(
    async (transcript: TranscriptEntry[]) => {
      if (isSubmitting) return;
      setIsSubmitting(true);

      try {
        const res = await fetch("/api/candidate/submit-interview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            interviewId,
            transcript: transcript.map((t) => ({
              role: t.role,
              content: t.content,
            })),
          }),
        });

        const data = await res.json();

        if (data.success) {
          toast.success("Interview submitted! Generating feedback…");
          router.push(`/candidate/feedback/${data.feedbackId}`);
        } else {
          toast.error(data.error || "Failed to submit interview");
        }
      } catch {
        toast.error("Failed to submit interview");
      } finally {
        setIsSubmitting(false);
      }
    },
    [interviewId, isSubmitting, router]
  );

  // ── Loading states ──────────────────────────────────────────────────────────
  if (isCheckingAuth || !isAuthenticated) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen space-y-4">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary" />
        <p className="text-gray-400">
          {isCheckingAuth ? "Checking authentication…" : "Redirecting to sign in…"}
        </p>
      </div>
    );
  }

  if (!interview) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary" />
      </div>
    );
  }

  if (isSubmitting) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen space-y-4">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-green-500" />
        <p className="text-gray-400">Submitting interview and generating feedback…</p>
      </div>
    );
  }

  return (
    <div className="container mx-auto p-6 max-w-4xl">
      <div className="card p-8">
        <LocalVoiceInterview
          interview={{
            id: interview.id,
            role: interview.role,
            level: interview.level,
            type: interview.type,
            techstack: interview.techstack,
            questions: interview.questions,
          }}
          onComplete={handleComplete}
        />
      </div>
    </div>
  );
}
