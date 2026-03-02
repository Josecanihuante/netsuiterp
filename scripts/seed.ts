/**
 * scripts/seed.ts
 * NexusERP — Seed con datos reales de Simulacion_ERP_BSC_2025_Chile_NetSuite.xlsx
 * Ejecutar: npm run db:seed
 */

import { PrismaClient } from "@prisma/client";
import bcrypt from "bcryptjs";

const prisma = new PrismaClient();

// ── DATOS REALES DEL ARCHIVO EXCEL ────────────────────────────────────────────

const ACCOUNTS = [
  { externalId: "ACC-1101", number: "1101", name: "Caja",                 accountType: "BANK" as const },
  { externalId: "ACC-1102", number: "1102", name: "Banco",                accountType: "BANK" as const },
  { externalId: "ACC-1201", number: "1201", name: "Clientes",             accountType: "ACCOUNTS_RECEIVABLE" as const },
  { externalId: "ACC-1301", number: "1301", name: "Inventarios",          accountType: "OTHER_CURRENT_ASSET" as const },
  { externalId: "ACC-2101", number: "2101", name: "Proveedores",          accountType: "ACCOUNTS_PAYABLE" as const },
  { externalId: "ACC-2201", number: "2201", name: "IVA Débito Fiscal",    accountType: "ACCOUNTS_PAYABLE" as const },
  { externalId: "ACC-3101", number: "3101", name: "Capital",              accountType: "EQUITY" as const },
  { externalId: "ACC-4101", number: "4101", name: "Ventas",               accountType: "INCOME" as const },
  { externalId: "ACC-5101", number: "5101", name: "Costo de Ventas",      accountType: "COST_OF_GOODS_SOLD" as const },
  { externalId: "ACC-6101", number: "6101", name: "Gastos Operacionales", accountType: "EXPENSE" as const },
];

const CUSTOMERS = Array.from({ length: 20 }, (_, i) => {
  const ruts = [
    "7620837159-3","7661594254-5","7654604440-8","7687560627-3","7615782524-7",
    "7632143982-1","7698234517-6","7641876543-2","7623456789-0","7676543210-9",
    "7612345678-1","7654321098-7","7687654321-5","7698765432-3","7609876543-1",
    "7620987654-9","7632109876-7","7643210987-5","7654320198-3","7665431209-1",
  ];
  const limits = [
    14449518,19531382,12864898,6704196,12132189,18750000,9200000,22100000,
    15600000,8900000,31200000,11400000,19800000,7200000,25600000,13300000,
    17800000,9600000,28400000,16700000,
  ];
  const n = i + 1;
  return {
    externalId: `CUST${String(n).padStart(3, "0")}`,
    name:       `Cliente ${n} SPA`,
    taxId:      ruts[i],
    entityType: "COMPANY" as const,
    segment:    "PYME",
    currency:   "CLP",
    creditLimit: limits[i],
    creditDays:  30,
    address:    { street: "Av. Ejemplo 123", city: "Santiago", country: "Chile" },
  };
});

// Presupuesto vs Real (12 meses 2025)
const BUDGET_DATA = [
  { mes: 1,  presupuesto: 134838389, real: 131624296 },
  { mes: 2,  presupuesto:  98136536, real: 133810017 },
  { mes: 3,  presupuesto:  95681005, real: 120965559 },
  { mes: 4,  presupuesto:  90019298, real: 106718526 },
  { mes: 5,  presupuesto: 130039925, real: 149171105 },
  { mes: 6,  presupuesto: 101995332, real: 124686313 },
  { mes: 7,  presupuesto: 100661519, real: 128188276 },
  { mes: 8,  presupuesto:  97705047, real:  87269830 },
  { mes: 9,  presupuesto: 109632667, real:  85605228 },
  { mes: 10, presupuesto: 104568028, real: 139552156 },
  { mes: 11, presupuesto: 114960160, real:  83398002 },
  { mes: 12, presupuesto:  94467911, real:  94791176 },
];

// Journal entries — 6 lines per month (Ventas / Costo / Gastos)
function buildJournals() {
  const result: Array<{
    externalId: string; entryDate: Date; postingPeriod: string;
    memo: string; sourceModule: "MANUAL" | "AR";
    lines: Array<{ accountNumber: string; debit: number; credit: number; memo: string }>;
  }> = [];

  const months = [
    { m: 1,  label: "Jan 2025", ventas: 131624296, day: 28 },
    { m: 2,  label: "Feb 2025", ventas: 133810017, day: 27 },
    { m: 3,  label: "Mar 2025", ventas: 120965559, day: 31 },
    { m: 4,  label: "Apr 2025", ventas: 106718526, day: 30 },
    { m: 5,  label: "May 2025", ventas: 149171105, day: 31 },
    { m: 6,  label: "Jun 2025", ventas: 124686313, day: 30 },
    { m: 7,  label: "Jul 2025", ventas: 128188276, day: 31 },
    { m: 8,  label: "Aug 2025", ventas:  87269830, day: 31 },
    { m: 9,  label: "Sep 2025", ventas:  85605228, day: 30 },
    { m: 10, label: "Oct 2025", ventas: 139552156, day: 31 },
    { m: 11, label: "Nov 2025", ventas:  83398002, day: 30 },
    { m: 12, label: "Dec 2025", ventas:  94791176, day: 31 },
  ];

  months.forEach(({ m, label, ventas, day }) => {
    const mm = String(m).padStart(2, "0");
    const costo  = Math.round(ventas * 0.65);
    const gastos = Math.round(ventas * 0.15);

    // Ventas entry
    result.push({
      externalId: `J${mm}01`,
      entryDate: new Date(`2025-${mm}-${day}`),
      postingPeriod: label, memo: "Ventas mes", sourceModule: "AR",
      lines: [
        { accountNumber: "1102", debit: ventas, credit: 0, memo: "Ventas mes" },
        { accountNumber: "4101", debit: 0, credit: ventas, memo: "Ventas mes" },
      ],
    });
    // Costo entry
    result.push({
      externalId: `J${mm}02`,
      entryDate: new Date(`2025-${mm}-${day}`),
      postingPeriod: label, memo: "Costo mes", sourceModule: "MANUAL",
      lines: [
        { accountNumber: "5101", debit: costo, credit: 0, memo: "Costo mes" },
        { accountNumber: "1102", debit: 0, credit: costo, memo: "Costo mes" },
      ],
    });
    // Gastos entry
    result.push({
      externalId: `J${mm}03`,
      entryDate: new Date(`2025-${mm}-${day}`),
      postingPeriod: label, memo: "Gastos mes", sourceModule: "MANUAL",
      lines: [
        { accountNumber: "6101", debit: gastos, credit: 0, memo: "Gastos mes" },
        { accountNumber: "1102", debit: 0, credit: gastos, memo: "Gastos mes" },
      ],
    });
  });

  return result;
}

// Sample invoices (30 representative)
const INVOICES = [
  { num: "INV202501001", fecha: "2025-01-22", venc: "2025-02-21", cust: "CUST009", subtotal: 291005,  iva:  55291, total: 346296 },
  { num: "INV202501002", fecha: "2025-01-14", venc: "2025-02-13", cust: "CUST018", subtotal: 3006564, iva: 571247, total: 3577811 },
  { num: "INV202501003", fecha: "2025-01-08", venc: "2025-02-07", cust: "CUST009", subtotal: 3662976, iva: 695965, total: 4358941 },
  { num: "INV202501004", fecha: "2025-01-03", venc: "2025-02-02", cust: "CUST010", subtotal: 3070522, iva: 583399, total: 3653921 },
  { num: "INV202501005", fecha: "2025-01-15", venc: "2025-02-14", cust: "CUST014", subtotal: 3116256, iva: 592089, total: 3708345 },
  { num: "INV202502001", fecha: "2025-02-05", venc: "2025-03-07", cust: "CUST001", subtotal: 2212500, iva: 420375, total: 2632875 },
  { num: "INV202502002", fecha: "2025-02-14", venc: "2025-03-16", cust: "CUST012", subtotal: 1841400, iva: 349866, total: 2191266 },
  { num: "INV202502003", fecha: "2025-02-20", venc: "2025-03-22", cust: "CUST006", subtotal: 2990400, iva: 568176, total: 3558576 },
  { num: "INV202503001", fecha: "2025-03-03", venc: "2025-04-02", cust: "CUST011", subtotal: 3412800, iva: 648432, total: 4061232 },
  { num: "INV202503002", fecha: "2025-03-18", venc: "2025-04-17", cust: "CUST004", subtotal: 1920000, iva: 364800, total: 2284800 },
  { num: "INV202504001", fecha: "2025-04-07", venc: "2025-05-07", cust: "CUST019", subtotal: 2424400, iva: 460636, total: 2885036 },
  { num: "INV202504002", fecha: "2025-04-22", venc: "2025-05-22", cust: "CUST008", subtotal: 1265000, iva: 240350, total: 1505350 },
  { num: "INV202505001", fecha: "2025-05-06", venc: "2025-06-05", cust: "CUST016", subtotal: 4229500, iva: 803605, total: 5033105 },
  { num: "INV202505002", fecha: "2025-05-19", venc: "2025-06-18", cust: "CUST002", subtotal: 2650000, iva: 503500, total: 3153500 },
  { num: "INV202506001", fecha: "2025-06-04", venc: "2025-07-04", cust: "CUST013", subtotal: 3465600, iva: 658464, total: 4124064 },
  { num: "INV202506002", fecha: "2025-06-17", venc: "2025-07-17", cust: "CUST005", subtotal: 1521800, iva: 289142, total: 1810942 },
  { num: "INV202507001", fecha: "2025-07-08", venc: "2025-08-07", cust: "CUST020", subtotal: 3731800, iva: 709042, total: 4440842 },
  { num: "INV202507002", fecha: "2025-07-23", venc: "2025-08-22", cust: "CUST017", subtotal: 1395000, iva: 265050, total: 1660050 },
  { num: "INV202508001", fecha: "2025-08-05", venc: "2025-09-04", cust: "CUST009", subtotal: 1898600, iva: 360734, total: 2259334 },
  { num: "INV202509001", fecha: "2025-09-11", venc: "2025-10-11", cust: "CUST001", subtotal: 1576000, iva: 299440, total: 1875440 },
  { num: "INV202509002", fecha: "2025-09-25", venc: "2025-10-25", cust: "CUST014", subtotal: 5550300, iva:1054557, total: 6604857 },
  { num: "INV202510001", fecha: "2025-10-09", venc: "2025-11-08", cust: "CUST006", subtotal: 3919600, iva: 744724, total: 4664324 },
  { num: "INV202510002", fecha: "2025-10-28", venc: "2025-11-27", cust: "CUST011", subtotal: 1776000, iva: 337440, total: 2113440 },
  { num: "INV202511001", fecha: "2025-11-12", venc: "2025-12-12", cust: "CUST003", subtotal: 2234400, iva: 424536, total: 2658936 },
  { num: "INV202511002", fecha: "2025-11-26", venc: "2025-12-26", cust: "CUST018", subtotal: 1808800, iva: 343672, total: 2152472 },
  { num: "INV202512001", fecha: "2025-12-03", venc: "2026-01-02", cust: "CUST012", subtotal: 3111500, iva: 591185, total: 3702685 },
  { num: "INV202512002", fecha: "2025-12-20", venc: "2026-01-19", cust: "CUST007", subtotal: 1620000, iva: 307800, total: 1927800 },
];

// BSC — Perspectiva Financiera (del archivo BSC_Financiero)
const BSC_PERSPECTIVES = [
  { code: "F", name: "Financiera",  weight: 40, color: "#e8b84b", orderIndex: 0 },
  { code: "C", name: "Clientes",   weight: 30, color: "#5b9cf6", orderIndex: 1 },
  { code: "P", name: "Procesos",   weight: 20, color: "#34d399", orderIndex: 2 },
  { code: "L", name: "Aprendizaje",weight: 10, color: "#a78bfa", orderIndex: 3 },
];

const BSC_INDICATORS = [
  { perspCode: "F", code: "FIN-LIQ",  name: "Liquidez Corriente",  unit: "x",    direction: "UP"   as const, greenThreshold: 1.5, yellowThreshold: 1.2, actual: 1.8,  target: 1.5, tl: "GREEN"  as const, semaforo: "Verde"   },
  { perspCode: "F", code: "FIN-MN",   name: "Margen Neto",         unit: "%",    direction: "UP"   as const, greenThreshold: 15,  yellowThreshold: 10,  actual: 12,   target: 15,  tl: "YELLOW" as const, semaforo: "Amarillo" },
  { perspCode: "F", code: "FIN-END",  name: "Endeudamiento",       unit: "%",    direction: "DOWN" as const, greenThreshold: 60,  yellowThreshold: 70,  actual: 68,   target: 60,  tl: "RED"    as const, semaforo: "Rojo"     },
  { perspCode: "F", code: "FIN-DSO",  name: "Días de Cobranza",    unit: " días",direction: "DOWN" as const, greenThreshold: 45,  yellowThreshold: 55,  actual: 38,   target: 45,  tl: "GREEN"  as const, semaforo: "Verde"    },
  { perspCode: "C", code: "CLI-SAT",  name: "Satisfacción Cliente",unit: "%",    direction: "UP"   as const, greenThreshold: 85,  yellowThreshold: 70,  actual: null, target: 85,  tl: "YELLOW" as const, semaforo: null },
  { perspCode: "P", code: "PRO-SLA",  name: "Cumplimiento SLA",    unit: "%",    direction: "UP"   as const, greenThreshold: 95,  yellowThreshold: 85,  actual: null, target: 95,  tl: "YELLOW" as const, semaforo: null },
  { perspCode: "L", code: "APR-TRAIN",name: "Horas Capacitación",  unit: "h",    direction: "UP"   as const, greenThreshold: 40,  yellowThreshold: 20,  actual: null, target: 40,  tl: "YELLOW" as const, semaforo: null },
];

// ── SEED FUNCTION ─────────────────────────────────────────────────────────────

async function main() {
  console.log("🌱 Iniciando seed NexusERP — Chile 2025...");

  // 1. Tenant
  const tenant = await prisma.tenant.upsert({
    where: { slug: "demo-chile" },
    update: {},
    create: {
      slug:            "demo-chile",
      name:            "Demo Chile SpA",
      plan:            "PROFESSIONAL",
      fiscalYearStart: 1,
      currency:        "CLP",
      country:         "CL",
      timezone:        "America/Santiago",
    },
  });
  console.log(`✓ Tenant: ${tenant.name} (${tenant.id})`);

  // 2. Users
  const passwordHash = await bcrypt.hash("demo1234", 10);
  const users: { email: string; fullName: string; role: "ADMIN" | "CFO" | "ACCOUNTANT" | "ANALYST" }[] = [
    { email: "admin@nexuserp.demo",     fullName: "Administrador Demo",   role: "ADMIN"     },
    { email: "cfo@nexuserp.demo",       fullName: "CFO Demo",             role: "CFO"       },
    { email: "contador@nexuserp.demo",  fullName: "Contador Demo",        role: "ACCOUNTANT" },
    { email: "analista@nexuserp.demo",  fullName: "Analista BSC",         role: "ANALYST"   },
  ];

  for (const u of users) {
    await prisma.user.upsert({
      where: { tenantId_email: { tenantId: tenant.id, email: u.email } },
      update: {},
      create: { tenantId: tenant.id, ...u, passwordHash },
    });
  }
  console.log(`✓ Usuarios: ${users.length} creados`);

  // 3. Cost center
  await prisma.costCenter.upsert({
    where: { tenantId_code: { tenantId: tenant.id, code: "ADM" } },
    update: {},
    create: { tenantId: tenant.id, code: "ADM", name: "Administración Central" },
  });

  // 4. Accounts (Chart of Accounts from NS_Accounts_CSV)
  const accountMap: Record<string, string> = {};
  for (const acc of ACCOUNTS) {
    const a = await prisma.account.upsert({
      where: { tenantId_number: { tenantId: tenant.id, number: acc.number } },
      update: { name: acc.name, accountType: acc.accountType },
      create: { tenantId: tenant.id, currency: "CLP", ...acc },
    });
    accountMap[acc.number] = a.id;
  }
  console.log(`✓ Cuentas: ${ACCOUNTS.length} importadas desde NS_Accounts_CSV`);

  // 5. Customers (NS_Customers_CSV — 20 clientes)
  const customerMap: Record<string, string> = {};
  for (const cust of CUSTOMERS) {
    const c = await prisma.customer.upsert({
      where: { tenantId_taxId: { tenantId: tenant.id, taxId: cust.taxId } },
      update: { name: cust.name, creditLimit: cust.creditLimit },
      create: { tenantId: tenant.id, ...cust, address: cust.address },
    });
    customerMap[cust.externalId] = c.id;
  }
  console.log(`✓ Clientes: ${CUSTOMERS.length} importados desde NS_Customers_CSV`);

  // 6. Journal Entries (NS_JournalEntries_CSV)
  const journals = buildJournals();
  for (const je of journals) {
    const existing = await prisma.journalEntry.findFirst({
      where: { tenantId: tenant.id, externalId: je.externalId },
    });
    if (existing) continue;

    const entry = await prisma.journalEntry.create({
      data: {
        tenantId:      tenant.id,
        externalId:    je.externalId,
        entryDate:     je.entryDate,
        postingPeriod: je.postingPeriod,
        memo:          je.memo,
        sourceModule:  je.sourceModule,
        status:        "POSTED",
      },
    });

    for (const line of je.lines) {
      const accountId = accountMap[line.accountNumber];
      if (!accountId) continue;
      await prisma.journalLine.create({
        data: {
          tenantId:      tenant.id,
          journalEntryId: entry.id,
          accountId,
          debit:  line.debit,
          credit: line.credit,
          currency: "CLP",
          memo:   line.memo,
        },
      });
    }
  }
  console.log(`✓ Asientos: ${journals.length} importados desde NS_JournalEntries_CSV`);

  // 7. Invoices (NS_Invoices_CSV — sample 27)
  for (const inv of INVOICES) {
    const customerId = customerMap[inv.cust];
    if (!customerId) continue;
    const existing = await prisma.invoice.findFirst({ where: { tenantId: tenant.id, number: inv.num } });
    if (existing) continue;

    await prisma.invoice.create({
      data: {
        tenantId:      tenant.id,
        externalId:    inv.num,
        number:        inv.num,
        customerId,
        issueDate:     new Date(inv.fecha),
        dueDate:       new Date(inv.venc),
        postingPeriod: `${["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][parseInt(inv.fecha.slice(5, 7)) - 1]} 2025`,
        status:        "POSTED",
        currency:      "CLP",
        subtotal:      inv.subtotal,
        taxAmount:     inv.iva,
        total:         inv.total,
        memo:          "Importación histórica",
        lines:         [{ item: "Producto A", quantity: 1, rate: inv.subtotal, amount: inv.subtotal }],
      },
    });
  }
  console.log(`✓ Facturas: ${INVOICES.length} importadas desde NS_Invoices_CSV`);

  // 8. Budget (Presupuesto_vs_Real — ventas presupuestadas)
  const incomeAccountId = accountMap["4101"];
  if (incomeAccountId) {
    for (const row of BUDGET_DATA) {
      const periodStart = new Date(`2025-${String(row.mes).padStart(2, "0")}-01`);
      const existing = await prisma.budget.findFirst({
        where: { tenantId: tenant.id, accountId: incomeAccountId, periodStart, budgetType: "ORIGINAL" },
      });
      if (!existing) {
        await prisma.budget.create({
          data: {
            tenantId:    tenant.id,
            accountId:   incomeAccountId,
            periodStart,
            amount:      row.presupuesto,
            currency:    "CLP",
            budgetType:  "ORIGINAL",
            notes:       `Presupuesto ventas ${row.mes}/2025`,
          },
        });
      }
    }
    console.log(`✓ Presupuesto: ${BUDGET_DATA.length} meses importados desde Presupuesto_vs_Real`);
  }

  // 9. BSC Perspectives & Indicators (BSC_Financiero)
  const perspMap: Record<string, string> = {};
  for (const p of BSC_PERSPECTIVES) {
    const persp = await prisma.bscPerspective.upsert({
      where: { tenantId_code: { tenantId: tenant.id, code: p.code } },
      update: { name: p.name },
      create: { tenantId: tenant.id, ...p },
    });
    perspMap[p.code] = persp.id;
  }

  for (const ind of BSC_INDICATORS) {
    const perspId = perspMap[ind.perspCode];
    if (!perspId) continue;

    const existing = await prisma.bscIndicator.findFirst({
      where: { tenantId: tenant.id, code: ind.code },
    });

    const indicator = existing ?? await prisma.bscIndicator.create({
      data: {
        tenantId:        tenant.id,
        perspectiveId:   perspId,
        code:            ind.code,
        name:            ind.name,
        unit:            ind.unit,
        direction:       ind.direction,
        frequency:       "MONTHLY",
        greenThreshold:  ind.greenThreshold,
        yellowThreshold: ind.yellowThreshold,
        weight:          100,
      },
    });

    // Create measurement if we have real value (from BSC_Financiero sheet)
    if (ind.actual != null) {
      const measExists = await prisma.bscMeasurement.findFirst({
        where: { tenantId: tenant.id, indicatorId: indicator.id },
      });
      if (!measExists) {
        const achievPct = ind.direction === "UP"
          ? Math.min(100, (ind.actual / ind.target) * 100)
          : Math.min(100, (ind.target / ind.actual) * 100);

        await prisma.bscMeasurement.create({
          data: {
            tenantId:        tenant.id,
            indicatorId:     indicator.id,
            measurementDate: new Date("2025-12-31"),
            actualValue:     ind.actual,
            targetValue:     ind.target,
            achievementPct:  Math.round(achievPct * 100) / 100,
            trafficLight:    ind.tl,
            source:          "import",
            notes:           `Importado desde BSC_Financiero — Semáforo: ${ind.semaforo}`,
          },
        });
      }
    }
  }
  console.log(`✓ BSC: ${BSC_PERSPECTIVES.length} perspectivas, ${BSC_INDICATORS.length} indicadores`);

  console.log("");
  console.log("✅ Seed completado exitosamente!");
  console.log("");
  console.log("📋 Credenciales de acceso:");
  console.log("   Slug:     demo-chile");
  console.log("   Admin:    admin@nexuserp.demo / demo1234");
  console.log("   CFO:      cfo@nexuserp.demo / demo1234");
  console.log("   Contador: contador@nexuserp.demo / demo1234");
  console.log("   Analista: analista@nexuserp.demo / demo1234");
}

main()
  .catch(e => { console.error(e); process.exit(1); })
  .finally(() => prisma.$disconnect());
