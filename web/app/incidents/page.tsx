import { ComingSoon } from "@/components/ui/coming-soon";

export default function Page() {
  return <ComingSoon design="Investigation.dc.html" endpoints={["GET /alerts", "POST /alerts/{id}/investigate"]} />;
}
