import { Suspense } from "react";
import { Loading } from "@/components/ui/api-status";
import { RehearsalView } from "./_components/rehearsal-view";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <RehearsalView />
    </Suspense>
  );
}
