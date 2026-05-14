import { BIPQ_QUESTIONS, PERSONALITIES } from "../config";
import ScoreBar from "./ScoreBar";
import type { Disease, PersonalityKey, Scores } from "../types";

interface Props {
  scores: Scores;
  disease: Disease;
  personality: PersonalityKey;
  onRestart: () => void;
  onSave: () => void;
}

export default function ReportScreen({ scores, disease, personality, onRestart, onSave }: Props) {
  const p = PERSONALITIES[personality];
  const scoredQuestions = BIPQ_QUESTIONS.filter((q) => !q.isCauses);
  const causes = (scores["causes"] as (string | null)[]) ?? [];
  const validCauses = causes.filter(Boolean) as string[];

  return (
    <main className="report">
      <header className="report__header">
        <div>
          <h1 className="report__title">Assessment results</h1>
          <div className="report__badges">
            <span className="badge badge--info">{disease}</span>
            <span className={`badge ${p.accentClass}`}>{p.label} patient</span>
          </div>
        </div>
        <div style={{ display: "flex", gap: "8px" }}>
          <button className="restart-btn" onClick={onSave}>
            Download transcript
          </button>
          <button className="restart-btn" onClick={onRestart}>
            New interview
          </button>
        </div>
      </header>

      {/* Scored questions */}
      <section className="report__scores">
        {scoredQuestions.map((q, i) => {
          const value = scores[q.id];
          if (typeof value !== "number") return null;
          return (
            <ScoreBar
              key={q.id}
              question={q}
              value={value}
              animationDelay={i * 80}
            />
          );
        })}
      </section>

      {/* Causal beliefs */}
      {validCauses.length > 0 && (
        <section className="report__causes">
          <h2 className="report__causes-title">Causal beliefs</h2>
          <ol className="causes-list">
            {validCauses.map((cause, i) => (
              <li key={i} className="causes-list__item">
                {cause}
              </li>
            ))}
          </ol>
        </section>
      )}
    </main>
  );
}
