import { StudySession } from "@/components/learning/StudySession";
import { readRequest } from "@/features/learning/api";

/** A conversation of a path; "new" is one not begun yet. */
export default async function PathSessionPage({
  params,
  searchParams,
}: Readonly<{
  params: Promise<{ pathId: string; sessionId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}>) {
  const { pathId, sessionId } = await params;
  return (
    <StudySession
      key={sessionId}
      pathId={pathId}
      sessionId={sessionId === "new" ? undefined : sessionId}
      request={readRequest(await searchParams)}
    />
  );
}
