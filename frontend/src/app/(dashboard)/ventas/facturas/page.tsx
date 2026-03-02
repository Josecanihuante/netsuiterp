"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { invoicesApi } from "@/lib/api";
import { Invoice } from "@/types";
import { fmtNum, fmtCLP, fmtDate } from "@/lib/utils";
import { Search } from "lucide-react";

export default function FacturasPage() {
  const [search, setSearch] = useState("");
  const [period, setPeriod] = useState("");
  const [page, setPage] = useState(1);

  const { data, isLoading } = useQuery({
    queryKey: ["invoices", page, search, period],
    queryFn: () => invoicesApi.list({ page, page_size: 50, search, period }).then(r => r.data),
  });

  const items: Invoice[] = data?.items ?? [];
  const totalSubtotal = items.reduce((s, i) => s + i.subtotal, 0);
  const totalIva = items.reduce((s, i) => s + i.tax_amount, 0);
  const totalTotal = items.reduce((s, i) => s + i.total, 0);

  const periods = ["Jan 2025","Feb 2025","Mar 2025","Apr 2025","May 2025","Jun 2025","Jul 2025","Aug 2025","Sep 2025","Oct 2025","Nov 2025","Dec 2025"];

  return (
    <div className="p-7 flex flex-col gap-6">
      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <p className="text-[10px] font-mono tracking-[.1em] uppercase text-muted-foreground mb-1">Ventas · Facturas_2025 / NS_Invoices_CSV</p>
          <h1 className="font-display text-3xl">Facturas <span style={{ color: "var(--gold)" }}>2025</span></h1>
        </div>
        <div className="flex gap-2 flex-wrap">
          <div className="flex items-center gap-2 bg-secondary border border-border rounded-md px-3 py-1.5">
            <Search className="w-3.5 h-3.5 text-muted-foreground" />
            <input className="bg-transparent outline-none text-sm placeholder:text-muted-foreground w-44" placeholder="Buscar folio..." value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} />
          </div>
          <select value={period} onChange={e => { setPeriod(e.target.value); setPage(1); }} className="bg-secondary border border-border rounded-md px-3 py-1.5 text-sm outline-none">
            <option value="">Todos los períodos</option>
            {periods.map(p => <option key={p} value={p}>{p}</option>)}
          </select>
        </div>
      </div>

      {/* KPI strip */}
      <div className="grid grid-cols-3 gap-4">
        {[
          { label: "Total mostrado", value: fmtNum(data?.total ?? 0), sub: "facturas", color: "var(--blue)" },
          { label: "Subtotal CLP", value: fmtCLP(totalSubtotal), sub: "sin IVA", color: "var(--gold)" },
          { label: "IVA 19%", value: fmtCLP(totalIva), sub: "débito fiscal", color: "var(--orange)" },
        ].map((k, i) => (
          <div key={i} className="kpi-card" style={{ "--accent-color": k.color } as React.CSSProperties}>
            <div className="text-[11px] font-mono uppercase tracking-wider text-muted-foreground mb-2">{k.label}</div>
            <div className="font-display text-2xl mb-1">{k.value}</div>
            <div className="text-[11px] text-muted-foreground">{k.sub}</div>
          </div>
        ))}
      </div>

      <div className="bg-card border border-border rounded-md overflow-hidden">
        <div className="overflow-x-auto max-h-[520px] overflow-y-auto">
          {isLoading ? (
            <div className="text-center py-12 text-muted-foreground">Cargando...</div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Folio</th>
                  <th>Fecha</th>
                  <th>Vencimiento</th>
                  <th>Período</th>
                  <th>Producto</th>
                  <th className="text-right">Qty</th>
                  <th className="text-right">Subtotal</th>
                  <th className="text-right">IVA 19%</th>
                  <th className="text-right">Total CLP</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                {items.map(i => (
                  <tr key={i.id}>
                    <td className="font-mono text-[11px]" style={{ color: "var(--blue)" }}>{i.invoice_number}</td>
                    <td className="font-mono text-[11px]">{fmtDate(i.issue_date)}</td>
                    <td className="font-mono text-[11px] text-muted-foreground">{i.due_date ? fmtDate(i.due_date) : "—"}</td>
                    <td><span className="badge badge-gray">{i.posting_period}</span></td>
                    <td>{i.product ?? "—"}</td>
                    <td className="text-right font-mono text-sm">{i.quantity ?? "—"}</td>
                    <td className="text-right font-mono text-sm">{fmtNum(i.subtotal)}</td>
                    <td className="text-right font-mono text-sm" style={{ color: "var(--orange)" }}>{fmtNum(i.tax_amount)}</td>
                    <td className="text-right font-mono text-sm font-semibold">{fmtNum(i.total)}</td>
                    <td><span className={`badge ${i.status === "posted" ? "badge-green" : "badge-gray"}`}>{i.status}</span></td>
                  </tr>
                ))}
              </tbody>
              {items.length > 0 && (
                <tfoot>
                  <tr className="border-t-2 border-border font-semibold bg-secondary">
                    <td colSpan={6} className="px-4 py-2.5 text-sm">SUBTOTAL MOSTRADO</td>
                    <td className="text-right font-mono px-4 py-2.5">{fmtNum(totalSubtotal)}</td>
                    <td className="text-right font-mono px-4 py-2.5" style={{ color: "var(--orange)" }}>{fmtNum(totalIva)}</td>
                    <td className="text-right font-mono px-4 py-2.5">{fmtNum(totalTotal)}</td>
                    <td />
                  </tr>
                </tfoot>
              )}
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
