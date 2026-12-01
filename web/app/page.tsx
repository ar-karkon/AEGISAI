import { ComingSoon } from "@/components/ui/coming-soon";

export default function Page() {
  return <ComingSoon design="Main.dc.html" endpoints={["GET /alerts", "GET /rehearsals/{id}/report", "GET /audit"]} />;
}
