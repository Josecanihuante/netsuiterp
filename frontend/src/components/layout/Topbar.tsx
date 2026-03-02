"use client";
import { useSession } from "next-auth/react";
import { Search, Bell, Download } from "lucide-react";
import Link from "next/link";

export function Topbar() {
  const { data: session } = useSession();
  const user = session?.user as any;
  const initials = user?.full_name
    ? user.full_name.split(" ").map((n: string) => n[0]).slice(0, 2).join("")
    : "?";

  return (
    <header
      className="flex-shrink-0 bg-card border-b border-border flex items-center justify-between px-5"
      style={{ height: "var(--topbar-height, 56px)" }}
    >
      {/* Logo */}
      <div className="flex items-center gap-3">
        <Link href="/dashboard" className="flex items-center gap-2.5">
          <div
            className="w-7 h-7 rounded flex items-center justify-center flex-shrink-0"
            style={{ background: "var(--gold)" }}
          >
            <svg viewBox="0 0 16 16" className="w-3.5 h-3.5" fill="#07090f">
              <path d="M8 1L1 4.5v7L8 15l7-3.5v-7L8 1z" />
              <path d="M8 1v14M1 4.5l7 3.5 7-3.5" fill="none" stroke="#07090f" strokeWidth=".7" />
            </svg>
          </div>
          <span className="font-display text-base" style={{ color: "var(--gold)" }}>
            NexusERP
          </span>
        </Link>

        {/* Search */}
        <div className="ml-4 flex items-center gap-2 bg-secondary border border-border rounded-md px-3 py-1.5 w-56">
          <Search className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
          <input
            className="bg-transparent border-none outline-none text-sm text-foreground placeholder:text-muted-foreground w-full"
            placeholder="Buscar..."
          />
        </div>
      </div>

      {/* Right */}
      <div className="flex items-center gap-2">
        <span
          className="text-[10px] font-mono px-2.5 py-1 rounded-full border"
          style={{ background: "var(--cyan-dim)", borderColor: "rgba(52,211,153,.25)", color: "var(--cyan)" }}
        >
          🇨🇱 Chile · CLP · 2025
        </span>

        <Link
          href="/importar"
          className="w-8 h-8 flex items-center justify-center rounded bg-secondary border border-border text-muted-foreground hover:text-foreground transition-colors"
          title="Importar datos"
        >
          <Download className="w-3.5 h-3.5" />
        </Link>

        <button className="w-8 h-8 flex items-center justify-center rounded bg-secondary border border-border text-muted-foreground hover:text-foreground transition-colors">
          <Bell className="w-3.5 h-3.5" />
        </button>

        {/* Avatar */}
        <div
          className="w-8 h-8 rounded-full flex items-center justify-center text-[11px] font-semibold cursor-pointer"
          style={{ background: "linear-gradient(135deg, var(--gold), var(--orange))", color: "#07090f" }}
          title={user?.email}
        >
          {initials}
        </div>
      </div>
    </header>
  );
}
