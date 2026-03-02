"use client";
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { accountsApi } from "@/lib/api";
import { Account } from "@/types";
import { fmtDate } from "@/lib/utils";
import { Search, Plus, AlertTriangle } from "lucide-react";
import { useForm } from "react-hook-form";

const TYPE_BADGE: Record<string, string> = {
  Bank: "badge-blue",
  AccountsReceivable: "badge-green",
  OtherCurrentAsset: "badge-gray",
  AccountsPayable: "badge-yellow",
  Equity: "badge-blue",
  Income: "badge-green",
  Expense: "badge-red",
  CostOfGoodsSold: "badge-red",
};

export default function CuentasPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [showAdd, setShowAdd] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["accounts", page, search],
    queryFn: () => accountsApi.list({ page, page_size: 50, search }).then(r => r.data),
  });

  const { register, handleSubmit, reset, formState: { errors, isSubmitting } } = useForm<{
    number: string; name: string; account_type: string;
  }>();

  const createMutation = useMutation({
    mutationFn: (data: unknown) => accountsApi.create(data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["accounts"] }); setShowAdd(false); reset(); },
  });

  const items: Account[] = data?.items ?? [];

  return (
    <div className="p-7 flex flex-col gap-6">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-[10px] font-mono tracking-[.1em] uppercase text-muted-foreground mb-1">Contabilidad · NS_Accounts_CSV</p>
          <h1 className="font-display text-3xl">Plan de <span style={{ color: "var(--gold)" }}>Cuentas</span></h1>
        </div>
        <div className="flex gap-2">
          <div className="flex items-center gap-2 bg-secondary border border-border rounded-md px-3 py-1.5 w-56">
            <Search className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
            <input
              className="bg-transparent outline-none text-sm placeholder:text-muted-foreground w-full"
              placeholder="Buscar cuenta..."
              value={search}
              onChange={e => { setSearch(e.target.value); setPage(1); }}
            />
          </div>
          <button
            onClick={() => setShowAdd(true)}
            className="flex items-center gap-2 px-3 py-1.5 rounded-md text-sm font-semibold"
            style={{ background: "var(--gold)", color: "#07090f" }}
          >
            <Plus className="w-4 h-4" />
            Nueva Cuenta
          </button>
        </div>
      </div>

      {/* Warning */}
      <div className="flex items-start gap-3 p-3 rounded-md border text-sm"
        style={{ background: "var(--orange-dim, rgba(251,146,60,.1))", borderColor: "rgba(251,146,60,.2)", color: "var(--orange)" }}>
        <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5" />
        <div>
          <strong>Tipo de cuenta corregido automáticamente:</strong> Las cuentas 1201 y 1301 del archivo original están marcadas como <code>Bank</code>.
          Se corrigieron a <code>AccountsReceivable</code> y <code>OtherCurrentAsset</code> para cumplir con el schema de NetSuite.
        </div>
      </div>

      <div className="bg-card border border-border rounded-md overflow-hidden">
        <div className="px-5 py-3 border-b border-border flex items-center justify-between">
          <span className="text-sm font-medium text-muted-foreground">{data?.total ?? 0} cuentas</span>
          <span className="text-[10px] font-mono text-muted-foreground">Subsidiaria: Chile · CLP</span>
        </div>
        <div className="overflow-x-auto max-h-[560px] overflow-y-auto">
          {isLoading ? (
            <div className="flex items-center justify-center py-16 text-muted-foreground text-sm">Cargando...</div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>External ID</th>
                  <th>Número</th>
                  <th>Nombre</th>
                  <th>Tipo NetSuite</th>
                  <th>Moneda</th>
                  <th>Estado</th>
                  <th>Creado</th>
                </tr>
              </thead>
              <tbody>
                {items.map(a => (
                  <tr key={a.id}>
                    <td className="font-mono text-[11px]" style={{ color: "var(--blue)" }}>{a.external_id ?? "—"}</td>
                    <td className="font-mono font-semibold">{a.number}</td>
                    <td>{a.name}</td>
                    <td><span className={`badge ${TYPE_BADGE[a.account_type] ?? "badge-gray"}`}>{a.account_type}</span></td>
                    <td className="font-mono text-[11px]">{a.currency}</td>
                    <td>
                      <span className={`badge ${a.is_active ? "badge-green" : "badge-gray"}`}>
                        {a.is_active ? "Activo" : "Inactivo"}
                      </span>
                    </td>
                    <td className="text-muted-foreground text-[11px] font-mono">{fmtDate(a.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* Add Account Modal */}
      {showAdd && (
        <div className="fixed inset-0 bg-black/70 backdrop-blur-sm z-50 flex items-center justify-center p-4" onClick={() => setShowAdd(false)}>
          <div className="bg-card border border-border rounded-lg w-full max-w-sm p-6" onClick={e => e.stopPropagation()}>
            <h2 className="font-display text-xl mb-5">Nueva Cuenta Contable</h2>
            <form onSubmit={handleSubmit(d => createMutation.mutate(d))} className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-[9px] font-mono tracking-widest uppercase text-muted-foreground mb-1.5">Número</label>
                  <input {...register("number", { required: true })} className="w-full bg-secondary border border-border rounded px-3 py-2 text-sm outline-none focus:border-[var(--gold)]" placeholder="1110" />
                </div>
                <div>
                  <label className="block text-[9px] font-mono tracking-widest uppercase text-muted-foreground mb-1.5">Tipo</label>
                  <select {...register("account_type", { required: true })} className="w-full bg-secondary border border-border rounded px-3 py-2 text-sm outline-none focus:border-[var(--gold)]">
                    {["Bank","AccountsReceivable","OtherCurrentAsset","FixedAsset","AccountsPayable","OtherCurrentLiability","Equity","Income","Expense","CostOfGoodsSold"].map(t => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-[9px] font-mono tracking-widest uppercase text-muted-foreground mb-1.5">Nombre</label>
                <input {...register("name", { required: true })} className="w-full bg-secondary border border-border rounded px-3 py-2 text-sm outline-none focus:border-[var(--gold)]" placeholder="Caja Chica" />
              </div>
              <div className="flex gap-2 justify-end mt-2">
                <button type="button" onClick={() => setShowAdd(false)} className="px-4 py-2 text-sm bg-secondary border border-border rounded-md">Cancelar</button>
                <button type="submit" disabled={isSubmitting || createMutation.isPending} className="px-4 py-2 text-sm rounded-md font-semibold" style={{ background: "var(--gold)", color: "#07090f" }}>
                  {createMutation.isPending ? "Guardando..." : "Agregar"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
