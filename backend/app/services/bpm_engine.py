"""
bpm_engine.py — BPM State Machine & Process Engine
NexusERP · Developer Backend · 2026-03-09

Responsabilities:
  - StateMachine: validates legal state transitions for Instance and Task
  - ProcessFlow: declarative process definition (nodes, gateways, sequences)
  - BpmEngine: orchestrates start, advance, complete, cancel, SLA
  - EventPublisher: publishes domain events to Redis Pub/Sub
  - Celery tasks: SLA monitoring every hour
"""
from __future__ import annotations

import uuid
import json
import structlog
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from enum import Enum
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import select, and_, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import ProcessDefinition, ProcessInstance, ProcessTask, User

logger = structlog.get_logger()


# ══════════════════════════════════════════════════════════════════════════════
# ── 1. State Enums ────────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

class InstanceStatus(str, Enum):
    RUNNING   = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    ERROR     = "error"


class TaskStatus(str, Enum):
    PENDING   = "pending"
    ACTIVE    = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    ERROR     = "error"


class NodeType(str, Enum):
    START_EVENT      = "start_event"
    END_EVENT        = "end_event"
    USER_TASK        = "user"
    SERVICE_TASK     = "service"
    EXCLUSIVE_GW     = "exclusive_gateway"   # XOR — solo una rama
    PARALLEL_GW      = "parallel_gateway"    # AND — todas las ramas
    INCLUSIVE_GW     = "inclusive_gateway"   # OR — ramas que cumplen condición


# ══════════════════════════════════════════════════════════════════════════════
# ── 2. State Machine (validated transitions) ──────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

# Tabla de transiciones válidas — ÚNICA fuente de verdad
_INSTANCE_TRANSITIONS: dict[str, set[str]] = {
    InstanceStatus.RUNNING:   {InstanceStatus.COMPLETED, InstanceStatus.CANCELLED, InstanceStatus.ERROR},
    InstanceStatus.ERROR:     {InstanceStatus.RUNNING},          # retry
    InstanceStatus.COMPLETED: set(),                              # terminal — inmutable
    InstanceStatus.CANCELLED: set(),                              # terminal — inmutable
}

_TASK_TRANSITIONS: dict[str, set[str]] = {
    TaskStatus.PENDING:   {TaskStatus.ACTIVE, TaskStatus.CANCELLED},
    TaskStatus.ACTIVE:    {TaskStatus.COMPLETED, TaskStatus.CANCELLED, TaskStatus.ERROR},
    TaskStatus.ERROR:     {TaskStatus.ACTIVE},                   # retry
    TaskStatus.COMPLETED: set(),
    TaskStatus.CANCELLED: set(),
}


class StateMachine:
    """Validates and applies state transitions for Instance and Task."""

    @staticmethod
    def transition_instance(instance: ProcessInstance, new_status: str) -> None:
        allowed = _INSTANCE_TRANSITIONS.get(instance.status, set())
        if new_status not in allowed:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Transición de instancia inválida: "
                    f"'{instance.status}' → '{new_status}'. "
                    f"Permitidas: {sorted(allowed) or ['ninguna (estado terminal)']}"
                ),
            )
        old = instance.status
        instance.status = new_status
        if new_status in {InstanceStatus.COMPLETED, InstanceStatus.CANCELLED, InstanceStatus.ERROR}:
            instance.completed_at = datetime.now(timezone.utc)
        logger.info("bpm.instance.transition",
                    instance_id=str(instance.id), from_=old, to=new_status)

    @staticmethod
    def transition_task(task: ProcessTask, new_status: str) -> None:
        allowed = _TASK_TRANSITIONS.get(task.status, set())
        if new_status not in allowed:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Transición de tarea inválida: "
                    f"'{task.status}' → '{new_status}' "
                    f"(tarea '{task.task_key}'). "
                    f"Permitidas: {sorted(allowed) or ['ninguna']}"
                ),
            )
        old = task.status
        task.status = new_status
        if new_status == TaskStatus.COMPLETED:
            task.completed_at = datetime.now(timezone.utc)
        logger.info("bpm.task.transition",
                    task_id=str(task.id), key=task.task_key, from_=old, to=new_status)


# ══════════════════════════════════════════════════════════════════════════════
# ── 3. Process Flow DSL  ──────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class FlowNode:
    key:          str
    name:         str
    node_type:    NodeType
    assigned_role: Optional[str]  = None   # role name for auto-assignment
    sla_hours:    Optional[int]   = None   # SLA in hours for user tasks
    form_schema:  dict            = field(default_factory=dict)
    service_fn:   Optional[str]   = None   # callable name for service tasks


@dataclass
class SequenceFlow:
    source: str
    target: str
    condition: Optional[str] = None  # Python expression evaluated against variables


@dataclass
class ProcessFlow:
    """
    Declarative in-code process definition.
    For each process key, this describes the nodes and transitions.
    When BPMN XML is provided the engine parses it; otherwise falls back here.
    """
    key:      str
    nodes:    list[FlowNode]
    flows:    list[SequenceFlow]

    def get_node(self, key: str) -> Optional[FlowNode]:
        return next((n for n in self.nodes if n.key == key), None)

    def next_nodes(self, from_key: str, variables: dict) -> list[FlowNode]:
        """Resolve outgoing flows from a node, evaluating gateway conditions."""
        outgoing = [f for f in self.flows if f.source == from_key]
        result = []
        for flow in outgoing:
            node = self.get_node(flow.target)
            if not node:
                continue
            if flow.condition:
                try:
                    if not eval(flow.condition, {"__builtins__": {}}, variables):  # noqa: S307
                        continue
                except Exception:
                    continue
            result.append(node)
            # XOR gateway: take only first matching branch
            if (src := self.get_node(from_key)) and src.node_type == NodeType.EXCLUSIVE_GW:
                break
        return result


# ── Built-in process flows (fallback cuando no hay BPMN XML) ──────────────────

BUILTIN_FLOWS: dict[str, ProcessFlow] = {

    # ── Aprobación de Orden de Compra ──────────────────────────────────────
    "purchase_approval": ProcessFlow(
        key="purchase_approval",
        nodes=[
            FlowNode("start",           "Inicio",                    NodeType.START_EVENT),
            FlowNode("review_request",  "Revisar Solicitud",         NodeType.USER_TASK,
                     assigned_role="accountant",  sla_hours=8,
                     form_schema={"fields": [
                         {"name": "approved",    "type": "boolean", "required": True},
                         {"name": "observations","type": "text",    "required": False},
                     ]}),
            FlowNode("gw_amount",       "¿Monto > Umbral?",          NodeType.EXCLUSIVE_GW),
            FlowNode("manager_approval","Aprobación Gerente",         NodeType.USER_TASK,
                     assigned_role="admin", sla_hours=24,
                     form_schema={"fields": [
                         {"name": "approved",    "type": "boolean", "required": True},
                         {"name": "notes",       "type": "text",    "required": False},
                     ]}),
            FlowNode("notify_supplier", "Notificar Proveedor",        NodeType.SERVICE_TASK,
                     service_fn="notify_supplier_approved"),
            FlowNode("notify_rejected", "Notificar Rechazo",          NodeType.SERVICE_TASK,
                     service_fn="notify_rejection"),
            FlowNode("end_approved",    "Proceso Completado",         NodeType.END_EVENT),
            FlowNode("end_rejected",    "Proceso Rechazado",          NodeType.END_EVENT),
        ],
        flows=[
            SequenceFlow("start",           "review_request"),
            SequenceFlow("review_request",  "gw_amount",
                         condition="form_data.get('approved', False)"),
            SequenceFlow("review_request",  "notify_rejected",
                         condition="not form_data.get('approved', True)"),
            SequenceFlow("gw_amount",       "manager_approval",
                         condition="float(variables.get('po_total', 0)) > 5000000"),
            SequenceFlow("gw_amount",       "notify_supplier",
                         condition="float(variables.get('po_total', 0)) <= 5000000"),
            SequenceFlow("manager_approval","notify_supplier",
                         condition="form_data.get('approved', False)"),
            SequenceFlow("manager_approval","notify_rejected",
                         condition="not form_data.get('approved', True)"),
            SequenceFlow("notify_supplier", "end_approved"),
            SequenceFlow("notify_rejected", "end_rejected"),
        ],
    ),

    # ── Alta de Cliente ────────────────────────────────────────────────────
    "customer_onboarding": ProcessFlow(
        key="customer_onboarding",
        nodes=[
            FlowNode("start",         "Inicio",                   NodeType.START_EVENT),
            FlowNode("validate_docs", "Validar Documentos",       NodeType.USER_TASK,
                     assigned_role="accountant", sla_hours=48,
                     form_schema={"fields": [
                         {"name": "docs_ok",     "type": "boolean", "required": True},
                         {"name": "credit_limit","type": "number",  "required": False},
                     ]}),
            FlowNode("gw_docs",       "¿Documentos OK?",          NodeType.EXCLUSIVE_GW),
            FlowNode("set_credit",    "Configurar Crédito",       NodeType.USER_TASK,
                     assigned_role="admin", sla_hours=24),
            FlowNode("notify_ok",     "Notificar Aprobación",     NodeType.SERVICE_TASK,
                     service_fn="notify_customer_approved"),
            FlowNode("notify_reject", "Notificar Rechazo Docs",   NodeType.SERVICE_TASK,
                     service_fn="notify_customer_rejected"),
            FlowNode("end_ok",        "Cliente Activo",           NodeType.END_EVENT),
            FlowNode("end_reject",    "Alta Rechazada",           NodeType.END_EVENT),
        ],
        flows=[
            SequenceFlow("start",         "validate_docs"),
            SequenceFlow("validate_docs", "gw_docs"),
            SequenceFlow("gw_docs",       "set_credit",
                         condition="form_data.get('docs_ok', False)"),
            SequenceFlow("gw_docs",       "notify_reject",
                         condition="not form_data.get('docs_ok', True)"),
            SequenceFlow("set_credit",    "notify_ok"),
            SequenceFlow("notify_ok",     "end_ok"),
            SequenceFlow("notify_reject", "end_reject"),
        ],
    ),

    # ── Aprobación de Gasto ────────────────────────────────────────────────
    "expense_approval": ProcessFlow(
        key="expense_approval",
        nodes=[
            FlowNode("start",         "Inicio",                  NodeType.START_EVENT),
            FlowNode("submit_expense","Enviar Gasto",            NodeType.USER_TASK,
                     assigned_role="viewer", sla_hours=4,
                     form_schema={"fields": [
                         {"name": "amount",      "type": "number", "required": True},
                         {"name": "description", "type": "text",   "required": True},
                         {"name": "receipt_url", "type": "text",   "required": False},
                     ]}),
            FlowNode("gw_level",      "¿Nivel de Aprobación?",  NodeType.EXCLUSIVE_GW),
            FlowNode("approve_mgr",   "Aprobación Supervisor",  NodeType.USER_TASK,
                     assigned_role="accountant", sla_hours=24),
            FlowNode("approve_dir",   "Aprobación Dirección",   NodeType.USER_TASK,
                     assigned_role="admin", sla_hours=48),
            FlowNode("process_pay",   "Procesar Pago",          NodeType.SERVICE_TASK,
                     service_fn="process_expense_payment"),
            FlowNode("end",           "Gasto Procesado",        NodeType.END_EVENT),
        ],
        flows=[
            SequenceFlow("start",          "submit_expense"),
            SequenceFlow("submit_expense", "gw_level"),
            SequenceFlow("gw_level",       "approve_mgr",
                         condition="float(form_data.get('amount', 0)) <= 500000"),
            SequenceFlow("gw_level",       "approve_dir",
                         condition="float(form_data.get('amount', 0)) > 500000"),
            SequenceFlow("approve_mgr",    "process_pay"),
            SequenceFlow("approve_dir",    "process_pay"),
            SequenceFlow("process_pay",    "end"),
        ],
    ),
}


# ══════════════════════════════════════════════════════════════════════════════
# ── 4. Event Publisher (Redis Pub/Sub) ────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

class EventPublisher:
    """
    Publishes BPM domain events to Redis Pub/Sub.
    BSC context subscribes to these events to update KPIs P-002 and P-004.
    """

    def __init__(self, redis_client=None):
        self._redis = redis_client

    async def publish(self, tenant_id: uuid.UUID, event_type: str, payload: dict) -> None:
        if not self._redis:
            logger.debug("bpm.event.skipped", reason="no_redis", event=event_type)
            return
        channel = f"bpm.events.{tenant_id}"
        message = json.dumps({
            "event_type":  event_type,
            "tenant_id":   str(tenant_id),
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            **payload,
        })
        try:
            await self._redis.publish(channel, message)
            logger.debug("bpm.event.published", channel=channel, event=event_type)
        except Exception as exc:
            logger.warning("bpm.event.publish_failed", error=str(exc))

    async def emit_instance_started(self, instance: ProcessInstance, defn: ProcessDefinition) -> None:
        await self.publish(instance.tenant_id, "INSTANCE_STARTED", {
            "instance_id":  str(instance.id),
            "process_key":  defn.key,
            "business_key": instance.business_key,
            "started_by":   str(instance.started_by),
            "variables":    instance.variables,
        })

    async def emit_task_assigned(self, task: ProcessTask, instance: ProcessInstance) -> None:
        await self.publish(instance.tenant_id, "TASK_ASSIGNED", {
            "task_id":      str(task.id),
            "instance_id":  str(instance.id),
            "task_key":     task.task_key,
            "task_name":    task.task_name,
            "assigned_to":  str(task.assigned_to) if task.assigned_to else None,
            "due_date":     task.due_date.isoformat() if task.due_date else None,
        })

    async def emit_task_completed(self, task: ProcessTask, instance: ProcessInstance) -> None:
        duration_hours = None
        if task.completed_at and task.created_at:
            delta = task.completed_at - task.created_at.replace(tzinfo=timezone.utc) \
                if task.created_at.tzinfo is None else task.completed_at - task.created_at
            duration_hours = round(delta.total_seconds() / 3600, 2)

        within_sla = None
        if task.due_date and task.completed_at:
            within_sla = task.completed_at <= task.due_date

        await self.publish(instance.tenant_id, "TASK_COMPLETED", {
            "task_id":        str(task.id),
            "instance_id":    str(instance.id),
            "task_key":       task.task_key,
            "completed_by":   str(task.completed_by) if task.completed_by else None,
            "duration_hours": duration_hours,
            "within_sla":     within_sla,
        })

    async def emit_sla_breached(self, task: ProcessTask, instance: ProcessInstance) -> None:
        await self.publish(instance.tenant_id, "SLA_BREACHED", {
            "task_id":     str(task.id),
            "instance_id": str(instance.id),
            "task_key":    task.task_key,
            "assigned_to": str(task.assigned_to) if task.assigned_to else None,
            "due_date":    task.due_date.isoformat() if task.due_date else None,
            "hours_overdue": round(
                (datetime.now(timezone.utc) - task.due_date).total_seconds() / 3600, 1
            ) if task.due_date else 0,
        })

    async def emit_instance_completed(self, instance: ProcessInstance, defn: ProcessDefinition) -> None:
        await self.publish(instance.tenant_id, "INSTANCE_COMPLETED", {
            "instance_id":  str(instance.id),
            "process_key":  defn.key,
            "business_key": instance.business_key,
            "outcome":      instance.variables.get("outcome", "completed"),
        })


# ══════════════════════════════════════════════════════════════════════════════
# ── 5. BPM Engine  ────────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

class BpmEngine:
    """
    Core orchestrator of BPM process execution.
    Handles: start, advance token, complete task, cancel, SLA assignment.
    """

    def __init__(self, db: AsyncSession, publisher: Optional[EventPublisher] = None):
        self.db = db
        self.publisher = publisher or EventPublisher()

    # ── Process Start ──────────────────────────────────────────────────────

    async def start_process(
        self,
        tenant_id: uuid.UUID,
        definition_id: uuid.UUID,
        started_by: uuid.UUID,
        variables: dict,
        business_key: Optional[str] = None,
    ) -> ProcessInstance:
        """
        Start a new process instance and advance it to the first user/service task.
        """
        defn = await self._get_definition(tenant_id, definition_id)
        flow = BUILTIN_FLOWS.get(defn.key)

        instance = ProcessInstance(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            definition_id=definition_id,
            business_key=business_key,
            variables=variables,
            started_by=started_by,
            status=InstanceStatus.RUNNING,
        )
        self.db.add(instance)
        await self.db.flush()

        # Advance from start_event to first real node(s)
        if flow:
            start_node = next((n for n in flow.nodes if n.node_type == NodeType.START_EVENT), None)
            if start_node:
                next_nodes = flow.next_nodes(start_node.key, {**variables})
                for node in next_nodes:
                    await self._create_task_from_node(
                        instance, defn, node, flow, variables
                    )
        else:
            # No flow definition — create a generic first task
            await self._create_generic_task(instance, "Tarea inicial")

        await self.publisher.emit_instance_started(instance, defn)
        logger.info("bpm.engine.started",
                    instance_id=str(instance.id), process=defn.key,
                    business_key=business_key)
        return instance

    # ── Task Completion & Token Advance ───────────────────────────────────

    async def complete_task(
        self,
        tenant_id: uuid.UUID,
        task_id: uuid.UUID,
        completed_by: uuid.UUID,
        form_data: dict,
        comments: Optional[str] = None,
    ) -> tuple[ProcessTask, list[ProcessTask]]:
        """
        Complete a task and advance the process token.

        Returns: (completed_task, list_of_new_tasks_created)
        """
        task, instance = await self._get_task_and_instance(tenant_id, task_id)
        defn = await self._get_definition(tenant_id, instance.definition_id)

        # Validate authorization: only assignee or admin
        if task.assigned_to and task.assigned_to != completed_by:
            # Allow admin roles to complete any task
            user = await self._get_user(tenant_id, completed_by)
            if user and user.role not in {"owner", "admin"}:
                raise HTTPException(
                    status_code=403,
                    detail="Solo el asignado o un administrador puede completar esta tarea",
                )

        # Apply state transition
        StateMachine.transition_task(task, TaskStatus.COMPLETED)
        task.completed_by = completed_by
        task.form_data = form_data
        task.comments = comments

        # Merge form_data into instance variables for downstream access
        updated_vars = {**instance.variables, "form_data": form_data}
        instance.variables = updated_vars
        await self.db.flush()

        await self.publisher.emit_task_completed(task, instance)

        # Advance token
        new_tasks = []
        flow = BUILTIN_FLOWS.get(defn.key)
        if flow:
            new_tasks = await self._advance_token(instance, defn, flow, task, updated_vars)

        return task, new_tasks

    async def _advance_token(
        self,
        instance: ProcessInstance,
        defn: ProcessDefinition,
        flow: ProcessFlow,
        completed_task: ProcessTask,
        variables: dict,
    ) -> list[ProcessTask]:
        """
        Evaluate the outgoing sequence flows after completing a task.
        Creates successor task(s). If reaching an EndEvent → complete instance.
        """
        current_node = flow.get_node(completed_task.task_key)
        if not current_node:
            return []

        next_nodes = flow.next_nodes(completed_task.task_key, variables)
        new_tasks = []

        for node in next_nodes:
            if node.node_type == NodeType.END_EVENT:
                await self._complete_instance(instance, defn, variables)
                return new_tasks

            if node.node_type in {NodeType.EXCLUSIVE_GW, NodeType.PARALLEL_GW, NodeType.INCLUSIVE_GW}:
                # Auto-traverse gateway (no user action needed)
                gw_nexts = flow.next_nodes(node.key, variables)
                for gn in gw_nexts:
                    if gn.node_type == NodeType.END_EVENT:
                        await self._complete_instance(instance, defn, variables)
                        return new_tasks
                    t = await self._create_task_from_node(instance, defn, gn, flow, variables)
                    new_tasks.append(t)
            else:
                t = await self._create_task_from_node(instance, defn, node, flow, variables)
                new_tasks.append(t)

        return new_tasks

    # ── Cancel ────────────────────────────────────────────────────────────

    async def cancel_instance(
        self,
        tenant_id: uuid.UUID,
        instance_id: uuid.UUID,
        cancelled_by: uuid.UUID,
        reason: str,
    ) -> ProcessInstance:
        instance = await self._get_instance(tenant_id, instance_id)
        StateMachine.transition_instance(instance, InstanceStatus.CANCELLED)
        instance.variables = {**instance.variables, "cancel_reason": reason}

        # Cancel all active tasks
        active_tasks = (await self.db.execute(
            select(ProcessTask).where(
                ProcessTask.instance_id == instance_id,
                ProcessTask.status == TaskStatus.ACTIVE,
            )
        )).scalars().all()

        for task in active_tasks:
            StateMachine.transition_task(task, TaskStatus.CANCELLED)
            task.comments = f"Cancelado porque la instancia fue cancelada: {reason}"

        defn = await self._get_definition(tenant_id, instance.definition_id)
        await self.publisher.emit_instance_completed(instance, defn)
        logger.info("bpm.engine.cancelled", instance_id=str(instance_id), reason=reason)
        return instance

    # ── Task Assignment ────────────────────────────────────────────────────

    async def assign_task(
        self,
        tenant_id: uuid.UUID,
        task_id: uuid.UUID,
        assigned_to: uuid.UUID,
        assigned_by: uuid.UUID,
    ) -> ProcessTask:
        task, instance = await self._get_task_and_instance(tenant_id, task_id)

        if task.status not in {TaskStatus.PENDING, TaskStatus.ACTIVE}:
            raise HTTPException(
                status_code=409,
                detail=f"No se puede asignar una tarea en estado '{task.status}'",
            )

        old_assignee = task.assigned_to
        task.assigned_to = assigned_to
        if task.status == TaskStatus.PENDING:
            StateMachine.transition_task(task, TaskStatus.ACTIVE)

        await self.publisher.emit_task_assigned(task, instance)
        logger.info("bpm.task.assigned",
                    task_id=str(task_id),
                    from_user=str(old_assignee), to_user=str(assigned_to))
        return task

    # ── SLA Monitoring (called by Celery Beat) ─────────────────────────────

    async def check_sla_breaches(self, tenant_id: uuid.UUID) -> int:
        """
        Find all active tasks past their due_date and emit SLA_BREACHED events.
        Returns number of breached tasks found.
        """
        now = datetime.now(timezone.utc)
        overdue = (await self.db.execute(
            select(ProcessTask, ProcessInstance)
            .join(ProcessInstance, ProcessTask.instance_id == ProcessInstance.id)
            .where(
                ProcessTask.tenant_id == tenant_id,
                ProcessTask.status == TaskStatus.ACTIVE,
                ProcessTask.due_date < now,
                ProcessInstance.status == InstanceStatus.RUNNING,
            )
        )).all()

        breached = 0
        for task, instance in overdue:
            await self.publisher.emit_sla_breached(task, instance)
            breached += 1
            logger.warning("bpm.sla.breached",
                           task_id=str(task.id), task_key=task.task_key,
                           due_date=str(task.due_date),
                           hours_overdue=round(
                               (now - task.due_date).total_seconds() / 3600, 1))

        return breached

    # ── Instance Analytics ─────────────────────────────────────────────────

    async def get_instance_timeline(
        self, tenant_id: uuid.UUID, instance_id: uuid.UUID
    ) -> dict:
        """Full audit trail of a process instance with task history."""
        instance = await self._get_instance(tenant_id, instance_id)
        defn = await self._get_definition(tenant_id, instance.definition_id)

        tasks = (await self.db.execute(
            select(ProcessTask)
            .where(ProcessTask.instance_id == instance_id)
            .order_by(ProcessTask.created_at.asc())
        )).scalars().all()

        timeline = []
        for t in tasks:
            duration_h = None
            if t.completed_at and t.created_at:
                created = t.created_at
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                completed = t.completed_at
                duration_h = round((completed - created).total_seconds() / 3600, 2)

            within_sla = None
            if t.due_date and t.completed_at:
                within_sla = t.completed_at <= t.due_date

            timeline.append({
                "task_id":        str(t.id),
                "task_key":       t.task_key,
                "task_name":      t.task_name,
                "task_type":      t.task_type,
                "status":         t.status,
                "assigned_to":    str(t.assigned_to) if t.assigned_to else None,
                "created_at":     t.created_at.isoformat() if t.created_at else None,
                "completed_at":   t.completed_at.isoformat() if t.completed_at else None,
                "due_date":       t.due_date.isoformat() if t.due_date else None,
                "duration_hours": duration_h,
                "within_sla":     within_sla,
                "form_data":      t.form_data,
                "comments":       t.comments,
            })

        total_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t.status == TaskStatus.COMPLETED)
        sla_ok = sum(1 for t in tasks
                     if t.status == TaskStatus.COMPLETED
                     and t.due_date and t.completed_at
                     and t.completed_at <= t.due_date)
        sla_compliance = (round(sla_ok / completed_tasks * 100, 1) if completed_tasks else None)

        return {
            "instance_id":    str(instance_id),
            "process_key":    defn.key,
            "process_name":   defn.name,
            "business_key":   instance.business_key,
            "status":         instance.status,
            "started_at":     instance.started_at.isoformat(),
            "completed_at":   instance.completed_at.isoformat() if instance.completed_at else None,
            "variables":      instance.variables,
            "sla_compliance": sla_compliance,
            "total_tasks":    total_tasks,
            "completed_tasks":completed_tasks,
            "timeline":       timeline,
        }

    async def get_process_analytics(
        self, tenant_id: uuid.UUID, definition_id: Optional[uuid.UUID] = None,
        days: int = 30,
    ) -> dict:
        """Aggregate analytics: avg duration, SLA compliance, bottleneck tasks."""
        from sqlalchemy import case as sa_case, literal

        since = datetime.now(timezone.utc) - timedelta(days=days)
        q = select(ProcessInstance).where(
            ProcessInstance.tenant_id == tenant_id,
            ProcessInstance.started_at >= since,
        )
        if definition_id:
            q = q.where(ProcessInstance.definition_id == definition_id)

        instances = (await self.db.execute(q)).scalars().all()

        total_count      = len(instances)
        completed_count  = sum(1 for i in instances if i.status == InstanceStatus.COMPLETED)
        cancelled_count  = sum(1 for i in instances if i.status == InstanceStatus.CANCELLED)
        active_count     = sum(1 for i in instances if i.status == InstanceStatus.RUNNING)

        durations = []
        for i in instances:
            if i.status == InstanceStatus.COMPLETED and i.completed_at:
                started = i.started_at
                if started.tzinfo is None:
                    started = started.replace(tzinfo=timezone.utc)
                durations.append((i.completed_at - started).total_seconds() / 3600)

        avg_duration_h = round(sum(durations) / len(durations), 2) if durations else None

        # Task-level bottleneck analysis
        task_q = (
            select(
                ProcessTask.task_key,
                ProcessTask.task_name,
                func.count(ProcessTask.id).label("count"),
                func.avg(
                    func.extract("epoch", ProcessTask.completed_at - ProcessTask.created_at) / 3600
                ).label("avg_hours"),
                func.count(ProcessTask.id).filter(
                    ProcessTask.due_date.isnot(None),
                    ProcessTask.completed_at > ProcessTask.due_date
                ).label("sla_breaches"),
            )
            .where(
                ProcessTask.tenant_id == tenant_id,
                ProcessTask.status == TaskStatus.COMPLETED,
                ProcessTask.created_at >= since,
            )
            .group_by(ProcessTask.task_key, ProcessTask.task_name)
            .order_by(func.avg(
                func.extract("epoch", ProcessTask.completed_at - ProcessTask.created_at)
            ).desc())
        )
        tasks_rows = (await self.db.execute(task_q)).all()
        bottlenecks = [
            {
                "task_key":    r.task_key,
                "task_name":   r.task_name,
                "executions":  r.count,
                "avg_hours":   round(float(r.avg_hours or 0), 2),
                "sla_breaches":r.sla_breaches,
                "breach_rate": round(r.sla_breaches / r.count * 100, 1) if r.count else 0,
            }
            for r in tasks_rows
        ]

        return {
            "period_days":    days,
            "total_instances": total_count,
            "active":         active_count,
            "completed":      completed_count,
            "cancelled":      cancelled_count,
            "avg_duration_hours": avg_duration_h,
            "completion_rate_pct": round(completed_count / total_count * 100, 1) if total_count else 0,
            "bottleneck_tasks": bottlenecks[:10],
        }

    # ── Private Helpers ────────────────────────────────────────────────────

    async def _create_task_from_node(
        self,
        instance: ProcessInstance,
        defn: ProcessDefinition,
        node: FlowNode,
        flow: ProcessFlow,
        variables: dict,
    ) -> ProcessTask:
        """Create a ProcessTask row from a FlowNode definition."""
        due_date = None
        if node.sla_hours:
            due_date = datetime.now(timezone.utc) + timedelta(hours=node.sla_hours)

        # Auto-assign based on role: find first user with matching role
        assigned_to = None
        if node.assigned_role:
            user = (await self.db.execute(
                select(User).where(
                    User.tenant_id == instance.tenant_id,
                    User.role == node.assigned_role,
                    User.is_active == True,
                ).limit(1)
            )).scalar_one_or_none()
            if user:
                assigned_to = user.id

        status = (
            TaskStatus.ACTIVE if node.node_type in {NodeType.USER_TASK, NodeType.SERVICE_TASK}
            else TaskStatus.COMPLETED
        )

        task = ProcessTask(
            id=uuid.uuid4(),
            tenant_id=instance.tenant_id,
            instance_id=instance.id,
            task_key=node.key,
            task_name=node.name,
            task_type=node.node_type.value if isinstance(node.node_type, Enum) else node.node_type,
            status=status,
            assigned_to=assigned_to,
            due_date=due_date,
            form_data={
                "schema": node.form_schema,
                "variables_snapshot": variables,
            } if node.form_schema else {},
        )
        self.db.add(task)
        await self.db.flush()

        # Auto-complete service tasks immediately
        if node.node_type == NodeType.SERVICE_TASK:
            await self._execute_service_task(task, instance, node, variables)
            StateMachine.transition_task(task, TaskStatus.COMPLETED)
            await self.db.flush()
            # Recurse: advance token past this service task
            outgoing = await self._advance_token(instance, defn, flow, task, variables)

        elif assigned_to:
            await self.publisher.emit_task_assigned(task, instance)

        return task

    async def _execute_service_task(
        self,
        task: ProcessTask,
        instance: ProcessInstance,
        node: FlowNode,
        variables: dict,
    ) -> None:
        """Execute built-in service task functions."""
        fn = node.service_fn
        if fn == "notify_supplier_approved":
            logger.info("bpm.service.notify_supplier_approved",
                        business_key=instance.business_key)
            instance.variables = {**instance.variables, "outcome": "approved"}
        elif fn == "notify_rejection":
            logger.info("bpm.service.notify_rejection",
                        business_key=instance.business_key)
            instance.variables = {**instance.variables, "outcome": "rejected"}
        elif fn == "notify_customer_approved":
            logger.info("bpm.service.customer_approved",
                        business_key=instance.business_key)
            instance.variables = {**instance.variables, "outcome": "approved"}
        elif fn == "notify_customer_rejected":
            logger.info("bpm.service.customer_rejected",
                        business_key=instance.business_key)
            instance.variables = {**instance.variables, "outcome": "rejected"}
        elif fn == "process_expense_payment":
            logger.info("bpm.service.expense_payment",
                        business_key=instance.business_key)
            instance.variables = {**instance.variables, "payment_processed": True}
        else:
            logger.warning("bpm.service.unknown_fn", fn=fn)

        task.form_data = {"service_fn": fn, "executed_at": datetime.now(timezone.utc).isoformat()}
        task.comments = f"Service task ejecutado automáticamente: {fn}"

    async def _complete_instance(
        self,
        instance: ProcessInstance,
        defn: ProcessDefinition,
        variables: dict,
    ) -> None:
        StateMachine.transition_instance(instance, InstanceStatus.COMPLETED)
        await self.publisher.emit_instance_completed(instance, defn)
        logger.info("bpm.engine.completed",
                    instance_id=str(instance.id),
                    outcome=variables.get("outcome", "completed"))

    async def _create_generic_task(self, instance: ProcessInstance, name: str) -> ProcessTask:
        task = ProcessTask(
            id=uuid.uuid4(),
            tenant_id=instance.tenant_id,
            instance_id=instance.id,
            task_key="task_1",
            task_name=name,
            task_type=NodeType.USER_TASK.value,
            status=TaskStatus.ACTIVE,
        )
        self.db.add(task)
        await self.db.flush()
        return task

    async def _get_definition(
        self, tenant_id: uuid.UUID, definition_id: uuid.UUID
    ) -> ProcessDefinition:
        row = (await self.db.execute(
            select(ProcessDefinition).where(
                ProcessDefinition.id == definition_id,
                ProcessDefinition.tenant_id == tenant_id,
                ProcessDefinition.is_active == True,
            )
        )).scalar_one_or_none()
        if not row:
            raise HTTPException(status_code=404, detail="Definición de proceso no encontrada")
        return row

    async def _get_instance(
        self, tenant_id: uuid.UUID, instance_id: uuid.UUID
    ) -> ProcessInstance:
        row = (await self.db.execute(
            select(ProcessInstance).where(
                ProcessInstance.id == instance_id,
                ProcessInstance.tenant_id == tenant_id,
            )
        )).scalar_one_or_none()
        if not row:
            raise HTTPException(status_code=404, detail="Instancia de proceso no encontrada")
        return row

    async def _get_task_and_instance(
        self, tenant_id: uuid.UUID, task_id: uuid.UUID
    ) -> tuple[ProcessTask, ProcessInstance]:
        row = (await self.db.execute(
            select(ProcessTask, ProcessInstance)
            .join(ProcessInstance, ProcessTask.instance_id == ProcessInstance.id)
            .where(
                ProcessTask.id == task_id,
                ProcessTask.tenant_id == tenant_id,
            )
        )).one_or_none()
        if not row:
            raise HTTPException(status_code=404, detail="Tarea no encontrada")
        return row

    async def _get_user(
        self, tenant_id: uuid.UUID, user_id: uuid.UUID
    ) -> Optional[User]:
        return (await self.db.execute(
            select(User).where(User.id == user_id, User.tenant_id == tenant_id)
        )).scalar_one_or_none()


# ══════════════════════════════════════════════════════════════════════════════
# ── 6. Celery Tasks (SLA Monitoring) ─────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

def register_celery_tasks(celery_app):
    """Register BPM Celery tasks. Call from celery_app configuration."""

    @celery_app.task(name="bpm.check_sla_all_tenants", queue="bpm")
    def check_sla_all_tenants():
        """
        Celery Beat task — runs every hour.
        Checks SLA breaches across ALL active tenants.
        """
        import asyncio
        from app.core.database import get_sync_db
        from app.models import Tenant

        async def _run():
            from app.core.database import async_session_factory
            async with async_session_factory() as db:
                tenants = (await db.execute(
                    select(Tenant).where(Tenant.is_active == True)
                )).scalars().all()

                total_breaches = 0
                for tenant in tenants:
                    engine = BpmEngine(db)
                    breaches = await engine.check_sla_breaches(tenant.id)
                    total_breaches += breaches
                    if breaches:
                        logger.warning("bpm.sla.tenant_summary",
                                       tenant=tenant.slug, breaches=breaches)

                await db.commit()
                logger.info("bpm.sla.check_complete", total_breaches=total_breaches)
                return total_breaches

        return asyncio.get_event_loop().run_until_complete(_run())

    @celery_app.task(name="bpm.start_process_async", queue="bpm", bind=True)
    def start_process_async(self, tenant_id: str, definition_id: str,
                            started_by: str, variables: dict,
                            business_key: str = None):
        """Async process start — triggered by ERP events (e.g., PurchaseOrderCreated)."""
        import asyncio

        async def _run():
            from app.core.database import async_session_factory
            from app.core.cache import get_redis
            async with async_session_factory() as db:
                redis = await get_redis()
                publisher = EventPublisher(redis)
                engine = BpmEngine(db, publisher)
                instance = await engine.start_process(
                    tenant_id=uuid.UUID(tenant_id),
                    definition_id=uuid.UUID(definition_id),
                    started_by=uuid.UUID(started_by),
                    variables=variables,
                    business_key=business_key,
                )
                await db.commit()
                return str(instance.id)

        try:
            return asyncio.get_event_loop().run_until_complete(_run())
        except Exception as exc:
            logger.error("bpm.start_async.failed", error=str(exc))
            raise self.retry(exc=exc, countdown=60, max_retries=3)
