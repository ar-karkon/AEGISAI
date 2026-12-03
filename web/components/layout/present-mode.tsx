"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";
import { PRESENT_PARAM, applyPresentParam } from "@/lib/present";

/**
 * Keeps <html data-present> in step with `?present=` after the first paint (PRESENT_BOOT_SCRIPT handles the first one).
 * Turning it on starts the demo from the home page and drops the parameter from the address bar.
 */
export function PresentMode() {
  const params = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();
  const param = params.get(PRESENT_PARAM);

  useEffect(() => {
    let on = false;
    try {
      on = applyPresentParam(param, sessionStorage);
    } catch {
      on = param === "1"; // storage blocked: still honour the parameter for this page
    }
    if (on) document.documentElement.dataset.present = "1";
    else delete document.documentElement.dataset.present;
    if (param === "1" || param === "0") {
      // starting presentation always starts from home; leaving it keeps the page and only cleans the URL
      const rest = new URLSearchParams(params.toString());
      rest.delete(PRESENT_PARAM);
      const target = param === "1" ? "/" : `${pathname}${rest.size ? `?${rest}` : ""}`;
      router.replace(target);
    }
  }, [param, params, pathname, router]);

  return null;
}
