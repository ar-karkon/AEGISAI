"use client";

import Link from "next/link";
import { AlertCard, type Alert } from "@/components/alerts/alert-card";
import { InvestigateButton } from "@/components/alerts/investigate-button";
import { ApiErrorBox, Loading } from "@/components/ui/api-status";
import { Empty } from "@/components/ui/section";
import { useApi } from "@/hooks/use-api";

/** Alerts that can be investigated. There is no GET /incidents list yet: an incident is reached from its alert. */
export default function Page() {
  const alerts = useApi<Alert[]>("/alerts");
  if (alerts.status === "loading") return <Loading />;
  if (alerts.status === "error") return <ApiErrorBox error={alerts.error} onRetry={alerts.reload} />;
  const open = alerts.data.filter((a) => a.state !== "closed");
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted">هر پرونده از یک هشدار شروع می‌شود. ایجنت فقط ابزار فقط‌خواندنی دارد و خروجی‌اش پیشنهاد است.</p>
      {open.length === 0 ? (
        <Empty>
          هنوز هشداری نیست، پس پرونده‌ای هم نیست. اول در{" "}
          <Link href="/monitor" className="font-semibold text-info-ink hover:underline">
            صفحه پایش
          </Link>{" "}
          یک بازپخش اجرا کنید.
        </Empty>
      ) : (
        open.map((a) => <AlertCard key={a.alert_id} alert={a} action={<InvestigateButton alertId={a.alert_id} />} />)
      )}
    </div>
  );
}
