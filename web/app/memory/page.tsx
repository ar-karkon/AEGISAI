import { Suspense } from "react";
import { Loading } from "@/components/ui/api-status";
import { MemoryView } from "./_components/memory-view";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <MemoryView />
    </Suspense>
  );
}
