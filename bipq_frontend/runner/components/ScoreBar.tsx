import { useEffect, useState } from "react";
import type { BIPQQuestion } from "../types";

interface Props {
  question: BIPQQuestion;
  value: number;
  animationDelay?: number; // ms
}

export default function ScoreBar({ question, value, animationDelay = 0 }: Props) {
  const [width, setWidth] = useState(0);

  useEffect(() => {
    const t = setTimeout(() => setWidth((value / 10) * 100), animationDelay + 100);
    return () => clearTimeout(t);
  }, [value, animationDelay]);

  return (
    <div className="score-bar">
      <div className="score-bar__header">
        <span className="score-bar__label">{question.label}</span>
        <span className="score-bar__value">{value}/10</span>
      </div>

      <div className="score-bar__track">
        <div
          className="score-bar__fill"
          style={{ width: `${width}%`, transition: "width 0.9s cubic-bezier(0.22,1,0.36,1)" }}
        />
      </div>

      <div className="score-bar__scale">
        <span>0 — {question.low}</span>
        <span>{question.high} — 10</span>
      </div>
    </div>
  );
}
