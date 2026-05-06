import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { generateQuestionsWithSpace } from "@/lib/services/ai-model.service";
import { generateFallbackQuestions } from "@/lib/services/fallback-questions";
import { getAuthContext } from "@/lib/security/auth-context";
import { requireRole } from "@/lib/security/guards";

const generateQuestionsSchema = z
  .object({
    role: z.string().min(1).max(120),
    level: z.string().min(1).max(80),
    type: z.string().min(1).max(80),
    amount: z.number().int().min(1).max(25),
  })
  .strict();

export async function POST(request: NextRequest) {
  try {
    const authResult = await getAuthContext(request);
    if (!authResult.ok) return authResult.response;

    const roleError = requireRole(authResult.context, ["organization", "college"]);
    if (roleError) return roleError;

    const rawBody = await request.json();
    const parseResult = generateQuestionsSchema.safeParse(rawBody);
    if (!parseResult.success) {
      return NextResponse.json(
        { error: "Invalid request body", details: parseResult.error.flatten() },
        { status: 400 }
      );
    }
    const { role, level, type, amount } = parseResult.data;

    console.log("🎯 Generating questions:", { role, level, type, amount });

    // ── Primary: HuggingFace Space ──────────────────────────────────────────
    try {
      const result = await generateQuestionsWithSpace({ role, level, type, amount });
      return NextResponse.json({
        questions: result.questions,
        metadata: { ...result.metadata, approach: "role-based", fallback: false },
      });
    } catch (spaceError) {
      console.warn(
        "⚠️ HuggingFace Space failed, switching to fallback:",
        spaceError instanceof Error ? spaceError.message : spaceError
      );
    }

    // ── Fallback: Groq → static bank ────────────────────────────────────────
    const fallback = await generateFallbackQuestions(role, level, type, Math.min(amount, 5));
    return NextResponse.json({
      questions: fallback.questions,
      metadata: {
        model: fallback.source === "groq" ? "groq/llama-3.1-8b-instant" : "static-bank",
        generatedAt: new Date().toISOString(),
        role,
        level,
        type,
        approach: "fallback",
        fallback: true,
        fallbackSource: fallback.source,
      },
    });
  } catch (error) {
    console.error("❌ generate-questions error:", error);
    return NextResponse.json(
      {
        error: "Failed to generate questions",
        details: error instanceof Error ? error.message : "Unknown error",
      },
      { status: 500 }
    );
  }
}
