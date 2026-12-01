import { Suspense } from "react";
import { Loading } from "@/components/ui/api-status";
import { MonitorView } from "./_components/monitor-view";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <MonitorView />
    </Suspense>
  );
}
