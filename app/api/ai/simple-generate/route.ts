import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { generateQuestionsWithSpace } from "@/lib/services/ai-model.service";
import { generateFallbackQuestions } from "@/lib/services/fallback-questions";
import { getAuthContext } from "@/lib/security/auth-context";
import { requireRole } from "@/lib/security/guards";

const simpleGenerateSchema = z
  .object({
    role: z.string().max(120).optional(),
    level: z.string().max(80).optional(),
    type: z.string().max(80).optional(),
    amount: z.number().int().min(1).max(25).optional(),
    techstack: z.array(z.string()).optional(),
  })
  .strict();

/**
 * POST /api/ai/simple-generate
 * Question generation for voice interviews.
 * Falls back to Groq → static bank when the HuggingFace Space is unavailable.
 */
export async function POST(request: NextRequest) {
  try {
    const authResult = await getAuthContext(request);
    if (!authResult.ok) return authResult.response;

    const roleError = requireRole(authResult.context, ["organization", "college"]);
    if (roleError) return roleError;

    const rawBody = await request.json();
    const parseResult = simpleGenerateSchema.safeParse(rawBody);
    if (!parseResult.success) {
      return NextResponse.json(
        { error: "Invalid request body", details: parseResult.error.flatten() },
        { status: 400 }
      );
    }

    const {
      role = "Software Engineer",
      level = "Mid-level",
      type = "Technical",
      amount = 5,
    } = parseResult.data;

    console.log("🎯 Simple generate (voice interview):", { role, level, type, amount });

    // ── Primary: HuggingFace Space ──────────────────────────────────────────
    try {
      const result = await generateQuestionsWithSpace({ role, level, type, amount });
      console.log(`✅ Space generated ${result.questions.length} questions`);
      return NextResponse.json({
        questions: result.questions,
        metadata: {
          ...result.metadata,
          method: "HuggingFace Space",
          approach: "simplified",
          fallback: false,
        },
      });
    } catch (spaceError) {
      console.warn(
        "⚠️ Space unavailable, using fallback:",
        spaceError instanceof Error ? spaceError.message : spaceError
      );
    }

    // ── Fallback: Groq → static bank ────────────────────────────────────────
    const fallback = await generateFallbackQuestions(role, level, type, Math.min(amount, 5));
    console.log(`✅ Fallback (${fallback.source}) returned ${fallback.questions.length} questions`);

    return NextResponse.json({
      questions: fallback.questions,
      metadata: {
        model: fallback.source === "groq" ? "groq/llama-3.1-8b-instant" : "static-bank",
        generatedAt: new Date().toISOString(),
        role,
        level,
        type,
        method: fallback.source === "groq" ? "Groq LLM" : "Static Question Bank",
        approach: "fallback",
        fallback: true,
        fallbackSource: fallback.source,
      },
    });
  } catch (error) {
    console.error("❌ simple-generate error:", error);
    return NextResponse.json(
      {
        error: "Failed to generate questions",
        details: error instanceof Error ? error.message : "Unknown error",
      },
      { status: 500 }
    );
  }
}
