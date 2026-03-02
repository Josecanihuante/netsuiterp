"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard, TrendingUp, BookOpen, FileText,
  Users, Receipt, BarChart3, PiggyBank, Upload, Settings, LogOut,
} from "lucide-react";
import { signOut } from "next-auth/react";
import { cn } from "@/lib/utils";

const navItems = [
  { section: "DASHBOARDS" },
  { href: "/dashboard", label: "BSC Dashboard", icon: LayoutDashboard },
  { href: "/financiero", label: "Financiero", icon: TrendingUp },
  { section: "CONTABILIDAD" },
  { href: "/contabilidad/cuentas", label: "Plan de Cuentas", icon: BookOpen },
  { href: "/contabilidad/asientos", label: "Libro Diario", icon: FileText },
  { href: "/contabilidad/presupuesto", label: "Presupuesto vs Real", icon: PiggyBank },
  { section: "CLIENTES & VENTAS" },
  { href: "/ventas/clientes", label: "Clientes", icon: Users },
  { href: "/ventas/facturas", label: "Facturas", icon: Receipt },
  { section: "BSC" },
  { href: "/bsc", label: "Indicadores BSC", icon: BarChart3 },
  { section: "HERRAMIENTAS" },
  { href: "/importar", label: "Importar Datos", icon: Upload },
  { href: "/configuracion", label: "Configuración", icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside
      className="w-[var(--sidebar-width)] flex-shrink-0 bg-card border-r border-border
                 flex flex-col overflow-y-auto"
      style={{ "--sidebar-width": "220px" } as React.CSSProperties}
    >
      <nav className="flex-1 py-3">
        {navItems.map((item, i) => {
          if ("section" in item) {
            return (
              <div
                key={i}
                className="px-4 pt-3 pb-1 text-[9px] font-mono tracking-[0.12em] uppercase text-muted-foreground"
              >
                {item.section}
              </div>
            );
          }
          const Icon = item.icon!;
          const active = pathname === item.href || (item.href !== "/dashboard" && pathname.startsWith(item.href));
          return (
            <Link key={item.href} href={item.href} className={cn("nav-item", active && "active")}>
              <Icon className="w-4 h-4 flex-shrink-0 opacity-80" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-border p-2">
        <button
          onClick={() => signOut({ callbackUrl: "/login" })}
          className="nav-item w-full text-destructive hover:text-destructive"
        >
          <LogOut className="w-4 h-4" />
          Cerrar sesión
        </button>
      </div>
    </aside>
  );
}
