import { BIPQ_QUESTIONS } from "../config";
import type { Scores } from "../types";

interface Props {
  qIndex: number;
  scores: Scores;
}

export default function ProgressPanel({ qIndex, scores }: Props) {
  return (
    <aside className="progress-panel">
      {BIPQ_QUESTIONS.map((q, i) => {
        const isDone = scores[q.id] !== undefined;
        const isActive = i === qIndex;

        return (
          <div
            key={q.id}
            className={[
              "progress-item",
              isDone ? "progress-item--done" : "",
              isActive ? "progress-item--active" : "",
            ]
              .filter(Boolean)
              .join(" ")}
          >
            <span className="progress-item__icon">
              {isDone ? "✓" : isActive ? "·" : "○"}
            </span>
            <span className="progress-item__label">{q.label}</span>
          </div>
        );
      })}
    </aside>
  );
}
