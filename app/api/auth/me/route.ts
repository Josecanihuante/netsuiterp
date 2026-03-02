// app/api/auth/me/route.ts
import { NextRequest } from "next/server";
import { getTenantId, getUserId, ok, apiError } from "@/lib/utils/api";
import prisma from "@/lib/db/prisma";

export async function GET(req: NextRequest) {
  try {
    const tenantId = getTenantId(req);
    const userId = getUserId(req);

    const user = await prisma.user.findUnique({
      where: { id: userId },
      select: {
        id: true, email: true, fullName: true, role: true, mfaEnabled: true,
        tenant: { select: { id: true, name: true, slug: true, currency: true, country: true, plan: true } },
      },
    });

    if (!user || user.tenant.id !== tenantId) {
      return new Response(JSON.stringify({ error: "Not found" }), { status: 404 });
    }

    return ok(user);
  } catch (e) { return apiError(e); }
}
