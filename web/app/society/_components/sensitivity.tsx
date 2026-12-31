import { Badge } from "@/components/ui/badge";
import { Section } from "@/components/ui/section";
import type { Schema } from "@/lib/api";
import { bpPercent } from "@/lib/format";

type Run = Schema<"SocietyRun">;
type Scenario = Schema<"SocietyScenario">;

const signed = (digits: number) => new Intl.NumberFormat("fa-IR", { maximumFractionDigits: digits, signDisplay: "exceptZero" });
const plain = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 2 });
const bn = (irr: number) => irr / 10 / 1e9;

/** Rial → «‎+۱۲ میلیارد تومان». */
export function billion(irr: number): string {
  const t = bn(irr);
  return `${signed(Math.abs(t) < 10 ? 1 : 0).format(t)} میلیارد تومان`;
}

/** Two rial amounts → «‎−۴۳۵ تا ‎+۲۸ میلیارد تومان» (one number when both ends are the same). */
export function billionRange(lo: number, hi: number): string {
  if (lo === hi) return billion(lo);
  const f = signed(Math.max(Math.abs(bn(lo)), Math.abs(bn(hi))) < 10 ? 1 : 0);
  return `${f.format(bn(lo))} تا ${f.format(bn(hi))} میلیارد تومان`;
}

/** The same amount without the unit, for a table whose header carries it. */
function billionNumber(irr: number): string {
  return signed(Math.abs(bn(irr)) < 10 ? 1 : 0).format(bn(irr));
}

export function percentRange(loBp: number, hiBp: number): string {
  return loBp === hiBp ? bpPercent(loBp, 1) : `${bpPercent(loBp, 1)} تا ${bpPercent(hiBp, 1)}`;
}

// Every number in this table comes from SocietyScenario.sensitivity: the model run again with one assumed parameter
// multiplied by the factor in the column header. The factors themselves are read from the API, not typed here.
export function Sensitivity({ run, scenario }: { run: Run; scenario: Scenario }) {
  const s = scenario.sensitivity;
  if (!s || s.rows.length === 0) return null;
  const notes = new Map(run.params.map((p) => [p.param, p.note]));
  const { low_factor: lo, high_factor: hi } = s.rows[0]!;
  const times = (f: number) => `${plain.format(f)}×`;
  return (
    <Section title="حساسیت به فرض‌ها" note="هر فرض جداگانه عوض می‌شود؛ بقیه و جمعیت ثابت می‌مانند">
      <p className="text-[13px] leading-7 text-ink-2">
        بازه کنار عددهای بالا از این جدول می‌آید: کمترین و بیشترین نتیجه وقتی هر پارامترِ «فرض» یک بار در {plain.format(lo)} و یک بار در{" "}
        {plain.format(hi)} ضرب شود. این بازه اطمینان آماری نیست. اگر علامت تغییر درآمد در یک ردیف عوض شود، یعنی همان یک فرض جواب «سود یا زیان» را
        تعیین می‌کند و تا کالیبره نشود نمی‌شود به آن تکیه کرد.
      </p>
      <div className="relative overflow-x-auto">
        <table className="w-full min-w-[560px] border-collapse text-[12.5px]">
          <thead>
            <tr className="border-b border-line text-right text-xs text-muted">
              <th rowSpan={2} className="px-2 py-2 align-bottom font-semibold">فرض</th>
              <th colSpan={2} className="px-2 pt-2 font-semibold">پذیرش</th>
              <th colSpan={2} className="px-2 pt-2 font-semibold">تغییر درآمد ماهانه (میلیارد تومان)</th>
            </tr>
            <tr className="border-b border-line text-right text-xs text-muted">
              <th className="px-2 pb-2 font-semibold">{times(lo)}</th>
              <th className="px-2 pb-2 font-semibold">{times(hi)}</th>
              <th className="px-2 pb-2 font-semibold">{times(lo)}</th>
              <th className="px-2 pb-2 font-semibold">{times(hi)}</th>
            </tr>
          </thead>
          <tbody>
            <tr className="border-b border-line bg-bg font-bold">
              <td className="px-2 py-2">مقدار فعلی همه فرض‌ها</td>
              <td className="px-2 py-2" colSpan={2}>{bpPercent(scenario.adoption_bp, 1)}</td>
              <td className="px-2 py-2" colSpan={2}>{billionNumber(scenario.revenue_delta_irr_scaled)}</td>
            </tr>
            {s.rows.map((r) => {
              const flips = Math.sign(r.revenue_at_low_irr_scaled) * Math.sign(r.revenue_at_high_irr_scaled) < 0;
              const money = `px-2 py-2 whitespace-nowrap ${flips ? "font-bold text-warn-ink" : ""}`;
              return (
                <tr key={r.param} className="border-b border-line/70">
                  <td className="px-2 py-2 leading-6">
                    {notes.get(r.param) || r.param} <span className="ltr-code text-muted" data-tech>{r.param}</span>
                    {flips && <span className="ms-2 inline-block"><Badge tone="warn">علامت درآمد عوض می‌شود</Badge></span>}
                  </td>
                  <td className="px-2 py-2 whitespace-nowrap">{bpPercent(r.adoption_at_low_bp, 1)}</td>
                  <td className="px-2 py-2 whitespace-nowrap">{bpPercent(r.adoption_at_high_bp, 1)}</td>
                  <td className={money}>{billionNumber(r.revenue_at_low_irr_scaled)}</td>
                  <td className={money}>{billionNumber(r.revenue_at_high_irr_scaled)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Section>
  );
}
