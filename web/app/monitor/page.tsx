import { ComingSoon } from "@/components/ui/coming-soon";

export default function Page() {
  return <ComingSoon design="Monitor.dc.html" endpoints={["POST /replay", "GET /alerts", "GET /complaint-clusters"]} />;
}
