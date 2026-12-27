import {
  Brain,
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

/** The path's emblem. */
export function Emblem({
  value,
  size,
  className,
}: {
  value: string;
  size: number;
  className?: string;
}) {
  const found = EMBLEMS.find((emblem) => emblem.value === value);
  return found ? (
    <found.Icon size={size} strokeWidth={1.75} className={className} />
  ) : (
    <Compass size={size} strokeWidth={1.75} className={className} />
  );
}
