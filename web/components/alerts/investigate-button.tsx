"use client";

import { useRouter } from "next/navigation";
import { ApiErrorBox } from "@/components/ui/api-status";
import { Button } from "@/components/ui/button";
import { useJob } from "@/hooks/use-job";

/** POST /alerts/{id}/investigate → job → open the incident it produced. */
export function InvestigateButton({ alertId }: { alertId: string }) {
  const router = useRouter();
  const { running, error, run } = useJob();
  return (
    <div className="flex flex-col items-end gap-2">
      <Button
        onClick={async () => {
          const id = await run(`/alerts/${encodeURIComponent(alertId)}/investigate`);
          if (id) router.push(`/incidents/${encodeURIComponent(id)}`);
        }}
        disabled={running}
      >
        {running ? "ایجنت در حال تحقیق…" : "شروع تحقیق ایجنت"}
      </Button>
      {error && <ApiErrorBox error={error} />}
    </div>
  );
}
