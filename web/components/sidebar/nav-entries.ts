import { Library, MessageSquarePlus, NotebookPen, Route, Settings, type LucideIcon } from "lucide-react";

export interface NavEntry {
  href: string;
  /** English text, also the translation key. */
  label: string;
  icon: LucideIcon;
}

/** Main entries, in order. Each feature adds its own entry when it is built. */
export const PRIMARY_NAV: NavEntry[] = [
  { href: "/", label: "New conversation", icon: MessageSquarePlus },
  { href: "/paths", label: "Learning paths", icon: Route },
  { href: "/documents", label: "Documents", icon: Library },
  { href: "/notes", label: "Notes", icon: NotebookPen },
];

/** Entries pinned to the bottom of the sidebar. */
export const SECONDARY_NAV: NavEntry[] = [
  { href: "/settings", label: "Settings", icon: Settings },
];

export function isNavActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}
