/**
 * Voice Chat Route
 * Handles the LLM turn in the interview conversation.
 * Uses Groq (fast & free) to generate the interviewer's next response
 * given the conversation history and interview context.
 */
import { NextRequest, NextResponse } from "next/server";
import Groq from "groq-sdk";
import { getAuthContext } from "@/lib/security/auth-context";

const groq = new Groq({ apiKey: process.env.GROQ_API_KEY });

interface ConversationMessage {
  role: "user" | "assistant" | "system";
  content: string;
}

interface ChatRequestBody {
  messages: ConversationMessage[];
  interviewContext: {
    role: string;
    level: string;
    type: string;
    techstack: string[];
    questions: string[];
    currentQuestionIndex: number;
  };
}

export async function POST(request: NextRequest) {
  try {
    const authResult = await getAuthContext(request);
    if (!authResult.ok) return authResult.response;

    const body = (await request.json()) as ChatRequestBody;
    const { messages, interviewContext } = body;

    if (!messages || !interviewContext) {
      return NextResponse.json(
        { error: "Missing messages or interviewContext" },
        { status: 400 }
      );
    }

    const {
      role,
      level,
      type,
      techstack,
      questions,
      currentQuestionIndex,
    } = interviewContext;

    const systemPrompt = `You are a professional technical interviewer at HireFlow conducting a ${type} interview for a ${level} ${role} position.

Tech Stack: ${techstack.join(", ")}

You have ${questions.length} questions. Currently on question ${currentQuestionIndex + 1} of ${questions.length}.

Questions:
${questions.map((q, i) => `${i + 1}. ${q}`).join("\n")}

STRICT RULES — this is a voice interview, keep every response under 2 sentences:
- Ask question ${currentQuestionIndex + 1}: "${questions[currentQuestionIndex] || "Thank the candidate and close the interview."}"
- After the candidate answers: give ONE short acknowledgement (max 8 words), then ask the next question in the same reply.
- If it is the last question and answered: say "Thank you, that concludes our interview." and nothing else.
- NEVER number questions out loud. NEVER repeat the question number.
- If the answer is too short (under 10 words): ask them to elaborate briefly.
- Total reply must be under 50 words.`;

    const completion = await groq.chat.completions.create({
      model: "llama-3.1-8b-instant",
      messages: [
        { role: "system", content: systemPrompt },
        ...messages.map((m) => ({ role: m.role, content: m.content })),
      ],
      max_tokens: 120,   // Hard cap — keeps TTS fast
      temperature: 0.5,  // Less random = more predictable short replies
    });

    const reply = completion.choices[0]?.message?.content?.trim() || "";

    // Determine if we should advance to the next question
    // Simple heuristic: if the last user message is non-empty, advance
    const lastUserMsg = [...messages].reverse().find((m) => m.role === "user");
    const shouldAdvance =
      !!lastUserMsg &&
      lastUserMsg.content.trim().length > 10 &&
      currentQuestionIndex < questions.length - 1;

    const isComplete =
      currentQuestionIndex >= questions.length - 1 &&
      !!lastUserMsg &&
      lastUserMsg.content.trim().length > 5;

    return NextResponse.json({
      reply,
      nextQuestionIndex: shouldAdvance
        ? currentQuestionIndex + 1
        : currentQuestionIndex,
      isComplete,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Chat error";
    console.error("[voice/chat]", message);
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
