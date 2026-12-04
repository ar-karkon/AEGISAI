"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

// لو-۱۱ presentation mode for the jury and the video: `?present=1` turns it on (and starts from the overview), `?present=0`
// turns it off. It lasts for the browser tab (sessionStorage), so links inside the app keep it. In it the page is zoomed
// and every element marked `data-tech` (API paths, technical pages, the search box) is hidden: see globals.css.
// Nothing is computed differently; only what is shown.
const KEY = "aegis.present";

export function PresentMode() {
  const params = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();
  const [on, setOn] = useState(false);
  const asked = params.get("present");

  useEffect(() => {
    if (asked === "1") {
      const first = sessionStorage.getItem(KEY) !== "1";
      sessionStorage.setItem(KEY, "1");
      if (first && pathname !== "/") router.replace("/");
    } else if (asked === "0") {
      sessionStorage.removeItem(KEY);
    }
    const now = sessionStorage.getItem(KEY) === "1";
    setOn(now);
    if (now) document.documentElement.dataset.present = "1";
    else delete document.documentElement.dataset.present;
  }, [asked, pathname, router]);

  if (!on) return null;
  return (
    <Link
      href={`${pathname}?present=0`}
      className="fixed bottom-4 left-4 z-50 rounded-full border border-line bg-card px-3 py-1.5 text-xs font-semibold text-ink-2 shadow-[0_1px_4px_rgba(10,37,64,.12)] hover:bg-bg"
    >
      خروج از حالت ارائه
    </Link>
  );
}
