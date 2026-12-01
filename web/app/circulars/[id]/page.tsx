import { ComingSoon } from "@/components/ui/coming-soon";

export default function Page() {
  return <ComingSoon design="Circulars.dc.html" endpoints={["GET /documents/{id}", "GET /rulesets/{id}", "POST /rulesets/{id}/approve"]} />;
}
