import { ComingSoon } from "@/components/ui/coming-soon";

export default function Page() {
  return <ComingSoon design="Investigation.dc.html" endpoints={["GET /incidents/{id}", "POST /incidents/{id}/confirm"]} />;
}
