import { BaseDetail } from "@/components/knowledge/BaseDetail";

export default async function KnowledgeBasePage({
  params,
}: Readonly<{ params: Promise<{ baseId: string }> }>) {
  const { baseId } = await params;
  return <BaseDetail key={baseId} baseId={baseId} />;
}
