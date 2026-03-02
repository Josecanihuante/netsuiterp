# NexusERP — Sistema ERP/BSC Multi-tenant

Stack completo desplegable en Vercel (frontend) + Railway/Render/Fly.io (backend) con PostgreSQL.

## Arquitectura

```
nexuserp/
├── frontend/          # Next.js 14 (App Router) → Vercel
├── backend/           # FastAPI → Railway / Render / Fly.io
└── infra/             # Docker Compose local, scripts DB
```

### Frontend (Next.js 14)
- App Router + Server Components
- NextAuth.js (JWT + OAuth) con RBAC
- TanStack Query para data fetching
- Shadcn/ui + Tailwind CSS
- Multi-tenant: `company_id` en cada request

### Backend (FastAPI)
- Python 3.11 + FastAPI + SQLAlchemy 2.0
- PostgreSQL con Row-Level Security (RLS)
- Alembic migraciones
- Pydantic v2 schemas
- JWT (access + refresh tokens)
- Audit log en cada mutación

### Base de Datos
- **OLTP**: PostgreSQL (transaccional)
- **OLAP/BSC**: Star schema en el mismo Postgres (escalar a ClickHouse/BigQuery si >10M rows)
- Multi-tenant: `tenant_id UUID` en todas las tablas + RLS policies

### Seguridad
- RBAC: roles `owner`, `admin`, `accountant`, `analyst`, `viewer`
- Row-Level Security en PostgreSQL
- Audit trail: tabla `audit_log` con user, action, before/after JSON
- Rate limiting por tenant
- MFA/SSO: preparado (NextAuth providers)

## Quick Start Local

```bash
# 1. Clonar y setup
cp infra/.env.example infra/.env
# Editar .env con tus credenciales

# 2. Levantar DB + backend
cd infra && docker compose up -d

# 3. Frontend
cd frontend && npm install && npm run dev

# 4. Backend (si no usas Docker)
cd backend && pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

## Deploy en Vercel

```bash
cd frontend
vercel --prod
# Configurar variables de entorno en Vercel dashboard:
# NEXTAUTH_SECRET, NEXTAUTH_URL, NEXT_PUBLIC_API_URL
```

## Variables de entorno

Ver `infra/.env.example` para lista completa.
