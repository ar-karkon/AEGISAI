import { ComingSoon } from "@/components/ui/coming-soon";

export default function Page() {
  return <ComingSoon design="Circulars.dc.html" endpoints={["POST /documents", "POST /documents/{id}/extract", "GET /extractions/{id}"]} />;
}
