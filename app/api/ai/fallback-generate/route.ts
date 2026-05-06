/**
 * POST /api/ai/fallback-generate
 * Direct access to the fallback question generator.
 * Useful for testing or when callers want to skip the Space entirely.
 */
import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { generateFallbackQuestions } from "@/lib/services/fallback-questions";
import { getAuthContext } from "@/lib/security/auth-context";
import { requireRole } from "@/lib/security/guards";

const schema = z
  .object({
    role: z.string().max(120).optional(),
    level: z.string().max(80).optional(),
    type: z.string().max(80).optional(),
    amount: z.number().int().min(1).max(10).optional(),
  })
  .strict();

export async function POST(request: NextRequest) {
  try {
    const authResult = await getAuthContext(request);
    if (!authResult.ok) return authResult.response;

    const roleError = requireRole(authResult.context, ["organization", "college"]);
    if (roleError) return roleError;

    const rawBody = await request.json();
    const parseResult = schema.safeParse(rawBody);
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

    const result = await generateFallbackQuestions(role, level, type, amount);

    return NextResponse.json({
      questions: result.questions,
      metadata: {
        model: result.source === "groq" ? "groq/llama-3.1-8b-instant" : "static-bank",
        generatedAt: new Date().toISOString(),
        role,
        level,
        type,
        fallbackSource: result.source,
      },
    });
  } catch (error) {
    console.error("❌ fallback-generate error:", error);
    return NextResponse.json(
      { error: "Fallback generation failed", details: error instanceof Error ? error.message : "Unknown error" },
      { status: 500 }
    );
  }
}
