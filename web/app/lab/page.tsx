import { ComingSoon } from "@/components/ui/coming-soon";

export default function Page() {
  return <ComingSoon design="DataLab.dc.html" endpoints={["POST /faults", "GET /faults/{id}/result"]} />;
}
