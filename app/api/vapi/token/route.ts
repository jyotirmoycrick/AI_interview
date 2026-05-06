/**
 * Local Voice Health-Check Route
 * Replaces the old Vapi token endpoint.
 * Returns the status of the local FastAPI voice server (TTS - Copy/app.py).
 */
import { NextRequest, NextResponse } from "next/server";
import { getAuthContext } from "@/lib/security/auth-context";
import { requireRole } from "@/lib/security/guards";

const LOCAL_VOICE_AI_URL =
  process.env.LOCAL_VOICE_AI_URL || "http://127.0.0.1:7860";

export async function POST(request: NextRequest) {
  try {
    const authResult = await getAuthContext(request);
    if (!authResult.ok) return authResult.response;
    const roleError = requireRole(authResult.context, ["candidate", "student"]);
    if (roleError) return roleError;

    // Ping the local voice server
    const res = await fetch(`${LOCAL_VOICE_AI_URL}/`, {
      method: "GET",
      signal: AbortSignal.timeout(3000),
    });

    if (!res.ok) {
      return NextResponse.json(
        { status: "unavailable", url: LOCAL_VOICE_AI_URL },
        { status: 503 }
      );
    }

    return NextResponse.json({
      status: "ok",
      url: LOCAL_VOICE_AI_URL,
      message: "Local voice server is running",
    });
  } catch {
    return NextResponse.json(
      {
        status: "unavailable",
        url: LOCAL_VOICE_AI_URL,
        message:
          'Local voice server is not running. Start it with: cd "TTS - Copy" && uvicorn app:app --host 127.0.0.1 --port 7860',
      },
      { status: 503 }
    );
  }
}
