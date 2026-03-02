// app/api/bsc/route.ts
import { NextRequest } from "next/server";
import { z } from "zod";
import prisma from "@/lib/db/prisma";
import { getTenantId, getUserId, requirePermission, apiError, audit, ok } from "@/lib/utils/api";

export async function GET(req: NextRequest) {
  try {
    const tenantId = getTenantId(req);
    requirePermission(req, "bsc:read");

    const perspectives = await prisma.bscPerspective.findMany({
      where: { tenantId },
      orderBy: { orderIndex: "asc" },
      include: {
        indicators: {
          where: { isActive: true },
          include: {
            measurements: { orderBy: { measurementDate: "desc" }, take: 1 },
          },
        },
      },
    });

    return ok(perspectives.map(p => ({
      ...p,
      weight: Number(p.weight),
      indicators: p.indicators.map(ind => ({
        ...ind,
        weight: Number(ind.weight),
        greenThreshold: Number(ind.greenThreshold),
        yellowThreshold: Number(ind.yellowThreshold),
        measurements: ind.measurements.map(m => ({
          ...m,
          actualValue: Number(m.actualValue),
          targetValue: m.targetValue ? Number(m.targetValue) : null,
          achievementPct: m.achievementPct ? Number(m.achievementPct) : null,
          measurementDate: m.measurementDate.toISOString(),
          createdAt: m.createdAt.toISOString(),
        })),
      })),
    })));
  } catch (e) { return apiError(e); }
}

const MeasurementSchema = z.object({
  indicatorId:     z.string(),
  measurementDate: z.string(),
  actualValue:     z.number(),
  targetValue:     z.number().optional(),
  notes:           z.string().optional(),
});

export async function POST(req: NextRequest) {
  try {
    const tenantId = getTenantId(req);
    const userId = getUserId(req);
    requirePermission(req, "bsc:write");

    const body = MeasurementSchema.parse(await req.json());
    const indicator = await prisma.bscIndicator.findFirst({
      where: { id: body.indicatorId, tenantId },
    });
    if (!indicator) {
      return apiError(new Error("Indicator not found"));
    }

    const target = body.targetValue ?? (await prisma.bscTarget.findFirst({
      where: { indicatorId: body.indicatorId },
      orderBy: { createdAt: "desc" },
    }))?.targetValue;

    const targetNum = target ? Number(target) : null;
    let achievementPct: number | null = null;
    let trafficLight: "GREEN" | "YELLOW" | "RED" = "YELLOW";

    if (targetNum) {
      const ratio = indicator.direction === "UP"
        ? body.actualValue / targetNum
        : targetNum / body.actualValue;
      achievementPct = Math.min(100, Math.round(ratio * 10000) / 100);
      const pct = ratio * 100;
      trafficLight = pct >= Number(indicator.greenThreshold) ? "GREEN"
        : pct >= Number(indicator.yellowThreshold) ? "YELLOW" : "RED";
    }

    const measurement = await prisma.bscMeasurement.create({
      data: {
        tenantId,
        indicatorId:     body.indicatorId,
        measurementDate: new Date(body.measurementDate),
        actualValue:     body.actualValue,
        targetValue:     targetNum ?? undefined,
        achievementPct:  achievementPct ?? undefined,
        trafficLight,
        source:          "manual",
        loadedBy:        userId || undefined,
        notes:           body.notes,
      },
    });

    await audit({ tenantId, userId, action: "CREATE", entityType: "BscMeasurement", entityId: measurement.id, newValues: body, req });
    return ok({ ...measurement, actualValue: Number(measurement.actualValue), achievementPct }, 201);
  } catch (e) { return apiError(e); }
}
