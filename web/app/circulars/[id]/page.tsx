import { Suspense } from "react";
import { Loading } from "@/components/ui/api-status";
import { CircularView } from "./_components/circular-view";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <Suspense fallback={<Loading />}>
      <CircularView id={decodeURIComponent(id)} />
    </Suspense>
  );
}
