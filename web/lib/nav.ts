// Pages, routes and icons (paths copied from design/screens/Sidebar.dc.html).

export type NavKey =
  | "overview" | "circulars" | "rehearsal" | "monitor" | "investigation" | "memory"
  | "datalab" | "evaluation" | "traces" | "settings";

export type Stage = "rehearsal" | "monitor" | "investigation" | "memory";

export interface NavItem {
  key: NavKey;
  label: string;
  href: string;
  /** Path prefixes that make this item active (besides href). */
  match: string[];
  crumb: string;
  stage?: Stage;
}

export const ICONS: Record<NavKey, string> = {
  overview: "M3 13h8V3H3zM13 21h8V11h-8zM13 3v6h8V3zM3 21h8v-6H3z",
  circulars: "M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zM14 3v6h6M8 13h8M8 17h5",
  rehearsal: "M9 3h6M10 3v6L4.5 18.5A2 2 0 0 0 6.2 21.5h11.6a2 2 0 0 0 1.7-3L14 9V3M7 15h10",
  monitor: "M3 12h4l3-8 4 16 3-8h4",
  investigation: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM21 21l-4.3-4.3M8 11h6M11 8v6",
  memory: "M12 3l8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12v9M12 12L4 7.5",
  datalab: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
  evaluation: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  traces: "M4 6h16M4 12h10M4 18h6M18 14l3 3-3 3",
  settings:
    "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z",
};

const OPS = "AEGIS / عملیات";
const TECH = "AEGIS / کیفیت و فنی";

/** `tech` groups are hidden in presentation mode (لو-۱۱). */
export const NAV_GROUPS: { title: string; tech?: boolean; items: NavItem[] }[] = [
  {
    title: "عملیات",
    items: [
      { key: "overview", label: "پیشخوان", href: "/", match: [], crumb: OPS },
      { key: "circulars", label: "بخشنامه و قواعد", href: "/circulars", match: ["/circulars"], crumb: OPS },
      { key: "rehearsal", label: "پیش‌آزمون", href: "/rehearsal", match: ["/rehearsal"], crumb: OPS, stage: "rehearsal" },
      { key: "monitor", label: "پایش", href: "/monitor", match: ["/monitor"], crumb: OPS, stage: "monitor" },
      { key: "investigation", label: "پرونده‌ها", href: "/incidents", match: ["/incidents"], crumb: OPS, stage: "investigation" },
      { key: "memory", label: "حافظه تست‌ها", href: "/memory", match: ["/memory"], crumb: OPS, stage: "memory" },
    ],
  },
  {
    title: "کیفیت و فنی",
    tech: true,
    items: [
      { key: "datalab", label: "داده و تزریق خطا", href: "/lab", match: ["/lab"], crumb: TECH },
      { key: "evaluation", label: "ارزیابی و بنچمارک", href: "/evaluation", match: ["/evaluation"], crumb: TECH },
      { key: "traces", label: "ردپا و لاگ‌ها", href: "/traces", match: ["/traces"], crumb: TECH },
      { key: "settings", label: "تنظیمات", href: "/settings", match: ["/settings"], crumb: TECH },
    ],
  },
];

export const STAGES: { key: Stage; label: string; href: string }[] = [
  { key: "rehearsal", label: "پیش‌آزمون", href: "/rehearsal" },
  { key: "monitor", label: "پایش", href: "/monitor" },
  { key: "investigation", label: "تحقیق", href: "/incidents" },
  { key: "memory", label: "یادگیری", href: "/memory" },
];

export function activeItem(pathname: string): NavItem {
  const all = NAV_GROUPS.flatMap((g) => g.items);
  return all.find((it) => it.match.some((m) => pathname === m || pathname.startsWith(m + "/"))) ?? all[0];
}
