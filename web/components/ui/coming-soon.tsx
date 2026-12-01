import { Card } from "./card";

/** Placeholder for a page that is not built yet; says which design file and endpoints it will use. */
export function ComingSoon({ design, endpoints }: { design: string; endpoints: string[] }) {
  return (
    <Card className="flex flex-col gap-2 text-sm text-muted">
      <p className="text-ink">این صفحه هنوز ساخته نشده است.</p>
      <p>
        طراحی: <span className="ltr-code">design/screens/{design}</span>
      </p>
      <p>
        مسیرهای API: <span className="ltr-code">{endpoints.join("  ·  ")}</span>
      </p>
    </Card>
  );
}
