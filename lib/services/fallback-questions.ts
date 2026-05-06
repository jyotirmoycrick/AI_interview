/**
 * Fallback Question Bank
 * Used when the HuggingFace Space is unavailable.
 *
 * Fallback chain:
 *   1. Groq LLM (llama-3.1-8b-instant) — fast & free, already in your env
 *   2. Curated static questions — always works, no network needed
 */

import Groq from "groq-sdk";

export interface FallbackResult {
  questions: string[];
  source: "groq" | "static";
}

// ─── Static question bank ────────────────────────────────────────────────────
// Keyed by normalised role keyword → level → questions
// Falls back to "general" when no role match is found.

const STATIC_QUESTIONS: Record<string, Record<string, string[]>> = {
  frontend: {
    junior: [
      "Can you explain the difference between let, const, and var in JavaScript?",
      "What is the virtual DOM in React and why is it useful?",
      "How does CSS specificity work?",
      "What is the difference between == and === in JavaScript?",
      "Can you describe what a REST API is and how you would consume one in a frontend app?",
    ],
    mid: [
      "How would you optimise the performance of a React application?",
      "Explain the concept of code splitting and lazy loading in a Next.js app.",
      "What are React hooks and how do they differ from class component lifecycle methods?",
      "How do you handle state management in a large-scale frontend application?",
      "Describe your approach to writing accessible (WCAG-compliant) UI components.",
    ],
    senior: [
      "How would you architect a micro-frontend system for a large enterprise application?",
      "Describe strategies you have used to reduce Time to First Byte and Largest Contentful Paint.",
      "How do you approach cross-browser compatibility and progressive enhancement?",
      "What patterns do you use to keep a large React codebase maintainable over time?",
      "How would you design a design-system component library that scales across multiple teams?",
    ],
  },
  backend: {
    junior: [
      "What is the difference between SQL and NoSQL databases?",
      "Can you explain what an API endpoint is and how HTTP methods are used?",
      "What is middleware in the context of a Node.js/Express application?",
      "How does authentication differ from authorisation?",
      "What is a foreign key and why is it important in relational databases?",
    ],
    mid: [
      "How would you design a RESTful API for a social media platform?",
      "Explain the concept of database indexing and when you would use it.",
      "What strategies do you use to handle errors and retries in distributed systems?",
      "How do you approach securing an API against common vulnerabilities like SQL injection and XSS?",
      "Describe the differences between horizontal and vertical scaling.",
    ],
    senior: [
      "How would you design a high-availability microservices architecture?",
      "Describe your approach to database schema migrations in a zero-downtime deployment.",
      "How do you handle distributed transactions across multiple services?",
      "What patterns do you use for event-driven architecture and message queues?",
      "How would you implement rate limiting and throttling at scale?",
    ],
  },
  fullstack: {
    junior: [
      "Can you walk me through how a request travels from the browser to a database and back?",
      "What is the difference between server-side rendering and client-side rendering?",
      "How do you manage environment variables in a full-stack application?",
      "What is CORS and why does it matter?",
      "Describe a simple CRUD application you have built and the tech stack you used.",
    ],
    mid: [
      "How do you decide when to render on the server versus the client in a Next.js app?",
      "Describe your approach to writing end-to-end tests for a full-stack feature.",
      "How do you handle authentication across a Next.js frontend and a Node.js API?",
      "What strategies do you use to keep the frontend and backend in sync during API changes?",
      "How would you implement real-time features like notifications or live updates?",
    ],
    senior: [
      "How would you architect a full-stack SaaS platform that needs to support multi-tenancy?",
      "Describe your approach to CI/CD pipelines for a full-stack monorepo.",
      "How do you balance developer experience with production performance in a full-stack app?",
      "What is your strategy for handling breaking API changes without downtime?",
      "How would you design the data layer for an application that needs both relational and document storage?",
    ],
  },
  devops: {
    mid: [
      "What is the difference between Docker and a virtual machine?",
      "How do you manage secrets in a Kubernetes cluster?",
      "Describe a CI/CD pipeline you have built from scratch.",
      "What is blue-green deployment and when would you use it?",
      "How do you monitor and alert on application health in production?",
    ],
    senior: [
      "How would you design a multi-region deployment strategy for a critical service?",
      "Describe your approach to infrastructure-as-code and how you manage drift.",
      "How do you handle incident response and post-mortems in your team?",
      "What strategies do you use to reduce cloud costs without sacrificing reliability?",
      "How would you implement a zero-trust security model for a cloud-native application?",
    ],
  },
  general: {
    junior: [
      "Tell me about a project you are proud of and what you learned from it.",
      "How do you approach debugging a problem you have never seen before?",
      "What is version control and how do you use Git in your daily workflow?",
      "How do you prioritise tasks when you have multiple deadlines?",
      "Describe a time you received critical feedback and how you responded.",
    ],
    mid: [
      "Describe a technically challenging problem you solved and walk me through your approach.",
      "How do you keep your technical skills up to date?",
      "Tell me about a time you had to make a trade-off between speed and quality.",
      "How do you collaborate with designers and product managers on a feature?",
      "What does good code review look like to you?",
    ],
    senior: [
      "How do you mentor junior engineers while still delivering on your own commitments?",
      "Describe a time you influenced a technical decision at the team or company level.",
      "How do you approach technical debt — when do you pay it down and when do you live with it?",
      "Tell me about a system you designed that did not scale as expected and what you did.",
      "How do you build alignment across teams with different priorities?",
    ],
  },
};

/** Normalise a role string to one of our bank keys */
function normaliseRole(role: string): string {
  const r = role.toLowerCase();
  if (r.includes("front")) return "frontend";
  if (r.includes("back")) return "backend";
  if (r.includes("full") || r.includes("stack")) return "fullstack";
  if (r.includes("devops") || r.includes("sre") || r.includes("platform")) return "devops";
  return "general";
}

/** Normalise a level string to junior / mid / senior */
function normaliseLevel(level: string): string {
  const l = level.toLowerCase();
  if (l.includes("junior") || l.includes("entry") || l.includes("grad")) return "junior";
  if (l.includes("senior") || l.includes("lead") || l.includes("staff") || l.includes("principal")) return "senior";
  return "mid";
}

/** Pick questions from the static bank */
function getStaticQuestions(role: string, level: string, amount: number): string[] {
  const roleKey = normaliseRole(role);
  const levelKey = normaliseLevel(level);

  const bank =
    STATIC_QUESTIONS[roleKey]?.[levelKey] ??
    STATIC_QUESTIONS[roleKey]?.["mid"] ??
    STATIC_QUESTIONS["general"][levelKey] ??
    STATIC_QUESTIONS["general"]["mid"];

  // Shuffle so repeated calls feel different
  const shuffled = [...bank].sort(() => Math.random() - 0.5);
  return shuffled.slice(0, amount);
}

// ─── Groq fallback ───────────────────────────────────────────────────────────

async function generateWithGroq(
  role: string,
  level: string,
  type: string,
  amount: number
): Promise<string[]> {
  const apiKey = process.env.GROQ_API_KEY;
  if (!apiKey) throw new Error("GROQ_API_KEY not set");

  const groq = new Groq({ apiKey });

  const prompt =
    `Generate exactly ${amount} ${type.toLowerCase()} interview questions for a ${level} ${role} position. ` +
    `Return ONLY a numbered list, one question per line, no extra commentary. Example format:\n` +
    `1. Question one?\n2. Question two?`;

  const completion = await groq.chat.completions.create({
    model: "llama-3.1-8b-instant",
    messages: [{ role: "user", content: prompt }],
    max_tokens: 400,
    temperature: 0.7,
  });

  const text = completion.choices[0]?.message?.content ?? "";

  // Parse numbered lines
  const questions: string[] = [];
  for (const line of text.split("\n")) {
    const match = line.match(/^\d+[\.\)]\s*(.+)/);
    if (match) {
      let q = match[1].trim();
      if (!q.endsWith("?")) q += "?";
      if (q.length > 15) questions.push(q);
    }
    if (questions.length >= amount) break;
  }

  if (questions.length === 0) throw new Error("Groq returned no parseable questions");
  return questions;
}

// ─── Public API ──────────────────────────────────────────────────────────────

/**
 * Generate fallback questions.
 * Tries Groq first (fast, free), then falls back to the static bank.
 */
export async function generateFallbackQuestions(
  role: string,
  level: string,
  type: string,
  amount: number
): Promise<FallbackResult> {
  // 1. Try Groq
  try {
    const questions = await generateWithGroq(role, level, type, amount);
    console.log(`✅ Fallback: Groq generated ${questions.length} questions`);
    return { questions, source: "groq" };
  } catch (err) {
    console.warn("⚠️ Groq fallback failed, using static bank:", err instanceof Error ? err.message : err);
  }

  // 2. Static bank — always works
  const questions = getStaticQuestions(role, level, amount);
  console.log(`✅ Fallback: static bank returned ${questions.length} questions`);
  return { questions, source: "static" };
}
