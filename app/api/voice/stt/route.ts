/**
 * STT Proxy Route
 * Forwards audio to the local FastAPI voice server (TTS - Copy/app.py).
 * Returns { text, confidence, needs_repeat } — the confidence score and
 * needs_repeat flag come from HireFlow's confidence-weighted STT engine.
 */
import { NextRequest, NextResponse } from "next/server";

const LOCAL_VOICE_AI_URL =
  process.env.LOCAL_VOICE_AI_URL || "http://127.0.0.1:7860";

const STT_TIMEOUT_MS = 20_000;

export async function POST(request: NextRequest) {
  try {
    const formData = await request.formData();
    const audio = formData.get("audio");

    if (!audio || !(audio instanceof Blob)) {
      return NextResponse.json(
        { error: "Missing audio file in request" },
        { status: 400 }
      );
    }

    const upstream = new FormData();
    upstream.append("audio", audio, "recording.webm");

    let res: Response;
    try {
      res = await fetch(`${LOCAL_VOICE_AI_URL}/api/stt`, {
        method: "POST",
        body: upstream,
        signal: AbortSignal.timeout(STT_TIMEOUT_MS),
      });
    } catch (fetchErr) {
      const msg = fetchErr instanceof Error ? fetchErr.message : String(fetchErr);
      console.warn("[voice/stt] Local server unreachable:", msg);
      return NextResponse.json(
        { error: "Local STT server unreachable", details: msg },
        { status: 503 }
      );
    }

    let data: { text?: string; confidence?: number; needs_repeat?: boolean; error?: string };
    try {
      data = await res.json();
    } catch {
      return NextResponse.json(
        { error: "Invalid response from STT server" },
        { status: 502 }
      );
    }

    if (!res.ok) {
      return NextResponse.json(
        { error: data.error || "STT failed" },
        { status: res.status }
      );
    }

    return NextResponse.json({
      text: data.text || "",
      confidence: data.confidence ?? 1.0,
      needs_repeat: data.needs_repeat ?? false,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "STT proxy error";
    console.error("[voice/stt]", message);
    return NextResponse.json(
      { error: "STT proxy error", details: message },
      { status: 503 }
    );
  }
}
