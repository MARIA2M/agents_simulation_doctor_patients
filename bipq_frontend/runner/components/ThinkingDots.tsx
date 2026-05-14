interface Props {
  label: string;
}

export default function ThinkingDots({ label }: Props) {
  return (
    <div className="thinking">
      <span className="thinking__label">{label} is thinking</span>
      <span className="thinking__dot" style={{ animationDelay: "0s" }} />
      <span className="thinking__dot" style={{ animationDelay: "0.2s" }} />
      <span className="thinking__dot" style={{ animationDelay: "0.4s" }} />
    </div>
  );
}
