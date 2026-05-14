import { useEffect, useRef } from "react";
import { BIPQ_QUESTIONS } from "../config";
import MessageBubble from "./MessageBubble";
import ProgressPanel from "./ProgressPanel";
import ThinkingDots from "./ThinkingDots";
import type { Message, Scores, Turn } from "../types";

interface Props {
  messages: Message[];
  currentTurn: Turn;
  qIndex: number;
  scores: Scores;
}

export default function InterviewScreen({ messages, currentTurn, qIndex, scores }: Props) {
  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, currentTurn]);

  const scoredCount = BIPQ_QUESTIONS.filter((q) => scores[q.id] !== undefined).length;

  return (
    <main className="interview">
      <header className="interview__header">
        <span className="interview__title">Interview in progress</span>
        <span className="interview__progress">
          {scoredCount} / {BIPQ_QUESTIONS.length} scored
        </span>
      </header>

      <div className="interview__body">
        <ProgressPanel qIndex={qIndex} scores={scores} />

        <section className="chat">
          <div className="chat__messages">
            {messages.map((m, i) => (
              <MessageBubble key={i} message={m} />
            ))}

            {currentTurn === "doctor" && <ThinkingDots label="Doctor" />}
            {currentTurn === "patient" && <ThinkingDots label="Patient" />}
            {currentTurn === "scoring" && (
              <p className="chat__scoring-note">Extracting score…</p>
            )}

            <div ref={chatEndRef} />
          </div>
        </section>
      </div>
    </main>
  );
}
