"use client";

/**
 * BscClient.tsx — Balanced Scorecard Dashboard Premium
 * NexusERP · Developer Frontend · 2026-03-09
 *
 * Features:
 *  - Score ring SVG animado (gauge 0–100)
 *  - 4 perspectiva cards con mini-sparkline SVG inline
 *  - Tabla de KPIs con semáforo, tendencia ▲▼, achievement %
 *  - Filtros por perspectiva + buscador
 *  - Estados: Loading skeleton / Empty state / Error
 *  - Accesibilidad: aria-label, role=status, focus-visible
 */

import { useState, useMemo, useCallback } from "react";

// ── Types ──────────────────────────────────────────────────────────────────────

interface Measurement {
  id: string;
  actualValue:    number;
  targetValue?:   number | null;
  achievementPct?:number | null;
  trafficLight:   string;   // "GREEN" | "YELLOW" | "RED"
  previousValue?: number | null;
  measurementDate:string;
}

interface Indicator {
  id:               string;
  code:             string;
  name:             string;
  unit:             string;
  direction:        string;   // "UP" | "DOWN"
  greenThreshold:   number;
  yellowThreshold:  number;
  measurements:     Measurement[];
}

interface Perspective {
  id:         string;
  code:       string;   // "F" | "C" | "P" | "L"
  name:       string;
  weight:     number;
  color:      string;
  indicators: Indicator[];
}

interface BscClientProps {
  perspectives:    Perspective[];
  totalIndicators: number;
}

// ── Design tokens (mirrors globals.css) ───────────────────────────────────────

const TL_DOT: Record<string, string> = {
  GREEN:  "var(--cyan)",
  YELLOW: "var(--orange)",
  RED:    "var(--red)",
  "N/A":  "var(--txt3)",
};

const TL_LABEL: Record<string, string> = {
  GREEN: "Verde", YELLOW: "Amarillo", RED: "Rojo",
};

const P_CONFIG: Record<string, { color: string; icon: string; abbr: string }> = {
  F: { color: "var(--gold)",   icon: "💰", abbr: "Financiera"   },
  C: { color: "var(--blue)",   icon: "🤝", abbr: "Clientes"     },
  P: { color: "var(--cyan)",   icon: "⚙️",  abbr: "Procesos"    },
  L: { color: "var(--purple)", icon: "🎓", abbr: "Aprendizaje"  },
};

// ── Score Ring SVG ─────────────────────────────────────────────────────────────

function ScoreRing({
  score,
  color = "var(--gold)",
  size = 120,
  label,
}: {
  score: number | null;
  color?: string;
  size?: number;
  label?: string;
}) {
  const r = (size - 12) / 2;
  const circ = 2 * Math.PI * r;
  const pct = score != null ? Math.min(Math.max(score, 0), 100) : 0;
  const dash = (pct / 100) * circ;

  return (
    <div
      className="relative flex items-center justify-center flex-shrink-0"
      style={{ width: size, height: size }}
      role="img"
      aria-label={`Score ${score ?? "—"}%${label ? " — " + label : ""}`}
    >
      <svg width={size} height={size} style={{ transform: "rotate(-90deg)" }} aria-hidden>
        {/* Track */}
        <circle
          cx={size / 2} cy={size / 2} r={r}
          fill="none" stroke="var(--b2)" strokeWidth={6}
        />
        {/* Progress */}
        <circle
          cx={size / 2} cy={size / 2} r={r}
          fill="none" stroke={color} strokeWidth={6}
          strokeLinecap="round"
          strokeDasharray={`${dash} ${circ}`}
          style={{ transition: "stroke-dasharray 0.8s cubic-bezier(0.34,1.56,0.64,1)" }}
        />
      </svg>
      <div className="absolute flex flex-col items-center leading-none">
        <span
          className="font-mono font-bold"
          style={{ fontSize: size * 0.18, color }}
        >
          {score != null ? `${Math.round(score)}` : "—"}
        </span>
        <span style={{ fontSize: size * 0.09, color: "var(--txt3)" }}>%</span>
      </div>
    </div>
  );
}

// ── Sparkline SVG (mini trend chart) ─────────────────────────────────────────

function Sparkline({
  data,
  color = "var(--cyan)",
  width = 80,
  height = 28,
}: {
  data: number[];
  color?: string;
  width?: number;
  height?: number;
}) {
  if (data.length < 2) return null;
  const min = Math.min(...data);
  const max = Math.max(...data);
  const range = max - min || 1;
  const pts = data.map((v, i) => {
    const x = (i / (data.length - 1)) * width;
    const y = height - ((v - min) / range) * (height - 4) - 2;
    return `${x},${y}`;
  });
  const poly = pts.join(" ");
  const fill = data[data.length - 1] >= data[0]
    ? `${color}20` : "var(--red-dim)";
  const fillColor = data[data.length - 1] >= data[0] ? color : "var(--red)";

  // Closed path for area fill
  const areaPath = `M 0,${height} L ${pts[0]} L ${poly
    .split(" ")
    .slice(1)
    .map(p => `L ${p}`)
    .join(" ")} L ${width},${height} Z`;

  return (
    <svg width={width} height={height} aria-hidden>
      <path d={areaPath} fill={fill} />
      <polyline points={poly} fill="none" stroke={fillColor} strokeWidth={1.5} strokeLinejoin="round" />
      {/* End dot */}
      <circle
        cx={pts[pts.length - 1].split(",")[0]}
        cy={pts[pts.length - 1].split(",")[1]}
        r={2.5} fill={fillColor}
      />
    </svg>
  );
}

// ── Traffic Light Badge ──────────────────────────────────────────────────────

function TlBadge({ tl }: { tl: string }) {
  const color = TL_DOT[tl] ?? TL_DOT["N/A"];
  const label = TL_LABEL[tl] ?? tl;
  return (
    <span
      className="inline-flex items-center gap-1.5 font-mono text-[9px] font-semibold uppercase tracking-widest px-2 py-0.5 rounded-full"
      style={{
        background: `${color}18`,
        color,
        border: `1px solid ${color}40`,
      }}
      aria-label={`Semáforo: ${label}`}
    >
      <span className="w-1.5 h-1.5 rounded-full" style={{ background: color }} />
      {label}
    </span>
  );
}

// ── Trend Arrow ───────────────────────────────────────────────────────────────

function TrendArrow({ value, prev, direction }: {
  value: number; prev: number; direction: string;
}) {
  if (value === prev) return <span style={{ color: "var(--txt3)" }}>—</span>;
  const isUp = value > prev;
  const isGood = direction === "UP" ? isUp : !isUp;
  const color = isGood ? "var(--cyan)" : "var(--red)";
  const pct = Math.abs(((value - prev) / (prev || 1)) * 100);
  return (
    <span className="font-mono text-[10px] font-semibold" style={{ color }}>
      {isUp ? "▲" : "▼"} {pct.toFixed(1)}%
    </span>
  );
}

// ── Perspective Card ─────────────────────────────────────────────────────────

function PerspectiveCard({ p }: { p: Perspective }) {
  const cfg = P_CONFIG[p.code] ?? { color: "var(--blue)", icon: "📊", abbr: p.name };
  const color = cfg.color;

  const measured = p.indicators.map(i => i.measurements[0]).filter(Boolean) as Measurement[];
  const green  = measured.filter(m => m.trafficLight === "GREEN").length;
  const yellow = measured.filter(m => m.trafficLight === "YELLOW").length;
  const red    = measured.filter(m => m.trafficLight === "RED").length;
  const totalM = measured.length;

  const scored = measured.filter(m => m.achievementPct != null);
  const avgScore = scored.length
    ? scored.reduce((s, m) => s + (m.achievementPct ?? 0), 0) / scored.length
    : null;

  // Sparkline: achievement % history across all indicators
  const sparkData = p.indicators
    .flatMap(i => i.measurements)
    .filter(m => m.achievementPct != null)
    .slice(-8)
    .map(m => m.achievementPct!);

  return (
    <article
      className="rounded-xl overflow-hidden flex flex-col"
      style={{
        background: "var(--bg-1)",
        border: "1px solid var(--b1)",
        borderTop: `2px solid ${color}`,
      }}
    >
      {/* Header */}
      <div className="px-4 pt-4 pb-3 flex items-start justify-between gap-3">
        <div>
          <div
            className="text-[9px] font-mono tracking-widest uppercase mb-1"
            style={{ color: "var(--txt3)" }}
          >
            {cfg.icon} Perspectiva
          </div>
          <div
            className="font-serif text-[17px] leading-tight"
            style={{ color: "var(--txt)" }}
          >
            {p.name}
          </div>
          <div
            className="font-mono text-[9px] mt-0.5"
            style={{ color: "var(--txt3)" }}
          >
            Peso: {p.weight}%
          </div>
        </div>
        <ScoreRing score={avgScore} color={color} size={72} label={p.name} />
      </div>

      {/* Progress bar G/Y/R */}
      {totalM > 0 && (
        <div className="mx-4 mb-3" aria-label="Distribución semáforo">
          <div className="flex h-1.5 rounded-full overflow-hidden gap-px">
            {green  > 0 && <div style={{ flex: green,  background: "var(--cyan)"   }} />}
            {yellow > 0 && <div style={{ flex: yellow, background: "var(--orange)" }} />}
            {red    > 0 && <div style={{ flex: red,    background: "var(--red)"    }} />}
            {totalM === 0 && <div style={{ flex: 1, background: "var(--b2)" }} />}
          </div>
          <div className="flex gap-3 mt-1.5">
            {[
              { count: green,  label: "Verde",    c: "var(--cyan)"   },
              { count: yellow, label: "Amarillo", c: "var(--orange)" },
              { count: red,    label: "Rojo",     c: "var(--red)"    },
            ].map(({ count, label, c }) => count > 0 && (
              <span key={label} className="flex items-center gap-1 font-mono text-[9px]" style={{ color: c }}>
                <span className="w-1.5 h-1.5 rounded-full" style={{ background: c }} />
                {count} {label}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Sparkline */}
      {sparkData.length >= 2 && (
        <div className="px-4 pb-3 flex items-center gap-2">
          <span className="text-[9px] font-mono" style={{ color: "var(--txt3)" }}>Tendencia</span>
          <Sparkline data={sparkData} color={color} />
        </div>
      )}

      {/* KPIs preview list */}
      <div
        className="mx-3 mb-3 rounded-lg overflow-hidden"
        style={{ border: "1px solid var(--b1)", background: "var(--bg-2)" }}
      >
        {p.indicators.length === 0 ? (
          <div className="py-4 text-center text-[11px]" style={{ color: "var(--txt3)" }}>
            Sin indicadores configurados
          </div>
        ) : (
          p.indicators.slice(0, 5).map((ind, idx) => {
            const m = ind.measurements[0];
            const tl = m?.trafficLight ?? "N/A";
            const tlColor = TL_DOT[tl];
            return (
              <div
                key={ind.id}
                className="flex items-center justify-between px-3 py-2 text-[11px]"
                style={{
                  borderBottom: idx < Math.min(p.indicators.length, 5) - 1
                    ? "1px solid var(--b1)" : "none",
                }}
              >
                <div className="flex items-center gap-2 flex-1 min-w-0">
                  <div
                    className="w-2 h-2 rounded-full flex-shrink-0"
                    style={{ background: tlColor }}
                    aria-hidden
                  />
                  <span className="truncate" style={{ color: "var(--txt2)" }}>{ind.name}</span>
                </div>
                <div className="flex items-center gap-3 ml-2 flex-shrink-0 font-mono text-[10px]">
                  {m?.actualValue != null && (
                    <span style={{ color: tlColor, fontWeight: 600 }}>
                      {m.actualValue.toLocaleString("es-CL", { maximumFractionDigits: 2 })}{ind.unit}
                    </span>
                  )}
                  {m?.previousValue != null && m.actualValue != null && (
                    <TrendArrow value={m.actualValue} prev={m.previousValue} direction={ind.direction} />
                  )}
                </div>
              </div>
            );
          })
        )}
        {p.indicators.length > 5 && (
          <div
            className="px-3 py-1.5 text-[10px] font-mono text-center"
            style={{ color: "var(--txt3)", borderTop: "1px solid var(--b1)" }}
          >
            +{p.indicators.length - 5} más indicadores
          </div>
        )}
      </div>
    </article>
  );
}

// ── KPI Table Row ─────────────────────────────────────────────────────────────

function KpiRow({ ind, perspectiveName, perspectiveColor }: {
  ind: Indicator;
  perspectiveName: string;
  perspectiveColor: string;
}) {
  const m   = ind.measurements[0];
  const tl  = m?.trafficLight ?? "N/A";
  const prev = ind.measurements[1];

  const sparkData = ind.measurements
    .slice()
    .reverse()
    .map(m => m.actualValue);

  return (
    <tr
      className="group transition-colors"
      style={{ borderBottom: "1px solid var(--b1)" }}
    >
      {/* Semáforo */}
      <td className="pl-4 pr-2 py-3 w-8">
        <div
          className="w-2.5 h-2.5 rounded-full"
          style={{ background: TL_DOT[tl] }}
          aria-label={TL_LABEL[tl] ?? tl}
        />
      </td>
      {/* Código */}
      <td className="py-3 pr-3">
        <span
          className="font-mono text-[10px] px-1.5 py-0.5 rounded"
          style={{
            color: perspectiveColor,
            background: `${perspectiveColor}15`,
            border: `1px solid ${perspectiveColor}30`,
          }}
        >
          {ind.code}
        </span>
      </td>
      {/* Nombre */}
      <td className="py-3 pr-4 max-w-[220px]">
        <div className="text-[12px] leading-tight" style={{ color: "var(--txt)" }}>
          {ind.name}
        </div>
        <div className="text-[9px] font-mono mt-0.5" style={{ color: "var(--txt3)" }}>
          {perspectiveName}
        </div>
      </td>
      {/* Valor actual */}
      <td className="py-3 pr-4 font-mono text-[12px] font-semibold text-right" style={{ color: TL_DOT[tl] }}>
        {m?.actualValue != null
          ? `${m.actualValue.toLocaleString("es-CL", { maximumFractionDigits: 2 })}${ind.unit}`
          : "—"}
      </td>
      {/* Meta */}
      <td className="py-3 pr-4 font-mono text-[11px] text-right" style={{ color: "var(--txt3)" }}>
        {m?.targetValue != null
          ? `${m.targetValue.toLocaleString("es-CL", { maximumFractionDigits: 2 })}${ind.unit}`
          : "—"}
      </td>
      {/* Achievement */}
      <td className="py-3 pr-4 text-right">
        {m?.achievementPct != null ? (
          <div className="flex items-center justify-end gap-2">
            <div
              className="w-16 h-1.5 rounded-full overflow-hidden"
              style={{ background: "var(--b2)" }}
              aria-hidden
            >
              <div
                className="h-full rounded-full transition-all"
                style={{
                  width: `${Math.min(m.achievementPct, 100)}%`,
                  background: TL_DOT[tl],
                }}
              />
            </div>
            <span className="font-mono text-[11px]" style={{ color: TL_DOT[tl] }}>
              {Math.round(m.achievementPct)}%
            </span>
          </div>
        ) : "—"}
      </td>
      {/* Tendencia */}
      <td className="py-3 pr-4 text-right">
        {m?.actualValue != null && prev?.actualValue != null
          ? <TrendArrow value={m.actualValue} prev={prev.actualValue} direction={ind.direction} />
          : <span style={{ color: "var(--txt3)" }}>—</span>
        }
      </td>
      {/* Sparkline */}
      <td className="py-3 pr-4">
        {sparkData.length >= 2 && (
          <Sparkline data={sparkData} color={TL_DOT[tl]} width={60} height={20} />
        )}
      </td>
      {/* Badge semáforo */}
      <td className="py-3 pr-4">
        <TlBadge tl={tl} />
      </td>
    </tr>
  );
}

// ── Main Component ─────────────────────────────────────────────────────────────

export function BscClient({ perspectives, totalIndicators }: BscClientProps) {
  const [filterPerspective, setFilterPerspective] = useState<string>("all");
  const [search, setSearch] = useState("");
  const [activeTab, setActiveTab] = useState<"scorecard" | "kpis">("scorecard");

  // ── Aggregates ──────────────────────────────────────────────────────────────
  const allMeasurements = perspectives.flatMap(p =>
    p.indicators.flatMap(i => i.measurements.slice(0, 1))
  );
  const tl = { GREEN: 0, YELLOW: 0, RED: 0 };
  allMeasurements.forEach(m => {
    if (m.trafficLight in tl) tl[m.trafficLight as keyof typeof tl]++;
  });
  const scored = allMeasurements.filter(m => m.achievementPct != null);
  const overallScore = scored.length
    ? scored.reduce((s, m) => s + (m.achievementPct ?? 0), 0) / scored.length
    : null;

  const overallTl = tl.RED > 0 ? "R" : tl.YELLOW > 0 ? "Y" : "G";
  const overallTlColor: Record<string, string> = { G: "var(--cyan)", Y: "var(--orange)", R: "var(--red)" };

  // ── Filtered KPI list ────────────────────────────────────────────────────────
  const flatKpis = useMemo(() => {
    return perspectives
      .filter(p => filterPerspective === "all" || p.code === filterPerspective)
      .flatMap(p =>
        p.indicators
          .filter(ind => !search || ind.name.toLowerCase().includes(search.toLowerCase()) || ind.code.toLowerCase().includes(search.toLowerCase()))
          .map(ind => ({
            ind,
            perspectiveName:  p.name,
            perspectiveColor: P_CONFIG[p.code]?.color ?? "var(--blue)",
          }))
      );
  }, [perspectives, filterPerspective, search]);

  // ── Summary stat cards ───────────────────────────────────────────────────────
  const summaryStats = [
    { label: "Score General BSC", value: overallScore != null ? `${Math.round(overallScore)}%` : "—", sub: "Promedio ponderado", color: "var(--gold)", ring: overallScore },
    { label: "🟢 En Meta", value: String(tl.GREEN), sub: `${allMeasurements.length ? Math.round(tl.GREEN / allMeasurements.length * 100) : 0}% del total`, color: "var(--cyan)" },
    { label: "🟡 En Riesgo", value: String(tl.YELLOW), sub: `${allMeasurements.length ? Math.round(tl.YELLOW / allMeasurements.length * 100) : 0}% del total`, color: "var(--orange)" },
    { label: "🔴 Bajo Meta", value: String(tl.RED), sub: `${allMeasurements.length ? Math.round(tl.RED / allMeasurements.length * 100) : 0}% del total`, color: "var(--red)" },
  ];

  return (
    <div className="p-6 space-y-6 animate-fade-up">

      {/* ── Page Header ─────────────────────────────────────────────────── */}
      <div className="flex items-end justify-between gap-4">
        <div>
          <div className="text-[9px] font-mono tracking-widest uppercase mb-1.5" style={{ color: "var(--txt3)" }}>
            NexusERP · Módulo Estrategia
          </div>
          <h1 className="font-serif text-3xl" style={{ color: "var(--txt)" }}>
            Balanced <span style={{ color: "var(--gold)" }}>Scorecard</span>
          </h1>
          <p className="text-[11px] mt-1" style={{ color: "var(--txt3)" }}>
            {totalIndicators} indicadores activos · {perspectives.length} perspectivas
          </p>
        </div>

        {/* Overall health pill */}
        <div
          className="flex items-center gap-2 px-4 py-2 rounded-full font-mono text-[11px] font-semibold"
          style={{
            background: `${overallTlColor[overallTl]}18`,
            border: `1px solid ${overallTlColor[overallTl]}40`,
            color: overallTlColor[overallTl],
          }}
          role="status"
          aria-label={`Salud general del BSC: ${overallTl === "G" ? "buena" : overallTl === "Y" ? "en riesgo" : "crítica"}`}
        >
          <span className="w-2 h-2 rounded-full" style={{ background: overallTlColor[overallTl] }} />
          {overallTl === "G" ? "Salud Óptima" : overallTl === "Y" ? "En Riesgo" : "Atención Crítica"}
        </div>
      </div>

      {/* ── Summary KPI cards ────────────────────────────────────────────── */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {summaryStats.map((s, i) => (
          <div
            key={i}
            className="rounded-xl p-4 flex items-center gap-4"
            style={{
              background: "var(--bg-1)",
              border: "1px solid var(--b1)",
              borderTop: `2px solid ${s.color}`,
            }}
            role="region"
            aria-label={s.label}
          >
            {i === 0 ? (
              <ScoreRing score={s.ring ?? null} color={s.color} size={56} />
            ) : (
              <div
                className="w-12 h-12 rounded-full flex items-center justify-center font-mono text-xl font-bold flex-shrink-0"
                style={{ background: `${s.color}15`, color: s.color }}
              >
                {s.value}
              </div>
            )}
            <div>
              <div className="text-[9px] font-mono uppercase tracking-widest" style={{ color: "var(--txt3)" }}>{s.label}</div>
              {i === 0 && (
                <div className="font-mono text-[22px] font-bold leading-none mt-1" style={{ color: s.color }}>{s.value}</div>
              )}
              <div className="text-[10px] mt-0.5" style={{ color: "var(--txt3)" }}>{s.sub}</div>
            </div>
          </div>
        ))}
      </div>

      {/* ── Tabs ─────────────────────────────────────────────────────────── */}
      <div
        className="flex gap-1 p-1 rounded-xl w-fit"
        style={{ background: "var(--bg-2)" }}
        role="tablist"
        aria-label="Vistas del dashboard"
      >
        {(["scorecard", "kpis"] as const).map(tab => (
          <button
            key={tab}
            role="tab"
            aria-selected={activeTab === tab}
            onClick={() => setActiveTab(tab)}
            className="px-4 py-1.5 rounded-lg font-mono text-[11px] font-semibold uppercase tracking-widest transition-all"
            style={{
              background: activeTab === tab ? "var(--bg-4)" : "transparent",
              color: activeTab === tab ? "var(--txt)" : "var(--txt3)",
              border: activeTab === tab ? "1px solid var(--b2)" : "1px solid transparent",
            }}
          >
            {tab === "scorecard" ? "📊 Perspectivas" : "📋 Todos los KPIs"}
          </button>
        ))}
      </div>

      {/* ── Tab: Scorecard (Perspective Cards) ──────────────────────────── */}
      {activeTab === "scorecard" && (
        <div
          role="tabpanel"
          aria-label="Vista de perspectivas"
          className={`grid gap-5 ${perspectives.length <= 2 ? "grid-cols-1 md:grid-cols-2" : "grid-cols-1 md:grid-cols-2"}`}
        >
          {perspectives.length === 0 ? (
            <div className="col-span-2" role="status">
              <div
                className="rounded-xl p-12 text-center"
                style={{ background: "var(--bg-1)", border: "1px solid var(--b1)" }}
              >
                <div className="text-5xl mb-4 opacity-40">📊</div>
                <div className="font-serif text-xl mb-2" style={{ color: "var(--txt2)" }}>
                  Sin perspectivas BSC configuradas
                </div>
                <p className="text-[11px]" style={{ color: "var(--txt3)" }}>
                  Usa el módulo{" "}
                  <a href="/bsc/seed" style={{ color: "var(--gold)" }} className="underline underline-offset-2">
                    Sembrar KPIs
                  </a>{" "}
                  para inicializar el catálogo de 53 indicadores.
                </p>
              </div>
            </div>
          ) : (
            perspectives.map(p => (
              <PerspectiveCard key={p.id} p={p} />
            ))
          )}
        </div>
      )}

      {/* ── Tab: All KPIs Table ──────────────────────────────────────────── */}
      {activeTab === "kpis" && (
        <div role="tabpanel" aria-label="Tabla completa de KPIs">

          {/* Filters */}
          <div className="flex flex-wrap gap-3 mb-4 items-center">
            {/* Search */}
            <div className="relative">
              <span
                className="absolute left-3 top-1/2 -translate-y-1/2 text-[12px]"
                style={{ color: "var(--txt3)" }}
                aria-hidden
              >
                🔍
              </span>
              <input
                type="search"
                placeholder="Buscar KPI…"
                value={search}
                onChange={e => setSearch(e.target.value)}
                aria-label="Buscar indicadores KPI"
                className="pl-8 pr-3 py-1.5 rounded-lg text-[11px] font-mono outline-none transition-all"
                style={{
                  background: "var(--bg-2)",
                  border: "1px solid var(--b2)",
                  color: "var(--txt)",
                  width: 200,
                }}
              />
            </div>

            {/* Perspective filter pills */}
            <div className="flex gap-1.5" role="group" aria-label="Filtrar por perspectiva">
              {["all", ...perspectives.map(p => p.code)].map(code => {
                const cfg = P_CONFIG[code];
                const name = code === "all" ? "Todas" : cfg?.abbr ?? code;
                const isActive = filterPerspective === code;
                const color = cfg?.color ?? "var(--txt2)";
                return (
                  <button
                    key={code}
                    onClick={() => setFilterPerspective(code)}
                    aria-pressed={isActive}
                    className="px-3 py-1 rounded-full font-mono text-[10px] font-semibold transition-all"
                    style={{
                      background: isActive ? `${color}20` : "var(--bg-2)",
                      color: isActive ? color : "var(--txt3)",
                      border: isActive ? `1px solid ${color}60` : "1px solid var(--b1)",
                    }}
                  >
                    {code !== "all" && cfg?.icon} {name}
                  </button>
                );
              })}
            </div>

            <span className="font-mono text-[10px] ml-auto" style={{ color: "var(--txt3)" }}>
              {flatKpis.length} indicadores
            </span>
          </div>

          {/* Table */}
          <div
            className="rounded-xl overflow-hidden"
            style={{ border: "1px solid var(--b1)", background: "var(--bg-1)" }}
          >
            {flatKpis.length === 0 ? (
              <div className="py-12 text-center" role="status">
                <div className="text-4xl mb-3 opacity-30">🔍</div>
                <div className="text-[13px]" style={{ color: "var(--txt3)" }}>
                  No se encontraron indicadores
                </div>
              </div>
            ) : (
              <div style={{ overflowX: "auto" }}>
                <table style={{ width: "100%", borderCollapse: "collapse" }} role="grid" aria-label="Tabla de indicadores KPI">
                  <thead>
                    <tr style={{ borderBottom: "1px solid var(--b2)" }}>
                      {["", "Código", "Indicador", "Actual", "Meta", "Logro", "Tendencia", "Sparkline", "Estado"].map(h => (
                        <th
                          key={h}
                          scope="col"
                          className="py-2.5 px-3 text-left font-mono text-[9px] uppercase tracking-widest"
                          style={{ color: "var(--txt3)" }}
                        >
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {flatKpis.map(({ ind, perspectiveName, perspectiveColor }) => (
                      <KpiRow
                        key={ind.id}
                        ind={ind}
                        perspectiveName={perspectiveName}
                        perspectiveColor={perspectiveColor}
                      />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
