import { PathSession } from "@/components/learning/PathSession";
import { asLearningMode } from "@/features/learning/api";

export default async function NewPathSessionPage({
  params,
  searchParams,
}: Readonly<{
  params: Promise<{ pathId: string }>;
  searchParams: Promise<{ start?: string; mode?: string }>;
}>) {
  const { pathId } = await params;
  const { start, mode } = await searchParams;
  return (
    <PathSession
      key={`new:${pathId}:${mode ?? ""}`}
      pathId={pathId}
      start={start === "1"}
      mode={asLearningMode(mode)}
    />
  );
}
