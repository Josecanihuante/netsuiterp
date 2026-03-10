"use client";
/**
 * useBpm — TanStack Query hooks for the BPM module
 */
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { bpmApi } from "@/lib/bpmApi";

// ── Query keys ──────────────────────────────────────────────────────────────
export const bpmKeys = {
    stats: ["bpm", "stats"] as const,
    definitions: (inactive?: boolean) => ["bpm", "definitions", inactive] as const,
    instances: (params?: object) => ["bpm", "instances", params] as const,
    timeline: (id: string) => ["bpm", "timeline", id] as const,
    tasks: (params?: object) => ["bpm", "tasks", params] as const,
    analytics: (params?: object) => ["bpm", "analytics", params] as const,
    overdue: ["bpm", "overdue"] as const,
    flows: ["bpm", "flows"] as const,
};

// ── Stats ────────────────────────────────────────────────────────────────────
export function useBpmStats() {
    return useQuery({
        queryKey: bpmKeys.stats,
        queryFn: bpmApi.getStats,
        refetchInterval: 30_000, // refresh every 30s for live dashboard
    });
}

// ── Definitions ──────────────────────────────────────────────────────────────
export function useDefinitions(includeInactive = false) {
    return useQuery({
        queryKey: bpmKeys.definitions(includeInactive),
        queryFn: () => bpmApi.listDefinitions(includeInactive),
    });
}

export function useCreateDefinition() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: bpmApi.createDefinition,
        onSuccess: () => qc.invalidateQueries({ queryKey: bpmKeys.definitions() }),
    });
}

export function useDeactivateDefinition() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (id: string) => bpmApi.deactivateDefinition(id),
        onSuccess: () => qc.invalidateQueries({ queryKey: bpmKeys.definitions() }),
    });
}

// ── Instances ────────────────────────────────────────────────────────────────
export function useInstances(params?: Parameters<typeof bpmApi.listInstances>[0]) {
    return useQuery({
        queryKey: bpmKeys.instances(params),
        queryFn: () => bpmApi.listInstances(params),
    });
}

export function useStartInstance() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: bpmApi.startInstance,
        onSuccess: () => {
            qc.invalidateQueries({ queryKey: bpmKeys.instances() });
            qc.invalidateQueries({ queryKey: bpmKeys.stats });
            qc.invalidateQueries({ queryKey: bpmKeys.tasks() });
        },
    });
}

export function useCancelInstance() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({ id, reason }: { id: string; reason: string }) =>
            bpmApi.cancelInstance(id, reason),
        onSuccess: () => {
            qc.invalidateQueries({ queryKey: bpmKeys.instances() });
            qc.invalidateQueries({ queryKey: bpmKeys.stats });
        },
    });
}

export function useTimeline(instanceId: string, enabled = true) {
    return useQuery({
        queryKey: bpmKeys.timeline(instanceId),
        queryFn: () => bpmApi.getTimeline(instanceId),
        enabled: enabled && !!instanceId,
    });
}

// ── Tasks ────────────────────────────────────────────────────────────────────
export function useTasks(params?: Parameters<typeof bpmApi.listTasks>[0]) {
    return useQuery({
        queryKey: bpmKeys.tasks(params),
        queryFn: () => bpmApi.listTasks(params),
        refetchInterval: 20_000,
    });
}

export function useCompleteTask() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({ taskId, ...data }: { taskId: string; form_data: Record<string, unknown>; comments?: string }) =>
            bpmApi.completeTask(taskId, data),
        onSuccess: () => {
            qc.invalidateQueries({ queryKey: bpmKeys.tasks() });
            qc.invalidateQueries({ queryKey: bpmKeys.instances() });
            qc.invalidateQueries({ queryKey: bpmKeys.stats });
        },
    });
}

export function useAssignTask() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({ taskId, userId }: { taskId: string; userId: string }) =>
            bpmApi.assignTask(taskId, userId),
        onSuccess: () => qc.invalidateQueries({ queryKey: bpmKeys.tasks() }),
    });
}

// ── Analytics ────────────────────────────────────────────────────────────────
export function useAnalytics(params?: { definition_id?: string; days?: number }) {
    return useQuery({
        queryKey: bpmKeys.analytics(params),
        queryFn: () => bpmApi.getAnalytics(params),
    });
}

export function useOverdueTasks() {
    return useQuery({
        queryKey: bpmKeys.overdue,
        queryFn: bpmApi.getOverdueTasks,
        refetchInterval: 60_000,
    });
}

export function useBuiltinFlows() {
    return useQuery({
        queryKey: bpmKeys.flows,
        queryFn: bpmApi.listFlows,
        staleTime: Infinity,
    });
}
