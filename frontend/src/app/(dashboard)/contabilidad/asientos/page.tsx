"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { journalsApi } from "@/lib/api";
import { JournalEntry } from "@/types";
import { fmtNum, fmtDate } from "@/lib/utils";
import { Search } from "lucide-react";

export default function AsientosPage() {
  const [search, setSearch] = useState("");
  const [period, setPeriod] = useState("");
  const [page, setPage] = useState(1);

  const { data, isLoading } = useQuery({
    queryKey: ["journals", page, search, period],
    queryFn: () => journalsApi.list({ page, page_size: 50, search, period }).then(r => r.data),
  });

  const items: JournalEntry[] = data?.items ?? [];
  const periods = ["Jan 2025","Feb 2025","Mar 2025","Apr 2025","May 2025","Jun 2025","Jul 2025","Aug 2025","Sep 2025","Oct 2025","Nov 2025","Dec 2025"];

  return (
    <div className="p-7 flex flex-col gap-6">
      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <p className="text-[10px] font-mono tracking-[.1em] uppercase text-muted-foreground mb-1">Contabilidad · NS_JournalEntries_CSV</p>
          <h1 className="font-display text-3xl">Libro <span style={{ color: "var(--gold)" }}>Diario</span></h1>
        </div>
        <div className="flex gap-2">
          <div className="flex items-center gap-2 bg-secondary border border-border rounded-md px-3 py-1.5">
            <Search className="w-3.5 h-3.5 text-muted-foreground" />
            <input className="bg-transparent outline-none text-sm placeholder:text-muted-foreground w-44" placeholder="Buscar asiento..." value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} />
          </div>
          <select value={period} onChange={e => { setPeriod(e.target.value); setPage(1); }} className="bg-secondary border border-border rounded-md px-3 py-1.5 text-sm outline-none">
            <option value="">Todos los períodos</option>
            {periods.map(p => <option key={p} value={p}>{p}</option>)}
          </select>
        </div>
      </div>

      <div className="bg-card border border-border rounded-md overflow-hidden">
        <div className="overflow-x-auto max-h-[600px] overflow-y-auto">
          {isLoading ? (
            <div className="text-center py-12 text-muted-foreground">Cargando...</div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Journal ID</th>
                  <th>Fecha</th>
                  <th>Período</th>
                  <th>Módulo</th>
                  <th>Glosa</th>
                  <th>Líneas</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                {items.map(j => (
                  <tr key={j.id}>
                    <td className="font-mono text-[11px]" style={{ color: "var(--blue)" }}>{j.external_id ?? j.id.slice(0, 8)}</td>
                    <td className="font-mono text-[11px]">{fmtDate(j.entry_date)}</td>
                    <td><span className="badge badge-gray">{j.posting_period}</span></td>
                    <td><span className="badge badge-blue">{j.source_module}</span></td>
                    <td className="text-sm">{j.memo}</td>
                    <td className="text-right font-mono text-sm">{j.lines.length}</td>
                    <td><span className={`badge ${j.status === "posted" ? "badge-green" : "badge-gray"}`}>{j.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        {data && data.pages > 1 && (
          <div className="flex items-center justify-between px-5 py-3 border-t border-border">
            <span className="text-[11px] font-mono text-muted-foreground">Página {page} de {data.pages} · {data.total} total</span>
            <div className="flex gap-2">
              <button disabled={page === 1} onClick={() => setPage(p => p - 1)} className="px-3 py-1 text-xs bg-secondary border border-border rounded disabled:opacity-40">← Anterior</button>
              <button disabled={page === data.pages} onClick={() => setPage(p => p + 1)} className="px-3 py-1 text-xs bg-secondary border border-border rounded disabled:opacity-40">Siguiente →</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
