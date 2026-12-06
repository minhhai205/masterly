/**
 * Completion drawn as a ring. The arc is in the page's ink and turns primary
 * only when the path is finished; the label carries a small `%` so it reads as
 * a quantity, not an id.
 */
export function ProgressRing({
  value,
  size = 32,
  stroke = 1.75,
}: {
  /** Completion in 0..1. */
  value: number;
  size?: number;
  stroke?: number;
}) {
  const safe = Math.max(0, Math.min(1, Number.isFinite(value) ? value : 0));
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const complete = safe >= 1;
  return (
    <span
      className="relative inline-flex shrink-0 items-center justify-center"
      style={{ width: size, height: size }}
    >
      <svg width={size} height={size} aria-hidden="true" className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="var(--border)"
          strokeWidth={stroke}
          opacity={0.45}
        />
        {safe > 0 && (
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={complete ? "var(--primary)" : "var(--foreground)"}
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={circumference * (1 - safe)}
            opacity={complete ? 1 : 0.7}
            className="transition-[stroke-dashoffset] duration-500"
          />
        )}
      </svg>
      <span className="absolute flex items-baseline text-[var(--muted-foreground)]">
        <span className="text-[11px] font-medium leading-none tabular-nums">
          {Math.round(safe * 100)}
        </span>
        <span className="text-[7px] font-medium leading-none opacity-70">%</span>
      </span>
    </span>
  );
}
