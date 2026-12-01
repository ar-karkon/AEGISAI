import { ComingSoon } from "@/components/ui/coming-soon";

export default function Page() {
  return <ComingSoon design="Rehearsal.dc.html" endpoints={["POST /rehearsals", "GET /jobs/{id}", "GET /rehearsals/{id}/report"]} />;
}
