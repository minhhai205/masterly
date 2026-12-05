import { PathSession } from "@/components/learning/PathSession";
import { asLearningRequest } from "@/features/learning/api";

export default async function PathSessionPage({
  params,
  searchParams,
}: Readonly<{
  params: Promise<{ pathId: string; sessionId: string }>;
  searchParams: Promise<{ ask?: string; point?: string }>;
}>) {
  const { pathId, sessionId } = await params;
  const { ask, point } = await searchParams;
  return (
    <PathSession
      key={sessionId}
      pathId={pathId}
      sessionId={sessionId}
      request={asLearningRequest(ask)}
      point={point ?? ""}
    />
  );
}
