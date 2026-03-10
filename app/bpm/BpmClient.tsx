"use client";
/**
 * BpmClient.tsx — BPM Module Main Dashboard
 * NexusERP · Developer Frontend · 2026-03-09
 *
 * Tabs:
 *  1. 📋 Inbox         — My pending tasks with urgency / due date
 *  2. 🔄 Instancias    — Running + completed process instances
 *  3. 📐 Definiciones  — Process catalog, start new process
 *  4. 📊 Analytics     — Duration, bottlenecks, SLA compliance
 */

import { useState, useCallback, useMemo } from "react";
import {
    useBpmStats, useTasks, useInstances, useDefinitions,
    useAnalytics, useOverdueTasks, useStartInstance, useCompleteTask,
    useCancelInstance,
} from "@/hooks/useBpm";
import type { ProcessTask, ProcessInstance, ProcessDefinition } from "@/lib/bpmApi";

// ── Design helpers ──────────────────────────────────────────────────────────

const STATUS_COLOR: Record<string, string> = {
    running: "var(--blue)",
    completed: "var(--cyan)",
    cancelled: "var(--txt3)",
    error: "var(--red)",
    pending: "var(--orange)",
    active: "var(--blue)",
};

const STATUS_LABEL: Record<string, string> = {
    running: "En curso",
    completed: "Completado",
    cancelled: "Cancelado",
    error: "Error",
    pending: "Pendiente",
    active: "Activo",
};

const URGENCY_COLOR: Record<string, string> = {
    G: "var(--cyan)", Y: "var(--orange)", R: "var(--red)", "N/A": "var(--txt3)",
};

const P_FLOW_ICON: Record<string, string> = {
    purchase_approval: "🛒",
    customer_onboarding: "🤝",
    expense_approval: "💳",
};

function fmtDate(iso?: string | null): string {
    if (!iso) return "—";
    return new Date(iso).toLocaleDateString("es-CL", {
        day: "2-digit", month: "short", year: "numeric",
    });
}

function fmtDateTime(iso?: string | null): string {
    if (!iso) return "—";
    return new Date(iso).toLocaleString("es-CL", {
        day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
    });
}

function relativeTime(iso: string): string {
    const diff = Date.now() - new Date(iso).getTime();
    const h = Math.floor(diff / 3_600_000);
    if (h < 1) return "hace menos de 1h";
    if (h < 24) return `hace ${h}h`;
    return `hace ${Math.floor(h / 24)}d`;
}

function isDue(iso?: string | null): boolean {
    if (!iso) return false;
    return new Date(iso) < new Date();
}

// ── Reusable UI primitives ──────────────────────────────────────────────────

function StatusBadge({ status }: { status: string }) {
    const color = STATUS_COLOR[status] ?? "var(--txt3)";
    return (
        <span
            className="inline-flex items-center gap-1.5 font-mono text-[9px] font-bold uppercase tracking-widest px-2 py-0.5 rounded-full"
            style={{ background: `${color}18`, color, border: `1px solid ${color}40` }}
        >
            <span className="w-1.5 h-1.5 rounded-full" style={{ background: color }} />
            {STATUS_LABEL[status] ?? status}
        </span>
    );
}

function SkeletonRows({ rows = 4 }: { rows?: number }) {
    return (
        <div className="space-y-2" aria-label="Cargando…" role="status">
            {Array.from({ length: rows }).map((_, i) => (
                <div key={i} className="rounded-xl h-14" style={{
                    background: "var(--bg-2)",
                    animation: "pulse 1.5s ease-in-out infinite",
                    animationDelay: `${i * 0.1}s`,
                }} />
            ))}
            <style>{`@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}`}</style>
        </div>
    );
}

function EmptyState({ icon, text, cta }: { icon: string; text: string; cta?: React.ReactNode }) {
    return (
        <div className="flex flex-col items-center justify-center py-16 gap-3" role="status">
            <div className="text-5xl opacity-25">{icon}</div>
            <p className="text-[12px]" style={{ color: "var(--txt3)" }}>{text}</p>
            {cta}
        </div>
    );
}

function Section({ title, count, children }: { title: string; count?: number; children: React.ReactNode }) {
    return (
        <div className="space-y-3">
            <div className="flex items-center gap-2">
                <h2 className="font-serif text-[16px]" style={{ color: "var(--txt)" }}>{title}</h2>
                {count != null && (
                    <span className="font-mono text-[10px] px-2 py-0.5 rounded-full"
                        style={{ background: "var(--bg-3)", color: "var(--txt3)" }}>
                        {count}
                    </span>
                )}
            </div>
            {children}
        </div>
    );
}

// ── Tab: Inbox ──────────────────────────────────────────────────────────────

function TaskRow({ task, onComplete }: {
    task: ProcessTask;
    onComplete: (task: ProcessTask) => void;
}) {
    const due = isDue(task.due_date);
    const urgency = task.urgency;
    const uc = URGENCY_COLOR[urgency];

    return (
        <div
            className="group flex items-start gap-3 px-4 py-3.5 rounded-xl transition-colors"
            style={{
                background: "var(--bg-1)",
                border: `1px solid var(--b1)`,
                borderLeft: `3px solid ${uc}`,
            }}
            role="listitem"
        >
            <div
                className="w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5 font-mono text-sm"
                style={{ background: `${uc}18`, color: uc }}
            >
                {urgency === "R" ? "🔴" : urgency === "Y" ? "🟡" : "🟢"}
            </div>

            <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-semibold text-[13px]" style={{ color: "var(--txt)" }}>
                        {task.task_name}
                    </span>
                    <StatusBadge status={task.status} />
                    {due && (
                        <span className="font-mono text-[9px] font-bold uppercase px-1.5 py-0.5 rounded"
                            style={{ background: "var(--red-dim)", color: "var(--red)" }}>
                            VENCIDO
                        </span>
                    )}
                </div>
                <div className="flex items-center gap-3 mt-1 flex-wrap">
                    <span className="font-mono text-[10px]" style={{ color: "var(--txt3)" }}>
                        {task.task_key}
                    </span>
                    {task.due_date && (
                        <span className="font-mono text-[10px]" style={{ color: due ? "var(--red)" : "var(--txt3)" }}>
                            Vence: {fmtDateTime(task.due_date)}
                        </span>
                    )}
                    <span className="font-mono text-[10px]" style={{ color: "var(--txt3)" }}>
                        {relativeTime(task.created_at)}
                    </span>
                </div>
            </div>

            <button
                onClick={() => onComplete(task)}
                aria-label={`Completar tarea: ${task.task_name}`}
                className="flex-shrink-0 px-3 py-1.5 rounded-lg font-mono text-[10px] font-bold uppercase tracking-widest transition-all"
                style={{
                    background: "var(--blue-dim)",
                    color: "var(--blue)",
                    border: "1px solid var(--blue)30",
                }}
            >
                Completar →
            </button>
        </div>
    );
}

function InboxTab({ onCompleteTask }: { onCompleteTask: (t: ProcessTask) => void }) {
    const [myTasks, setMyTasks] = useState(true);
    const { data, isLoading } = useTasks({ my_tasks: myTasks, status: "active" });
    const { data: overdueData } = useOverdueTasks();

    const tasks = data?.items ?? [];
    const total = data?.total ?? 0;
    const overdue = overdueData?.items ?? [];

    return (
        <div className="space-y-6">
            {/* Filters */}
            <div className="flex items-center gap-3">
                {(["Mis tareas", "Todas las activas"] as const).map((label, i) => (
                    <button
                        key={i}
                        onClick={() => setMyTasks(i === 0)}
                        aria-pressed={myTasks === (i === 0)}
                        className="px-3 py-1.5 rounded-lg font-mono text-[10px] font-semibold uppercase tracking-widest transition-all"
                        style={{
                            background: (myTasks === (i === 0)) ? "var(--bg-4)" : "var(--bg-2)",
                            color: (myTasks === (i === 0)) ? "var(--txt)" : "var(--txt3)",
                            border: "1px solid var(--b1)",
                        }}
                    >
                        {label}
                    </button>
                ))}
                <span className="font-mono text-[10px] ml-auto" style={{ color: "var(--txt3)" }}>
                    {total} tareas
                </span>
            </div>

            {/* Overdue alert */}
            {overdue.length > 0 && (
                <div
                    className="flex items-start gap-3 px-4 py-3 rounded-xl"
                    style={{ background: "var(--red-dim)", border: "1px solid var(--red)30" }}
                    role="alert"
                >
                    <span className="text-xl">⚠️</span>
                    <div>
                        <div className="font-semibold text-[12px]" style={{ color: "var(--red)" }}>
                            {overdue.length} tarea(s) con SLA vencido
                        </div>
                        <div className="font-mono text-[10px] mt-0.5" style={{ color: "var(--txt3)" }}>
                            {overdue.slice(0, 2).map(t => t.task_name).join(", ")}
                            {overdue.length > 2 && ` +${overdue.length - 2} más`}
                        </div>
                    </div>
                </div>
            )}

            {/* Task list */}
            {isLoading ? <SkeletonRows /> : tasks.length === 0 ? (
                <EmptyState icon="✅" text="Sin tareas pendientes. ¡Al día!" />
            ) : (
                <div className="space-y-2" role="list" aria-label="Bandeja de tareas">
                    {tasks.map(t => (
                        <TaskRow key={t.id} task={t} onComplete={onCompleteTask} />
                    ))}
                </div>
            )}
        </div>
    );
}

// ── Tab: Instances ──────────────────────────────────────────────────────────

function InstanceRow({ inst }: { inst: ProcessInstance }) {
    const dur = inst.completed_at
        ? Math.round((new Date(inst.completed_at).getTime() - new Date(inst.started_at).getTime()) / 3_600_000)
        : null;

    return (
        <div
            className="flex items-center gap-4 px-4 py-3 rounded-xl"
            style={{ background: "var(--bg-1)", border: "1px solid var(--b1)" }}
        >
            <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono text-[10px]" style={{ color: "var(--txt3)" }}>
                        #{inst.id.slice(0, 8)}
                    </span>
                    {inst.business_key && (
                        <span className="font-mono text-[10px] px-1.5 py-0.5 rounded"
                            style={{ background: "var(--bg-3)", color: "var(--txt2)" }}>
                            {inst.business_key}
                        </span>
                    )}
                    <StatusBadge status={inst.status} />
                </div>
                <div className="flex items-center gap-4 mt-1">
                    <span className="font-mono text-[10px]" style={{ color: "var(--txt3)" }}>
                        Iniciado: {fmtDateTime(inst.started_at)}
                    </span>
                    {dur != null && (
                        <span className="font-mono text-[10px]" style={{ color: "var(--txt3)" }}>
                            Duración: {dur}h
                        </span>
                    )}
                    {inst.status === "running" && (
                        <span className="font-mono text-[10px]" style={{ color: "var(--blue)" }}>
                            {relativeTime(inst.started_at)}
                        </span>
                    )}
                </div>
            </div>
        </div>
    );
}

function InstancesTab({ onStart }: { onStart: () => void }) {
    const [statusFilter, setStatusFilter] = useState<string>("running");
    const { data, isLoading } = useInstances({ status: statusFilter, limit: 30 });
    const instances = data?.items ?? [];

    return (
        <div className="space-y-4">
            {/* Filters */}
            <div className="flex items-center gap-2 flex-wrap">
                {["running", "completed", "cancelled", "error"].map(s => (
                    <button
                        key={s}
                        onClick={() => setStatusFilter(s)}
                        aria-pressed={statusFilter === s}
                        className="px-3 py-1 rounded-full font-mono text-[10px] font-semibold uppercase tracking-widest transition-all"
                        style={{
                            background: statusFilter === s ? `${STATUS_COLOR[s]}20` : "var(--bg-2)",
                            color: statusFilter === s ? STATUS_COLOR[s] : "var(--txt3)",
                            border: `1px solid ${statusFilter === s ? STATUS_COLOR[s] + "50" : "var(--b1)"}`,
                        }}
                    >
                        {STATUS_LABEL[s]}
                    </button>
                ))}
                <button
                    onClick={onStart}
                    className="ml-auto px-3 py-1.5 rounded-lg font-mono text-[10px] font-bold uppercase tracking-widest transition-all"
                    style={{ background: "var(--gold-dim)", color: "var(--gold)", border: "1px solid var(--gold)40" }}
                >
                    ＋ Iniciar proceso
                </button>
            </div>

            {isLoading ? <SkeletonRows /> : instances.length === 0 ? (
                <EmptyState icon="🔄" text={`Sin instancias ${STATUS_LABEL[statusFilter]?.toLowerCase() ?? statusFilter}`} />
            ) : (
                <div className="space-y-2">
                    {instances.map(i => <InstanceRow key={i.id} inst={i} />)}
                </div>
            )}
        </div>
    );
}

// ── Tab: Definitions ────────────────────────────────────────────────────────

function DefinitionCard({ def, onStart }: { def: ProcessDefinition; onStart: (def: ProcessDefinition) => void }) {
    const icon = P_FLOW_ICON[def.key] ?? "⚙️";
    return (
        <div
            className="flex items-start gap-4 px-4 py-4 rounded-xl"
            style={{ background: "var(--bg-1)", border: "1px solid var(--b1)" }}
        >
            <div
                className="w-10 h-10 rounded-xl flex items-center justify-center text-xl flex-shrink-0"
                style={{ background: "var(--bg-3)" }}
            >
                {icon}
            </div>
            <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-semibold text-[13px]" style={{ color: "var(--txt)" }}>{def.name}</span>
                    <span className="font-mono text-[9px] px-1.5 py-0.5 rounded"
                        style={{ background: "var(--bg-3)", color: "var(--txt3)" }}>
                        v{def.version}
                    </span>
                    {def.has_builtin_flow && (
                        <span className="font-mono text-[9px] font-bold px-1.5 py-0.5 rounded"
                            style={{ background: "var(--gold-dim)", color: "var(--gold)" }}>
                            Built-in
                        </span>
                    )}
                    {!def.is_active && (
                        <span className="font-mono text-[9px] px-1.5 py-0.5 rounded"
                            style={{ background: "var(--red-dim)", color: "var(--red)" }}>
                            Inactivo
                        </span>
                    )}
                </div>
                <div className="font-mono text-[10px] mt-0.5" style={{ color: "var(--txt3)" }}>
                    {def.key} {def.category ? `· ${def.category}` : ""}
                </div>
                {def.description && (
                    <p className="text-[11px] mt-1.5" style={{ color: "var(--txt2)" }}>{def.description}</p>
                )}
            </div>
            {def.is_active && (
                <button
                    onClick={() => onStart(def)}
                    aria-label={`Iniciar ${def.name}`}
                    className="flex-shrink-0 px-3 py-1.5 rounded-lg font-mono text-[10px] font-bold uppercase tracking-widest transition-all"
                    style={{ background: "var(--blue-dim)", color: "var(--blue)", border: "1px solid var(--blue)30" }}
                >
                    Iniciar
                </button>
            )}
        </div>
    );
}

function DefinitionsTab({ onStartDef }: { onStartDef: (def: ProcessDefinition) => void }) {
    const { data: defs = [], isLoading } = useDefinitions();
    return (
        <div className="space-y-3">
            <p className="text-[11px]" style={{ color: "var(--txt3)" }}>
                Catálogo de procesos configurados para tu organización.
            </p>
            {isLoading ? <SkeletonRows rows={3} /> : defs.length === 0 ? (
                <EmptyState icon="📐" text="Sin definiciones de proceso registradas." />
            ) : (
                <div className="space-y-2">
                    {defs.map(d => <DefinitionCard key={d.id} def={d} onStart={onStartDef} />)}
                </div>
            )}
        </div>
    );
}

// ── Tab: Analytics ──────────────────────────────────────────────────────────

function AnalyticsTab() {
    const [days, setDays] = useState(30);
    const { data: analytics, isLoading } = useAnalytics({ days });
    const { data: stats } = useBpmStats();

    const kpis = [
        { label: "Instancias activas", value: stats?.active_instances ?? "—", color: "var(--blue)" },
        { label: "Completadas", value: stats?.completed_instances ?? "—", color: "var(--cyan)" },
        { label: "Tareas pendientes", value: stats?.pending_tasks ?? "—", color: "var(--orange)" },
        { label: "Tasa de completación", value: analytics ? `${analytics.completion_rate_pct.toFixed(1)}%` : "—", color: "var(--cyan)" },
        { label: "Duración promedio", value: analytics?.avg_duration_hours != null ? `${analytics.avg_duration_hours.toFixed(1)}h` : "—", color: "var(--gold)" },
        { label: "Total instancias", value: analytics?.total_instances ?? "—", color: "var(--txt2)" },
    ];

    return (
        <div className="space-y-6">
            {/* Period selector */}
            <div className="flex items-center gap-2">
                <span className="text-[11px] font-mono" style={{ color: "var(--txt3)" }}>Período:</span>
                {[7, 30, 90].map(d => (
                    <button
                        key={d}
                        onClick={() => setDays(d)}
                        aria-pressed={days === d}
                        className="px-3 py-1 rounded-full font-mono text-[10px] font-semibold transition-all"
                        style={{
                            background: days === d ? "var(--gold-dim)" : "var(--bg-2)",
                            color: days === d ? "var(--gold)" : "var(--txt3)",
                            border: days === d ? "1px solid var(--gold)40" : "1px solid var(--b1)",
                        }}
                    >
                        {d === 7 ? "1 semana" : d === 30 ? "30 días" : "90 días"}
                    </button>
                ))}
            </div>

            {/* KPI summary grid */}
            <div className="grid grid-cols-2 lg:grid-cols-3 gap-3">
                {kpis.map((k, i) => (
                    <div key={i} className="rounded-xl px-4 py-3"
                        style={{ background: "var(--bg-1)", border: "1px solid var(--b1)", borderTop: `2px solid ${k.color}` }}>
                        <div className="font-mono text-[9px] uppercase tracking-widest mb-1" style={{ color: "var(--txt3)" }}>
                            {k.label}
                        </div>
                        <div className="font-mono text-[22px] font-bold" style={{ color: k.color }}>
                            {k.value}
                        </div>
                    </div>
                ))}
            </div>

            {/* Bottlenecks table */}
            {isLoading ? <SkeletonRows rows={3} /> : analytics?.bottleneck_tasks && analytics.bottleneck_tasks.length > 0 && (
                <div>
                    <h3 className="font-serif text-[14px] mb-3" style={{ color: "var(--txt)" }}>
                        Cuellos de botella — tareas más lentas
                    </h3>
                    <div className="rounded-xl overflow-hidden" style={{ border: "1px solid var(--b1)", background: "var(--bg-1)" }}>
                        <table style={{ width: "100%", borderCollapse: "collapse" }} role="grid">
                            <thead>
                                <tr style={{ borderBottom: "1px solid var(--b2)" }}>
                                    {["Tarea", "Ejecuciones", "Duración prom.", "Breaches SLA", "Tasa breach"].map(h => (
                                        <th key={h} scope="col"
                                            className="px-4 py-2.5 text-left font-mono text-[9px] uppercase tracking-widest"
                                            style={{ color: "var(--txt3)" }}>{h}</th>
                                    ))}
                                </tr>
                            </thead>
                            <tbody>
                                {analytics.bottleneck_tasks.map((t, i) => (
                                    <tr key={i} style={{ borderBottom: i < analytics.bottleneck_tasks.length - 1 ? "1px solid var(--b1)" : "none" }}>
                                        <td className="px-4 py-3">
                                            <div className="text-[12px]" style={{ color: "var(--txt)" }}>{t.task_name}</div>
                                            <div className="font-mono text-[9px]" style={{ color: "var(--txt3)" }}>{t.task_key}</div>
                                        </td>
                                        <td className="px-4 py-3 font-mono text-[12px]" style={{ color: "var(--txt2)" }}>{t.executions}</td>
                                        <td className="px-4 py-3 font-mono text-[12px]" style={{ color: t.avg_hours > 24 ? "var(--red)" : "var(--txt2)" }}>
                                            {t.avg_hours.toFixed(1)}h
                                        </td>
                                        <td className="px-4 py-3 font-mono text-[12px]" style={{ color: t.sla_breaches > 0 ? "var(--orange)" : "var(--txt3)" }}>
                                            {t.sla_breaches}
                                        </td>
                                        <td className="px-4 py-3">
                                            <div className="flex items-center gap-2">
                                                <div className="w-16 h-1.5 rounded-full overflow-hidden" style={{ background: "var(--bg-3)" }}>
                                                    <div className="h-full rounded-full"
                                                        style={{
                                                            width: `${Math.min(t.breach_rate, 100)}%`,
                                                            background: t.breach_rate > 50 ? "var(--red)" : t.breach_rate > 20 ? "var(--orange)" : "var(--cyan)",
                                                        }} />
                                                </div>
                                                <span className="font-mono text-[10px]" style={{
                                                    color: t.breach_rate > 50 ? "var(--red)" : t.breach_rate > 20 ? "var(--orange)" : "var(--cyan)",
                                                }}>
                                                    {t.breach_rate.toFixed(1)}%
                                                </span>
                                            </div>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}

            {/* Built-in flows */}
            {stats?.builtin_flows && stats.builtin_flows.length > 0 && (
                <div>
                    <h3 className="font-serif text-[14px] mb-2" style={{ color: "var(--txt)" }}>Flujos integrados disponibles</h3>
                    <div className="flex gap-2 flex-wrap">
                        {stats.builtin_flows.map(f => (
                            <div key={f} className="flex items-center gap-2 px-3 py-1.5 rounded-lg"
                                style={{ background: "var(--bg-2)", border: "1px solid var(--b1)" }}>
                                <span>{P_FLOW_ICON[f] ?? "⚙️"}</span>
                                <span className="font-mono text-[10px]" style={{ color: "var(--txt2)" }}>{f}</span>
                            </div>
                        ))}
                    </div>
                </div>
            )}
        </div>
    );
}

// ── Modal: Complete Task ───────────────────────────────────────────────────

function CompleteTaskModal({ task, onClose }: { task: ProcessTask | null; onClose: () => void }) {
    const [comments, setComments] = useState("");
    const [approved, setApproved] = useState<boolean | null>(null);
    const complete = useCompleteTask();

    if (!task) return null;

    const handleSubmit = async () => {
        await complete.mutateAsync({
            taskId: task.id,
            form_data: approved !== null ? { approved } : {},
            comments: comments || undefined,
        });
        onClose();
    };

    const hasApproval = ["approval", "review"].some(k => task.task_key.includes(k));

    return (
        <div
            className="fixed inset-0 z-50 flex items-center justify-center p-4"
            style={{ background: "rgba(0,0,0,0.7)", backdropFilter: "blur(4px)" }}
            role="dialog"
            aria-modal="true"
            aria-labelledby="modal-title"
        >
            <div
                className="w-full max-w-md rounded-2xl p-6 space-y-4"
                style={{ background: "var(--bg-1)", border: "1px solid var(--b2)" }}
            >
                <div>
                    <h2 id="modal-title" className="font-serif text-[18px]" style={{ color: "var(--txt)" }}>
                        Completar tarea
                    </h2>
                    <p className="text-[11px] font-mono mt-1" style={{ color: "var(--gold)" }}>
                        {task.task_name}
                    </p>
                </div>

                {/* Approval buttons if task is approval type */}
                {hasApproval && (
                    <div className="space-y-2">
                        <label className="text-[11px] font-mono" style={{ color: "var(--txt3)" }}>
                            Decisión
                        </label>
                        <div className="flex gap-2">
                            {[
                                { val: true, label: "✅ Aprobar", color: "var(--cyan)" },
                                { val: false, label: "❌ Rechazar", color: "var(--red)" },
                            ].map(({ val, label, color }) => (
                                <button
                                    key={String(val)}
                                    onClick={() => setApproved(val)}
                                    aria-pressed={approved === val}
                                    className="flex-1 py-2 rounded-xl font-mono text-[11px] font-bold transition-all"
                                    style={{
                                        background: approved === val ? `${color}20` : "var(--bg-2)",
                                        color: approved === val ? color : "var(--txt3)",
                                        border: approved === val ? `2px solid ${color}60` : "2px solid var(--b1)",
                                    }}
                                >
                                    {label}
                                </button>
                            ))}
                        </div>
                    </div>
                )}

                {/* Comments */}
                <div className="space-y-1.5">
                    <label htmlFor="comments" className="text-[11px] font-mono" style={{ color: "var(--txt3)" }}>
                        Comentarios (opcional)
                    </label>
                    <textarea
                        id="comments"
                        rows={3}
                        value={comments}
                        onChange={e => setComments(e.target.value)}
                        placeholder="Agregar notas o justificación…"
                        className="w-full rounded-xl px-3 py-2 text-[12px] font-mono resize-none outline-none transition-all"
                        style={{
                            background: "var(--bg-2)",
                            border: "1px solid var(--b2)",
                            color: "var(--txt)",
                        }}
                    />
                </div>

                <div className="flex gap-3 pt-2">
                    <button
                        onClick={onClose}
                        className="flex-1 py-2 rounded-xl font-mono text-[11px] font-semibold"
                        style={{ background: "var(--bg-2)", color: "var(--txt3)", border: "1px solid var(--b1)" }}
                    >
                        Cancelar
                    </button>
                    <button
                        onClick={handleSubmit}
                        disabled={complete.isPending || (hasApproval && approved === null)}
                        aria-busy={complete.isPending}
                        className="flex-1 py-2 rounded-xl font-mono text-[11px] font-bold uppercase tracking-widest transition-all disabled:opacity-40"
                        style={{ background: "var(--gold-dim)", color: "var(--gold)", border: "1px solid var(--gold)40" }}
                    >
                        {complete.isPending ? "Guardando…" : "Confirmar"}
                    </button>
                </div>
            </div>
        </div>
    );
}

// ── Modal: Start Process ───────────────────────────────────────────────────

function StartProcessModal({ def, onClose }: { def: ProcessDefinition | null; onClose: () => void }) {
    const [businessKey, setBusinessKey] = useState("");
    const startInst = useStartInstance();

    if (!def) return null;

    const handleStart = async () => {
        await startInst.mutateAsync({
            definition_id: def.id,
            business_key: businessKey || undefined,
            variables: {},
        });
        onClose();
    };

    return (
        <div
            className="fixed inset-0 z-50 flex items-center justify-center p-4"
            style={{ background: "rgba(0,0,0,0.7)", backdropFilter: "blur(4px)" }}
            role="dialog"
            aria-modal="true"
            aria-labelledby="start-modal-title"
        >
            <div
                className="w-full max-w-sm rounded-2xl p-6 space-y-4"
                style={{ background: "var(--bg-1)", border: "1px solid var(--b2)" }}
            >
                <div>
                    <h2 id="start-modal-title" className="font-serif text-[18px]" style={{ color: "var(--txt)" }}>
                        Iniciar proceso
                    </h2>
                    <p className="text-[11px] font-mono mt-1" style={{ color: "var(--gold)" }}>
                        {P_FLOW_ICON[def.key] ?? "⚙️"} {def.name}
                    </p>
                </div>

                <div className="space-y-1.5">
                    <label htmlFor="bkey" className="text-[11px] font-mono" style={{ color: "var(--txt3)" }}>
                        Clave de negocio (opcional)
                    </label>
                    <input
                        id="bkey" type="text"
                        value={businessKey}
                        onChange={e => setBusinessKey(e.target.value)}
                        placeholder="ej: OC-2026-0042"
                        className="w-full rounded-xl px-3 py-2 text-[12px] font-mono outline-none transition-all"
                        style={{ background: "var(--bg-2)", border: "1px solid var(--b2)", color: "var(--txt)" }}
                    />
                    <p className="text-[10px]" style={{ color: "var(--txt3)" }}>
                        Identificador único para este proceso (número de OC, cliente, etc.)
                    </p>
                </div>

                <div className="flex gap-3">
                    <button onClick={onClose}
                        className="flex-1 py-2 rounded-xl font-mono text-[11px]"
                        style={{ background: "var(--bg-2)", color: "var(--txt3)", border: "1px solid var(--b1)" }}>
                        Cancelar
                    </button>
                    <button
                        onClick={handleStart}
                        disabled={startInst.isPending}
                        aria-busy={startInst.isPending}
                        className="flex-1 py-2 rounded-xl font-mono text-[11px] font-bold uppercase tracking-widest disabled:opacity-40"
                        style={{ background: "var(--gold-dim)", color: "var(--gold)", border: "1px solid var(--gold)40" }}>
                        {startInst.isPending ? "Iniciando…" : "▶ Iniciar"}
                    </button>
                </div>
            </div>
        </div>
    );
}

// ── Main Component ─────────────────────────────────────────────────────────

type BpmTab = "inbox" | "instances" | "definitions" | "analytics";

const TABS: { id: BpmTab; label: string; icon: string }[] = [
    { id: "inbox", label: "Inbox", icon: "📋" },
    { id: "instances", label: "Instancias", icon: "🔄" },
    { id: "definitions", label: "Definiciones", icon: "📐" },
    { id: "analytics", label: "Analytics", icon: "📊" },
];

export default function BpmClient() {
    const [activeTab, setActiveTab] = useState<BpmTab>("inbox");
    const [completeTask, setCompleteTask] = useState<ProcessTask | null>(null);
    const [startDef, setStartDef] = useState<ProcessDefinition | null>(null);
    const { data: stats } = useBpmStats();

    const tabCount: Partial<Record<BpmTab, number>> = {
        inbox: stats?.pending_tasks,
    };

    const handleStartFromInstances = useCallback(() => {
        setActiveTab("definitions");
    }, []);

    return (
        <div className="p-6 space-y-6 animate-fade-up">

            {/* ── Header ──────────────────────────────────────────────────── */}
            <div className="flex items-end justify-between gap-4 flex-wrap">
                <div>
                    <div className="text-[9px] font-mono tracking-widest uppercase mb-1.5" style={{ color: "var(--txt3)" }}>
                        NexusERP · Módulo BPM
                    </div>
                    <h1 className="font-serif text-3xl" style={{ color: "var(--txt)" }}>
                        Gestión de <span style={{ color: "var(--blue)" }}>Procesos</span>
                    </h1>
                    <p className="text-[11px] mt-1" style={{ color: "var(--txt3)" }}>
                        {stats?.active_instances ?? "—"} instancias activas ·{" "}
                        {stats?.pending_tasks ?? "—"} tareas pendientes
                    </p>
                </div>

                {/* Live indicator */}
                <div className="flex items-center gap-2 font-mono text-[10px]" style={{ color: "var(--txt3)" }}>
                    <span
                        className="w-2 h-2 rounded-full"
                        style={{ background: "var(--cyan)", boxShadow: "0 0 6px var(--cyan)", animation: "pulse 2s infinite" }}
                    />
                    Actualización en tiempo real
                </div>
            </div>

            {/* ── Stat cards ──────────────────────────────────────────────── */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                {[
                    { label: "Procesos activos", value: stats?.active_instances, color: "var(--blue)", icon: "🔄" },
                    { label: "Completados", value: stats?.completed_instances, color: "var(--cyan)", icon: "✅" },
                    { label: "Tareas pendientes", value: stats?.pending_tasks, color: "var(--orange)", icon: "📋" },
                    { label: "Completadas hoy", value: stats?.completed_tasks_today, color: "var(--gold)", icon: "⚡" },
                ].map((s, i) => (
                    <div key={i}
                        className="rounded-xl px-4 py-3 flex items-center gap-3"
                        style={{ background: "var(--bg-1)", border: "1px solid var(--b1)", borderTop: `2px solid ${s.color}` }}>
                        <span className="text-2xl">{s.icon}</span>
                        <div>
                            <div className="font-mono text-[9px] uppercase tracking-widest" style={{ color: "var(--txt3)" }}>
                                {s.label}
                            </div>
                            <div className="font-mono text-[22px] font-bold" style={{ color: s.color }}>
                                {s.value ?? "—"}
                            </div>
                        </div>
                    </div>
                ))}
            </div>

            {/* ── Tabs ────────────────────────────────────────────────────── */}
            <div
                className="flex gap-1 p-1 rounded-xl w-fit overflow-x-auto"
                style={{ background: "var(--bg-2)" }}
                role="tablist"
                aria-label="Secciones del módulo BPM"
            >
                {TABS.map(tab => {
                    const count = tabCount[tab.id];
                    const isActive = activeTab === tab.id;
                    return (
                        <button
                            key={tab.id}
                            role="tab"
                            aria-selected={isActive}
                            onClick={() => setActiveTab(tab.id)}
                            className="relative flex items-center gap-1.5 px-4 py-1.5 rounded-lg font-mono text-[11px] font-semibold uppercase tracking-widest transition-all whitespace-nowrap"
                            style={{
                                background: isActive ? "var(--bg-4)" : "transparent",
                                color: isActive ? "var(--txt)" : "var(--txt3)",
                                border: isActive ? "1px solid var(--b2)" : "1px solid transparent",
                            }}
                        >
                            {tab.icon} {tab.label}
                            {count != null && count > 0 && (
                                <span
                                    className="absolute -top-1 -right-1 w-4 h-4 rounded-full flex items-center justify-center font-mono text-[8px] font-black"
                                    style={{ background: "var(--orange)", color: "white" }}
                                >
                                    {count > 99 ? "99+" : count}
                                </span>
                            )}
                        </button>
                    );
                })}
            </div>

            {/* ── Tab content ─────────────────────────────────────────────── */}
            <div role="tabpanel" aria-label={TABS.find(t => t.id === activeTab)?.label}>
                {activeTab === "inbox" && <InboxTab onCompleteTask={setCompleteTask} />}
                {activeTab === "instances" && <InstancesTab onStart={handleStartFromInstances} />}
                {activeTab === "definitions" && <DefinitionsTab onStartDef={setStartDef} />}
                {activeTab === "analytics" && <AnalyticsTab />}
            </div>

            {/* ── Modals ──────────────────────────────────────────────────── */}
            <CompleteTaskModal task={completeTask} onClose={() => setCompleteTask(null)} />
            <StartProcessModal def={startDef} onClose={() => setStartDef(null)} />
        </div>
    );
}
