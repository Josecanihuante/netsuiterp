/**
 * BPM API client — typed wrappers for /api/v1/bpm endpoints
 * Used by TanStack Query hooks in useBpm.ts
 */
import axios from "axios";

const api = axios.create({ baseURL: "/api/v1/bpm", withCredentials: true });

// ── Types ──────────────────────────────────────────────────────────────────

export interface ProcessDefinition {
    id: string;
    key: string;
    name: string;
    description?: string;
    version: number;
    category?: string;
    is_active: boolean;
    has_builtin_flow: boolean;
    created_at: string;
}

export interface ProcessInstance {
    id: string;
    definition_id: string;
    business_key?: string;
    status: "running" | "completed" | "cancelled" | "error";
    started_at: string;
    completed_at?: string;
    variables: Record<string, unknown>;
}

export type TaskStatus = "pending" | "active" | "completed" | "cancelled" | "error";
export type Urgency = "G" | "Y" | "R" | "N/A";

export interface ProcessTask {
    id: string;
    instance_id: string;
    task_key: string;
    task_name: string;
    task_type: string;
    status: TaskStatus;
    assigned_to?: string;
    due_date?: string;
    completed_at?: string;
    form_data: Record<string, unknown>;
    comments?: string;
    created_at: string;
    urgency: Urgency;
}

export interface BpmStats {
    total_definitions: number;
    active_instances: number;
    completed_instances: number;
    cancelled_instances: number;
    pending_tasks: number;
    completed_tasks_today: number;
    builtin_flows: string[];
}

export interface TaskTimeline {
    instance_id: string;
    process_key: string;
    process_name: string;
    business_key?: string;
    status: string;
    started_at: string;
    completed_at?: string;
    variables: Record<string, unknown>;
    sla_compliance?: number;
    total_tasks: number;
    completed_tasks: number;
    timeline: Array<{
        task_id: string;
        task_key: string;
        task_name: string;
        task_type: string;
        status: string;
        assigned_to?: string;
        created_at?: string;
        completed_at?: string;
        due_date?: string;
        duration_hours?: number;
        within_sla?: boolean;
        form_data?: Record<string, unknown>;
        comments?: string;
    }>;
}

export interface ProcessAnalytics {
    period_days: number;
    total_instances: number;
    active: number;
    completed: number;
    cancelled: number;
    avg_duration_hours?: number;
    completion_rate_pct: number;
    bottleneck_tasks: Array<{
        task_key: string;
        task_name: string;
        executions: number;
        avg_hours: number;
        sla_breaches: number;
        breach_rate: number;
    }>;
}

export interface BuiltinFlow {
    key: string;
    nodes: Array<{
        key: string;
        name: string;
        node_type: string;
        sla_hours?: number;
        assigned_role?: string;
        has_form: boolean;
    }>;
    flows: Array<{
        source: string;
        target: string;
        condition?: string;
    }>;
}

// ── API calls ──────────────────────────────────────────────────────────────

export const bpmApi = {
    // Stats
    getStats: () =>
        api.get<BpmStats>("/stats").then(r => r.data),

    // Definitions
    listDefinitions: (includeInactive = false) =>
        api.get<ProcessDefinition[]>("/definitions", { params: { include_inactive: includeInactive } }).then(r => r.data),
    createDefinition: (data: Pick<ProcessDefinition, "key" | "name" | "description" | "category">) =>
        api.post<ProcessDefinition>("/definitions", data).then(r => r.data),
    deactivateDefinition: (id: string) =>
        api.delete(`/definitions/${id}`),

    // Instances
    listInstances: (params?: { status?: string; definition_id?: string; skip?: number; limit?: number }) =>
        api.get<{ items: ProcessInstance[]; total: number }>("/instances", { params }).then(r => r.data),
    startInstance: (data: { definition_id: string; variables?: Record<string, unknown>; business_key?: string }) =>
        api.post<ProcessInstance>("/instances", data).then(r => r.data),
    getTimeline: (instanceId: string) =>
        api.get<TaskTimeline>(`/instances/${instanceId}/timeline`).then(r => r.data),
    cancelInstance: (instanceId: string, reason: string) =>
        api.post<ProcessInstance>(`/instances/${instanceId}/cancel`, { reason }).then(r => r.data),

    // Tasks
    listTasks: (params?: { my_tasks?: boolean; status?: string; instance_id?: string; skip?: number; limit?: number }) =>
        api.get<{ items: ProcessTask[]; total: number }>("/tasks", { params }).then(r => r.data),
    completeTask: (taskId: string, data: { form_data: Record<string, unknown>; comments?: string }) =>
        api.post(`/tasks/${taskId}/complete`, data).then(r => r.data),
    assignTask: (taskId: string, assignedTo: string) =>
        api.put(`/tasks/${taskId}/assign`, { assigned_to: assignedTo }).then(r => r.data),

    // Analytics
    getAnalytics: (params?: { definition_id?: string; days?: number }) =>
        api.get<ProcessAnalytics>("/analytics", { params }).then(r => r.data),
    getOverdueTasks: () =>
        api.get<{ items: ProcessTask[]; count: number }>("/sla/overdue").then(r => r.data),
    listFlows: () =>
        api.get<BuiltinFlow[]>("/flows").then(r => r.data),
};
