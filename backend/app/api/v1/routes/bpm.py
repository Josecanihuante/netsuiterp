"""
bpm.py — BPM REST API (powered by BpmEngine)
NexusERP · Developer Backend · 2026-03-09

Routes connect HTTP layer → BpmEngine service.
The engine enforces state machines, evaluates gateways, assigns tasks and
publishes domain events to Redis Pub/Sub.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func as sqlfunc
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_permission
from app.models import ProcessDefinition, ProcessInstance, ProcessTask
from app.services.bpm_engine import BpmEngine, EventPublisher, BUILTIN_FLOWS

router = APIRouter()


# ══════════════════════════════════════════════════════════════════════════════
# ── Schemas ───────────────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

class _Base(BaseModel):
    model_config = {"from_attributes": True}


class ProcessDefinitionCreate(_Base):
    key:         str  = Field(..., min_length=2, max_length=100)
    name:        str  = Field(..., min_length=2, max_length=200)
    description: Optional[str] = None
    bpmn_xml:    Optional[str] = None
    category:    Optional[str] = None


class ProcessDefinitionOut(_Base):
    id:          uuid.UUID
    key:         str
    name:        str
    description: Optional[str]
    version:     int
    category:    Optional[str]
    is_active:   bool
    has_builtin_flow: bool = False
    created_at:  datetime


class StartInstanceIn(_Base):
    definition_id: uuid.UUID
    business_key:  Optional[str] = None
    variables:     dict          = Field(default_factory=dict)


class ProcessInstanceOut(_Base):
    id:            uuid.UUID
    definition_id: uuid.UUID
    business_key:  Optional[str]
    status:        str
    started_at:    datetime
    completed_at:  Optional[datetime]
    variables:     dict


class ProcessTaskOut(_Base):
    id:           uuid.UUID
    instance_id:  uuid.UUID
    task_key:     str
    task_name:    str
    task_type:    str
    status:       str
    assigned_to:  Optional[uuid.UUID]
    due_date:     Optional[datetime]
    completed_at: Optional[datetime]
    form_data:    dict
    comments:     Optional[str]
    created_at:   datetime


class CompleteTaskIn(_Base):
    form_data: dict          = Field(default_factory=dict)
    comments:  Optional[str] = None


class AssignTaskIn(_Base):
    assigned_to: uuid.UUID


class CancelInstanceIn(_Base):
    reason: str = Field(..., min_length=5, max_length=300)


class ProcessStats(_Base):
    total_definitions:    int
    active_instances:     int
    completed_instances:  int
    cancelled_instances:  int
    pending_tasks:        int
    completed_tasks_today:int
    builtin_flows:        list[str]


# ══════════════════════════════════════════════════════════════════════════════
# ── Process Definitions ───────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/definitions", response_model=list[ProcessDefinitionOut],
            summary="Listar Definiciones de Proceso")
async def list_definitions(
    include_inactive: bool = False,
    current_user=Depends(require_permission("bpm:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna todas las definiciones BPMN activas del tenant.
    Incluye indicador `has_builtin_flow` para saber si el motor lo puede ejecutar.
    """
    q = select(ProcessDefinition).where(
        ProcessDefinition.tenant_id == current_user._tenant_id,
    )
    if not include_inactive:
        q = q.where(ProcessDefinition.is_active == True)
    q = q.order_by(ProcessDefinition.name)
    rows = (await db.execute(q)).scalars().all()

    result = []
    for r in rows:
        out = ProcessDefinitionOut.model_validate(r)
        out.has_builtin_flow = r.key in BUILTIN_FLOWS
        result.append(out)
    return result


@router.get("/definitions/{definition_id}", response_model=ProcessDefinitionOut,
            summary="Obtener Definición de Proceso")
async def get_definition(
    definition_id: uuid.UUID,
    current_user=Depends(require_permission("bpm:read")),
    db: AsyncSession = Depends(get_db),
):
    defn = await _get_definition_or_404(db, definition_id, current_user._tenant_id)
    out = ProcessDefinitionOut.model_validate(defn)
    out.has_builtin_flow = defn.key in BUILTIN_FLOWS
    return out


@router.post("/definitions", response_model=ProcessDefinitionOut, status_code=201,
             summary="Crear / Versionar Definición de Proceso")
async def create_definition(
    data: ProcessDefinitionCreate,
    current_user=Depends(require_permission("bpm:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Crea una nueva definición. Si ya existe una con el mismo `key`, incrementa la versión.
    Solo la versión más reciente y activa puede instanciarse.
    """
    existing = (await db.execute(
        select(ProcessDefinition)
        .where(ProcessDefinition.tenant_id == current_user._tenant_id,
               ProcessDefinition.key == data.key)
        .order_by(ProcessDefinition.version.desc())
        .limit(1)
    )).scalar_one_or_none()
    version = (existing.version + 1) if existing else 1

    defn = ProcessDefinition(
        id=uuid.uuid4(),
        tenant_id=current_user._tenant_id,
        created_by=current_user.id,
        version=version,
        **data.model_dump(),
    )
    db.add(defn)
    await db.commit()
    await db.refresh(defn)
    out = ProcessDefinitionOut.model_validate(defn)
    out.has_builtin_flow = defn.key in BUILTIN_FLOWS
    return out


@router.put("/definitions/{definition_id}", response_model=ProcessDefinitionOut,
            summary="Actualizar Definición de Proceso")
async def update_definition(
    definition_id: uuid.UUID,
    data: ProcessDefinitionCreate,
    current_user=Depends(require_permission("bpm:write")),
    db: AsyncSession = Depends(get_db),
):
    defn = await _get_definition_or_404(db, definition_id, current_user._tenant_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(defn, k, v)
    await db.commit()
    await db.refresh(defn)
    out = ProcessDefinitionOut.model_validate(defn)
    out.has_builtin_flow = defn.key in BUILTIN_FLOWS
    return out


@router.delete("/definitions/{definition_id}", status_code=204,
               summary="Desactivar Definición de Proceso")
async def deactivate_definition(
    definition_id: uuid.UUID,
    current_user=Depends(require_permission("bpm:write")),
    db: AsyncSession = Depends(get_db),
):
    defn = await _get_definition_or_404(db, definition_id, current_user._tenant_id)
    defn.is_active = False
    await db.commit()


# ══════════════════════════════════════════════════════════════════════════════
# ── Process Instances ─────────────────────────────────════════════════════════
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/instances", summary="Listar Instancias de Proceso")
async def list_instances(
    status:        Optional[str]       = Query(None, pattern="^(running|completed|cancelled|error)$"),
    definition_id: Optional[uuid.UUID] = None,
    business_key:  Optional[str]       = None,
    skip:          int                 = Query(0, ge=0),
    limit:         int                 = Query(50, ge=1, le=200),
    current_user=Depends(require_permission("bpm:read")),
    db: AsyncSession = Depends(get_db),
):
    q = select(ProcessInstance).where(
        ProcessInstance.tenant_id == current_user._tenant_id,
    )
    if status:
        q = q.where(ProcessInstance.status == status)
    if definition_id:
        q = q.where(ProcessInstance.definition_id == definition_id)
    if business_key:
        q = q.where(ProcessInstance.business_key == business_key)

    total = (await db.execute(
        select(sqlfunc.count()).select_from(q.subquery())
    )).scalar_one()

    q = q.order_by(ProcessInstance.started_at.desc()).offset(skip).limit(limit)
    rows = (await db.execute(q)).scalars().all()

    return {
        "items": [ProcessInstanceOut.model_validate(r) for r in rows],
        "total": total,
        "skip": skip,
        "limit": limit,
    }


@router.post("/instances", response_model=ProcessInstanceOut, status_code=201,
             summary="Iniciar Instancia de Proceso")
async def start_instance(
    data: StartInstanceIn,
    current_user=Depends(require_permission("bpm:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Inicia una nueva instancia del proceso. El motor BPM:
    1. Valida la definición y su flow
    2. Avanza el token desde el StartEvent hasta la primera tarea de usuario
    3. Asigna la tarea según el role configurado en el flow
    4. Calcula el SLA deadline
    5. Publica el evento INSTANCE_STARTED a Redis
    """
    engine = BpmEngine(db)
    instance = await engine.start_process(
        tenant_id=current_user._tenant_id,
        definition_id=data.definition_id,
        started_by=current_user.id,
        variables=data.variables,
        business_key=data.business_key,
    )
    await db.commit()
    await db.refresh(instance)
    return ProcessInstanceOut.model_validate(instance)


@router.get("/instances/{instance_id}", response_model=ProcessInstanceOut,
            summary="Obtener Instancia de Proceso")
async def get_instance(
    instance_id: uuid.UUID,
    current_user=Depends(require_permission("bpm:read")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_instance_or_404(db, instance_id, current_user._tenant_id)
    return ProcessInstanceOut.model_validate(row)


@router.get("/instances/{instance_id}/timeline",
            summary="Timeline completo de una Instancia (audit trail)")
async def get_instance_timeline(
    instance_id: uuid.UUID,
    current_user=Depends(require_permission("bpm:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna el historial completo de tareas, con tiempos, SLA compliance y variables.
    Equivale al audit trail del proceso.
    """
    engine = BpmEngine(db)
    return await engine.get_instance_timeline(current_user._tenant_id, instance_id)


@router.post("/instances/{instance_id}/cancel",
             response_model=ProcessInstanceOut,
             summary="Cancelar Instancia de Proceso")
async def cancel_instance(
    instance_id: uuid.UUID,
    data: CancelInstanceIn,
    current_user=Depends(require_permission("bpm:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Cancela una instancia running. El motor:
    1. Valida la transición: running → cancelled
    2. Cancela todas las tareas activas
    3. Publica INSTANCE_COMPLETED con outcome=cancelled
    """
    engine = BpmEngine(db)
    instance = await engine.cancel_instance(
        tenant_id=current_user._tenant_id,
        instance_id=instance_id,
        cancelled_by=current_user.id,
        reason=data.reason,
    )
    await db.commit()
    await db.refresh(instance)
    return ProcessInstanceOut.model_validate(instance)


# ══════════════════════════════════════════════════════════════════════════════
# ── Tasks ─────────────────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/tasks", summary="Bandeja de Tareas (Task Inbox)")
async def list_tasks(
    my_tasks:   bool           = Query(False, description="Solo mis tareas asignadas"),
    status:     Optional[str]  = Query("active", pattern="^(pending|active|completed|cancelled|error)$"),
    instance_id:Optional[uuid.UUID] = None,
    skip:       int            = Query(0, ge=0),
    limit:      int            = Query(50, ge=1, le=200),
    current_user=Depends(require_permission("bpm:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Task Inbox. Filtra por estado, instancia o usuario asignado.
    Incluye semáforo de urgencia basado en due_date.
    """
    q = select(ProcessTask).where(
        ProcessTask.tenant_id == current_user._tenant_id,
    )
    if my_tasks:
        q = q.where(ProcessTask.assigned_to == current_user.id)
    if status:
        q = q.where(ProcessTask.status == status)
    if instance_id:
        q = q.where(ProcessTask.instance_id == instance_id)

    total = (await db.execute(
        select(sqlfunc.count()).select_from(q.subquery())
    )).scalar_one()

    q = q.order_by(ProcessTask.due_date.asc().nullslast(),
                   ProcessTask.created_at.asc()).offset(skip).limit(limit)
    rows = (await db.execute(q)).scalars().all()

    now = datetime.now(timezone.utc)
    items = []
    for t in rows:
        out = ProcessTaskOut.model_validate(t).model_dump()
        # Urgency traffic light based on SLA
        if t.due_date:
            hours_left = (t.due_date - now).total_seconds() / 3600
            if hours_left < 0:
                out["urgency"] = "R"        # vencida
            elif hours_left < 4:
                out["urgency"] = "Y"        # crítica
            else:
                out["urgency"] = "G"        # en tiempo
        else:
            out["urgency"] = "N/A"
        items.append(out)

    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.get("/tasks/{task_id}", summary="Obtener Tarea por ID")
async def get_task(
    task_id: uuid.UUID,
    current_user=Depends(require_permission("bpm:read")),
    db: AsyncSession = Depends(get_db),
):
    task = await _get_task_or_404(db, task_id, current_user._tenant_id)
    return ProcessTaskOut.model_validate(task)


@router.post("/tasks/{task_id}/complete",
             summary="Completar Tarea y Avanzar el Proceso")
async def complete_task(
    task_id: uuid.UUID,
    data: CompleteTaskIn,
    current_user=Depends(require_permission("bpm:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Completa una tarea de usuario. El motor BPM:
    1. Valida la transición: active → completed
    2. Fusiona form_data en las variables del proceso
    3. Evalúa gateways y condicionales para determinar la siguiente tarea
    4. Crea la(s) tarea(s) siguiente(s) con SLA asignado
    5. Si llega a EndEvent → cierra la instancia
    6. Publica TASK_COMPLETED a Redis (consumido por BSC para KPI P-002)
    """
    engine = BpmEngine(db)
    completed_task, new_tasks = await engine.complete_task(
        tenant_id=current_user._tenant_id,
        task_id=task_id,
        completed_by=current_user.id,
        form_data=data.form_data,
        comments=data.comments,
    )
    await db.commit()
    await db.refresh(completed_task)

    return {
        "completed_task": ProcessTaskOut.model_validate(completed_task),
        "new_tasks_created": [ProcessTaskOut.model_validate(t) for t in new_tasks],
        "tasks_created_count": len(new_tasks),
    }


@router.put("/tasks/{task_id}/assign",
            summary="Asignar / Reasignar Tarea")
async def assign_task(
    task_id: uuid.UUID,
    data: AssignTaskIn,
    current_user=Depends(require_permission("bpm:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Asigna o reasigna una tarea. Si estaba en pending, la activa automáticamente.
    Publica TASK_ASSIGNED a Redis.
    """
    engine = BpmEngine(db)
    task = await engine.assign_task(
        tenant_id=current_user._tenant_id,
        task_id=task_id,
        assigned_to=data.assigned_to,
        assigned_by=current_user.id,
    )
    await db.commit()
    await db.refresh(task)
    return ProcessTaskOut.model_validate(task)


# ══════════════════════════════════════════════════════════════════════════════
# ── Analytics & Stats ─────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/stats", response_model=ProcessStats,
            summary="Estadísticas Generales de BPM")
async def get_bpm_stats(
    current_user=Depends(require_permission("bpm:read")),
    db: AsyncSession = Depends(get_db),
):
    tid   = current_user._tenant_id
    today = datetime.now(timezone.utc).date()

    total_def        = (await db.execute(select(sqlfunc.count(ProcessDefinition.id)).where(
        ProcessDefinition.tenant_id == tid, ProcessDefinition.is_active == True))).scalar_one()
    active_inst      = (await db.execute(select(sqlfunc.count(ProcessInstance.id)).where(
        ProcessInstance.tenant_id == tid, ProcessInstance.status == "running"))).scalar_one()
    completed_inst   = (await db.execute(select(sqlfunc.count(ProcessInstance.id)).where(
        ProcessInstance.tenant_id == tid, ProcessInstance.status == "completed"))).scalar_one()
    cancelled_inst   = (await db.execute(select(sqlfunc.count(ProcessInstance.id)).where(
        ProcessInstance.tenant_id == tid, ProcessInstance.status == "cancelled"))).scalar_one()
    pending_tasks    = (await db.execute(select(sqlfunc.count(ProcessTask.id)).where(
        ProcessTask.tenant_id == tid, ProcessTask.status == "active"))).scalar_one()
    completed_today  = (await db.execute(select(sqlfunc.count(ProcessTask.id)).where(
        ProcessTask.tenant_id == tid,
        ProcessTask.status == "completed",
        sqlfunc.date(ProcessTask.completed_at) == today))).scalar_one()

    return ProcessStats(
        total_definitions=total_def,
        active_instances=active_inst,
        completed_instances=completed_inst,
        cancelled_instances=cancelled_inst,
        pending_tasks=pending_tasks,
        completed_tasks_today=completed_today,
        builtin_flows=list(BUILTIN_FLOWS.keys()),
    )


@router.get("/analytics", summary="Analytics de Procesos (SLA, Duración, Cuellos de Botella)")
async def get_process_analytics(
    definition_id: Optional[uuid.UUID] = None,
    days:          int                 = Query(30, ge=7, le=365),
    current_user=Depends(require_permission("bpm:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Agrega métricas de todos los procesos en los últimos N días:
    - Tasa de completado / cancelación
    - Duración promedio end-to-end
    - Top 10 tareas cuello de botella por tiempo promedio y SLA breach rate
    """
    engine = BpmEngine(db)
    return await engine.get_process_analytics(
        tenant_id=current_user._tenant_id,
        definition_id=definition_id,
        days=days,
    )


@router.get("/sla/overdue", summary="Tareas Vencidas (SLA Breached)")
async def get_overdue_tasks(
    current_user=Depends(require_permission("bpm:read")),
    db: AsyncSession = Depends(get_db),
):
    """Retorna todas las tareas activas que superaron su due_date."""
    now = datetime.now(timezone.utc)
    rows = (await db.execute(
        select(ProcessTask)
        .where(
            ProcessTask.tenant_id == current_user._tenant_id,
            ProcessTask.status == "active",
            ProcessTask.due_date < now,
        )
        .order_by(ProcessTask.due_date.asc())
    )).scalars().all()

    items = []
    for t in rows:
        hours_overdue = round((now - t.due_date).total_seconds() / 3600, 1) if t.due_date else 0
        items.append({
            **ProcessTaskOut.model_validate(t).model_dump(),
            "hours_overdue": hours_overdue,
            "urgency": "R",
        })
    return {"items": items, "count": len(items)}


@router.get("/flows", summary="Listar Flows Built-in disponibles")
async def list_builtin_flows(
    current_user=Depends(require_permission("bpm:read")),
):
    """Retorna los procesos definidos en código con sus nodos y flujos."""
    result = []
    for key, flow in BUILTIN_FLOWS.items():
        result.append({
            "key": flow.key,
            "nodes": [
                {
                    "key":       n.key,
                    "name":      n.name,
                    "node_type": n.node_type.value if hasattr(n.node_type, "value") else n.node_type,
                    "sla_hours": n.sla_hours,
                    "assigned_role": n.assigned_role,
                    "has_form":  bool(n.form_schema),
                }
                for n in flow.nodes
            ],
            "flows": [
                {
                    "source":    f.source,
                    "target":    f.target,
                    "condition": f.condition,
                }
                for f in flow.flows
            ],
        })
    return result


# ══════════════════════════════════════════════════════════════════════════════
# ── Helpers ───────────────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

async def _get_definition_or_404(
    db: AsyncSession, definition_id: uuid.UUID, tenant_id: uuid.UUID
) -> ProcessDefinition:
    row = (await db.execute(
        select(ProcessDefinition).where(
            ProcessDefinition.id == definition_id,
            ProcessDefinition.tenant_id == tenant_id,
        )
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Definición de proceso no encontrada")
    return row


async def _get_instance_or_404(
    db: AsyncSession, instance_id: uuid.UUID, tenant_id: uuid.UUID
) -> ProcessInstance:
    row = (await db.execute(
        select(ProcessInstance).where(
            ProcessInstance.id == instance_id,
            ProcessInstance.tenant_id == tenant_id,
        )
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Instancia de proceso no encontrada")
    return row


async def _get_task_or_404(
    db: AsyncSession, task_id: uuid.UUID, tenant_id: uuid.UUID
) -> ProcessTask:
    row = (await db.execute(
        select(ProcessTask).where(
            ProcessTask.id == task_id,
            ProcessTask.tenant_id == tenant_id,
        )
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Tarea no encontrada")
    return row
