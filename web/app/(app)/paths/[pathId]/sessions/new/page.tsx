import { PathSession } from "@/components/learning/PathSession";
import { asLearningMode, asLearningRequest } from "@/features/learning/api";

export default async function NewPathSessionPage({
  params,
  searchParams,
}: Readonly<{
  params: Promise<{ pathId: string }>;
  searchParams: Promise<{ start?: string; mode?: string; ask?: string; point?: string }>;
}>) {
  const { pathId } = await params;
  const { start, mode, ask, point } = await searchParams;
  return (
    <PathSession
      key={`new:${pathId}:${mode ?? ""}:${ask ?? ""}:${point ?? ""}`}
      pathId={pathId}
      start={start === "1"}
      mode={asLearningMode(mode)}
      request={asLearningRequest(ask)}
      point={point ?? ""}
    />
  );
}
