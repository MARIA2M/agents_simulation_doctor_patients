// src/types.ts

export type Phase = "setup" | "running" | "complete";
export type Turn = "doctor" | "patient" | "scoring" | null;

export type Role = "doctor" | "patient";
export interface Message {
  role: Role;
  content: string;
}

export interface BIPQQuestion {
  id: string;
  label: string;
  text: string;
  low: string | null;
  high: string | null;
  isCauses: boolean;
}

export type ScoreValue = number | (string | null)[];
export type BmqScores = Record<string, number>; // floats 1.0–5.0
export type Scores = Record<string, ScoreValue>;

export interface ScorerResult {
  id: string;
  value: ScoreValue;
  causesAnalysis?: CausesScore;
}

// Patient profile (matches the JSON files in patients/)
export interface PatientProfile {
  patient_id: string;
  disease_profile: {
    diagnosis: string;
    stage: string;
    treatment_regimen: string;
    key_symptoms: string[];
    trajectory: string;
    demographics: { age: number; gender: string; occupation: string };
  };
  belief_profile: {
    b_ipq: Record<string, number | string[]>;
    bmq: Record<string, number>;
  };
}

// Summary returned by GET /patients
export interface PatientSummary {
  patient_id: string;
  disease: string;
  age: number;
  gender: string;
  occupation: string;
  stage: string;
  key_symptoms: string[];
}

// Causes scoring — returned by the FastAPI /score endpoint
export type CauseCategory =
  | "biological" | "behavioural" | "psychological"
  | "social" | "medical" | "chance" | "unknown";

export interface ClassifiedCause {
  text: string;
  category: CauseCategory;
}

export interface CauseMatch {
  ground_truth: ClassifiedCause;
  inferred: ClassifiedCause | null;
  similarity: number;
  matched: boolean;
}

export interface CausesScore {
  inferred_causes: ClassifiedCause[];
  category_diversity: number;
  ground_truth_causes?: ClassifiedCause[];
  matches?: CauseMatch[];
  coverage_score?: number;
  mean_similarity?: number;
  unmatched_inferred?: ClassifiedCause[];
}
