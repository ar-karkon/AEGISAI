import { IncidentView } from "./_components/incident-view";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <IncidentView id={decodeURIComponent(id)} />;
}
