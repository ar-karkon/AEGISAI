/**
 * Presentation mode (لو-۱۱): `?present=1` on any URL turns it on for this browser tab, `?present=0` turns it off.
 * On: the page is zoomed to 125%, technical details (`.tech-detail`: API paths, field names, raw JSON, the search box)
 * are hidden, and the app starts from the home page. The flag lives in sessionStorage, so links inside the app keep it
 * without carrying the parameter, and a new tab starts normal.
 */
export const PRESENT_KEY = "aegis-present";
export const PRESENT_PARAM = "present";

/** "1" → on, "0" → off, anything else → unchanged. Returns whether the mode is on afterwards. */
export function applyPresentParam(param: string | null, storage: Pick<Storage, "getItem" | "setItem" | "removeItem">): boolean {
  if (param === "1") storage.setItem(PRESENT_KEY, "1");
  else if (param === "0") storage.removeItem(PRESENT_KEY);
  return storage.getItem(PRESENT_KEY) === "1";
}

/**
 * Inline script for <head>: sets <html data-present="1"> before the first paint, so the zoom never jumps.
 * Same logic as applyPresentParam; kept tiny and dependency-free on purpose.
 */
export const PRESENT_BOOT_SCRIPT = `try{var q=new URLSearchParams(location.search).get("${PRESENT_PARAM}"),s=sessionStorage;if(q==="1")s.setItem("${PRESENT_KEY}","1");else if(q==="0")s.removeItem("${PRESENT_KEY}");if(s.getItem("${PRESENT_KEY}")==="1")document.documentElement.dataset.present="1"}catch(e){}`;
