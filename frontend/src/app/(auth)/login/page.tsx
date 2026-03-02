"use client";
import { useState } from "react";
import { signIn } from "next-auth/react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Loader2 } from "lucide-react";
import Link from "next/link";

const schema = z.object({
  email: z.string().email("Email inválido"),
  password: z.string().min(8, "Mínimo 8 caracteres"),
});
type FormData = z.infer<typeof schema>;

export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<FormData>({
    resolver: zodResolver(schema),
  });

  const onSubmit = async (data: FormData) => {
    setError("");
    const res = await signIn("credentials", { ...data, redirect: false });
    if (res?.error) {
      setError("Email o contraseña incorrectos");
    } else {
      router.push("/dashboard");
    }
  };

  return (
    <div className="min-h-screen bg-background flex items-center justify-center p-4">
      {/* Background grid */}
      <div
        className="fixed inset-0 opacity-[0.03]"
        style={{ backgroundImage: "linear-gradient(var(--gold) 1px, transparent 1px), linear-gradient(90deg, var(--gold) 1px, transparent 1px)", backgroundSize: "40px 40px" }}
      />

      <div className="relative w-full max-w-sm">
        {/* Logo */}
        <div className="text-center mb-8">
          <div
            className="w-12 h-12 rounded-lg flex items-center justify-center mx-auto mb-4"
            style={{ background: "var(--gold)" }}
          >
            <svg viewBox="0 0 16 16" className="w-6 h-6" fill="#07090f">
              <path d="M8 1L1 4.5v7L8 15l7-3.5v-7L8 1z" />
              <path d="M8 1v14M1 4.5l7 3.5 7-3.5" fill="none" stroke="#07090f" strokeWidth=".8" />
            </svg>
          </div>
          <h1 className="font-display text-3xl" style={{ color: "var(--gold)" }}>NexusERP</h1>
          <p className="text-sm text-muted-foreground mt-1">Sistema ERP/BSC Multi-tenant</p>
        </div>

        {/* Card */}
        <div className="bg-card border border-border rounded-lg p-7">
          <h2 className="text-lg font-semibold mb-5">Iniciar sesión</h2>

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div>
              <label className="block text-[10px] font-mono tracking-widest uppercase text-muted-foreground mb-1.5">
                Email
              </label>
              <input
                {...register("email")}
                type="email"
                placeholder="usuario@empresa.cl"
                className="w-full bg-secondary border border-border rounded-md px-3 py-2.5 text-sm text-foreground placeholder:text-muted-foreground outline-none focus:border-[var(--gold)] transition-colors"
              />
              {errors.email && <p className="text-[11px] text-destructive mt-1">{errors.email.message}</p>}
            </div>

            <div>
              <label className="block text-[10px] font-mono tracking-widest uppercase text-muted-foreground mb-1.5">
                Contraseña
              </label>
              <input
                {...register("password")}
                type="password"
                placeholder="••••••••"
                className="w-full bg-secondary border border-border rounded-md px-3 py-2.5 text-sm text-foreground placeholder:text-muted-foreground outline-none focus:border-[var(--gold)] transition-colors"
              />
              {errors.password && <p className="text-[11px] text-destructive mt-1">{errors.password.message}</p>}
            </div>

            {error && (
              <div className="bg-destructive/10 border border-destructive/20 rounded-md p-2.5 text-[12px] text-destructive">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full flex items-center justify-center gap-2 py-2.5 rounded-md font-semibold text-sm transition-all"
              style={{ background: "var(--gold)", color: "#07090f" }}
            >
              {isSubmitting && <Loader2 className="w-4 h-4 animate-spin" />}
              {isSubmitting ? "Ingresando..." : "Ingresar"}
            </button>
          </form>

          <p className="text-center text-[12px] text-muted-foreground mt-5">
            ¿Sin cuenta?{" "}
            <Link href="/register" className="underline" style={{ color: "var(--gold)" }}>
              Registrar empresa
            </Link>
          </p>
        </div>

        <p className="text-center text-[11px] text-muted-foreground mt-6 font-mono">
          Demo: admin@demo.cl / demo12345
        </p>
      </div>
    </div>
  );
}
