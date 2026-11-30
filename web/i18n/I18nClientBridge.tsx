"use client";

import { usePathname } from "next/navigation";
import { useAppShell } from "@/context/AppShellContext";
import { I18nProvider } from "./I18nProvider";

/** Pages seen before anyone is signed in: always English. */
const SIGNED_OUT_PAGES = new Set(["/login", "/register"]);

export function I18nClientBridge({ children }: { children: React.ReactNode }) {
  const { language, languageReady } = useAppShell();
  const signedOut = SIGNED_OUT_PAGES.has(usePathname());

  return (
    <I18nProvider
      language={signedOut ? "en" : language}
      enabled={signedOut || languageReady}
    >
      {children}
    </I18nProvider>
  );
}
