import { redirect } from "next/navigation";

/** An address kept from before: the path's page is where to go on. */
export default async function PathSessionPage({
  params,
}: Readonly<{ params: Promise<{ pathId: string }> }>) {
  const { pathId } = await params;
  redirect(`/paths/${encodeURIComponent(pathId)}`);
}
