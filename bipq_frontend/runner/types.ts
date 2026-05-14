// ─── App phases ──────────────────────────────────────────────────────────────

export type Phase = "setup" | "running" | "complete";

export type Turn = "doctor" | "patient" | "scoring" | null;

// ─── Conversation ─────────────────────────────────────────────────────────────

export type Role = "doctor" | "patient";

export interface Message {
  role: Role;
  content: string;
}

// ─── BIPQ ─────────────────────────────────────────────────────────────────────

export interface BIPQQuestion {
  id: string;
  label: string;
  text: string;
  low: string | null;
  high: string | null;
  isCauses: boolean;
}

export type ScoreValue = number | (string | null)[];

export type Scores = Record<string, ScoreValue>;

export interface ScorerResult {
  id: string;
  value: ScoreValue;
}

// ─── Personality ──────────────────────────────────────────────────────────────

export type PersonalityKey = "anxious" | "stoic" | "optimistic" | "depressed" | "angry";

export interface PersonalityProfile {
  label: string;
  icon: string;             // Tabler icon class e.g. "ti-bolt"
  accentClass: string;      // CSS class for accent colour
  description: string;
  prompt: string;
}

// ─── Disease ──────────────────────────────────────────────────────────────────

export type Disease = "HIV" | "CLL";
