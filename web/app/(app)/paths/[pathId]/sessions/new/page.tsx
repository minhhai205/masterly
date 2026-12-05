import { PathSession } from "@/components/learning/PathSession";
import { asLearningMode } from "@/features/learning/api";

export default async function NewPathSessionPage({
  params,
  searchParams,
}: Readonly<{
  params: Promise<{ pathId: string }>;
  searchParams: Promise<{ start?: string; mode?: string; point?: string }>;
}>) {
  const { pathId } = await params;
  const { start, mode, point } = await searchParams;
  return (
    <PathSession
      key={`new:${pathId}:${mode ?? ""}:${point ?? ""}`}
      pathId={pathId}
      start={start === "1"}
      mode={asLearningMode(mode)}
      point={point ?? ""}
    />
  );
}
