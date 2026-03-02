"use client";
import { useQuery } from "@tanstack/react-query";
import { bscApi, budgetApi, invoicesApi, customersApi } from "@/lib/api";
import { fmtCLP, fmtNum, deltaCls, deltaSymbol, tlColor } from "@/lib/utils";
import { BscIndicator, BscMeasurement, Budget } from "@/types";
import {
  BarChart, Bar, LineChart, Line, XAxis, YAxis, Tooltip,
  ResponsiveContainer, CartesianGrid, Legend
} from "recharts";
import { TrendingUp, Users, Receipt, BookOpen } from "lucide-react";

export default function DashboardPage() {
  const { data: indicators } = useQuery({ queryKey: ["bsc-indicators"], queryFn: () => bscApi.indicators().then(r => r.data as BscIndicator[]) });
  const { data: measurements } = useQuery({ queryKey: ["bsc-measurements"], queryFn: () => bscApi.measurements().then(r => r.data as BscMeasurement[]) });
  const { data: budgetData } = useQuery({ queryKey: ["budget", 2025], queryFn: () => budgetApi.list(2025).then(r => r.data as Budget[]) });
  const { data: invoicesPage } = useQuery({ queryKey: ["invoices-count"], queryFn: () => invoicesApi.list({ page: 1, page_size: 1 }).then(r => r.data) });
  const { data: customersPage } = useQuery({ queryKey: ["customers-count"], queryFn: () => customersApi.list({ page: 1, page_size: 1 }).then(r => r.data) });

  const totalReal = budgetData?.reduce((s, b) => s + (b.actual_amount ?? b.amount), 0) ?? 0;
  const totalPpto = budgetData?.reduce((s, b) => s + b.amount, 0) ?? 0;
  const varPct = totalPpto > 0 ? ((totalReal - totalPpto) / totalPpto * 100).toFixed(1) : "0";

  // Merge latest measurement per indicator
  const latestMeasurements = (indicators ?? []).map(ind => {
    const ms = (measurements ?? []).filter(m => m.indicator_id === ind.id).sort((a, b) => b.measurement_date.localeCompare(a.measurement_date));
    return { indicator: ind, measurement: ms[0] ?? null };
  });

  const budgetChartData = (budgetData ?? []).map(b => ({
    mes: new Date(b.period_start + "T00:00").toLocaleString("es-CL", { month: "short" }),
    Real: b.actual_amount ?? 0,
    Presupuesto: b.amount,
  }));

  return (
    <div className="p-7 flex flex-col gap-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <p className="text-[10px] font-mono tracking-[.1em] uppercase text-muted-foreground mb-1">
            Balance Scorecard — Chile 2025
          </p>
          <h1 className="font-display text-3xl">
            Dashboard <span style={{ color: "var(--gold)" }}>Ejecutivo</span>
          </h1>
        </div>
        <div
          className="flex items-center gap-2 text-[11px] font-mono px-3 py-1.5 rounded-md border"
          style={{ background: "var(--cyan-dim)", borderColor: "rgba(52,211,153,.25)", color: "var(--cyan)" }}
        >
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
          Datos en tiempo real
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-4 gap-4">
        {[
          { label: "Ventas Reales 2025", value: fmtCLP(totalReal), sub: `vs ${fmtCLP(totalPpto)} ppto`, delta: parseFloat(varPct), color: "var(--gold)", icon: TrendingUp },
          { label: "Clientes Activos", value: fmtNum(customersPage?.total ?? 0), sub: "Maestro de clientes", delta: null, color: "var(--cyan)", icon: Users },
          { label: "Total Facturas", value: fmtNum(invoicesPage?.total ?? 0), sub: "Emitidas en 2025", delta: null, color: "var(--blue)", icon: Receipt },
          { label: "Indicadores BSC", value: fmtNum(indicators?.length ?? 0), sub: `${latestMeasurements.filter(m => m.measurement?.traffic_light === "G").length} en verde`, delta: null, color: "var(--purple)", icon: BookOpen },
        ].map((k, i) => {
          const Icon = k.icon;
          return (
            <div key={i} className="kpi-card" style={{ "--accent-color": k.color } as React.CSSProperties}>
              <div className="flex items-start justify-between mb-3">
                <span className="text-[11px] font-mono tracking-wider text-muted-foreground uppercase">{k.label}</span>
                <Icon className="w-4 h-4 text-muted-foreground" />
              </div>
              <div className="font-display text-2xl mb-2">{k.value}</div>
              <div className="flex items-center gap-2">
                {k.delta !== null && (
                  <span className={deltaCls(k.delta)}>
                    {deltaSymbol(k.delta)} {Math.abs(k.delta)}%
                  </span>
                )}
                <span className="text-[11px] text-muted-foreground">{k.sub}</span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Charts + BSC */}
      <div className="grid grid-cols-5 gap-4">
        {/* Budget Chart */}
        <div className="col-span-3 bg-card border border-border rounded-md overflow-hidden">
          <div className="flex items-center justify-between px-5 py-3.5 border-b border-border">
            <h3 className="text-sm font-medium text-muted-foreground flex items-center gap-2">
              <TrendingUp className="w-3.5 h-3.5" />
              Ventas Reales vs Presupuesto 2025
            </h3>
          </div>
          <div className="p-5">
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={budgetChartData} barGap={2}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,.04)" />
                <XAxis dataKey="mes" tick={{ fontSize: 10, fill: "#475569", fontFamily: "var(--font-geist-mono)" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 9, fill: "#475569" }} axisLine={false} tickLine={false} tickFormatter={v => fmtCLP(v)} width={72} />
                <Tooltip
                  contentStyle={{ background: "#1e2535", border: "1px solid rgba(255,255,255,.1)", borderRadius: 6, fontSize: 11 }}
                  formatter={(v: number) => fmtCLP(v)}
                />
                <Bar dataKey="Presupuesto" fill="rgba(91,156,246,.4)" radius={[2, 2, 0, 0]} />
                <Bar dataKey="Real" fill="var(--gold)" radius={[2, 2, 0, 0]} />
                <Legend iconSize={8} wrapperStyle={{ fontSize: 10, fontFamily: "var(--font-geist-mono)" }} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* BSC Scoreboard */}
        <div className="col-span-2 bg-card border border-border rounded-md overflow-hidden">
          <div className="px-5 py-3.5 border-b border-border">
            <h3 className="text-sm font-medium text-muted-foreground">Perspectiva Financiera — BSC</h3>
          </div>
          <div className="p-4 space-y-1">
            {latestMeasurements.map(({ indicator: ind, measurement: m }) => {
              const tl = m?.traffic_light ?? "Y";
              return (
                <div key={ind.id} className="flex items-center justify-between py-2.5 border-b border-border last:border-0">
                  <div className="flex items-center gap-2.5">
                    <span className="w-2 h-2 rounded-full flex-shrink-0" style={{ background: tlColor(tl) }} />
                    <div>
                      <div className="text-sm font-medium">{ind.name}</div>
                      <div className="text-[10px] text-muted-foreground font-mono">{ind.objective}</div>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-sm font-semibold font-mono" style={{ color: tlColor(tl) }}>
                      {m?.actual_value}{ind.unit}
                    </div>
                    <div className="text-[10px] text-muted-foreground font-mono">Meta: {ind.target_value}{ind.unit}</div>
                  </div>
                </div>
              );
            })}
            {latestMeasurements.length === 0 && (
              <p className="text-sm text-muted-foreground text-center py-8">
                Sin indicadores. <a href="/importar" className="underline" style={{ color: "var(--gold)" }}>Importar datos BSC</a>
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Budget detail table */}
      {budgetData && budgetData.length > 0 && (
        <div className="bg-card border border-border rounded-md overflow-hidden">
          <div className="px-5 py-3.5 border-b border-border flex items-center justify-between">
            <h3 className="text-sm font-medium text-muted-foreground">Presupuesto vs Real — 12 Meses 2025</h3>
            <span className="text-[10px] font-mono text-muted-foreground">Fuente: Presupuesto_vs_Real</span>
          </div>
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Mes</th>
                  <th className="text-right">Presupuesto CLP</th>
                  <th className="text-right">Real CLP</th>
                  <th className="text-right">Variación</th>
                  <th className="text-right">Var %</th>
                  <th>Ejecución</th>
                </tr>
              </thead>
              <tbody>
                {budgetData.map((b) => {
                  const real = b.actual_amount ?? 0;
                  const vari = real - b.amount;
                  const pct = b.amount > 0 ? (vari / b.amount * 100) : 0;
                  const barW = Math.min(100, Math.abs(pct) / 40 * 100);
                  return (
                    <tr key={b.id}>
                      <td className="font-semibold">{new Date(b.period_start + "T00:00").toLocaleString("es-CL", { month: "long" })}</td>
                      <td className="text-right font-mono text-sm">{fmtNum(b.amount)}</td>
                      <td className="text-right font-mono text-sm">{fmtNum(real)}</td>
                      <td className="text-right font-mono text-sm" style={{ color: vari >= 0 ? "var(--cyan)" : "var(--red)" }}>
                        {vari >= 0 ? "+" : ""}{fmtNum(vari)}
                      </td>
                      <td className="text-right font-mono text-sm" style={{ color: pct >= 0 ? "var(--cyan)" : "var(--red)" }}>
                        {pct >= 0 ? "+" : ""}{pct.toFixed(1)}%
                      </td>
                      <td style={{ width: 120 }}>
                        <div className="h-1.5 bg-secondary rounded-full overflow-hidden">
                          <div
                            className="h-full rounded-full transition-all"
                            style={{ width: `${barW}%`, background: pct >= 0 ? "var(--cyan)" : "var(--red)" }}
                          />
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
