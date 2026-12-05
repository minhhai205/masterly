import { BaseDetail } from "@/components/knowledge/BaseDetail";

export default async function KnowledgeBasePage({
  params,
  searchParams,
}: Readonly<{
  params: Promise<{ baseId: string }>;
  searchParams: Promise<{ document?: string; page?: string }>;
}>) {
  const { baseId } = await params;
  // A cited source opens its document at its page.
  const { document, page } = await searchParams;
  const pageNumber = Number(page);
  return (
    <BaseDetail
      key={`${baseId}:${document ?? ""}:${page ?? ""}`}
      baseId={baseId}
      openDocument={typeof document === "string" ? document : undefined}
      openPage={Number.isInteger(pageNumber) && pageNumber > 0 ? pageNumber : undefined}
    />
  );
}
