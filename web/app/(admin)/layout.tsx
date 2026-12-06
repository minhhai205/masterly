/** Pages for the group owner, full width without the app sidebar. */
export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return <div className="min-h-dvh bg-[var(--background)]">{children}</div>;
}
