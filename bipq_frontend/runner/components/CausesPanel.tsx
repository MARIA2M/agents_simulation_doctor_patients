import type { CausesScore, CauseCategory } from "../types";

interface Props {
  causesScore: CausesScore;
}

const CATEGORY_COLORS: Record<CauseCategory, string> = {
  biological:    "rgba(18,197,217,0.15)",
  behavioural:   "rgba(246,185,59,0.15)",
  psychological: "rgba(139,142,199,0.2)",
  social:        "rgba(34,211,158,0.15)",
  medical:       "rgba(18,197,217,0.1)",
  chance:        "rgba(120,150,184,0.15)",
  unknown:       "rgba(120,150,184,0.1)",
};

const CATEGORY_TEXT: Record<CauseCategory, string> = {
  biological:    "#12c5d9",
  behavioural:   "#f6b93b",
  psychological: "#8b8ec7",
  social:        "#22d39e",
  medical:       "#a5e8f0",
  chance:        "#7896b8",
  unknown:       "#4a6485",
};

export default function CausesPanel({ causesScore }: Props) {
  const { inferred_causes, ground_truth_causes, matches, coverage_score,
          mean_similarity, unmatched_inferred, category_diversity } = causesScore;

  const hasMatches = matches && matches.length > 0;

  return (
    <section className="causes-panel">
      <h2 className="causes-panel__title">Causal beliefs</h2>

      {hasMatches ? (
        <>
          <div className="causes-table-header">
            <span>Ground truth</span>
            <span>Inferred</span>
            <span>Similarity</span>
          </div>
          {matches!.map((m, i) => (
            <div key={i} className={`causes-row ${m.similarity >= 0.45 ? "causes-row--match" : "causes-row--miss"}`}>
              <div className="causes-cell">
                <span className="cause-text">{m.ground_truth.text}</span>
                <CategoryBadge cat={m.ground_truth.category} />
              </div>
              <div className="causes-cell">
                {m.inferred
                  ? <><span className="cause-text">{m.inferred.text}</span><CategoryBadge cat={m.inferred.category} /></>
                  : <span className="cause-missing">no match</span>}
              </div>
              <div className="causes-cell causes-cell--sim">
                <div className="sim-bar-wrap">
                  <div className="sim-bar-track">
                    <div className="sim-bar-fill" style={{
                      width: `${m.similarity * 100}%`,
                      background: simColor(m.similarity),
                    }} />
                  </div>
                  <span className="sim-bar-label" style={{ color: simColor(m.similarity) }}>
                    {m.similarity.toFixed(2)}
                  </span>
                </div>
              </div>
            </div>
          ))}
          {unmatched_inferred && unmatched_inferred.length > 0 && (
            <div className="causes-unmatched">
              <span className="causes-unmatched__label">Unmatched inferred:</span>
              {unmatched_inferred.map((c, i) => (
                <span key={i} className="cause-chip">
                  <span className="cause-text">{c.text}</span>
                  <CategoryBadge cat={c.category} />
                </span>
              ))}
            </div>
          )}
        </>
      ) : (
        <div className="causes-two-col">
          <div>
            <p className="causes-col-label">Ground truth causes</p>
            {(ground_truth_causes ?? []).map((c, i) => (
              <div key={i} className="cause-item">
                <span className="cause-rank">{i + 1}.</span>
                <div><span className="cause-text">{c.text}</span> <CategoryBadge cat={c.category} /></div>
              </div>
            ))}
            {(!ground_truth_causes || ground_truth_causes.length === 0) && (
              <span className="cause-missing">none</span>
            )}
          </div>
          <div>
            <p className="causes-col-label">Inferred causes</p>
            {inferred_causes.map((c, i) => (
              <div key={i} className="cause-item">
                <span className="cause-rank">{i + 1}.</span>
                <div><span className="cause-text">{c.text}</span> <CategoryBadge cat={c.category} /></div>
              </div>
            ))}
            {inferred_causes.length === 0 && <span className="cause-missing">none extracted</span>}
          </div>
        </div>
      )}

      <div className={`causes-metrics ${!hasMatches ? "causes-metrics--single" : ""}`}>
        <Metric label="Diversity" value={`${(category_diversity * 100).toFixed(0)}%`} />
        {coverage_score != null && <Metric label="Coverage" value={`${(coverage_score * 100).toFixed(0)}%`} />}
        {mean_similarity != null && <Metric label="Mean sim" value={mean_similarity.toFixed(3)} />}
      </div>

      {!hasMatches && ground_truth_causes && ground_truth_causes.length > 0 && (
        <p className="causes-embed-note">
          Semantic similarity unavailable — run <code>ollama pull nomic-embed-text</code> for full matching.
        </p>
      )}
    </section>
  );
}

function simColor(sim: number): string {
  if (sim >= 0.8) return "var(--success)";
  if (sim >= 0.45) return "var(--warning)";
  return "var(--danger)";
}

function CategoryBadge({ cat }: { cat: CauseCategory }) {
  return (
    <span className="cause-badge" style={{
      background: CATEGORY_COLORS[cat],
      color: CATEGORY_TEXT[cat],
    }}>
      {cat}
    </span>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="causes-metric">
      <span className="causes-metric__label">{label}</span>
      <span className="causes-metric__value">{value}</span>
    </div>
  );
}
