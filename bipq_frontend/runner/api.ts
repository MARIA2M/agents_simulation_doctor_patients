import { BIPQ_QUESTIONS, OLLAMA_MODEL, OLLAMA_URL } from "./config";
import type { Disease, Message, ScorerResult } from "./types";

// ─── Ollama message format ────────────────────────────────────────────────────

interface OllamaMessage {
  role: "system" | "user" | "assistant";
  content: string;
}

// ─── Shared fetch wrapper ─────────────────────────────────────────────────────

async function ollamaFetch(
  messages: OllamaMessage[],
  temperature = 0.7
): Promise<string> {
  const res = await fetch(`${OLLAMA_URL}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model: OLLAMA_MODEL,
      messages,
      stream: false,
      options: { temperature },
    }),
  });

  if (!res.ok) {
    const err = await res.text();
    throw new Error(`Ollama error ${res.status}: ${err}`);
  }

  const data = await res.json();
  return (data.message?.content ?? "").trim();
}

// ─── Doctor ───────────────────────────────────────────────────────────────────

export async function callDoctor(
  qIndex: number,
  isFollowUp: boolean,
  disease: Disease
): Promise<string> {
  const q = BIPQ_QUESTIONS[qIndex];

  const instruction = isFollowUp
    ? `The patient gave a brief answer about: "${q.text}". Ask a warm, natural follow-up. One sentence only.`
    : `Ask the patient about: "${q.text}". Phrase it naturally and empathetically. Do NOT mention a numeric scale. One or two sentences only.`;

  return ollamaFetch([
    {
      role: "system",
      content: `You are a compassionate doctor administering the Brief Illness Perception Questionnaire to a patient with ${disease}. Be warm and professional.`,
    },
    { role: "user", content: instruction },
  ]);
}

// ─── Patient ──────────────────────────────────────────────────────────────────

export async function callPatient(
  history: Message[],
  disease: Disease,
  personalityPrompt: string
): Promise<string> {
  // Doctor messages → role "user", patient messages → role "assistant"
  const historyMessages: OllamaMessage[] = history.map((m) => ({
    role: m.role === "doctor" ? "user" : "assistant",
    content: m.content,
  }));

  // Last message must be from the user (doctor)
  if (
    !historyMessages.length ||
    historyMessages[historyMessages.length - 1].role !== "user"
  ) {
    historyMessages.push({ role: "user", content: "Hello" });
  }

  return ollamaFetch([
    {
      role: "system",
      content: `You are a patient with ${disease}. ${personalityPrompt}\nRespond naturally in 2–4 sentences. Never mention numbers or rating scales. Speak as a real patient would.`,
    },
    ...historyMessages,
  ]);
}

// ─── Scorer ───────────────────────────────────────────────────────────────────

export async function callScorer(
  qIndex: number,
  exchange: string[]
): Promise<ScorerResult> {
  const q = BIPQ_QUESTIONS[qIndex];
  const exchangeText = exchange.join(" | ");

  const prompt = q.isCauses
    ? `Patient was asked: "${q.text}"\nPatient said: "${exchangeText}"\n\nExtract up to 3 causes they mentioned.\nRespond ONLY with valid JSON (no markdown, no extra text):\n{"causes":["cause1","cause2","cause3"]}\nUse null for missing slots.`
    : `Patient was asked: "${q.text}"\nPatient said: "${exchangeText}"\n\nScale: 0 = ${q.low}, 10 = ${q.high}\nAssign the best score 0-10.\nRespond ONLY with valid JSON (no markdown, no extra text):\n{"score":<integer>}`;

  const raw = await ollamaFetch(
    [
      {
        role: "system",
        content:
          "You are a clinical assessor. Extract scores from patient statements. Return ONLY valid JSON, no other text.",
      },
      { role: "user", content: prompt },
    ],
    0.0
  );

  const cleaned = raw.replace(/```json|```/g, "").trim();

  try {
    const parsed: Record<string, unknown> = JSON.parse(cleaned);
    if (q.isCauses) {
      return { id: q.id, value: (parsed.causes as (string | null)[]) ?? [] };
    }
    const score = Math.max(0, Math.min(10, parseInt(String(parsed.score)) || 5));
    return { id: q.id, value: score };
  } catch {
    if (!q.isCauses) {
      const match = cleaned.match(/\b(10|[0-9])\b/);
      return { id: q.id, value: match ? parseInt(match[0]) : 5 };
    }
    return { id: q.id, value: [] };
  }
}
