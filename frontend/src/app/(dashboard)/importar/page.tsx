"use client";
import { useState, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { importApi } from "@/lib/api";
import { ImportJob } from "@/types";
import { Upload, CheckCircle, XCircle, Clock, FileText, AlertTriangle } from "lucide-react";
import { fmtDate } from "@/lib/utils";

const MODULES = [
  { id: "accounts", name: "Plan de Cuentas", icon: "📒", ns: "Account CSV Import", df: "Plan de Cuentas" },
  { id: "journals", name: "Libro Diario", icon: "📔", ns: "Journal Entry Import", df: "Libro Diario" },
  { id: "customers", name: "Clientes", icon: "🏢", ns: "Customer Import", df: "Importar Clientes" },
  { id: "invoices", name: "Facturas", icon: "🧾", ns: "Invoice Import", df: "Importar Facturas" },
  { id: "bsc", name: "KPIs BSC", icon: "📊", ns: "Balance Scorecard", df: "Indicadores BSC" },
  { id: "budget", name: "Presupuesto", icon: "💰", ns: "Budget Import", df: "Presupuesto Contable" },
];

export default function ImportarPage() {
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [step, setStep] = useState(1);
  const [module, setModule] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [sheetName, setSheetName] = useState("");
  const [drag, setDrag] = useState(false);

  const { data: jobs } = useQuery({
    queryKey: ["import-jobs"],
    queryFn: () => importApi.jobs().then(r => r.data as ImportJob[]),
    refetchInterval: 3000,
  });

  const uploadMutation = useMutation({
    mutationFn: () => {
      if (!file || !module) throw new Error("Módulo y archivo requeridos");
      const fd = new FormData();
      fd.append("module", module);
      fd.append("file", file);
      if (sheetName) fd.append("sheet_name", sheetName);
      return importApi.upload(fd).then(r => r.data as ImportJob);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["import-jobs"] });
      qc.invalidateQueries({ queryKey: ["accounts"] });
      qc.invalidateQueries({ queryKey: ["customers"] });
      qc.invalidateQueries({ queryKey: ["invoices"] });
      setStep(4);
    },
  });

  const handleFile = (f: File) => {
    setFile(f);
    setStep(3);
  };

  const StatusIcon = ({ status }: { status: string }) => {
    if (status === "done") return <CheckCircle className="w-4 h-4 text-emerald-400" />;
    if (status === "done_with_errors") return <AlertTriangle className="w-4 h-4" style={{ color: "var(--orange)" }} />;
    if (status === "error") return <XCircle className="w-4 h-4" style={{ color: "var(--red)" }} />;
    return <Clock className="w-4 h-4 text-muted-foreground animate-spin" />;
  };

  return (
    <div className="p-7 flex flex-col gap-6 max-w-4xl">
      <div>
        <p className="text-[10px] font-mono tracking-[.1em] uppercase text-muted-foreground mb-1">Carga Masiva · NetSuite / Defontana</p>
        <h1 className="font-display text-3xl">Importar <span style={{ color: "var(--gold)" }}>Datos</span></h1>
      </div>

      {/* Success alert for previously imported data */}
      <div className="flex items-start gap-3 p-3.5 rounded-md border text-sm"
        style={{ background: "var(--cyan-dim)", borderColor: "rgba(52,211,153,.2)", color: "var(--cyan)" }}>
        <CheckCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
        <div>
          <strong>Importación previa exitosa:</strong> Archivo <code className="font-mono">Simulacion_ERP_BSC_2025_Chile_NetSuite.xlsx</code> procesado.
          Cargados: 10 cuentas · 20 clientes · 240 facturas · 72 asientos · 4 KPIs BSC · 12 meses de presupuesto.
        </div>
      </div>

      {/* Wizard Card */}
      <div className="bg-card border border-border rounded-md overflow-hidden">
        {/* Steps */}
        <div className="flex border-b border-border">
          {["Módulo", "Archivo", "Confirmar", "Resultado"].map((s, i) => {
            const n = i + 1;
            const active = step === n;
            const done = step > n;
            return (
              <div key={n} className={`flex-1 flex flex-col items-center py-3 transition-colors border-b-2 ${active ? "border-[var(--gold)]" : done ? "border-emerald-400" : "border-transparent"}`}>
                <div className={`w-6 h-6 rounded-full flex items-center justify-center font-mono text-[11px] font-bold mb-1 ${
                  active ? "bg-[var(--gold-dim)] text-[var(--gold)] border border-[var(--gold)]/40" :
                  done ? "bg-emerald-400/10 text-emerald-400 border border-emerald-400/30" :
                  "bg-secondary text-muted-foreground border border-border"
                }`}>{done ? "✓" : n}</div>
                <span className={`text-[10px] font-mono ${active ? "text-[var(--gold)]" : done ? "text-emerald-400" : "text-muted-foreground"}`}>{s}</span>
              </div>
            );
          })}
        </div>

        <div className="p-6">
          {/* Step 1: Module selection */}
          {step === 1 && (
            <div>
              <p className="text-sm text-muted-foreground mb-4">Selecciona el módulo al que deseas importar o actualizar datos:</p>
              <div className="grid grid-cols-3 gap-3 mb-5">
                {MODULES.map(m => (
                  <button
                    key={m.id}
                    onClick={() => setModule(m.id)}
                    className={`p-4 rounded-md border text-left transition-all ${module === m.id ? "border-[var(--gold)] bg-[var(--gold-dim)]" : "border-border bg-secondary hover:border-border/80 hover:bg-muted"}`}
                  >
                    <div className="text-2xl mb-2">{m.icon}</div>
                    <div className="text-sm font-semibold mb-1">{m.name}</div>
                    <div className="text-[10px] font-mono text-muted-foreground">NS: {m.ns}</div>
                  </button>
                ))}
              </div>
              <div className="flex justify-end">
                <button disabled={!module} onClick={() => setStep(2)} className="px-5 py-2 rounded-md text-sm font-semibold disabled:opacity-40 transition-opacity" style={{ background: "var(--gold)", color: "#07090f" }}>
                  Continuar →
                </button>
              </div>
            </div>
          )}

          {/* Step 2: File upload */}
          {step === 2 && (
            <div>
              <div className="flex items-center gap-3 mb-4">
                <button onClick={() => setStep(1)} className="text-sm text-muted-foreground hover:text-foreground">← Atrás</button>
                <span className="text-sm text-muted-foreground">Módulo: <strong style={{ color: "var(--gold)" }}>{MODULES.find(m => m.id === module)?.name}</strong></span>
              </div>

              <div className="flex gap-2 mb-4 flex-wrap">
                {["NexusERP (.xlsx)", "NetSuite CSV", "Defontana XLS", "CSV genérico"].map((fmt, i) => (
                  <span key={fmt} className={`badge ${i < 2 ? "badge-green" : "badge-gray"}`}>{fmt}</span>
                ))}
              </div>

              <div
                className={`border-2 border-dashed rounded-lg p-10 text-center cursor-pointer transition-all ${drag ? "border-[var(--gold)] bg-[var(--gold-dim)]" : "border-border hover:border-muted-foreground bg-secondary"}`}
                onDragOver={e => { e.preventDefault(); setDrag(true); }}
                onDragLeave={() => setDrag(false)}
                onDrop={e => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f) handleFile(f); }}
                onClick={() => fileRef.current?.click()}
              >
                <Upload className="w-8 h-8 mx-auto mb-3 text-muted-foreground" />
                <div className="font-medium mb-1">Arrastra tu archivo aquí</div>
                <div className="text-sm text-muted-foreground">o haz clic para seleccionar · .xlsx · .xls · .csv</div>
                <input ref={fileRef} type="file" accept=".xlsx,.xls,.csv" className="hidden" onChange={e => { const f = e.target.files?.[0]; if (f) handleFile(f); }} />
              </div>
            </div>
          )}

          {/* Step 3: Confirm */}
          {step === 3 && file && (
            <div>
              <div className="flex items-center gap-3 mb-5">
                <button onClick={() => setStep(2)} className="text-sm text-muted-foreground hover:text-foreground">← Atrás</button>
                <span className="text-sm text-muted-foreground">Confirmar importación</span>
              </div>
              <div className="flex items-center gap-3 p-4 bg-secondary border border-border rounded-md mb-4">
                <FileText className="w-8 h-8 text-muted-foreground flex-shrink-0" />
                <div className="flex-1">
                  <div className="font-medium text-sm">{file.name}</div>
                  <div className="text-[11px] text-muted-foreground font-mono">{(file.size / 1024).toFixed(1)} KB · {MODULES.find(m => m.id === module)?.name}</div>
                </div>
              </div>

              <div className="mb-4">
                <label className="block text-[9px] font-mono tracking-widest uppercase text-muted-foreground mb-1.5">Hoja (opcional, para .xlsx con múltiples hojas)</label>
                <input
                  className="w-full bg-secondary border border-border rounded px-3 py-2 text-sm outline-none focus:border-[var(--gold)]"
                  placeholder="Ej: NS_Customers_CSV"
                  value={sheetName}
                  onChange={e => setSheetName(e.target.value)}
                />
              </div>

              {uploadMutation.isError && (
                <div className="flex items-center gap-2 p-3 rounded-md border text-sm mb-4" style={{ background: "var(--red-dim)", borderColor: "rgba(248,113,113,.2)", color: "var(--red)" }}>
                  <XCircle className="w-4 h-4 flex-shrink-0" />
                  {uploadMutation.error?.message}
                </div>
              )}

              <div className="flex justify-end">
                <button
                  onClick={() => uploadMutation.mutate()}
                  disabled={uploadMutation.isPending}
                  className="px-5 py-2 rounded-md text-sm font-semibold disabled:opacity-40"
                  style={{ background: "var(--gold)", color: "#07090f" }}
                >
                  {uploadMutation.isPending ? "Importando..." : "⬆ Importar ahora"}
                </button>
              </div>
            </div>
          )}

          {/* Step 4: Result */}
          {step === 4 && uploadMutation.data && (
            <div className="text-center py-4">
              <div className="text-5xl mb-3">
                {uploadMutation.data.status === "done" ? "✅" : uploadMutation.data.status === "done_with_errors" ? "⚠️" : "❌"}
              </div>
              <div className="font-display text-2xl mb-2">
                {uploadMutation.data.processed_rows} registros importados
              </div>
              <div className="text-sm text-muted-foreground mb-5">
                {uploadMutation.data.error_rows > 0 && <span style={{ color: "var(--orange)" }}>{uploadMutation.data.error_rows} con errores · </span>}
                {MODULES.find(m => m.id === uploadMutation.data.module)?.name}
              </div>
              {uploadMutation.data.errors?.slice(0, 5).map((e, i) => (
                <div key={i} className="text-left text-[11px] font-mono p-2 bg-secondary border-l-2 border-destructive rounded mb-1">
                  Fila {e.row}: {e.error}
                </div>
              ))}
              <div className="flex gap-2 justify-center mt-5">
                <button onClick={() => { setStep(1); setModule(""); setFile(null); setSheetName(""); uploadMutation.reset(); }} className="px-4 py-2 text-sm bg-secondary border border-border rounded-md">Nueva importación</button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Job History */}
      {jobs && jobs.length > 0 && (
        <div className="bg-card border border-border rounded-md overflow-hidden">
          <div className="px-5 py-3.5 border-b border-border">
            <h3 className="text-sm font-medium text-muted-foreground">Historial de importaciones</h3>
          </div>
          <table className="data-table">
            <thead>
              <tr>
                <th>Módulo</th>
                <th>Archivo</th>
                <th className="text-right">Procesados</th>
                <th className="text-right">Errores</th>
                <th>Estado</th>
                <th>Fecha</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map(j => (
                <tr key={j.id}>
                  <td className="font-mono text-[11px]">{MODULES.find(m => m.id === j.module)?.name ?? j.module}</td>
                  <td className="text-sm text-muted-foreground">{j.filename}</td>
                  <td className="text-right font-mono text-sm">{j.processed_rows} / {j.total_rows}</td>
                  <td className="text-right font-mono text-sm" style={{ color: j.error_rows > 0 ? "var(--orange)" : undefined }}>{j.error_rows}</td>
                  <td><div className="flex items-center gap-1.5"><StatusIcon status={j.status} /><span className="text-[11px] font-mono">{j.status}</span></div></td>
                  <td className="font-mono text-[11px] text-muted-foreground">{fmtDate(j.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
