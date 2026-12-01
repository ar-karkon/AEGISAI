import { ComingSoon } from "@/components/ui/coming-soon";

export default function Page() {
  return <ComingSoon design="Memory.dc.html" endpoints={["POST /incidents/{id}/propose-test", "GET /incidents/{id}/proposed-test", "POST /tests/{id}/approve"]} />;
}
