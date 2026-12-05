"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Loader2, MessageSquareText, XCircle } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useAppShell } from "@/context/AppShellContext";
import { getPoint, type PointReport } from "@/features/learning/api";
import { formatDate, formatRelative } from "@/lib/datetime";

const MISTAKE_LABEL: Record<string, string> = {
  metacognitive: "Left blank",
  application: "Wrong answer",
};

/**
 * The evidence behind one knowledge point, read when it is opened.
 *
 * The outline says whether a point is through its gate; this says why: how far
 * it is from the gate, every answer that counted, the mistakes made, and when
 * it comes back for review. *revision* reloads it when the path changes.
 */
export function PointDetail({
  pathId,
  pointId,
  revision,
}: {
  pathId: string;
  pointId: string;
  revision: number;
}) {
  const { t } = useTranslation();
  const [report, setReport] = useState<PointReport | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    getPoint(pathId, pointId)
      .then((next) => {
        if (!live) return;
        setReport(next);
        setFailed(false);
      })
      .catch(() => {
        if (live) setFailed(true);
      });
    return () => {
      live = false;
    };
  }, [pathId, pointId, revision, attempt]);

  const shown = report?.id === pointId ? report : null;
  return (
    <div className="mt-1.5 mb-2 ml-1 space-y-3 border-l border-[var(--border)] pl-3 text-xs">
      {failed && !shown ? (
        <p className="text-[var(--muted-foreground)]">
          {t("Could not load this knowledge point.")}{" "}
          <button
            type="button"
            onClick={() => setAttempt((value) => value + 1)}
            className="font-medium text-[var(--primary)] hover:underline"
          >
            {t("Try again")}
          </button>
        </p>
      ) : !shown ? (
        <Loader2 size={14} className="animate-spin text-[var(--muted-foreground)]" aria-label={t("Loading…")} />
      ) : (
        <Report report={shown} />
      )}
    </div>
  );
}

function Report({ report }: { report: PointReport }) {
  const { t } = useTranslation();
  const { language } = useAppShell();
  const review = report.review;
  return (
    <>
      <GateBar report={report} />
      {report.deferred && (
        <p className="text-[var(--muted-foreground)]">{t("Set aside for later; it comes last in the outline.")}</p>
      )}

      <Row label={t("Spaced review")}>
        {review ? (
          <>
            {review.due
              ? t("Due now")
              : t("Due {{relative}} · {{absolute}}", {
                  relative: formatRelative(review.due_at, language),
                  absolute: formatDate(new Date(review.due_at * 1000), language),
                })}
            <span className="block text-[var(--muted-foreground)]">
              {t("Recall {{recall}}% · memory lasts about {{stability}} days", {
                recall: Math.round(review.retrievability * 100),
                stability: review.stability.toFixed(1),
              })}
            </span>
            <span className="block text-[var(--muted-foreground)]">
              {t("risk {{risk}}%", { risk: Math.round(review.forgetting_risk * 100) })}
              {review.lapse_count > 0 &&
                ` · ${t("forgotten {{count}} times", { count: review.lapse_count })}`}
            </span>
          </>
        ) : (
          <span className="text-[var(--muted-foreground)]">{t("Not scheduled yet")}</span>
        )}
      </Row>

      {report.attempts.length > 0 ? (
        <div>
          <div className="text-[var(--muted-foreground)]">
            {report.answered_count > 0
              ? t("Attempts ({{correct}}/{{total}} correct)", {
                  correct: report.correct_count,
                  total: report.answered_count,
                })
              : t("Attempts")}
          </div>
          <ul className="mt-1 space-y-1.5">
            {[...report.attempts].reverse().map((attempt) => {
              const explanation = attempt.kind === "qualitative";
              return (
                <li key={attempt.id} className="flex gap-2">
                  {explanation ? (
                    <MessageSquareText
                      size={13}
                      className={`mt-0.5 shrink-0 ${attempt.correct ? "text-[var(--primary)]" : "text-[var(--muted-foreground)]"}`}
                    />
                  ) : attempt.correct ? (
                    <CheckCircle2 size={13} className="mt-0.5 shrink-0 text-[var(--primary)]" />
                  ) : (
                    <XCircle size={13} className="mt-0.5 shrink-0 text-[var(--destructive)]" />
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="text-[var(--foreground)]">
                      {explanation
                        ? attempt.correct
                          ? t("Explanation passed")
                          : t("Explanation not there yet")
                        : attempt.prompt || t("(question unavailable)")}
                    </div>
                    <div className="text-[var(--muted-foreground)]">
                      {explanation ? t("Tutor's note: ") : t("You said: ")}
                      {attempt.answer || t("(blank)")}
                      <span className="ml-2">{formatRelative(attempt.at, language)}</span>
                      {attempt.corrected && <span className="ml-2">{t("key corrected")}</span>}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      ) : (
        <p className="text-[var(--muted-foreground)]">
          {t(
            "No attempts yet. Once you work through this point, its questions, your answers and how they were graded will appear here.",
          )}
        </p>
      )}

      {report.errors.length > 0 && (
        <Row label={t("Mistakes")}>
          <ul className="space-y-1">
            {report.errors.map((mistake) => (
              <li key={mistake.question_id}>
                <span className="block truncate" title={mistake.prompt}>
                  {mistake.prompt}
                </span>
                <span className="text-[var(--muted-foreground)]">
                  {t(MISTAKE_LABEL[mistake.error_type] ?? "Wrong answer")}
                  {mistake.retries > 0 && ` · ${t("{{count}} retries", { count: mistake.retries })}`}
                  {" · "}
                  {mistake.cleared ? t("cleared") : t("still open")}
                </span>
              </li>
            ))}
          </ul>
        </Row>
      )}
    </>
  );
}

/** Mastery against the gate it has to clear. */
function GateBar({ report }: { report: PointReport }) {
  const { t } = useTranslation();
  const qualitative = report.gate === "qualitative";
  // An explanation gate is passed or not; drawing quiz accuracy as its fill
  // would show a full bar beside a point that is still not through.
  const pct = qualitative ? (report.mastered ? 100 : 0) : Math.round(report.mastery * 100);
  const thresholdPct = Math.round(report.threshold * 100);
  const perfectButBelow =
    !qualitative &&
    report.answered_count > 0 &&
    report.correct_count === report.answered_count &&
    report.mastery < report.threshold;
  return (
    <div>
      <div className="flex items-center justify-between gap-3">
        <span className="text-[var(--muted-foreground)]">
          {qualitative
            ? t("Explanation gate: explain it in your own words")
            : t("Mastery gate: {{pct}}%", { pct: thresholdPct })}
        </span>
        <span
          className={`font-medium tabular-nums ${report.mastered ? "text-[var(--primary)]" : "text-[var(--muted-foreground)]"}`}
        >
          {pct}%
        </span>
      </div>
      <div className="relative mt-1 h-1.5 overflow-hidden rounded-full bg-[var(--muted)]">
        <div className="h-full rounded-full bg-[var(--primary)]" style={{ width: `${pct}%` }} />
        {!qualitative && (
          <div
            className="absolute top-0 h-full w-0.5 bg-[var(--foreground)]/60"
            style={{ left: `${thresholdPct}%` }}
          />
        )}
      </div>
      {perfectButBelow && (
        <p className="mt-1 text-[var(--muted-foreground)]">
          {t(
            "All {{total}} answers are right, but mastery also needs enough recent answers. A few more right answers will clear the gate.",
            { total: report.answered_count },
          )}
        </p>
      )}
      {qualitative && !report.mastered && report.answered_count > 0 && (
        <p className="mt-1 text-[var(--muted-foreground)]">
          {t(
            "Questions do not open this gate: it opens when you explain the idea in your own words and the tutor judges it. Your answers still count as practice.",
          )}
        </p>
      )}
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="text-[var(--muted-foreground)]">{label}</div>
      <div className="mt-0.5 text-[var(--foreground)]">{children}</div>
    </div>
  );
}
