"use client";
import { Card, CardHeader, CardTitle, CardBody, KpiCard } from "@/components/ui";
import { formatNumber } from "@/lib/utils/format";

interface BudgetRow {
  mes: string; month: number; budget: number;
  actual: number; variance: number; variancePct: number;
}

export function PresupuestoClient({ rows, year }: { rows: BudgetRow[]; year: number }) {
  const totalBudget = rows.reduce((s, r) => s + r.budget, 0);
  const totalActual = rows.reduce((s, r) => s + r.actual, 0);
  const totalVariance = totalActual - totalBudget;
  const totalVariancePct = totalBudget > 0 ? ((totalActual / totalBudget - 1) * 100).toFixed(1) : "0";

  const maxVal = Math.max(...rows.map(r => Math.max(r.budget, r.actual)), 1);
  const over = rows.filter(r => r.variance > 0).length;
  const under = rows.filter(r => r.variance < 0).length;

  return (
    <div className="p-7 space-y-6 animate-fade-up">
      <div>
        <div className="text-[10px] font-mono tracking-widest uppercase mb-1" style={{ color: "var(--txt3)" }}>
          Contabilidad · Presupuesto_vs_Real
        </div>
        <h1 className="font-serif text-3xl" style={{ color: "var(--txt)" }}>
          Presupuesto <span style={{ color: "var(--gold)" }}>vs Real</span>{" "}
          <span className="text-[22px]" style={{ color: "var(--txt3)" }}>{year}</span>
        </h1>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-4 gap-4">
        <KpiCard label="Total Presupuestado" value={`$${(totalBudget / 1e9).toFixed(2)}B`} sub={`${year} — 12 meses`} color="blue" />
        <KpiCard label="Total Ejecutado" value={`$${(totalActual / 1e9).toFixed(2)}B`}
          sub={`Var: ${totalVariance >= 0 ? "+" : ""}${parseFloat(totalVariancePct) >= 0 ? "+" : ""}${totalVariancePct}%`}
          delta={{ value: totalVariance }} color={totalVariance >= 0 ? "cyan" : "red"} />
        <KpiCard label="Meses sobre presupuesto" value={String(over)} sub={`${under} meses bajo presupuesto`} color="gold" />
        <KpiCard label="Variación Neta" value={`$${(Math.abs(totalVariance) / 1e6).toFixed(0)}M`}
          sub={totalVariance >= 0 ? "▲ Exceso de ventas" : "▼ Déficit de ventas"} color={totalVariance >= 0 ? "cyan" : "red"} />
      </div>

      {/* Dual bar chart */}
      <Card>
        <CardHeader>
          <CardTitle icon={<ChartIcon />}>Ejecución Mensual — Presupuesto vs Real CLP</CardTitle>
          <div className="flex items-center gap-4 text-[10px] font-mono" style={{ color: "var(--txt3)" }}>
            <span className="flex items-center gap-1.5">
              <span style={{ width: 12, height: 3, background: "var(--blue)", opacity: .6, display: "inline-block", borderRadius: 1 }} />
              Presupuesto
            </span>
            <span className="flex items-center gap-1.5">
              <span style={{ width: 12, height: 3, background: "var(--gold)", opacity: .8, display: "inline-block", borderRadius: 1 }} />
              Real
            </span>
          </div>
        </CardHeader>
        <CardBody>
          <div className="flex items-end gap-1.5" style={{ height: 120 }}>
            {rows.map((r, i) => {
              const hB = Math.max(2, (r.budget / maxVal) * 120);
              const hA = Math.max(2, (r.actual / maxVal) * 120);
              const over = r.variance >= 0;
              return (
                <div key={i} className="flex-1 flex items-end gap-0.5" title={`${r.mes}: Ppto $${formatNumber(r.budget)} | Real $${formatNumber(r.actual)}`}>
                  <div className="flex-1 rounded-t"
                    style={{ height: hB, background: "var(--blue)", opacity: .45, transition: "height .3s" }} />
                  <div className="flex-1 rounded-t"
                    style={{ height: hA, background: over ? "var(--cyan)" : "var(--red)", opacity: .75, transition: "height .3s" }} />
                </div>
              );
            })}
          </div>
          <div className="flex gap-1.5 mt-1">
            {rows.map((r, i) => (
              <div key={i} className="flex-1 text-center font-mono text-[8px]" style={{ color: "var(--txt3)" }}>{r.mes}</div>
            ))}
          </div>
        </CardBody>
      </Card>

      {/* Table */}
      <Card>
        <CardHeader>
          <CardTitle icon={<TableIcon />}>Detalle Mensual {year}</CardTitle>
        </CardHeader>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-[12px]">
            <thead>
              <tr style={{ background: "var(--bg-2)" }}>
                {["Mes","Presupuesto CLP","Real CLP","Variación","Var %","Ejecución"].map(h => (
                  <th key={h} className="text-left px-4 py-2.5 font-mono text-[9px] tracking-widest uppercase border-b"
                    style={{ color: "var(--txt3)", borderColor: "var(--b2)", whiteSpace: "nowrap" }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => {
                const isOver = r.variance >= 0;
                const barW = Math.min(100, Math.abs(r.variancePct) / 50 * 100);
                return (
                  <tr key={i} className="border-b" style={{ borderColor: "var(--b1)" }}>
                    <td className="px-4 py-2.5 font-medium">{r.mes}</td>
                    <td className="px-4 py-2.5 text-right font-mono">{formatNumber(r.budget)}</td>
                    <td className="px-4 py-2.5 text-right font-mono font-semibold">{formatNumber(r.actual)}</td>
                    <td className="px-4 py-2.5 text-right font-mono"
                      style={{ color: isOver ? "var(--cyan)" : "var(--red)" }}>
                      {isOver ? "+" : ""}{formatNumber(r.variance)}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono"
                      style={{ color: isOver ? "var(--cyan)" : "var(--red)" }}>
                      {r.variancePct > 0 ? "+" : ""}{r.variancePct}%
                    </td>
                    <td className="px-4 py-2.5" style={{ minWidth: 120 }}>
                      <div style={{ height: 6, background: "var(--bg-3)", borderRadius: 3 }}>
                        <div style={{
                          height: "100%", width: `${barW}%`,
                          background: isOver ? "var(--cyan)" : "var(--red)",
                          borderRadius: 3, transition: ".3s"
                        }} />
                      </div>
                    </td>
                  </tr>
                );
              })}
              <tr style={{ background: "var(--bg-2)", borderTop: "2px solid var(--b2)", fontWeight: 700 }}>
                <td className="px-4 py-2.5">TOTAL {year}</td>
                <td className="px-4 py-2.5 text-right font-mono">{formatNumber(totalBudget)}</td>
                <td className="px-4 py-2.5 text-right font-mono">{formatNumber(totalActual)}</td>
                <td className="px-4 py-2.5 text-right font-mono"
                  style={{ color: totalVariance >= 0 ? "var(--cyan)" : "var(--red)" }}>
                  {totalVariance >= 0 ? "+" : ""}{formatNumber(totalVariance)}
                </td>
                <td className="px-4 py-2.5 text-right font-mono"
                  style={{ color: totalVariance >= 0 ? "var(--cyan)" : "var(--red)" }}>
                  {parseFloat(totalVariancePct) > 0 ? "+" : ""}{totalVariancePct}%
                </td>
                <td />
              </tr>
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

function ChartIcon() { return <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5"><path d="M2 11 6 7l3 3 5-5"/></svg>; }
function TableIcon() { return <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5"><path d="M3 3h10v10H3z"/><path d="M3 7h10M7 3v10"/></svg>; }
