/**
 * TTS Proxy Route
 * Forwards text to the local FastAPI voice server (TTS - Copy/app.py)
 * and streams back the generated WAV audio.
 *
 * The Python server now splits text into sentences and generates them
 * in parallel, so latency is ~2-4s for the first sentence rather than
 * waiting for the full response.
 */
import { NextRequest, NextResponse } from "next/server";

const LOCAL_VOICE_AI_URL =
  process.env.LOCAL_VOICE_AI_URL || "http://127.0.0.1:7860";

// Generous timeout — parallel sentence generation still takes time on CPU
const TTS_TIMEOUT_MS = 60_000;

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const { text, language = "en" } = body as { text?: string; language?: string };

    if (!text || !text.trim()) {
      return NextResponse.json({ error: "Text is required" }, { status: 400 });
    }

    const upstream = new FormData();
    upstream.append("text", text.trim());
    upstream.append("language", language);

    let ttsRes: Response;
    try {
      ttsRes = await fetch(`${LOCAL_VOICE_AI_URL}/api/tts`, {
        method: "POST",
        body: upstream,
        signal: AbortSignal.timeout(TTS_TIMEOUT_MS),
      });
    } catch (fetchErr) {
      const msg = fetchErr instanceof Error ? fetchErr.message : String(fetchErr);
      console.warn("[voice/tts] Local server unreachable:", msg);
      return NextResponse.json(
        { error: "Local TTS server unreachable", details: msg },
        { status: 503 }
      );
    }

    let ttsData: { audio_url?: string; error?: string; sentences?: number };
    try {
      ttsData = await ttsRes.json();
    } catch {
      return NextResponse.json(
        { error: "Invalid response from TTS server" },
        { status: 502 }
      );
    }

    if (!ttsRes.ok || !ttsData.audio_url) {
      console.warn("[voice/tts] TTS server error:", ttsData.error);
      return NextResponse.json(
        { error: ttsData.error || "TTS generation failed" },
        { status: ttsRes.status || 500 }
      );
    }

    // Fetch the generated audio bytes
    let audioRes: Response;
    try {
      audioRes = await fetch(`${LOCAL_VOICE_AI_URL}${ttsData.audio_url}`, {
        signal: AbortSignal.timeout(15_000),
      });
    } catch (fetchErr) {
      const msg = fetchErr instanceof Error ? fetchErr.message : String(fetchErr);
      return NextResponse.json(
        { error: "Failed to fetch generated audio", details: msg },
        { status: 502 }
      );
    }

    if (!audioRes.ok) {
      return NextResponse.json(
        { error: "Generated audio file not found" },
        { status: 502 }
      );
    }

    const audioBuffer = await audioRes.arrayBuffer();

    if (audioBuffer.byteLength === 0) {
      return NextResponse.json({ error: "Empty audio returned" }, { status: 502 });
    }

    return new NextResponse(audioBuffer, {
      status: 200,
      headers: {
        "Content-Type": "audio/wav",
        "Content-Length": String(audioBuffer.byteLength),
        "Cache-Control": "no-store",
      },
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "TTS proxy error";
    console.error("[voice/tts]", message);
    return NextResponse.json(
      { error: "TTS proxy error", details: message },
      { status: 500 }
    );
  }
}
