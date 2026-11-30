import { ChatView } from "@/components/chat/ChatView";

export default async function ConversationPage({
  params,
}: Readonly<{ params: Promise<{ sessionId: string }> }>) {
  const { sessionId } = await params;
  return <ChatView key={sessionId} sessionId={sessionId} />;
}
