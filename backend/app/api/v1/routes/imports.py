from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import uuid

from app.core.database import get_db
from app.core.security import require_permission
from app.models import ImportJob
from app.schemas import ImportJobOut
from app.services.import_service import ImportService

router = APIRouter()

ALLOWED_MODULES = {"accounts", "customers", "invoices", "journals", "bsc", "budget"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


@router.post("/upload", response_model=ImportJobOut, status_code=201)
async def upload_import(
    module: str = Form(...),
    sheet_name: str | None = Form(None),
    file: UploadFile = File(...),
    current_user=Depends(require_permission("import:run")),
    db: AsyncSession = Depends(get_db),
):
    """Upload Excel/CSV file and process import for the given module."""
    if module not in ALLOWED_MODULES:
        raise HTTPException(400, f"Módulo inválido. Válidos: {ALLOWED_MODULES}")

    if not file.filename.lower().endswith((".xlsx", ".xls", ".csv")):
        raise HTTPException(400, "Formato no soportado. Use .xlsx, .xls o .csv")

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(413, "Archivo demasiado grande (máx 10 MB)")

    service = ImportService(db, current_user._tenant_id, current_user.id)
    job = await service.process_file(file.filename, content, module, sheet_name)
    return ImportJobOut.model_validate(job)


@router.get("/jobs", response_model=list[ImportJobOut])
async def list_import_jobs(
    limit: int = Query(20, le=100),
    current_user=Depends(require_permission("import:run")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ImportJob)
        .where(ImportJob.tenant_id == current_user._tenant_id)
        .order_by(ImportJob.created_at.desc())
        .limit(limit)
    )
    return [ImportJobOut.model_validate(j) for j in result.scalars().all()]


@router.get("/jobs/{job_id}", response_model=ImportJobOut)
async def get_import_job(
    job_id: uuid.UUID,
    current_user=Depends(require_permission("import:run")),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(ImportJob, job_id)
    if not job or job.tenant_id != current_user._tenant_id:
        raise HTTPException(404, "Job no encontrado")
    return ImportJobOut.model_validate(job)
