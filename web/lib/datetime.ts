import type { AppLanguage } from "@/i18n/languages";

export type Language = AppLanguage;

export function getLocale(lang: Language): string {
  return lang === "vi" ? "vi-VN" : "en-US";
}

export function formatDate(
  date: Date,
  lang: Language,
  options: Intl.DateTimeFormatOptions = {
    year: "numeric",
    month: "short",
    day: "numeric",
  },
): string {
  return new Intl.DateTimeFormat(getLocale(lang), options).format(date);
}

export function formatTime(
  date: Date,
  lang: Language,
  options: Intl.DateTimeFormatOptions = { hour: "2-digit", minute: "2-digit" },
): string {
  return new Intl.DateTimeFormat(getLocale(lang), options).format(date);
}

/** "in 3 days", "last month": how far *epochSeconds* is from now. */
export function formatRelative(epochSeconds: number, lang: Language): string {
  const delta = epochSeconds - Date.now() / 1000;
  const abs = Math.abs(delta);
  const [value, unit]: [number, Intl.RelativeTimeFormatUnit] =
    abs < 60
      ? [Math.round(abs), "second"]
      : abs < 3600
        ? [Math.round(abs / 60), "minute"]
        : abs < 86400
          ? [Math.round(abs / 3600), "hour"]
          : abs < 604800
            ? [Math.round(abs / 86400), "day"]
            : // Past a week, days stop being readable: "last month", not "31 days ago".
              abs < 2592000
              ? [Math.round(abs / 604800), "week"]
              : abs < 31536000
                ? [Math.round(abs / 2592000), "month"]
                : [Math.round(abs / 31536000), "year"];
  return new Intl.RelativeTimeFormat(getLocale(lang), { numeric: "auto" }).format(
    delta < 0 ? -value : value,
    unit,
  );
}
