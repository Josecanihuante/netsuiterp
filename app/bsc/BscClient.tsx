"use client";
import { Card, CardHeader, CardTitle, CardBody, Badge, KpiCard } from "@/components/ui";

interface Measurement {
  id: string; actualValue: number; targetValue?: number | null;
  achievementPct?: number | null; trafficLight: string;
  previousValue?: number | null; measurementDate: string;
}

interface Indicator {
  id: string; code: string; name: string; unit: string;
  direction: string; greenThreshold: number; yellowThreshold: number;
  measurements: Measurement[];
}

interface Perspective {
  id: string; code: string; name: string; weight: number; color: string;
  indicators: Indicator[];
}

const TL_COLORS: Record<string, string> = {
  GREEN: "var(--cyan)", YELLOW: "var(--orange)", RED: "var(--red)",
};

const P_COLORS: Record<string, string> = {
  F: "var(--gold)", C: "var(--blue)", P: "var(--cyan)", L: "var(--purple)",
};

export function BscClient({ perspectives, totalIndicators }: { perspectives: Perspective[]; totalIndicators: number }) {
  const allMeasurements = perspectives.flatMap(p => p.indicators.flatMap(i => i.measurements));
  const tl = { GREEN: 0, YELLOW: 0, RED: 0 };
  allMeasurements.forEach(m => { tl[m.trafficLight as keyof typeof tl] = (tl[m.trafficLight as keyof typeof tl] ?? 0) + 1; });

  const scored = allMeasurements.filter(m => m.achievementPct != null);
  const overallScore = scored.length
    ? Math.round(scored.reduce((s, m) => s + (m.achievementPct ?? 0), 0) / scored.length)
    : null;

  return (
    <div className="p-7 space-y-6 animate-fade-up">
      <div>
        <div className="text-[10px] font-mono tracking-widest uppercase mb-1" style={{ color: "var(--txt3)" }}>
          Balance Scorecard · Perspectiva Financiera
        </div>
        <h1 className="font-serif text-3xl" style={{ color: "var(--txt)" }}>
          Scorecard <span style={{ color: "var(--gold)" }}>BSC</span>
        </h1>
      </div>

      {/* Summary KPIs */}
      <div className="grid grid-cols-4 gap-4">
        <KpiCard label="Score General BSC" value={overallScore != null ? `${overallScore}%` : "—"} sub="Promedio ponderado" color="gold" />
        <KpiCard label="🟢 Indicadores Verde" value={String(tl.GREEN)} sub="Cumpliendo meta" color="cyan" />
        <KpiCard label="🟡 Indicadores Amarillo" value={String(tl.YELLOW)} sub="En riesgo" color="orange" as any />
        <KpiCard label="🔴 Indicadores Rojo" value={String(tl.RED)} sub="Bajo meta" color="red" />
      </div>

      {/* Perspectives */}
      <div className="grid grid-cols-2 gap-5">
        {perspectives.map(p => {
          const pColor = P_COLORS[p.code] ?? "var(--blue)";
          const pTl = { GREEN: 0, YELLOW: 0, RED: 0 };
          p.indicators.forEach(ind => {
            const latest = ind.measurements[0];
            if (latest) pTl[latest.trafficLight as keyof typeof pTl]++;
          });
          const pScore = p.indicators.length > 0
            ? Math.round(p.indicators.reduce((s, ind) => {
                const m = ind.measurements[0];
                return s + (m?.achievementPct ?? 0);
              }, 0) / p.indicators.length)
            : null;

          return (
            <Card key={p.id}>
              <div className="px-4 py-3 border-b flex items-center justify-between"
                style={{ borderColor: "var(--b1)", borderLeft: `3px solid ${pColor}` }}>
                <div>
                  <div className="font-mono text-[9px] tracking-widest uppercase mb-0.5" style={{ color: "var(--txt3)" }}>
                    Perspectiva
                  </div>
                  <div className="font-serif text-lg">{p.name}</div>
                </div>
                <div className="flex flex-col items-center justify-center w-14 h-14 rounded-full border-2 font-mono text-[14px] font-semibold"
                  style={{ borderColor: pColor, color: pColor }}>
                  {pScore != null ? `${pScore}` : "—"}
                </div>
              </div>
              <div className="p-4 space-y-1">
                {p.indicators.length === 0 ? (
                  <div className="text-center py-6 text-[12px]" style={{ color: "var(--txt3)" }}>
                    Sin indicadores configurados
                  </div>
                ) : p.indicators.map(ind => {
                  const latest = ind.measurements[0];
                  const tl = latest?.trafficLight ?? "YELLOW";
                  const prev = ind.measurements[1];
                  const trend = prev && latest
                    ? (ind.direction === "UP"
                      ? latest.actualValue >= prev.actualValue ? "▲" : "▼"
                      : latest.actualValue <= prev.actualValue ? "▲" : "▼")
                    : null;

                  return (
                    <div key={ind.id} className="flex items-center justify-between py-2 border-b"
                      style={{ borderColor: "var(--b1)" }}>
                      <div className="flex items-center gap-2 flex-1">
                        <div className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: TL_COLORS[tl] }} />
                        <div>
                          <div className="text-[12px]">{ind.name}</div>
                          <div className="font-mono text-[9px]" style={{ color: "var(--txt3)" }}>{ind.code}</div>
                        </div>
                      </div>
                      <div className="flex items-center gap-4 font-mono text-[11px]">
                        <span style={{ color: "var(--txt3)" }}>
                          Meta: {latest?.targetValue != null ? `${latest.targetValue}${ind.unit}` : "—"}
                        </span>
                        <span style={{ color: TL_COLORS[tl], fontWeight: 600 }}>
                          {latest?.actualValue != null ? `${latest.actualValue}${ind.unit}` : "—"}
                        </span>
                        {trend && (
                          <span style={{ color: trend === "▲" ? "var(--cyan)" : "var(--red)", fontSize: 10 }}>
                            {trend}
                          </span>
                        )}
                        {latest?.achievementPct != null && (
                          <Badge variant={tl === "GREEN" ? "green" : tl === "YELLOW" ? "yellow" : "red"}>
                            {Math.round(latest.achievementPct)}%
                          </Badge>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>
          );
        })}

        {perspectives.length === 0 && (
          <div className="col-span-2">
            <Card>
              <CardBody>
                <div className="text-center py-12">
                  <div className="text-4xl mb-3 opacity-50">📊</div>
                  <div className="font-serif text-xl mb-2" style={{ color: "var(--txt2)" }}>Sin perspectivas BSC</div>
                  <p className="text-[12px]" style={{ color: "var(--txt3)" }}>
                    Importa KPIs usando el módulo{" "}
                    <a href="/importar" style={{ color: "var(--gold)" }}>Importar Datos</a>{" "}
                    con el formato BSC_Financiero del archivo NetSuite.
                  </p>
                </div>
              </CardBody>
            </Card>
          </div>
        )}
      </div>
    </div>
  );
}
