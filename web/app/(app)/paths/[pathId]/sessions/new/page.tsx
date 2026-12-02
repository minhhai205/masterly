import { PathSession } from "@/components/learning/PathSession";

export default async function NewPathSessionPage({
  params,
  searchParams,
}: Readonly<{
  params: Promise<{ pathId: string }>;
  searchParams: Promise<{ start?: string }>;
}>) {
  const { pathId } = await params;
  const { start } = await searchParams;
  return <PathSession key={`new:${pathId}`} pathId={pathId} start={start === "1"} />;
}
