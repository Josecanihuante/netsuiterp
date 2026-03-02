"use client";
import { useQuery } from "@tanstack/react-query";
import { budgetApi } from "@/lib/api";
import { Budget } from "@/types";
import { fmtCLP, fmtNum } from "@/lib/utils";
import { BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer, Legend } from "recharts";

export default function PresupuestoPage() {
  const { data: budgets, isLoading } = useQuery({
    queryKey: ["budget", 2025],
    queryFn: () => budgetApi.list(2025).then(r => r.data as Budget[]),
  });

  const totalPpto = budgets?.reduce((s, b) => s + b.amount, 0) ?? 0;
  const totalReal = budgets?.reduce((s, b) => s + (b.actual_amount ?? 0), 0) ?? 0;
  const totalVar = totalReal - totalPpto;

  const chartData = (budgets ?? []).map(b => ({
    mes: new Date(b.period_start + "T00:00").toLocaleString("es-CL", { month: "short" }),
    Presupuesto: b.amount,
    Real: b.actual_amount ?? 0,
  }));

  return (
    <div className="p-7 flex flex-col gap-6">
      <div>
        <p className="text-[10px] font-mono tracking-[.1em] uppercase text-muted-foreground mb-1">Contabilidad · Presupuesto_vs_Real</p>
        <h1 className="font-display text-3xl">Presupuesto <span style={{ color: "var(--gold)" }}>vs Real</span></h1>
      </div>

      <div className="grid grid-cols-3 gap-4">
        {[
          { label: "Total Presupuestado", value: fmtCLP(totalPpto), color: "var(--blue)" },
          { label: "Total Ejecutado", value: fmtCLP(totalReal), color: "var(--gold)" },
          { label: "Variación Neta", value: `${totalVar >= 0 ? "+" : ""}${fmtCLP(totalVar)}`, color: totalVar >= 0 ? "var(--cyan)" : "var(--red)" },
        ].map((k, i) => (
          <div key={i} className="kpi-card" style={{ "--accent-color": k.color } as React.CSSProperties}>
            <div className="text-[11px] font-mono uppercase tracking-wider text-muted-foreground mb-2">{k.label}</div>
            <div className="font-display text-2xl" style={{ color: i === 2 ? k.color : undefined }}>{k.value}</div>
          </div>
        ))}
      </div>

      <div className="bg-card border border-border rounded-md overflow-hidden">
        <div className="px-5 py-3.5 border-b border-border">
          <h3 className="text-sm font-medium text-muted-foreground">Ejecución Presupuestaria 2025</h3>
        </div>
        <div className="p-5">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={chartData} barGap={2}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,.04)" />
              <XAxis dataKey="mes" tick={{ fontSize: 10, fill: "#475569", fontFamily: "monospace" }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fontSize: 9, fill: "#475569" }} axisLine={false} tickLine={false} tickFormatter={v => fmtCLP(v)} width={80} />
              <Tooltip contentStyle={{ background: "#1e2535", border: "1px solid rgba(255,255,255,.1)", borderRadius: 6, fontSize: 11 }} formatter={(v: number) => fmtCLP(v)} />
              <Bar dataKey="Presupuesto" fill="rgba(91,156,246,.4)" radius={[2,2,0,0]} />
              <Bar dataKey="Real" fill="var(--gold)" radius={[2,2,0,0]} />
              <Legend iconSize={8} wrapperStyle={{ fontSize: 10 }} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="bg-card border border-border rounded-md overflow-hidden">
        <div className="overflow-x-auto">
          {isLoading ? (
            <div className="text-center py-12 text-muted-foreground">Cargando...</div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Mes</th>
                  <th className="text-right">Presupuesto CLP</th>
                  <th className="text-right">Real CLP</th>
                  <th className="text-right">Variación</th>
                  <th className="text-right">Var %</th>
                  <th>Barra</th>
                </tr>
              </thead>
              <tbody>
                {(budgets ?? []).map(b => {
                  const real = b.actual_amount ?? 0;
                  const vari = real - b.amount;
                  const pct = b.amount > 0 ? (vari / b.amount * 100) : 0;
                  const barW = Math.min(100, Math.abs(pct) / 40 * 100);
                  return (
                    <tr key={b.id}>
                      <td className="font-semibold">{new Date(b.period_start + "T00:00").toLocaleString("es-CL", { month: "long" })}</td>
                      <td className="text-right font-mono text-sm">{fmtNum(b.amount)}</td>
                      <td className="text-right font-mono text-sm">{fmtNum(real)}</td>
                      <td className="text-right font-mono text-sm" style={{ color: vari >= 0 ? "var(--cyan)" : "var(--red)" }}>{vari >= 0 ? "+" : ""}{fmtNum(vari)}</td>
                      <td className="text-right font-mono text-sm" style={{ color: pct >= 0 ? "var(--cyan)" : "var(--red)" }}>{pct >= 0 ? "+" : ""}{pct.toFixed(1)}%</td>
                      <td style={{ width: 120 }}>
                        <div className="h-1.5 bg-secondary rounded-full overflow-hidden">
                          <div className="h-full rounded-full" style={{ width: `${barW}%`, background: pct >= 0 ? "var(--cyan)" : "var(--red)" }} />
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
