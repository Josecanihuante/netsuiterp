import type { Metadata } from "next";
import { requireSession } from "@/lib/auth/session";
import AppShell from "@/components/layout/AppShell";
import prisma from "@/lib/db/prisma";
import { ImportarClient } from "./ImportarClient";

export const metadata: Metadata = { title: "Importar Datos" };

export default async function ImportarPage() {
  const user = await requireSession();

  const [recentJobs] = await Promise.all([
    prisma.importJob.findMany({
      where: { tenantId: user.tenantId },
      orderBy: { createdAt: "desc" },
      take: 10,
      include: { user: { select: { fullName: true } } },
    }),
  ]);

  const tenant = await prisma.tenant.findUnique({
    where: { id: user.tenantId },
    select: { name: true, currency: true },
  });

  const serialized = recentJobs.map(j => ({
    ...j,
    createdAt: j.createdAt.toISOString(),
    startedAt: j.startedAt?.toISOString() ?? null,
    completedAt: j.completedAt?.toISOString() ?? null,
    userName: j.user.fullName,
    errors: j.errors as unknown[],
  }));

  return (
    <AppShell user={{ ...user, tenant: tenant ?? undefined }}>
      <ImportarClient recentJobs={serialized} canWrite={["ADMIN","SUPER_ADMIN","CFO","ACCOUNTANT"].includes(user.role)} />
    </AppShell>
  );
}
