import { Suspense } from "react";
import { Loading } from "@/components/ui/api-status";
import { TracesView } from "./_components/traces-view";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <TracesView />
    </Suspense>
  );
}
