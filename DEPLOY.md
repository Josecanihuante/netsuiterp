# NexusERP — Guía de Deploy en Vercel

## Stack
- **Frontend + API:** Next.js 15 (App Router) → Vercel
- **ORM:** Prisma 5 + PostgreSQL (Neon / Supabase / Railway)
- **Auth:** JWT httpOnly cookies + RBAC multi-tenant
- **DB:** PostgreSQL con multi-tenant (tenant_id en cada tabla)

---

## Paso 1 — Base de datos PostgreSQL (Neon — recomendado, free tier)

1. Ir a [neon.tech](https://neon.tech) → crear cuenta → crear proyecto
2. En el panel de Neon:
   - Project name: `nexuserp`
   - Region: `US East (Ohio)` ← más cercano a Vercel iad1
3. Copiar las dos URLs:
   - **DATABASE_URL** → Connection pooling URL (empieza con `postgresql://...?pgbouncer=true`)
   - **DIRECT_URL** → Direct connection URL (sin pgbouncer, para migraciones)

---

## Paso 2 — Repositorio GitHub

```bash
cd nexuserp
git init
git add .
git commit -m "feat: NexusERP initial commit — Next.js + Prisma + PostgreSQL"
git remote add origin https://github.com/TU_USUARIO/nexuserp.git
git push -u origin main
```

---

## Paso 3 — Deploy en Vercel

1. Ir a [vercel.com](https://vercel.com) → Import Git Repository
2. Seleccionar el repo `nexuserp`
3. Framework: **Next.js** (auto-detectado)
4. **Build Command:** `prisma generate && next build`
5. **Output Directory:** `.next`

### Variables de entorno en Vercel (Settings → Environment Variables)

Agregar todas estas variables:

```
DATABASE_URL=postgresql://USER:PASS@HOST/nexuserp?sslmode=require&pgbouncer=true
DIRECT_URL=postgresql://USER:PASS@HOST/nexuserp?sslmode=require
JWT_SECRET=genera_con_openssl_rand_base64_32_aqui_minimo_32_caracteres
JWT_EXPIRES_IN=15m
REFRESH_TOKEN_SECRET=otro_secreto_diferente_32_chars_minimo
REFRESH_TOKEN_EXPIRES_IN=7d
NEXT_PUBLIC_APP_URL=https://TU-APP.vercel.app
NODE_ENV=production
```

**Generar secretos seguros:**
```bash
openssl rand -base64 32  # para JWT_SECRET
openssl rand -base64 32  # para REFRESH_TOKEN_SECRET
```

---

## Paso 4 — Migración y Seed de base de datos

### Opción A: Desde tu máquina local (recomendado)

```bash
# 1. Copiar .env
cp .env.example .env
# Llenar DATABASE_URL y DIRECT_URL con las URLs de Neon

# 2. Instalar dependencias
npm install

# 3. Generar cliente Prisma
npm run db:generate

# 4. Ejecutar migración (crea todas las tablas)
npm run db:migrate
# Si es primera vez, puedes usar db:push para desarrollo:
# npx prisma db push

# 5. Cargar seed con datos reales de Chile 2025
npm run db:seed
```

### Opción B: Usar Prisma Studio para verificar
```bash
npm run db:studio
# Abre http://localhost:5555
```

---

## Paso 5 — Verificar el deploy

1. Acceder a `https://TU-APP.vercel.app`
2. Será redirigido a `/login`
3. Ingresar con:
   - **Slug empresa:** `demo-chile`
   - **Email:** `admin@nexuserp.demo`
   - **Contraseña:** `demo1234`
4. Deberías ver el Dashboard BSC con los datos de Chile 2025

---

## Troubleshooting común

### Error: `PrismaClientInitializationError`
- Verificar que `DATABASE_URL` y `DIRECT_URL` estén seteadas en Vercel
- Asegurarse de que `?sslmode=require` esté al final de la URL

### Error: `Module not found: bcryptjs`
- Verificar que `bcryptjs` esté en `dependencies` (no devDependencies)
- Ejecutar `npm install` nuevamente

### Error en build: `Cannot find module '@prisma/client'`
- El Build Command debe ser: `prisma generate && next build`
- Verificar en Vercel Settings → Build & Development Settings

### Tablas no existen (`P2021: The table does not exist`)
- Ejecutar `npm run db:migrate` desde local apuntando a la DB de producción
- O en Vercel dashboard, ir a Functions y verificar los logs

### Cookie SameSite en producción
- El middleware usa `sameSite: "lax"` que funciona correctamente en Vercel
- Si usas dominio custom, asegurarse de que HTTPS esté activo

---

## Arquitectura de seguridad

```
Request → Vercel Edge (middleware.ts)
  └─ Verifica JWT en httpOnly cookie
  └─ Inyecta x-tenant-id, x-user-id, x-user-role en headers
  └─ API Routes leen headers (no pueden ser falsificados por cliente)
     └─ Prisma queries siempre filtran por tenantId
        → Multi-tenant isolation garantizada
```

### RBAC por módulo

| Rol          | Cuentas | Clientes | Facturas | Asientos | Presupuesto | BSC       | Importar  | Auditoría |
|-------------|---------|----------|----------|----------|-------------|-----------|-----------|-----------|
| SUPER_ADMIN | R/W     | R/W      | R/W      | R/W/POST | R/W         | R/W/CONF  | R/W       | R         |
| ADMIN       | R/W     | R/W      | R/W      | R/W/POST | R/W         | R/W/CONF  | R/W       | R         |
| CFO         | R       | R        | R        | R/POST   | R/W         | R/W/CONF  | R/W       | R         |
| ACCOUNTANT  | R/W     | R/W      | R/W      | R/W/POST | R           | R         | R/W       | —         |
| ANALYST     | R       | R        | R        | R        | R           | R         | R         | —         |
| SALES       | —       | R/W      | R/W      | —        | —           | R         | —         | —         |
| READ_ONLY   | R       | R        | R        | R        | R           | R         | —         | —         |

---

## Multi-tenant: agregar nueva empresa

```bash
# Seed manual vía Prisma Studio, o mediante API:
POST /api/admin/tenants  (requiere SUPER_ADMIN)
{
  "slug": "mi-empresa",
  "name": "Mi Empresa SpA",
  "currency": "CLP",
  "country": "CL"
}
```

---

## Estructura del proyecto

```
nexuserp/
├── app/
│   ├── api/
│   │   ├── accounts/route.ts      # GET, POST cuentas
│   │   ├── customers/route.ts     # GET, POST clientes
│   │   ├── invoices/route.ts      # GET, POST facturas
│   │   ├── journals/route.ts      # GET, POST asientos
│   │   ├── bsc/route.ts           # GET perspectivas, POST mediciones
│   │   ├── budget/route.ts        # GET vs real, POST presupuesto
│   │   ├── import/route.ts        # POST importación masiva
│   │   └── auth/
│   │       ├── login/route.ts
│   │       ├── logout/route.ts
│   │       └── me/route.ts
│   ├── dashboard/                 # BSC Dashboard (server + client)
│   ├── cuentas/                   # Plan de Cuentas
│   ├── clientes/                  # Maestro Clientes
│   ├── facturas/                  # Facturas / Invoices
│   ├── asientos/                  # Libro Diario
│   ├── presupuesto/               # Presupuesto vs Real
│   ├── bsc/                       # Balance Scorecard detalle
│   ├── importar/                  # Módulo importación masiva
│   └── login/                     # Autenticación
├── components/
│   ├── layout/AppShell.tsx        # Sidebar + Topbar responsive
│   ├── ui/index.tsx               # Design system (Button, Badge, Card, KpiCard...)
│   └── charts/BudgetChart.tsx     # Gráfico presupuesto
├── lib/
│   ├── auth/jwt.ts                # JWT sign/verify + RBAC permissions
│   ├── auth/session.ts            # Server-side session helpers
│   ├── db/prisma.ts               # Prisma singleton
│   └── utils/
│       ├── api.ts                 # getTenantId, requirePermission, audit, paginated
│       └── format.ts              # formatCLP, formatDate, MONTH_NAMES
├── middleware.ts                  # Edge: JWT validation + tenant injection
├── prisma/schema.prisma           # 18 modelos: Tenant, User, Account, Customer...
├── scripts/seed.ts                # Seed con datos Chile 2025 del Excel NetSuite
├── types/index.ts                 # TypeScript types
├── vercel.json                    # Config Vercel
└── .env.example                   # Variables de entorno requeridas
```

---

## Comandos de desarrollo

```bash
# Desarrollo local
npm run dev               # Next.js en http://localhost:3000

# Base de datos
npm run db:generate       # Regenerar cliente Prisma
npm run db:push           # Sync schema (dev, sin migración)
npm run db:migrate        # Deploy migraciones (producción)
npm run db:seed           # Cargar datos demo Chile 2025
npm run db:studio         # Prisma Studio GUI

# Build y deploy
npm run build             # Build Next.js
npm run lint              # ESLint
```

---

## Datos incluidos en el seed

Del archivo `Simulacion_ERP_BSC_2025_Chile_NetSuite.xlsx`:

| Módulo | Fuente | Registros |
|--------|--------|-----------|
| Plan de Cuentas | NS_Accounts_CSV | 10 cuentas |
| Clientes | NS_Customers_CSV | 20 clientes |
| Facturas | NS_Invoices_CSV | 27 facturas muestra |
| Asientos | NS_JournalEntries_CSV | 36 asientos (3/mes × 12) |
| Presupuesto | Presupuesto_vs_Real | 12 meses 2025 |
| BSC | BSC_Financiero | 4 perspectivas, 7 indicadores |

**⚠️ Problemas corregidos del archivo original:**
- `1201 Clientes`: tipo corregido de `Bank` → `ACCOUNTS_RECEIVABLE`
- `1301 Inventarios`: tipo corregido de `Bank` → `OTHER_CURRENT_ASSET`
- `KPIs_Financieros` y `Balances_Mensuales`: hojas vacías en el Excel, KPIs calculados desde asientos contables
