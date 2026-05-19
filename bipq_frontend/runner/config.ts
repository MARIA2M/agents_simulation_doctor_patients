import type { BIPQQuestion } from "./types";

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
    id: "treatment_control",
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
    id: "emotional_response",   // matches patient JSON key exactly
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

export const BMQ_QUESTIONS: BIPQQuestion[] = [
  {
    id: "specific_necessity",
    label: "Specific-Necessity",
    text: "How necessary do you feel your prescribed medication is for your health?",
    low: "not at all necessary",
    high: "absolutely essential",
    isCauses: false,
  },
  {
    id: "specific_concerns",
    label: "Specific-Concerns",
    text: "Do you have any concerns or worries about your medication — side effects, long-term effects, dependence?",
    low: "no concerns at all",
    high: "very strongly concerned",
    isCauses: false,
  },
  {
    id: "general_harm",
    label: "General-Harm",
    text: "How do you feel about medicines in general — do you think they cause more harm than good?",
    low: "medicines are safe and beneficial",
    high: "medicines are fundamentally harmful",
    isCauses: false,
  },
  {
    id: "general_overuse",
    label: "General-Overuse",
    text: "Do you feel that doctors tend to prescribe too many medications?",
    low: "doctors prescribe appropriately",
    high: "doctors massively over-prescribe",
    isCauses: false,
  },
];

// Maximum follow-up questions per BIPQ item before forcing a score
export const MAX_FOLLOW_UPS = 2;

// Minimum word count below which a follow-up is triggered
export const SHORT_RESPONSE_THRESHOLD = 10;
