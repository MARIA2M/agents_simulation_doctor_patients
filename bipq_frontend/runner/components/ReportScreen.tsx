import { BIPQ_QUESTIONS } from "../config";
import ScoreBar from "./ScoreBar";
import CausesPanel from "./CausesPanel";
import type { CausesScore, Scores } from "../types";
import type { EvaluationReport } from "../api";

interface Props {
  scores: Scores;
  causesScore: CausesScore | null;
  evalReport: EvaluationReport | null;
  patientId: string;
  disease: string;
  onRestart: () => void;
}

export default function ReportScreen({
  scores, causesScore, evalReport, patientId, disease, onRestart,
}: Props) {
  const scoredQuestions = BIPQ_QUESTIONS.filter((q) => !q.isCauses);

  return (
    <main className="report">
      <header className="report__header">
        <div>
          <h1 className="report__title">Assessment results</h1>
          <div className="report__badges">
            <span className="badge badge--info">{disease}</span>
            <span className="badge badge--info">{patientId}</span>
          </div>
        </div>
        <button className="restart-btn" onClick={onRestart}>New interview</button>
      </header>

      {/* B-IPQ score bars */}
      <section className="report__scores">
        {scoredQuestions.map((q, i) => {
          const value = scores[q.id];
          if (typeof value !== "number") return null;
          return <ScoreBar key={q.id} question={q} value={value} animationDelay={i * 80} />;
        })}
      </section>

      {/* Causes */}
      {causesScore && <CausesPanel causesScore={causesScore} />}

      {/* Evaluation metrics */}
      {evalReport && (
        <section className="eval-section">
          <h2 className="eval-section__title">Evaluation vs. ground truth</h2>

          <div className="eval-table">
            <div className="eval-row eval-row--header">
              <span>Dimension</span><span>GT</span><span>Inf</span>
              <span>AE</span><span>Bias</span><span>±1</span><span>±2</span>
            </div>
            {evalReport.dimensions.map((d) => (
              <div key={d.id} className={`eval-row ${d.within_1 ? "eval-row--ok" : "eval-row--miss"}`}>
                <span>{d.label}</span>
                <span>{d.ground_truth}</span>
                <span>{d.inferred}</span>
                <span>{d.absolute_error.toFixed(1)}</span>
                <span className={d.bias > 0 ? "bias--over" : d.bias < 0 ? "bias--under" : ""}>
                  {d.bias > 0 ? "+" : ""}{d.bias.toFixed(1)}
                </span>
                <span>{d.within_1 ? "✓" : "✗"}</span>
                <span>{d.within_2 ? "✓" : "✗"}</span>
              </div>
            ))}
          </div>

          <div className="eval-metrics">
            {[
              { label: "MAE",       value: evalReport.mae.toFixed(3) },
              { label: "Bias",      value: (evalReport.mean_bias > 0 ? "+" : "") + evalReport.mean_bias.toFixed(3) },
              { label: "Pearson r", value: evalReport.pearson_r.toFixed(3) },
              { label: "Exact",     value: `${evalReport.exact_matches}/${evalReport.total}` },
              { label: "Within ±1", value: `${evalReport.within_1_pct}%` },
              { label: "Within ±2", value: `${evalReport.within_2_pct}%` },
            ].map(({ label, value }) => (
              <div key={label} className="eval-metric">
                <span className="eval-metric__label">{label}</span>
                <span className="eval-metric__value">{value}</span>
              </div>
            ))}
          </div>
        </section>
      )}
    </main>
  );
}
