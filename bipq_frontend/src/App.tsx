import { useState } from "react";
import { callDoctor, callPatient, callScorer } from "../runner/api";
import {
  BIPQ_QUESTIONS,
  MAX_FOLLOW_UPS,
  PERSONALITIES,
  SHORT_RESPONSE_THRESHOLD,
} from "../runner/config";
import SetupScreen from "../runner/components/SetupScreen";
import InterviewScreen from "../runner/components/InterviewScreen";
import ReportScreen from "../runner/components/ReportScreen";
import type { Disease, Message, PersonalityKey, Phase, Scores, Turn } from "../runner/types";

export default function App() {
  // ── Setup selections ──────────────────────────────────────────────────────
  const [disease, setDisease] = useState<Disease>("HIV");
  const [personality, setPersonality] = useState<PersonalityKey>("anxious");

  // ── Conversation state ────────────────────────────────────────────────────
  const [phase, setPhase] = useState<Phase>("setup");
  const [messages, setMessages] = useState<Message[]>([]);
  const [scores, setScores] = useState<Scores>({});
  const [qIndex, setQIndex] = useState(0);
  const [currentTurn, setCurrentTurn] = useState<Turn>(null);
  const [error, setError] = useState<string | null>(null);

  // ── Conversation runner ───────────────────────────────────────────────────
  // Fully recursive async function — all state is passed as parameters
  // so there are no stale closure issues.

  const runConversation = async (
    qi: number,
    followUps: number,
    msgs: Message[],
    exchange: string[],
    sc: Scores,
    dis: Disease,
    pers: PersonalityKey
  ): Promise<Scores> => {
    if (qi >= BIPQ_QUESTIONS.length) return sc;

    setQIndex(qi);

    // Doctor asks
    setCurrentTurn("doctor");
    const doctorMsg = await callDoctor(qi, followUps > 0, dis);
    const m1: Message[] = [...msgs, { role: "doctor", content: doctorMsg }];
    setMessages([...m1]);

    // Patient responds
    setCurrentTurn("patient");
    const patientMsg = await callPatient(m1, dis, PERSONALITIES[pers].prompt);
    const m2: Message[] = [...m1, { role: "patient", content: patientMsg }];
    const ex2 = [...exchange, patientMsg];
    setMessages([...m2]);

    // Trigger a follow-up if the response is too short and budget allows
    const tooShort = patientMsg.split(" ").length < SHORT_RESPONSE_THRESHOLD;
    if (tooShort && followUps < MAX_FOLLOW_UPS) {
      return runConversation(qi, followUps + 1, m2, ex2, sc, dis, pers);
    }

    // Extract score
    setCurrentTurn("scoring");
    const result = await callScorer(qi, ex2);
    const sc2: Scores = { ...sc, [result.id]: result.value };
    setScores({ ...sc2 });

    // Advance to next question
    return runConversation(qi + 1, 0, m2, [], sc2, dis, pers);
  };

  // ── Handlers ──────────────────────────────────────────────────────────────

  const saveTranscript = (msgs: Message[], sc: Scores, dis: Disease, pers: PersonalityKey) => {
    const payload = {
      config: { disease: dis, personality: pers, model: "llama3.2" },
      conversation: msgs,
      scores: sc,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `transcript_${pers}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleStart = async () => {
    setPhase("running");
    setMessages([]);
    setScores({});
    setQIndex(0);
    setCurrentTurn(null);
    setError(null);

    try {
      const finalScores = await runConversation(0, 0, [], [], {}, disease, personality);
      setPhase("complete");
      saveTranscript(messages, finalScores, disease, personality);
    } catch (e) {
      setError(e instanceof Error ? e.message : "An unexpected error occurred.");
      setPhase("setup");
    } finally {
      setCurrentTurn(null);
    }
  };

  const handleRestart = () => {
    setPhase("setup");
    setMessages([]);
    setScores({});
    setError(null);
  };

  // ── Render ────────────────────────────────────────────────────────────────

  return (
    <div className="app-root">
      {error && (
        <div className="error-banner">
          <span>Error: {error}</span>
          <button onClick={() => setError(null)}>Dismiss</button>
        </div>
      )}

      {phase === "setup" && (
        <SetupScreen
          disease={disease}
          setDisease={setDisease}
          personality={personality}
          setPersonality={setPersonality}
          onStart={handleStart}
        />
      )}

      {phase === "running" && (
        <InterviewScreen
          messages={messages}
          currentTurn={currentTurn}
          qIndex={qIndex}
          scores={scores}
        />
      )}

      {phase === "complete" && (
        <ReportScreen
          scores={scores}
          disease={disease}
          personality={personality}
          onRestart={handleRestart}
          onSave={() => saveTranscript(messages, scores, disease, personality)}
        />
      )}
    </div>
  );
}
