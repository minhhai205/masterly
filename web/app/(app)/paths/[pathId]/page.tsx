import { PathPage } from "@/components/learning/PathPage";

export default async function LearningPathPage({
  params,
}: Readonly<{ params: Promise<{ pathId: string }> }>) {
  const { pathId } = await params;
  return <PathPage key={pathId} pathId={pathId} />;
}
