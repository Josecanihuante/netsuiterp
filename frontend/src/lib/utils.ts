import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Format CLP in compact notation */
export function fmtCLP(value: number | string): string {
  const n = typeof value === "string" ? parseFloat(value) : value;
  if (Math.abs(n) >= 1e9) return `$${(n / 1e9).toFixed(2)}B`;
  if (Math.abs(n) >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
  return `$${Math.round(n).toLocaleString("es-CL")}`;
}

/** Full number with thousand separators */
export function fmtNum(value: number | string): string {
  const n = typeof value === "string" ? parseFloat(value) : value;
  return Math.round(n).toLocaleString("es-CL");
}

/** Format date string to DD/MM/YYYY */
export function fmtDate(dateStr: string): string {
  if (!dateStr) return "—";
  const d = new Date(dateStr + "T00:00:00");
  return d.toLocaleDateString("es-CL", { day: "2-digit", month: "2-digit", year: "numeric" });
}

/** Traffic light color */
export function tlColor(tl: "G" | "Y" | "R" | string | null): string {
  if (tl === "G") return "var(--cyan)";
  if (tl === "R") return "var(--red)";
  return "var(--orange)";
}

/** Percentage delta badge class */
export function deltaCls(value: number): string {
  return value >= 0 ? "delta-up" : "delta-down";
}

export function deltaSymbol(value: number): string {
  return value >= 0 ? "▲" : "▼";
}
