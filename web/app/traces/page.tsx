import { ComingSoon } from "@/components/ui/coming-soon";

export default function Page() {
  return <ComingSoon design="Traces.dc.html" endpoints={["GET /audit", "GET /jobs", "GET /health"]} />;
}
