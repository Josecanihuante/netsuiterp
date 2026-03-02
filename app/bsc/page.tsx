import type { Metadata } from "next";
import { requireSession } from "@/lib/auth/session";
import AppShell from "@/components/layout/AppShell";
import prisma from "@/lib/db/prisma";
import { BscClient } from "./BscClient";

export const metadata: Metadata = { title: "BSC — Balance Scorecard" };

export default async function BscPage() {
  const user = await requireSession();

  const [perspectives, indicators] = await Promise.all([
    prisma.bscPerspective.findMany({
      where: { tenantId: user.tenantId },
      orderBy: { orderIndex: "asc" },
      include: {
        indicators: {
          where: { isActive: true },
          include: {
            measurements: { orderBy: { measurementDate: "desc" }, take: 3 },
            targets: { where: { periodYear: new Date().getFullYear() }, orderBy: { periodValue: "asc" } },
          },
        },
      },
    }),
    prisma.bscIndicator.count({ where: { tenantId: user.tenantId, isActive: true } }),
  ]);

  const tenant = await prisma.tenant.findUnique({
    where: { id: user.tenantId },
    select: { name: true, currency: true },
  });

  const serialized = perspectives.map(p => ({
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
        previousValue: m.previousValue ? Number(m.previousValue) : null,
        measurementDate: m.measurementDate.toISOString(),
        createdAt: m.createdAt.toISOString(),
      })),
      targets: ind.targets.map(t => ({
        ...t,
        targetValue: Number(t.targetValue),
        createdAt: t.createdAt.toISOString(),
      })),
    })),
  }));

  return (
    <AppShell user={{ ...user, tenant: tenant ?? undefined }}>
      <BscClient perspectives={serialized} totalIndicators={indicators} />
    </AppShell>
  );
}
