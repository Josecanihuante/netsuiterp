import type { Metadata } from "next";
import { requireSession } from "@/lib/auth/session";
import AppShell from "@/components/layout/AppShell";
import prisma from "@/lib/db/prisma";

export const metadata: Metadata = { title: "BPM — Gestión de Procesos" };

export default async function BpmLayout({ children }: { children: React.ReactNode }) {
    const user = await requireSession();
    const tenant = await prisma.tenant.findUnique({
        where: { id: user.tenantId },
        select: { name: true, currency: true },
    });

    return (
        <AppShell user={{ ...user, tenant: tenant ?? undefined }}>
            {children}
        </AppShell>
    );
}
