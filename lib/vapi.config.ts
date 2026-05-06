/**
 * voice.config.ts (formerly vapi.config.ts)
 *
 * Configuration for the local voice interview system.
 * TTS  → Coqui XTTS v2  (TTS - Copy/app.py  /api/tts)
 * STT  → faster-whisper  (TTS - Copy/app.py  /api/stt)
 * LLM  → Groq llama-3.1-8b-instant  (/api/voice/chat)
 *
 * The local FastAPI server must be running before starting an interview:
 *   cd "TTS - Copy"
 *   uvicorn app:app --host 127.0.0.1 --port 7860
 */

export const LOCAL_VOICE_AI_URL =
  process.env.LOCAL_VOICE_AI_URL || "http://127.0.0.1:7860";

/** Default interviewer persona used in the system prompt */
export const defaultInterviewerPersona = {
  name: "HireFlow Interviewer",
  firstMessage:
    "Hello! Thank you for taking the time to speak with me today. I'm excited to learn more about you and your experience.",
  language: "en",
};

/**
 * Build a system prompt for the Groq LLM based on interview context.
 */
export function buildInterviewerSystemPrompt(
  role = "Software Engineer",
  level = "Mid-level",
  type = "Technical",
  techstack: string[] = []
): string {
  return `You are a professional job interviewer at HireFlow conducting a ${type} interview for a ${level} ${role} position.
${techstack.length ? `Tech Stack: ${techstack.join(", ")}` : ""}

Guidelines:
- Ask relevant questions based on the candidate's role and experience level.
- Be professional, encouraging, and thorough.
- Listen carefully to responses and ask follow-up questions when appropriate.
- Keep responses concise and natural — this is a voice conversation.
- Use official yet friendly language.
- Do NOT ramble; keep answers short as in a real voice interview.
- Conclude by thanking the candidate and informing them the company will be in touch.`;
}

/**
 * Get interview configuration (mirrors the old getAssistantConfig shape
 * so existing callers don't need to change).
 */
export function getAssistantConfig(
  role?: string,
  level?: string,
  type?: string
) {
  return {
    persona: defaultInterviewerPersona,
    systemPrompt: buildInterviewerSystemPrompt(role, level, type),
    ttsUrl: `${LOCAL_VOICE_AI_URL}/api/tts`,
    sttUrl: `${LOCAL_VOICE_AI_URL}/api/stt`,
  };
}
