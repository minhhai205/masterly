import AppShell from "@/components/layout/AppShell";
import Sidebar from "@/components/sidebar/Sidebar";
import { ChatProvider } from "@/features/chat/ChatProvider";
import { HistoryProvider } from "@/features/chat/HistoryProvider";

/** Every signed-in page: the sidebar plus the page content. */
export default function AppLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <HistoryProvider>
      <ChatProvider>
        <AppShell sidebar={<Sidebar />}>{children}</AppShell>
      </ChatProvider>
    </HistoryProvider>
  );
}
