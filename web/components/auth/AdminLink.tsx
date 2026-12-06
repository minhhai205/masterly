"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useAuthStatus } from "@/hooks/useAuthStatus";
import Tooltip from "@/shared/ui/Tooltip";

/** The group owner's way to the accounts page; nobody else sees it. */
export function AdminLink({ collapsed = false }: { collapsed?: boolean }) {
  const pathname = usePathname();
  const { t } = useTranslation();
  const { isOwner } = useAuthStatus();

  if (!isOwner) return null;

  const active = pathname.startsWith("/admin");
  const tone = active
    ? "bg-[var(--primary)]/10 text-[var(--primary)]"
    : "text-[var(--muted-foreground)] hover:bg-[var(--background)]/50 hover:text-[var(--foreground)]";

  if (collapsed) {
    return (
      <Tooltip label={t("Admin — User Management")} side="right">
        <Link href="/admin/users" className={`rounded-lg p-2 transition-colors ${tone}`} aria-label={t("Admin")}>
          <ShieldCheck size={16} strokeWidth={1.5} />
        </Link>
      </Tooltip>
    );
  }

  return (
    <Link
      href="/admin/users"
      className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-[13.5px] transition-colors ${tone}`}
    >
      <ShieldCheck size={16} strokeWidth={1.5} />
      <span>{t("Admin")}</span>
    </Link>
  );
}
