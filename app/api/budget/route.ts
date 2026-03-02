// app/api/budget/route.ts
import { NextRequest } from "next/server";
import { z } from "zod";
import prisma from "@/lib/db/prisma";
import { getTenantId, getUserId, requirePermission, apiError, audit, ok } from "@/lib/utils/api";

export async function GET(req: NextRequest) {
  try {
    const tenantId = getTenantId(req);
    requirePermission(req, "budget:read");

    const url = new URL(req.url);
    const year = parseInt(url.searchParams.get("year") ?? String(new Date().getFullYear()));

    // Budgets by month
    const budgets = await prisma.budget.groupBy({
      by: ["periodStart"],
      where: {
        tenantId,
        budgetType: "ORIGINAL",
        periodStart: {
          gte: new Date(`${year}-01-01`),
          lt:  new Date(`${year + 1}-01-01`),
        },
      },
      _sum: { amount: true },
      orderBy: { periodStart: "asc" },
    });

    // Actual: aggregate income account credits from journal lines
    const incomeAccounts = await prisma.account.findMany({
      where: { tenantId, accountType: "INCOME" },
      select: { id: true },
    });

    const actuals = await prisma.journalLine.groupBy({
      by: [],
      where: {
        tenantId,
        accountId: { in: incomeAccounts.map(a => a.id) },
        credit: { gt: 0 },
        journalEntry: {
          entryDate: { gte: new Date(`${year}-01-01`), lt: new Date(`${year + 1}-01-01`) },
        },
      },
      _sum: { credit: true },
    });

    // Group actuals by month via raw entries
    const journalEntries = await prisma.journalEntry.findMany({
      where: {
        tenantId,
        entryDate: { gte: new Date(`${year}-01-01`), lt: new Date(`${year + 1}-01-01`) },
      },
      include: {
        lines: {
          where: {
            accountId: { in: incomeAccounts.map(a => a.id) },
            credit: { gt: 0 },
          },
        },
      },
    });

    const actualByMonth: Record<number, number> = {};
    journalEntries.forEach(je => {
      const month = je.entryDate.getMonth();
      je.lines.forEach(l => {
        actualByMonth[month] = (actualByMonth[month] ?? 0) + Number(l.credit);
      });
    });

    const MONTH_NAMES = ["Ene","Feb","Mar","Abr","May","Jun","Jul","Ago","Sep","Oct","Nov","Dic"];
    const rows = MONTH_NAMES.map((mes, i) => {
      const b = budgets.find(r => new Date(r.periodStart).getMonth() === i);
      const budget = Number(b?._sum.amount ?? 0);
      const actual = actualByMonth[i] ?? 0;
      const variance = actual - budget;
      return {
        mes,
        month:       i + 1,
        periodStart: `${year}-${String(i + 1).padStart(2, "0")}-01`,
        budget,
        actual,
        variance,
        variancePct: budget > 0 ? parseFloat(((actual / budget - 1) * 100).toFixed(1)) : 0,
      };
    });

    return ok({
      year,
      rows,
      totals: {
        budget:   rows.reduce((s, r) => s + r.budget, 0),
        actual:   rows.reduce((s, r) => s + r.actual, 0),
        variance: rows.reduce((s, r) => s + r.variance, 0),
      },
    });
  } catch (e) { return apiError(e); }
}

const BudgetRowSchema = z.object({
  accountId:   z.string(),
  periodStart: z.string(),
  amount:      z.number(),
  budgetType:  z.enum(["ORIGINAL","REVISED","FORECAST"]).default("ORIGINAL"),
  notes:       z.string().optional(),
});

export async function POST(req: NextRequest) {
  try {
    const tenantId = getTenantId(req);
    const userId = getUserId(req);
    requirePermission(req, "budget:write");

    const body = BudgetRowSchema.parse(await req.json());
    const budget = await prisma.budget.upsert({
      where: {
        tenantId_accountId_periodStart_budgetType: {
          tenantId,
          accountId:   body.accountId,
          periodStart: new Date(body.periodStart),
          budgetType:  body.budgetType,
        },
      },
      update: { amount: body.amount, notes: body.notes },
      create: { tenantId, ...body, currency: "CLP", periodStart: new Date(body.periodStart) },
    });

    await audit({ tenantId, userId, action: "UPSERT", entityType: "Budget", entityId: budget.id, newValues: body, req });
    return ok(budget, 201);
  } catch (e) { return apiError(e); }
}
