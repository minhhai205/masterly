import { PathSession } from "@/components/learning/PathSession";

export default async function PathSessionPage({
  params,
}: Readonly<{ params: Promise<{ pathId: string; sessionId: string }> }>) {
  const { pathId, sessionId } = await params;
  return <PathSession key={sessionId} pathId={pathId} sessionId={sessionId} />;
}
