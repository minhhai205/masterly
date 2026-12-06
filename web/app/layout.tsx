import type { Metadata } from "next";
import { Inter, Lora } from "next/font/google";
import "./globals.css";
import ThemeScript from "@/components/ThemeScript";
import SettingsReturnTracker from "@/components/settings/SettingsReturnTracker";
import { AppShellProvider } from "@/context/AppShellContext";
import { I18nClientBridge } from "@/i18n/I18nClientBridge";

// Both faces ship the Vietnamese subset, so diacritics render in the same font.
const fontSans = Inter({
  subsets: ["latin", "vietnamese"],
  display: "swap",
  variable: "--font-sans",
});

const fontSerif = Lora({
  subsets: ["latin", "vietnamese"],
  display: "swap",
  variable: "--font-serif",
});

// The title is in the layout's head, not here: metadata is rendered again on every
// navigation, and the tab briefly shows the address while its title is swapped.
export const metadata: Metadata = {
  description: "Không gian học tập AI cá nhân hóa, thích ứng theo tiến trình người học",
  icons: { icon: "/icon.svg" },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="vi"
      suppressHydrationWarning
      data-scroll-behavior="smooth"
      className={`${fontSans.variable} ${fontSerif.variable}`}
    >
      <head>
        <title>Masterly</title>
        <ThemeScript />
      </head>
      <body
        className="font-sans bg-[var(--background)] text-[var(--foreground)]"
        suppressHydrationWarning
      >
        <AppShellProvider>
          <I18nClientBridge>
            <SettingsReturnTracker />
            {children}
          </I18nClientBridge>
        </AppShellProvider>
      </body>
    </html>
  );
}
