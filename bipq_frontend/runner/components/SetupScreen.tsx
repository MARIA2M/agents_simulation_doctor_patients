import { useEffect, useState } from "react";
import { fetchPatients, fetchPatient } from "../api";
import type { PatientSummary, PatientProfile } from "../types";

interface Props {
  onStart: (profile: PatientProfile) => void;
  saveEnabled: boolean;
  onToggleSave: () => void;
}

export default function SetupScreen({ onStart, saveEnabled, onToggleSave }: Props) {
  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchPatients()
      .then(setPatients)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const handleStart = async () => {
    if (!selected) return;
    setStarting(true);
    try {
      const profile = await fetchPatient(selected) as PatientProfile;
      onStart(profile);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load patient");
      setStarting(false);
    }
  };

  const hivPatients = patients.filter((p) => p.disease === "HIV");
  const cllPatients = patients.filter((p) => p.disease === "CLL");

  return (
    <main className="setup">
      <header className="setup__header">
        <h1 className="setup__title">BIPQ interview demo</h1>
        <p className="setup__subtitle">
          Select a patient profile to begin. The doctor LLM will conduct a
          naturalistic interview; the patient LLM responds based on the
          profile's clinical details and B-IPQ belief scores. Evaluation
          metrics are computed against the profile's ground truth at the end.
        </p>
      </header>

      {error && <p className="error-banner">{error}</p>}

      {loading ? (
        <p className="setup__loading">Loading patients…</p>
      ) : (
        <>
          {[{ label: "HIV patients", list: hivPatients }, { label: "CLL patients", list: cllPatients }].map(
            ({ label, list }) => (
              <section className="setup__section" key={label}>
                <h2 className="setup__section-label">{label}</h2>
                <div className="patient-grid">
                  {list.map((p) => (
                    <button
                      key={p.patient_id}
                      className={`patient-card ${selected === p.patient_id ? "patient-card--selected" : ""}`}
                      onClick={() => setSelected(p.patient_id)}
                    >
                      <span className="patient-card__id">{p.patient_id}</span>
                      <span className="patient-card__demo">{p.age} y/o {p.gender}</span>
                      {p.occupation && (
                        <span className="patient-card__occupation">{p.occupation}</span>
                      )}
                      {p.key_symptoms.length > 0 && (
                        <span className="patient-card__symptoms">
                          {p.key_symptoms.slice(0, 2).join(" · ")}
                        </span>
                      )}
                    </button>
                  ))}
                </div>
              </section>
            )
          )}

          <button className="save-toggle" onClick={onToggleSave} type="button">
            <span className={`save-toggle__indicator ${saveEnabled ? "save-toggle__indicator--on" : ""}`} />
            {saveEnabled ? "Save transcript" : "Don't save transcript"}
          </button>

          <button
            className="start-btn"
            onClick={handleStart}
            disabled={!selected || starting}
          >
            {starting ? "Loading profile…" : "Start interview"}
          </button>
        </>
      )}
    </main>
  );
}
