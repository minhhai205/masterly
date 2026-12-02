"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslation } from "react-i18next";

import { Emblem } from "@/components/learning/emblems";
import { listPaths, pathRoute, PATHS_CHANGED, type LearningPath } from "@/features/learning/api";

/**
 * The learning paths, each standing for its conversations: those are opened
 * from the path's page rather than listed with the ordinary ones.
 */
export function PathList({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useTranslation();
  const pathname = usePathname();
  const [paths, setPaths] = useState<LearningPath[]>([]);

  const load = useCallback(async () => {
    try {
      setPaths(await listPaths());
    } catch {
      // The list stays as it was; the paths page says what went wrong.
    }
  }, []);

  useEffect(() => {
    // Loading on mount; the state is set when it returns.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
    const onChange = () => void load();
    window.addEventListener(PATHS_CHANGED, onChange);
    return () => window.removeEventListener(PATHS_CHANGED, onChange);
  }, [load]);

  if (paths.length === 0) return null;
  return (
    <section aria-label={t("Your learning paths")} className="pt-4">
      <h2 className="px-2.5 pb-1 text-xs font-medium text-[var(--muted-foreground)]">
        {t("Your learning paths")}
      </h2>
      <ul className="space-y-0.5">
        {paths.map((path) => {
          const href = pathRoute(path.id);
          const active = pathname === href || pathname.startsWith(`${href}/`);
          return (
            <li key={path.id}>
              <Link
                href={href}
                prefetch={false}
                onClick={onNavigate}
                title={path.name}
                aria-current={active ? "page" : undefined}
                className={`flex min-h-8 items-center gap-2 rounded-md py-1.5 pl-2.5 pr-2 text-[13.5px] transition-colors ${
                  active
                    ? "bg-[var(--accent)] font-medium text-[var(--foreground)]"
                    : "text-foreground/85 hover:bg-background/60"
                }`}
              >
                <Emblem
                  value={path.emoji}
                  done={path.map.complete}
                  size={14}
                  className="shrink-0 text-[var(--muted-foreground)]"
                />
                <span className="truncate">{path.name}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
