import {
  Brain,
  CircleCheck,
  Compass,
  FlaskConical,
  Mountain,
  Orbit,
  Ruler,
  Sprout,
  Telescope,
  type LucideIcon,
} from "lucide-react";

/** The stored value is an emoji; it is shown as the line icon it stands for. */
export const EMBLEMS: { value: string; Icon: LucideIcon }[] = [
  { value: "🧭", Icon: Compass },
  { value: "🏔️", Icon: Mountain },
  { value: "🌿", Icon: Sprout },
  { value: "🔭", Icon: Telescope },
  { value: "🧪", Icon: FlaskConical },
  { value: "🧠", Icon: Brain },
  { value: "📐", Icon: Ruler },
  { value: "🌌", Icon: Orbit },
];

/** The path's emblem, or a check once every point is mastered. */
export function Emblem({
  value,
  done = false,
  size,
  className,
}: {
  value: string;
  done?: boolean;
  size: number;
  className?: string;
}) {
  if (done) return <CircleCheck size={size} strokeWidth={1.75} className={className} />;
  const found = EMBLEMS.find((emblem) => emblem.value === value);
  return found ? (
    <found.Icon size={size} strokeWidth={1.75} className={className} />
  ) : (
    <Compass size={size} strokeWidth={1.75} className={className} />
  );
}
