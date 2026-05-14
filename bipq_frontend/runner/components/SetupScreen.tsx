import { DISEASES, PERSONALITIES, PERSONALITY_KEYS } from "../config";
import type { Disease, PersonalityKey } from "../types";

interface Props {
  disease: Disease;
  setDisease: (d: Disease) => void;
  personality: PersonalityKey;
  setPersonality: (p: PersonalityKey) => void;
  onStart: () => void;
}

export default function SetupScreen({
  disease,
  setDisease,
  personality,
  setPersonality,
  onStart,
}: Props) {
  return (
    <main className="setup">
      <header className="setup__header">
        <h1 className="setup__title">BIPQ interview demo</h1>
        <p className="setup__subtitle">
          A doctor LLM interviews a patient LLM using the Brief Illness
          Perception Questionnaire. Configure the patient below, then watch the
          conversation unfold and receive a scored report.
        </p>
      </header>

      {/* Disease selector */}
      <section className="setup__section">
        <h2 className="setup__section-label">Disease</h2>
        <div className="toggle-group">
          {DISEASES.map((d) => (
            <button
              key={d}
              className={`toggle-btn ${disease === d ? "toggle-btn--active" : ""}`}
              onClick={() => setDisease(d)}
            >
              {d}
            </button>
          ))}
        </div>
      </section>

      {/* Personality selector */}
      <section className="setup__section">
        <h2 className="setup__section-label">Patient personality</h2>
        <div className="personality-grid">
          {PERSONALITY_KEYS.map((key) => {
            const p = PERSONALITIES[key];
            const selected = personality === key;
            return (
              <button
                key={key}
                className={`personality-card ${p.accentClass} ${selected ? "personality-card--selected" : ""}`}
                onClick={() => setPersonality(key)}
              >
                <span className="personality-card__label">{p.label}</span>
                <span className="personality-card__desc">{p.description}</span>
              </button>
            );
          })}
        </div>
      </section>

      <button className="start-btn" onClick={onStart}>
        Start interview
      </button>
    </main>
  );
}
