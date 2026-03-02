"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { customersApi } from "@/lib/api";
import { Customer } from "@/types";
import { fmtNum, fmtCLP, fmtDate } from "@/lib/utils";
import { Search, Info } from "lucide-react";

export default function ClientesPage() {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  const { data, isLoading } = useQuery({
    queryKey: ["customers", page, search],
    queryFn: () => customersApi.list({ page, page_size: 50, search }).then(r => r.data),
  });

  const items: Customer[] = data?.items ?? [];

  return (
    <div className="p-7 flex flex-col gap-6">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-[10px] font-mono tracking-[.1em] uppercase text-muted-foreground mb-1">Clientes · NS_Customers_CSV</p>
          <h1 className="font-display text-3xl">Maestro de <span style={{ color: "var(--gold)" }}>Clientes</span></h1>
        </div>
        <div className="flex items-center gap-2 bg-secondary border border-border rounded-md px-3 py-1.5 w-64">
          <Search className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
          <input
            className="bg-transparent outline-none text-sm placeholder:text-muted-foreground w-full"
            placeholder="Buscar cliente, RUT..."
            value={search}
            onChange={e => { setSearch(e.target.value); setPage(1); }}
          />
        </div>
      </div>

      <div className="flex items-start gap-3 p-3 rounded-md border text-sm"
        style={{ background: "var(--blue-dim)", borderColor: "rgba(91,156,246,.2)", color: "var(--blue)" }}>
        <Info className="w-4 h-4 flex-shrink-0 mt-0.5" />
        <div>
          {data?.total ?? 0} clientes importados desde <strong>NS_Customers_CSV</strong>. 
          Todos de subsidiaria Chile · Moneda CLP. Los campos Email y Phone están en blanco en el archivo origen.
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
                  <th>Customer ID</th>
                  <th>Nombre</th>
                  <th>RUT</th>
                  <th>Ciudad</th>
                  <th>País</th>
                  <th>Moneda</th>
                  <th className="text-right">Límite Crédito</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                {items.map(c => (
                  <tr key={c.id}>
                    <td className="font-mono text-[11px]" style={{ color: "var(--blue)" }}>{c.external_id}</td>
                    <td className="font-medium">{c.company_name}</td>
                    <td className="font-mono text-[11px]">{c.tax_id ?? "—"}</td>
                    <td>{c.city ?? "—"}</td>
                    <td><span className="badge badge-gray">🇨🇱 {c.country}</span></td>
                    <td><span className="badge badge-blue">{c.currency}</span></td>
                    <td className="text-right font-mono text-sm">{c.credit_limit ? fmtCLP(c.credit_limit) : "—"}</td>
                    <td><span className={`badge ${c.is_active ? "badge-green" : "badge-gray"}`}>{c.is_active ? "Activo" : "Inactivo"}</span></td>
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
