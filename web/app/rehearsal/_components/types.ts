import type { Schema } from "@/lib/api";

export type Report = Schema<"RehearsalReport">;
export type Version = Schema<"SutVersion">;
export type Family = Schema<"FaultFamily">;
export type TestResult = Schema<"TestResult">;

export const VERSIONS: { key: Version; label: string; long: string }[] = [
  { key: "normal", label: "عادی", long: "نسخه عادی" },
  { key: "buggy", label: "خطادار", long: "نسخه خطادار" },
  { key: "fixed", label: "اصلاح‌شده", long: "نسخه اصلاح‌شده" },
];

export const FAMILIES: Family[] = ["F1", "F2", "F3", "F4", "F5"];

export const versionLabel = (v: Version) => VERSIONS.find((x) => x.key === v)?.long ?? v;

export function count(r: Report, k: "pass" | "fail" | "unknown" | "error"): number | null {
  return r.counts[k] ?? null;
}
