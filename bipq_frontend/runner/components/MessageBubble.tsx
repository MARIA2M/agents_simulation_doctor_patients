import type { Message } from "../types";

interface Props {
  message: Message;
}

export default function MessageBubble({ message }: Props) {
  const isDoctor = message.role === "doctor";

  return (
    <div className={`bubble-row ${isDoctor ? "bubble-row--doctor" : "bubble-row--patient"}`}>
      <div className="bubble-meta">
        {isDoctor ? "Doctor" : "Patient"}
      </div>
      <div className={`bubble ${isDoctor ? "bubble--doctor" : "bubble--patient"}`}>
        {message.content}
      </div>
    </div>
  );
}
