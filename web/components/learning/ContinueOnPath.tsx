"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";

import {
  listPathSessions,
  newSessionRoute,
  pathRoute,
  sessionRoute,
  type LearningRequest,
} from "@/features/learning/api";

/**
 * Every learning and review button lands here: the request goes to the path's
 * latest conversation, so learning and reviewing stay in one place. Only a path
 * with no conversation yet gets a new one.
 */
export function ContinueOnPath({
  pathId,
  request,
  point,
}: {
  pathId: string;
  request: LearningRequest;
  point: string;
}) {
  const router = useRouter();
  useEffect(() => {
    let live = true;
    const query = `ask=${request}${point ? `&point=${encodeURIComponent(point)}` : ""}`;
    listPathSessions(pathId)
      .then((sessions) => {
        if (!live) return;
        const latest = sessions[0];
        router.replace(
          latest
            ? `${sessionRoute(pathId, latest.id)}?${query}`
            : `${newSessionRoute(pathId, "study")}&${query}`,
        );
      })
      .catch(() => {
        if (live) router.replace(pathRoute(pathId));
      });
    return () => {
      live = false;
    };
  }, [pathId, request, point, router]);
  return (
    <div className="flex h-full items-center justify-center text-[var(--muted-foreground)]">
      <Loader2 size={20} className="animate-spin" />
    </div>
  );
}
