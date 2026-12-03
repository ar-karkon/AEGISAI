import type { Metadata } from "next";
import { Suspense } from "react";
import "@fontsource-variable/vazirmatn";
import "@fontsource-variable/jetbrains-mono";
import "./globals.css";
import { Sidebar } from "@/components/layout/sidebar";
import { PresentMode } from "@/components/layout/present-mode";
import { Topbar } from "@/components/layout/topbar";
import { PRESENT_BOOT_SCRIPT } from "@/lib/present";

export const metadata: Metadata = {
  title: "AEGIS AI",
  description: "دستیار تضمین صحت کمپین‌های فروش",
  icons: { icon: "/shield.png" },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fa" dir="rtl" suppressHydrationWarning>
      <head>
        {/* sets data-present before the first paint (presentation mode, لو-۱۱) */}
        <script dangerouslySetInnerHTML={{ __html: PRESENT_BOOT_SCRIPT }} />
      </head>
      <body className="min-h-dvh antialiased">
        <Suspense fallback={null}>
          <PresentMode />
        </Suspense>
        <a
          href="#main"
          className="sr-only z-50 rounded-lg bg-brand px-4 py-2 font-semibold text-white focus:not-sr-only focus:fixed focus:top-3 focus:right-3"
        >
          پرش به محتوای اصلی
        </a>
        <div className="flex min-h-dvh flex-col lg:flex-row">
          <Sidebar />
          <main id="main" tabIndex={-1} className="flex min-w-0 flex-1 flex-col gap-6 px-4 py-5 sm:px-7 lg:py-7">
            <Topbar />
            {children}
          </main>
        </div>
      </body>
    </html>
  );
}
