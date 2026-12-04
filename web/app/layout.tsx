import type { Metadata } from "next";
import "@fontsource-variable/vazirmatn";
import "@fontsource-variable/jetbrains-mono";
import "./globals.css";
import { Suspense } from "react";
import { PresentMode } from "@/components/layout/present-mode";
import { Sidebar } from "@/components/layout/sidebar";
import { Topbar } from "@/components/layout/topbar";

export const metadata: Metadata = {
  title: "AEGIS AI",
  description: "دستیار تضمین صحت کمپین‌های فروش",
  icons: { icon: "/shield.png" },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fa" dir="rtl">
      <body className="min-h-dvh antialiased">
        <div className="flex min-h-dvh flex-col lg:flex-row">
          <Sidebar />
          <main className="flex min-w-0 flex-1 flex-col gap-6 px-4 py-5 sm:px-7 lg:py-7">
            <Topbar />
            {children}
          </main>
        </div>
        <Suspense fallback={null}>
          <PresentMode />
        </Suspense>
      </body>
    </html>
  );
}
