import { ContinueOnPath } from "@/components/learning/ContinueOnPath";
import { asLearningRequest } from "@/features/learning/api";

export default async function ContinuePathSessionPage({
  params,
  searchParams,
}: Readonly<{
  params: Promise<{ pathId: string }>;
  searchParams: Promise<{ ask?: string; point?: string }>;
}>) {
  const { pathId } = await params;
  const { ask, point } = await searchParams;
  return <ContinueOnPath pathId={pathId} request={asLearningRequest(ask) || "learn"} point={point ?? ""} />;
}
