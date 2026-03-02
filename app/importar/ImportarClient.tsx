"use client";
import { useState, useCallback } from "react";
import { Card, CardHeader, CardTitle, CardBody, Badge, Button } from "@/components/ui";
import { formatDate } from "@/lib/utils/format";

interface ImportJob {
  id: string; module: string; fileName: string; status: string;
  totalRows: number; processedRows: number; errorRows: number;
  userName: string; createdAt: string; completedAt?: string | null;
}

const MODULES = [
  { id: "accounts",   name: "Plan de Cuentas",        ns: "NS_Accounts_CSV",       icon: "📒" },
  { id: "customers",  name: "Clientes",                ns: "NS_Customers_CSV",      icon: "🏢" },
  { id: "invoices",   name: "Facturas / Invoices",     ns: "NS_Invoices_CSV",       icon: "🧾" },
  { id: "journals",   name: "Asientos Contables",      ns: "NS_JournalEntries_CSV", icon: "📔" },
  { id: "bsc",        name: "KPIs BSC",                ns: "BSC_Financiero",        icon: "📊" },
  { id: "budget",     name: "Presupuesto",             ns: "Presupuesto_vs_Real",   icon: "💰" },
];

const JOB_STATUS: Record<string, "green" | "yellow" | "red" | "gray"> = {
  COMPLETED: "green", COMPLETED_WITH_ERRORS: "yellow", FAILED: "red", PROCESSING: "blue" as never, PENDING: "gray",
};

export function ImportarClient({ recentJobs, canWrite }: { recentJobs: ImportJob[]; canWrite: boolean }) {
  const [step, setStep] = useState(1);
  const [module, setModule] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [rows, setRows] = useState<Record<string, unknown>[]>([]);
  const [headers, setHeaders] = useState<string[]>([]);
  const [result, setResult] = useState<{ status: string; processed: number; errors: number } | null>(null);
  const [loading, setLoading] = useState(false);
  const [log, setLog] = useState<string[]>([]);
  const [progress, setProgress] = useState(0);
  const [dragOver, setDragOver] = useState(false);

  function addLog(msg: string) {
    setLog(prev => [...prev, `[${new Date().toLocaleTimeString()}] ${msg}`]);
  }

  const parseFile = useCallback(async (f: File) => {
    setFile(f);
    try {
      const XLSX = (await import("xlsx")).default;
      const buffer = await f.arrayBuffer();
      const wb = XLSX.read(buffer, { type: "array", cellDates: true });

      // Auto-select best sheet
      const mod = MODULES.find(m => m.id === module);
      const bestSheet = wb.SheetNames.find(s => s === mod?.ns) ??
        wb.SheetNames.find(s => s.toLowerCase().includes(module)) ??
        wb.SheetNames[0];

      const ws = wb.Sheets[bestSheet];
      const data = XLSX.utils.sheet_to_json<Record<string, unknown>>(ws, { defval: "" });
      setRows(data);
      setHeaders(data.length > 0 ? Object.keys(data[0]) : []);
      addLog(`✓ Archivo "${f.name}" cargado: ${data.length} filas, hoja "${bestSheet}"`);
      setStep(3);
    } catch (e) {
      addLog(`✗ Error al leer archivo: ${e}`);
    }
  }, [module]);

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragOver(false);
    const f = e.dataTransfer.files[0];
    if (f) parseFile(f);
  }

  async function runImport() {
    if (!rows.length || !module) return;
    setStep(4);
    setLoading(true);
    setProgress(0);
    addLog(`Iniciando importación — Módulo: ${module} — ${rows.length} filas`);

    const chunkSize = 50;
    let processed = 0;
    let errors = 0;

    for (let i = 0; i < rows.length; i += chunkSize) {
      const chunk = rows.slice(i, i + chunkSize);
      try {
        const res = await fetch("/api/import", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ module, rows: chunk, fileName: file?.name ?? "upload" }),
        });
        const data = await res.json();
        if (res.ok) {
          processed += data.data?.processedRows ?? chunk.length;
          errors += data.data?.errorRows ?? 0;
          addLog(`✓ Lote ${Math.floor(i / chunkSize) + 1}: ${chunk.length} filas procesadas`);
        } else {
          errors += chunk.length;
          addLog(`✗ Error en lote ${Math.floor(i / chunkSize) + 1}: ${data.error}`);
        }
      } catch (e) {
        errors += chunk.length;
        addLog(`✗ Error de red: ${e}`);
      }
      setProgress(Math.round(((i + chunk.length) / rows.length) * 100));
    }

    setResult({ status: errors === 0 ? "COMPLETED" : "COMPLETED_WITH_ERRORS", processed, errors });
    setLoading(false);
    addLog(errors === 0
      ? `✓✓ Importación completada: ${processed} registros`
      : `⚠ Importación con ${errors} errores: ${processed - errors} exitosos`);
  }

  function reset() {
    setStep(1); setModule(""); setFile(null); setRows([]); setHeaders([]);
    setResult(null); setLoading(false); setLog([]); setProgress(0);
  }

  return (
    <div className="p-7 space-y-6 animate-fade-up">
      <div className="flex items-start justify-between">
        <div>
          <div className="text-[10px] font-mono tracking-widest uppercase mb-1" style={{ color: "var(--txt3)" }}>
            Carga Masiva · Formato NetSuite / Defontana
          </div>
          <h1 className="font-serif text-3xl" style={{ color: "var(--txt)" }}>
            Importar <span style={{ color: "var(--gold)" }}>Datos</span>
          </h1>
        </div>
      </div>

      {!canWrite && (
        <div className="flex items-start gap-3 px-4 py-3 rounded border text-[12px]"
          style={{ background: "var(--red-dim)", borderColor: "rgba(248,113,113,.2)", color: "var(--red)" }}>
          <span>⚠</span>
          <span>Tu rol no tiene permisos para importar datos. Contacta al administrador.</span>
        </div>
      )}

      {/* Step progress */}
      <div className="flex border-b" style={{ borderColor: "var(--b1)" }}>
        {[
          { n: 1, label: "Módulo" }, { n: 2, label: "Archivo" },
          { n: 3, label: "Vista Previa" }, { n: 4, label: "Importar" },
        ].map(s => (
          <div key={s.n} className="flex-1 text-center pb-3 transition-all"
            style={{ borderBottom: `2px solid ${step === s.n ? "var(--gold)" : step > s.n ? "var(--cyan)" : "transparent"}` }}>
            <div className="w-6 h-6 rounded-full mx-auto mb-1.5 flex items-center justify-center text-[11px] font-mono font-semibold"
              style={{
                background: step === s.n ? "var(--gold-dim)" : step > s.n ? "var(--cyan-dim)" : "var(--bg-3)",
                color: step === s.n ? "var(--gold)" : step > s.n ? "var(--cyan)" : "var(--txt3)",
                border: `1px solid ${step === s.n ? "rgba(232,184,75,.4)" : step > s.n ? "rgba(52,211,153,.3)" : "var(--b1)"}`,
              }}>
              {step > s.n ? "✓" : s.n}
            </div>
            <div className="text-[10px] font-mono"
              style={{ color: step === s.n ? "var(--gold)" : step > s.n ? "var(--cyan)" : "var(--txt3)" }}>
              {s.label}
            </div>
          </div>
        ))}
      </div>

      <Card>
        <CardBody>

          {/* STEP 1: Select module */}
          {step === 1 && (
            <div>
              <p className="text-[12px] mb-4" style={{ color: "var(--txt2)" }}>
                Selecciona el módulo destino. Los datos se importarán usando el formato NetSuite CSV Export.
              </p>
              <div className="grid grid-cols-3 gap-3">
                {MODULES.map(m => (
                  <button key={m.id} onClick={() => setModule(m.id)}
                    className="text-center p-4 rounded border transition-all cursor-pointer"
                    style={{
                      background: module === m.id ? "var(--gold-dim)" : "var(--bg-2)",
                      borderColor: module === m.id ? "var(--gold)" : "var(--b1)",
                      color: "var(--txt)",
                    }}>
                    <div className="text-3xl mb-2">{m.icon}</div>
                    <div className="text-[13px] font-medium mb-1">{m.name}</div>
                    <div className="font-mono text-[9px]" style={{ color: "var(--txt3)" }}>{m.ns}</div>
                  </button>
                ))}
              </div>
              <div className="flex justify-end mt-4">
                <Button variant="primary" disabled={!module || !canWrite} onClick={() => setStep(2)}>
                  Continuar →
                </Button>
              </div>
            </div>
          )}

          {/* STEP 2: Upload file */}
          {step === 2 && (
            <div>
              <div className="flex items-center gap-3 mb-4">
                <Button variant="ghost" size="sm" onClick={() => setStep(1)}>← Atrás</Button>
                <span className="text-[12px]" style={{ color: "var(--txt3)" }}>
                  Módulo: <strong style={{ color: "var(--gold)" }}>{MODULES.find(m => m.id === module)?.name}</strong>
                </span>
              </div>

              <div className="flex gap-2 mb-4 flex-wrap">
                {["NexusERP (.xlsx)","NetSuite CSV Export","Defontana XLS","CSV genérico"].map(f => (
                  <Badge key={f} variant={f.includes("NexusERP") ? "green" : f.includes("NetSuite") ? "blue" : "gray"}>{f}</Badge>
                ))}
              </div>

              <div
                onDragOver={e => { e.preventDefault(); setDragOver(true); }}
                onDragLeave={() => setDragOver(false)}
                onDrop={handleDrop}
                style={{
                  border: `2px dashed ${dragOver ? "var(--gold)" : "var(--b2)"}`,
                  borderRadius: 8, padding: "48px 32px", textAlign: "center",
                  background: dragOver ? "var(--gold-dim)" : "var(--bg-2)",
                  cursor: "pointer", transition: ".2s", position: "relative",
                }}>
                <input type="file" accept=".xlsx,.xls,.csv" onChange={e => e.target.files?.[0] && parseFile(e.target.files[0])}
                  style={{ position: "absolute", inset: 0, opacity: 0, cursor: "pointer", width: "100%", height: "100%" }} />
                <div className="text-4xl mb-3">📂</div>
                <div className="font-medium mb-1">Arrastra tu archivo aquí</div>
                <div className="text-[12px]" style={{ color: "var(--txt3)" }}>o haz clic para seleccionar · .xlsx · .xls · .csv</div>
              </div>
            </div>
          )}

          {/* STEP 3: Preview */}
          {step === 3 && rows.length > 0 && (
            <div>
              <div className="flex items-center gap-3 mb-4">
                <Button variant="ghost" size="sm" onClick={() => setStep(2)}>← Atrás</Button>
                <span className="text-[12px]" style={{ color: "var(--txt3)" }}>
                  <strong style={{ color: "var(--cyan)" }}>{rows.length} filas</strong> detectadas en {file?.name}
                </span>
              </div>

              <div className="flex items-start gap-3 px-4 py-3 rounded border text-[12px] mb-4"
                style={{ background: "var(--cyan-dim)", borderColor: "rgba(52,211,153,.2)", color: "var(--cyan)" }}>
                <span>✓</span>
                <div>
                  Archivo cargado correctamente. <strong>{headers.length} columnas</strong> detectadas.
                  Vista previa de las primeras 5 filas:
                </div>
              </div>

              <div style={{ overflowX: "auto", maxHeight: 280, overflowY: "auto", border: "1px solid var(--b1)", borderRadius: 4 }}>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 11 }}>
                  <thead>
                    <tr style={{ background: "var(--bg-3)", position: "sticky", top: 0 }}>
                      {headers.map(h => (
                        <th key={h} style={{
                          padding: "7px 10px", textAlign: "left", fontFamily: "var(--font-geist-mono)",
                          fontSize: 8, letterSpacing: ".08em", textTransform: "uppercase",
                          color: "var(--txt3)", borderBottom: "1px solid var(--b2)", whiteSpace: "nowrap",
                        }}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.slice(0, 5).map((row, i) => (
                      <tr key={i} style={{ borderBottom: "1px solid var(--b1)" }}>
                        {headers.map(h => (
                          <td key={h} style={{
                            padding: "6px 10px", fontFamily: "var(--font-geist-mono)",
                            fontSize: 10, whiteSpace: "nowrap", color: "var(--txt2)",
                          }}>{String(row[h] ?? "—").slice(0, 40)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="flex justify-end mt-4">
                <Button variant="primary" onClick={runImport} loading={loading}>
                  ⬆ Importar {rows.length} filas
                </Button>
              </div>
            </div>
          )}

          {/* STEP 4: Result */}
          {step === 4 && (
            <div>
              {loading ? (
                <div className="text-center py-8">
                  <div className="text-4xl mb-3">⏳</div>
                  <div className="font-serif text-xl mb-2">Importando...</div>
                  <div className="text-[12px] mb-4" style={{ color: "var(--txt3)" }}>
                    Procesando {rows.length} filas en lotes de 50
                  </div>
                  <div style={{ height: 5, background: "var(--bg-3)", borderRadius: 4, margin: "0 auto", maxWidth: 320 }}>
                    <div style={{
                      height: "100%", width: `${progress}%`,
                      background: "linear-gradient(90deg, var(--gold), var(--cyan))",
                      borderRadius: 4, transition: "width .3s"
                    }} />
                  </div>
                  <div className="font-mono text-[11px] mt-2" style={{ color: "var(--txt3)" }}>{progress}%</div>
                </div>
              ) : result && (
                <div className="text-center py-6">
                  <div className="text-5xl mb-3">{result.errors === 0 ? "✅" : "⚠️"}</div>
                  <div className="font-serif text-2xl mb-2">
                    {result.errors === 0 ? "Importación exitosa" : "Completado con advertencias"}
                  </div>
                  <div className="text-[12px] mb-6" style={{ color: "var(--txt3)" }}>
                    {result.processed} registros procesados · {result.errors} errores
                  </div>
                  <div className="flex justify-center gap-3">
                    <Button variant="primary" onClick={reset}>Nueva importación</Button>
                    <Button variant="ghost" onClick={() => window.location.href = "/dashboard"}>Ver Dashboard</Button>
                  </div>
                </div>
              )}

              {/* Log */}
              {log.length > 0 && (
                <div style={{
                  background: "#060810", border: "1px solid var(--b1)", borderRadius: 4,
                  padding: 14, fontFamily: "var(--font-geist-mono)", fontSize: 11,
                  maxHeight: 180, overflowY: "auto", color: "var(--txt2)", marginTop: 16,
                }}>
                  {log.map((l, i) => (
                    <div key={i} style={{
                      color: l.includes("✓") ? "var(--cyan)" : l.includes("✗") ? "var(--red)" : l.includes("⚠") ? "var(--orange)" : "var(--txt3)",
                    }}>{l}</div>
                  ))}
                </div>
              )}
            </div>
          )}

        </CardBody>
      </Card>

      {/* Recent import jobs */}
      {recentJobs.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle icon={<HistoryIcon />}>Historial de Importaciones</CardTitle>
          </CardHeader>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-[12px]">
              <thead>
                <tr style={{ background: "var(--bg-2)" }}>
                  {["Módulo","Archivo","Estado","Total","OK","Errores","Usuario","Fecha"].map(h => (
                    <th key={h} className="text-left px-4 py-2.5 font-mono text-[9px] tracking-widest uppercase border-b"
                      style={{ color: "var(--txt3)", borderColor: "var(--b2)" }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {recentJobs.map(j => (
                  <tr key={j.id} className="border-b" style={{ borderColor: "var(--b1)" }}>
                    <td className="px-4 py-2.5"><Badge variant="blue">{j.module}</Badge></td>
                    <td className="px-4 py-2.5 font-mono text-[11px]" style={{ color: "var(--txt2)" }}>{j.fileName}</td>
                    <td className="px-4 py-2.5"><Badge variant={JOB_STATUS[j.status] ?? "gray"}>{j.status}</Badge></td>
                    <td className="px-4 py-2.5 text-right font-mono">{j.totalRows}</td>
                    <td className="px-4 py-2.5 text-right font-mono" style={{ color: "var(--cyan)" }}>{j.processedRows}</td>
                    <td className="px-4 py-2.5 text-right font-mono" style={{ color: j.errorRows > 0 ? "var(--red)" : "var(--txt3)" }}>{j.errorRows}</td>
                    <td className="px-4 py-2.5" style={{ color: "var(--txt3)" }}>{j.userName}</td>
                    <td className="px-4 py-2.5 font-mono text-[11px]" style={{ color: "var(--txt3)" }}>{formatDate(j.createdAt)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}

function HistoryIcon() { return <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5"><circle cx="8" cy="8" r="6"/><path d="M8 4v4l3 2"/></svg>; }
