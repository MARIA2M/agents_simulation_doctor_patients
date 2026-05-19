import { useState } from "react";
import {
  callBmqDoctor, callBmqScorer,
  callDoctor, callPatient, callScorer,
  evaluateScores, saveTranscript,
} from "../runner/api";
import { BIPQ_QUESTIONS, BMQ_QUESTIONS, MAX_FOLLOW_UPS, SHORT_RESPONSE_THRESHOLD } from "../runner/config";
import SetupScreen from "../runner/components/SetupScreen";
import InterviewScreen from "../runner/components/InterviewScreen";
import ReportScreen from "../runner/components/ReportScreen";
import type {
  BmqScores, Message, PatientProfile, Phase, Scores, Turn, CausesScore,
} from "../runner/types";
import type { EvaluationReport } from "../runner/api";

export default function App() {
  const [phase, setPhase] = useState<Phase>("setup");
  const [profile, setProfile] = useState<PatientProfile | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [scores, setScores] = useState<Scores>({});
  const [bmqScores, setBmqScores] = useState<BmqScores>({});
  const [causesScore, setCausesScore] = useState<CausesScore | null>(null);
  const [evalReport, setEvalReport] = useState<EvaluationReport | null>(null);
  const [qIndex, setQIndex] = useState(0);
  const [currentTurn, setCurrentTurn] = useState<Turn>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveEnabled, setSaveEnabled] = useState(true);

  const disease = profile
    ? (profile.disease_profile.diagnosis.includes("HIV") ? "HIV" : "CLL")
    : "HIV";

  const runConversation = async (
    qi: number, followUps: number,
    msgs: Message[], exchange: string[],
    sc: Scores, prof: PatientProfile
  ): Promise<{ scores: Scores; messages: Message[] }> => {
    if (qi >= BIPQ_QUESTIONS.length) return { scores: sc, messages: msgs };
    setQIndex(qi);

    setCurrentTurn("doctor");
    const dm = await callDoctor(qi, followUps > 0, disease);
    const m1: Message[] = [...msgs, { role: "doctor", content: dm }];
    setMessages([...m1]);

    setCurrentTurn("patient");
    const pm = await callPatient(m1, disease, "", prof as unknown as Record<string, unknown>);
    const m2: Message[] = [...m1, { role: "patient", content: pm }];
    const ex2 = [...exchange, pm];
    setMessages([...m2]);

    const tooShort = pm.split(" ").length < SHORT_RESPONSE_THRESHOLD;
    if (tooShort && followUps < MAX_FOLLOW_UPS) {
      return runConversation(qi, followUps + 1, m2, ex2, sc, prof);
    }

    setCurrentTurn("scoring");
    const gtCauses = prof.belief_profile.b_ipq["causes"] as string[] | undefined;
    const result = await callScorer(qi, ex2, gtCauses);
    const sc2: Scores = { ...sc, [result.id]: result.value };
    if (result.causesAnalysis) setCausesScore(result.causesAnalysis);
    setScores({ ...sc2 });

    return runConversation(qi + 1, 0, m2, [], sc2, prof);
  };

  const runBmqConversation = async (
    qi: number, followUps: number,
    msgs: Message[], exchange: string[],
    bmq: BmqScores, prof: PatientProfile
  ): Promise<{ bmqScores: BmqScores; messages: Message[] }> => {
    if (qi >= BMQ_QUESTIONS.length) return { bmqScores: bmq, messages: msgs };

    setCurrentTurn("doctor");
    const dm = await callBmqDoctor(qi, followUps > 0, disease);
    const m1: Message[] = [...msgs, { role: "doctor", content: dm }];
    setMessages([...m1]);

    setCurrentTurn("patient");
    const pm = await callPatient(m1, disease, "", prof as unknown as Record<string, unknown>);
    const m2: Message[] = [...m1, { role: "patient", content: pm }];
    const ex2 = [...exchange, pm];
    setMessages([...m2]);

    const tooShort = pm.split(" ").length < SHORT_RESPONSE_THRESHOLD;
    if (tooShort && followUps < MAX_FOLLOW_UPS) {
      return runBmqConversation(qi, followUps + 1, m2, ex2, bmq, prof);
    }

    setCurrentTurn("scoring");
    const result = await callBmqScorer(qi, ex2);
    const bmq2: BmqScores = { ...bmq, [result.id]: result.value };
    setBmqScores({ ...bmq2 });

    return runBmqConversation(qi + 1, 0, m2, [], bmq2, prof);
  };

  const handleStart = async (selectedProfile: PatientProfile) => {
    setProfile(selectedProfile);
    setPhase("running");
    setMessages([]);
    setScores({});
    setBmqScores({});
    setCausesScore(null);
    setEvalReport(null);
    setQIndex(0);
    setError(null);

    try {
      const { scores: finalScores, messages: bipqMessages } =
        await runConversation(0, 0, [], [], {}, selectedProfile);

      const { bmqScores: finalBmqScores, messages: finalMessages } =
        await runBmqConversation(0, 0, bipqMessages, [], {}, selectedProfile);

      // Run evaluation against ground truth (B-IPQ + BMQ)
      const gtBipq = selectedProfile.belief_profile.b_ipq as Record<string, number>;
      const inferredNumeric = Object.fromEntries(
        Object.entries(finalScores).filter(([, v]) => typeof v === "number")
      ) as Record<string, number>;
      const report = await evaluateScores(
        { belief_profile: { b_ipq: gtBipq, bmq: selectedProfile.belief_profile.bmq } },
        inferredNumeric,
        finalBmqScores,
      );
      setEvalReport(report);

      if (saveEnabled) {
        await saveTranscript(
          selectedProfile.patient_id,
          finalMessages,
          finalScores as Record<string, unknown>,
          finalBmqScores,
          causesScore ? (causesScore as unknown as Record<string, unknown>) : null,
          selectedProfile as unknown as Record<string, unknown>,
          report as unknown as Record<string, unknown>,
        );
      }

      setPhase("complete");
    } catch (e) {
      setError(e instanceof Error ? e.message : "An error occurred.");
      setPhase("setup");
    } finally {
      setCurrentTurn(null);
    }
  };

  const handleRestart = () => {
    setPhase("setup");
    setMessages([]);
    setScores({});
    setBmqScores({});
    setCausesScore(null);
    setEvalReport(null);
    setError(null);
  };

  return (
    <div className="app-root">
      {error && (
        <div className="error-banner">
          <span>{error}</span>
          <button onClick={() => setError(null)}>Dismiss</button>
        </div>
      )}
      {phase === "setup" && (
        <SetupScreen
          onStart={handleStart}
          saveEnabled={saveEnabled}
          onToggleSave={() => setSaveEnabled((v) => !v)}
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
      {phase === "complete" && profile && (
        <ReportScreen
          scores={scores}
          bmqScores={bmqScores}
          causesScore={causesScore}
          evalReport={evalReport}
          patientId={profile.patient_id}
          disease={disease}
          onRestart={handleRestart}
        />
      )}
    </div>
  );
}
