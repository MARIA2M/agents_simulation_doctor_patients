import type { BIPQQuestion, Disease, PersonalityKey, PersonalityProfile } from "./types";

// ─── Ollama settings ──────────────────────────────────────────────────────────
// Make sure Ollama is running: `ollama serve`
// Allow browser requests: `OLLAMA_ORIGINS=* ollama serve`
// Pull a model first: `ollama pull llama3.2`

export const OLLAMA_URL = "http://localhost:11434";
export const OLLAMA_MODEL = "llama3.2"; // swap to any model you have pulled

// ─── Diseases ─────────────────────────────────────────────────────────────────

export const DISEASES: Disease[] = ["HIV", "CLL"];

// ─── Personality profiles ─────────────────────────────────────────────────────

export const PERSONALITIES: Record<PersonalityKey, PersonalityProfile> = {
  anxious: {
    label: "Anxious",
    icon: "ti-bolt",
    accentClass: "accent-warning",
    description:
      "Constantly worried, frequently expresses fear about the future and tends to catastrophize.",
    prompt:
      "You are very anxious and constantly worried about your illness. You frequently express fear about the future and tend to catastrophize.",
  },
  stoic: {
    label: "Stoic",
    icon: "ti-square",
    accentClass: "accent-neutral",
    description:
      "Calm and emotionally restrained. Gives short, matter-of-fact answers and rarely shows emotion.",
    prompt:
      "You are calm and emotionally restrained. You give short, matter-of-fact answers and rarely show emotion.",
  },
  optimistic: {
    label: "Optimistic",
    icon: "ti-sun",
    accentClass: "accent-success",
    description:
      "Upbeat and hopeful despite diagnosis. Focuses on good days and trusts that treatment will work.",
    prompt:
      "You have a positive outlook despite your diagnosis. You focus on good days and trust that your treatment will work.",
  },
  depressed: {
    label: "Depressed",
    icon: "ti-cloud-rain",
    accentClass: "accent-depressed",
    description:
      "Feels hopeless and overwhelmed by illness. Low-energy with a pessimistic view of prognosis.",
    prompt:
      "You feel hopeless and overwhelmed by your illness. You are low-energy and pessimistic about your prognosis.",
  },
  angry: {
    label: "Angry",
    icon: "ti-flame",
    accentClass: "accent-danger",
    description:
      "Frustrated and sometimes bitter about the diagnosis. Feels let down by the medical system.",
    prompt:
      "You are frustrated and sometimes bitter about your diagnosis. You feel let down by the medical system and resent being sick.",
  },
};

export const PERSONALITY_KEYS = Object.keys(PERSONALITIES) as PersonalityKey[];

// ─── BIPQ questions ───────────────────────────────────────────────────────────

export const BIPQ_QUESTIONS: BIPQQuestion[] = [
  {
    id: "consequences",
    label: "Consequences",
    text: "How much does your illness affect your daily life?",
    low: "no affect at all",
    high: "severely affects life",
    isCauses: false,
  },
  {
    id: "timeline",
    label: "Timeline",
    text: "How long do you think your illness will last?",
    low: "a very short time",
    high: "forever",
    isCauses: false,
  },
  {
    id: "personal_control",
    label: "Personal control",
    text: "How much control do you feel you have over your illness?",
    low: "absolutely no control",
    high: "extreme control",
    isCauses: false,
  },
  {
    id: "treatment_ctrl",
    label: "Treatment control",
    text: "How much do you think your treatment can help?",
    low: "not at all helpful",
    high: "extremely helpful",
    isCauses: false,
  },
  {
    id: "identity",
    label: "Identity",
    text: "How much do you experience symptoms?",
    low: "no symptoms at all",
    high: "many severe symptoms",
    isCauses: false,
  },
  {
    id: "concern",
    label: "Concern",
    text: "How concerned are you about your illness?",
    low: "not at all concerned",
    high: "extremely concerned",
    isCauses: false,
  },
  {
    id: "coherence",
    label: "Coherence",
    text: "How well do you feel you understand your illness?",
    low: "don't understand at all",
    high: "understand very clearly",
    isCauses: false,
  },
  {
    id: "emotional",
    label: "Emotional response",
    text: "How much does your illness affect you emotionally?",
    low: "not at all",
    high: "extremely affected",
    isCauses: false,
  },
  {
    id: "causes",
    label: "Causal beliefs",
    text: "What do you believe are the main factors that caused your illness?",
    low: null,
    high: null,
    isCauses: true,
  },
];

// Maximum follow-up questions per BIPQ item before forcing a score
export const MAX_FOLLOW_UPS = 2;

// Minimum word count below which a follow-up is triggered
export const SHORT_RESPONSE_THRESHOLD = 10;
