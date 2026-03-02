"use client";
import { useQuery } from "@tanstack/react-query";
import { bscApi } from "@/lib/api";
import { BscIndicator, BscMeasurement } from "@/types";
import { tlColor } from "@/lib/utils";

export default function BscPage() {
  const { data: indicators } = useQuery({ queryKey: ["bsc-indicators"], queryFn: () => bscApi.indicators().then(r => r.data as BscIndicator[]) });
  const { data: measurements } = useQuery({ queryKey: ["bsc-measurements"], queryFn: () => bscApi.measurements().then(r => r.data as BscMeasurement[]) });

  const bscData = (indicators ?? []).map(ind => {
    const ms = (measurements ?? []).filter(m => m.indicator_id === ind.id).sort((a, b) => b.measurement_date.localeCompare(a.measurement_date));
    return { indicator: ind, measurement: ms[0] ?? null };
  });

  const byPerspective: Record<string, typeof bscData> = {};
  bscData.forEach(d => {
    const p = d.indicator.perspective;
    if (!byPerspective[p]) byPerspective[p] = [];
    byPerspective[p].push(d);
  });

  const PERSP_COLORS: Record<string, string> = {
    Financiera: "var(--gold)", Clientes: "var(--cyan)", Procesos: "var(--blue)", Aprendizaje: "var(--purple)"
  };

  return (
    <div className="p-7 flex flex-col gap-6">
      <div>
        <p className="text-[10px] font-mono tracking-[.1em] uppercase text-muted-foreground mb-1">Balance Scorecard · BSC_Financiero</p>
        <h1 className="font-display text-3xl">Indicadores <span style={{ color: "var(--gold)" }}>BSC</span></h1>
      </div>

      <div className="grid grid-cols-2 gap-4">
        {Object.entries(byPerspective).map(([perspectiva, items]) => {
          const color = PERSP_COLORS[perspectiva] ?? "var(--txt)";
          const greenCount = items.filter(i => i.measurement?.traffic_light === "G").length;
          const score = Math.round(greenCount / items.length * 100);
          return (
            <div key={perspectiva} className="bg-card border border-border rounded-md overflow-hidden" style={{ borderLeftWidth: 3, borderLeftColor: color }}>
              <div className="flex items-center justify-between px-5 py-4">
                <div>
                  <div className="text-[10px] font-mono uppercase tracking-wider text-muted-foreground mb-1">PERSPECTIVA</div>
                  <div className="font-display text-xl" style={{ color }}>{perspectiva}</div>
                </div>
                <div className="w-14 h-14 rounded-full border-2 flex items-center justify-center flex-col" style={{ borderColor: color, color }}>
                  <span className="font-mono text-base font-bold">{score}</span>
                </div>
              </div>
              <div className="border-t border-border">
                {items.map(({ indicator: ind, measurement: m }) => {
                  const tl = m?.traffic_light ?? "Y";
                  return (
                    <div key={ind.id} className="flex items-center justify-between px-5 py-3 border-b border-border last:border-0">
                      <div className="flex items-center gap-2.5">
                        <span className="w-2 h-2 rounded-full flex-shrink-0" style={{ background: tlColor(tl) }} />
                        <div>
                          <div className="text-sm font-medium">{ind.name}</div>
                          {ind.objective && <div className="text-[10px] text-muted-foreground">{ind.objective}</div>}
                        </div>
                      </div>
                      <div className="text-right">
                        <div className="font-mono text-sm font-semibold" style={{ color: tlColor(tl) }}>
                          {m?.actual_value ?? "—"}{ind.unit}
                        </div>
                        <div className="text-[10px] font-mono text-muted-foreground">Meta: {ind.target_value ?? "—"}{ind.unit}</div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      {bscData.length === 0 && (
        <div className="text-center py-16 text-muted-foreground">
          <div className="text-4xl mb-3 opacity-30">📊</div>
          <div className="font-display text-xl mb-2">Sin indicadores BSC</div>
          <p className="text-sm">Importa el archivo <code>BSC_Financiero</code> desde la sección <a href="/importar" className="underline" style={{ color: "var(--gold)" }}>Importar Datos</a></p>
        </div>
      )}
    </div>
  );
}
