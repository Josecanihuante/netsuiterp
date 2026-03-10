"""
KPI Seed Script — NexusERP
Creates the 53 KPI indicators defined in the catalog for a tenant.
Run once per tenant after initial setup.
Usage:
    python -m app.services.kpi_seed <tenant_id>
"""
from __future__ import annotations

import asyncio
import sys
import uuid
from decimal import Decimal

KPI_CATALOG = [
    # ── Perspectiva Financiera ─── Rentabilidad ────────────────────────────────
    {
        "code": "F-001", "name": "Margen Neto", "perspective": "Financiera",
        "category": "Rentabilidad", "unit": "%", "frequency": "Mensual",
        "formula": "(Utilidad Neta / Ventas Netas) × 100",
        "objective": "Maximizar la rentabilidad neta sobre ventas",
        "alert_red": Decimal("5"), "alert_yellow": Decimal("10"), "alert_green": Decimal("15"),
        "alert_direction": "higher", "target_value": Decimal("12"),
    },
    {
        "code": "F-002", "name": "Margen Bruto", "perspective": "Financiera",
        "category": "Rentabilidad", "unit": "%", "frequency": "Mensual",
        "formula": "(Ventas - COGS) / Ventas × 100",
        "objective": "Medir eficiencia en producción/servicio",
        "alert_red": Decimal("30"), "alert_yellow": Decimal("40"), "alert_green": Decimal("50"),
        "alert_direction": "higher", "target_value": Decimal("45"),
    },
    {
        "code": "F-003", "name": "Margen EBITDA", "perspective": "Financiera",
        "category": "Rentabilidad", "unit": "%", "frequency": "Mensual",
        "formula": "EBITDA / Ventas × 100",
        "objective": "Medir rentabilidad operacional antes de D&A e impuestos",
        "alert_red": Decimal("10"), "alert_yellow": Decimal("15"), "alert_green": Decimal("20"),
        "alert_direction": "higher", "target_value": Decimal("18"),
    },
    {
        "code": "F-004", "name": "Margen Operacional (EBIT)", "perspective": "Financiera",
        "category": "Rentabilidad", "unit": "%", "frequency": "Mensual",
        "formula": "EBIT / Ventas × 100",
        "objective": "Rentabilidad de las operaciones core del negocio",
        "alert_red": Decimal("8"), "alert_yellow": Decimal("12"), "alert_green": Decimal("18"),
        "alert_direction": "higher", "target_value": Decimal("15"),
    },
    {
        "code": "F-005", "name": "ROE — Retorno sobre Patrimonio", "perspective": "Financiera",
        "category": "Rentabilidad", "unit": "%", "frequency": "Trimestral",
        "formula": "Utilidad Neta / Patrimonio × 100",
        "objective": "Rendimiento entregado a los accionistas",
        "alert_red": Decimal("8"), "alert_yellow": Decimal("12"), "alert_green": Decimal("18"),
        "alert_direction": "higher", "target_value": Decimal("15"),
    },
    {
        "code": "F-006", "name": "ROA — Retorno sobre Activos", "perspective": "Financiera",
        "category": "Rentabilidad", "unit": "%", "frequency": "Trimestral",
        "formula": "Utilidad Neta / Activos Totales × 100",
        "objective": "Eficiencia en uso de activos para generar utilidades",
        "alert_red": Decimal("3"), "alert_yellow": Decimal("6"), "alert_green": Decimal("10"),
        "alert_direction": "higher", "target_value": Decimal("8"),
    },
    {
        "code": "F-007", "name": "ROIC — Retorno sobre Capital Invertido", "perspective": "Financiera",
        "category": "Rentabilidad", "unit": "%", "frequency": "Trimestral",
        "formula": "NOPAT / Capital Invertido × 100",
        "objective": "Rentabilidad del capital efectivamente invertido",
        "alert_red": Decimal("8"), "alert_yellow": Decimal("12"), "alert_green": Decimal("16"),
        "alert_direction": "higher", "target_value": Decimal("14"),
    },
    {
        "code": "F-008", "name": "ROI — Retorno sobre Inversión", "perspective": "Financiera",
        "category": "Rentabilidad", "unit": "%", "frequency": "Por proyecto",
        "formula": "(Ganancia - Inversión) / Inversión × 100",
        "objective": "Evaluar la rentabilidad de inversiones específicas",
        "alert_red": Decimal("0"), "alert_yellow": Decimal("10"), "alert_green": Decimal("20"),
        "alert_direction": "higher", "target_value": Decimal("15"),
    },
    # ── Liquidez ───────────────────────────────────────────────────────────────
    {
        "code": "F-009", "name": "Razón Corriente", "perspective": "Financiera",
        "category": "Liquidez", "unit": "Ratio", "frequency": "Mensual",
        "formula": "Activo Corriente / Pasivo Corriente",
        "objective": "Capacidad de cubrir obligaciones de corto plazo",
        "alert_red": Decimal("1.0"), "alert_yellow": Decimal("1.3"), "alert_green": Decimal("1.6"),
        "alert_direction": "higher", "target_value": Decimal("1.5"),
    },
    {
        "code": "F-010", "name": "Prueba Ácida", "perspective": "Financiera",
        "category": "Liquidez", "unit": "Ratio", "frequency": "Mensual",
        "formula": "(Activo Corriente - Inventario) / Pasivo Corriente",
        "objective": "Liquidez excluye inventario (activo menos líquido)",
        "alert_red": Decimal("0.8"), "alert_yellow": Decimal("0.9"), "alert_green": Decimal("1.1"),
        "alert_direction": "higher", "target_value": Decimal("1.0"),
    },
    {
        "code": "F-011", "name": "Liquidez Inmediata (Cash Ratio)", "perspective": "Financiera",
        "category": "Liquidez", "unit": "Ratio", "frequency": "Diario",
        "formula": "(Caja + Equivalentes) / Pasivo Corriente",
        "objective": "Capacidad inmediata de pago con efectivo disponible",
        "alert_red": Decimal("0.2"), "alert_yellow": Decimal("0.3"), "alert_green": Decimal("0.5"),
        "alert_direction": "higher", "target_value": Decimal("0.4"),
    },
    {
        "code": "F-012", "name": "Capital de Trabajo Neto", "perspective": "Financiera",
        "category": "Liquidez", "unit": "CLP", "frequency": "Mensual",
        "formula": "Activo Corriente - Pasivo Corriente",
        "objective": "Fondos disponibles para operación continua",
        "alert_red": Decimal("0"), "alert_yellow": Decimal("5000000"), "alert_green": Decimal("20000000"),
        "alert_direction": "higher", "target_value": Decimal("15000000"),
    },
    {
        "code": "F-013", "name": "Flujo de Caja Operacional", "perspective": "Financiera",
        "category": "Liquidez", "unit": "CLP", "frequency": "Mensual",
        "formula": "FCO del período (estado de flujo de efectivo)",
        "objective": "Generación de caja desde operaciones",
        "alert_red": Decimal("0"), "alert_yellow": Decimal("5000000"), "alert_green": Decimal("15000000"),
        "alert_direction": "higher", "target_value": Decimal("10000000"),
    },
    {
        "code": "F-014", "name": "Días de Caja (Cash Runway)", "perspective": "Financiera",
        "category": "Liquidez", "unit": "Días", "frequency": "Semanal",
        "formula": "Caja / Gastos Operacionales Diarios",
        "objective": "Cuántos días puede operar con caja actual",
        "alert_red": Decimal("15"), "alert_yellow": Decimal("25"), "alert_green": Decimal("45"),
        "alert_direction": "higher", "target_value": Decimal("30"),
    },
    # ── Endeudamiento ──────────────────────────────────────────────────────────
    {
        "code": "F-015", "name": "Razón Deuda / Patrimonio", "perspective": "Financiera",
        "category": "Endeudamiento", "unit": "Ratio", "frequency": "Mensual",
        "formula": "Pasivo Total / Patrimonio",
        "objective": "Apalancamiento financiero de la empresa",
        "alert_red": Decimal("3.0"), "alert_yellow": Decimal("2.5"), "alert_green": Decimal("1.5"),
        "alert_direction": "lower", "target_value": Decimal("2.0"),
    },
    {
        "code": "F-016", "name": "Deuda Neta / EBITDA", "perspective": "Financiera",
        "category": "Endeudamiento", "unit": "Ratio", "frequency": "Trimestral",
        "formula": "Deuda Financiera Neta / EBITDA",
        "objective": "Capacidad de cubrir deuda con generación operacional",
        "alert_red": Decimal("4.0"), "alert_yellow": Decimal("3.0"), "alert_green": Decimal("2.0"),
        "alert_direction": "lower", "target_value": Decimal("2.5"),
    },
    {
        "code": "F-017", "name": "Cobertura de Intereses", "perspective": "Financiera",
        "category": "Endeudamiento", "unit": "Ratio", "frequency": "Mensual",
        "formula": "EBIT / Gastos Financieros",
        "objective": "Capacidad de cubrir intereses con utilidad operacional",
        "alert_red": Decimal("1.5"), "alert_yellow": Decimal("2.5"), "alert_green": Decimal("4.0"),
        "alert_direction": "higher", "target_value": Decimal("3.0"),
    },
    {
        "code": "F-018", "name": "Razón de Endeudamiento Total", "perspective": "Financiera",
        "category": "Endeudamiento", "unit": "%", "frequency": "Mensual",
        "formula": "Pasivo Total / Activo Total × 100",
        "objective": "Proporción de activos financiados con deuda",
        "alert_red": Decimal("70"), "alert_yellow": Decimal("60"), "alert_green": Decimal("45"),
        "alert_direction": "lower", "target_value": Decimal("50"),
    },
    # ── Eficiencia y Gestión ─────────────────────────────────────────────────
    {
        "code": "F-019", "name": "Rotación de Activos Totales", "perspective": "Financiera",
        "category": "Eficiencia", "unit": "Veces", "frequency": "Trimestral",
        "formula": "Ventas Netas / Activos Totales",
        "objective": "Eficiencia en uso de activos para generar ventas",
        "alert_red": Decimal("0.5"), "alert_yellow": Decimal("0.8"), "alert_green": Decimal("1.2"),
        "alert_direction": "higher", "target_value": Decimal("1.0"),
    },
    {
        "code": "F-020", "name": "Rotación de Inventario", "perspective": "Financiera",
        "category": "Eficiencia", "unit": "Veces", "frequency": "Mensual",
        "formula": "COGS / Inventario Promedio",
        "objective": "Velocidad con que el inventario se convierte en ventas",
        "alert_red": Decimal("2"), "alert_yellow": Decimal("4"), "alert_green": Decimal("8"),
        "alert_direction": "higher", "target_value": Decimal("6"),
    },
    {
        "code": "F-021", "name": "Días de Inventario (DSI)", "perspective": "Financiera",
        "category": "Eficiencia", "unit": "Días", "frequency": "Mensual",
        "formula": "(Inventario / COGS) × 365",
        "objective": "Días promedio que el inventario permanece en bodega",
        "alert_red": Decimal("120"), "alert_yellow": Decimal("90"), "alert_green": Decimal("45"),
        "alert_direction": "lower", "target_value": Decimal("60"),
    },
    {
        "code": "F-022", "name": "Días de Cobro (DSO)", "perspective": "Financiera",
        "category": "Eficiencia", "unit": "Días", "frequency": "Mensual",
        "formula": "(Cuentas por Cobrar / Ventas a Crédito) × 365",
        "objective": "Velocidad de cobro de facturas emitidas",
        "alert_red": Decimal("60"), "alert_yellow": Decimal("45"), "alert_green": Decimal("25"),
        "alert_direction": "lower", "target_value": Decimal("30"),
    },
    {
        "code": "F-023", "name": "Días de Pago (DPO)", "perspective": "Financiera",
        "category": "Eficiencia", "unit": "Días", "frequency": "Mensual",
        "formula": "(Cuentas por Pagar / COGS) × 365",
        "objective": "Días promedio para pagar a proveedores",
        "alert_red": Decimal("15"), "alert_yellow": Decimal("25"), "alert_green": Decimal("50"),
        "alert_direction": "higher", "target_value": Decimal("45"),
    },
    {
        "code": "F-024", "name": "Ciclo de Conversión de Efectivo (CCE)", "perspective": "Financiera",
        "category": "Eficiencia", "unit": "Días", "frequency": "Mensual",
        "formula": "DSI + DSO - DPO",
        "objective": "Días entre pago a proveedores y cobro a clientes",
        "alert_red": Decimal("90"), "alert_yellow": Decimal("60"), "alert_green": Decimal("30"),
        "alert_direction": "lower", "target_value": Decimal("45"),
    },
    {
        "code": "F-025", "name": "Rotación Cuentas por Cobrar", "perspective": "Financiera",
        "category": "Eficiencia", "unit": "Veces", "frequency": "Mensual",
        "formula": "Ventas a Crédito / CxC Promedio",
        "objective": "Frecuencia con que se cobran las CxC en el año",
        "alert_red": Decimal("4"), "alert_yellow": Decimal("6"), "alert_green": Decimal("10"),
        "alert_direction": "higher", "target_value": Decimal("8"),
    },
    # ── Crecimiento y Valor ────────────────────────────────────────────────────
    {
        "code": "F-026", "name": "Crecimiento de Ventas YoY", "perspective": "Financiera",
        "category": "Crecimiento", "unit": "%", "frequency": "Mensual",
        "formula": "(Ventas_t - Ventas_t-12) / Ventas_t-12 × 100",
        "objective": "Tasa de crecimiento de ingresos año a año",
        "alert_red": Decimal("0"), "alert_yellow": Decimal("3"), "alert_green": Decimal("8"),
        "alert_direction": "higher", "target_value": Decimal("5"),
    },
    {
        "code": "F-027", "name": "Crecimiento de EBITDA YoY", "perspective": "Financiera",
        "category": "Crecimiento", "unit": "%", "frequency": "Trimestral",
        "formula": "Variación porcentual del EBITDA respecto al mismo período del año anterior",
        "objective": "Crecimiento de la generación operacional de caja",
        "alert_red": Decimal("0"), "alert_yellow": Decimal("5"), "alert_green": Decimal("12"),
        "alert_direction": "higher", "target_value": Decimal("8"),
    },
    {
        "code": "F-028", "name": "EVA — Economic Value Added", "perspective": "Financiera",
        "category": "Crecimiento", "unit": "CLP", "frequency": "Trimestral",
        "formula": "NOPAT - (WACC × Capital Invertido)",
        "objective": "Valor económico creado (o destruido) sobre el costo del capital",
        "alert_red": Decimal("0"), "alert_yellow": Decimal("2000000"), "alert_green": Decimal("8000000"),
        "alert_direction": "higher", "target_value": Decimal("5000000"),
    },
    {
        "code": "F-029", "name": "Desviación Presupuesto vs Real", "perspective": "Financiera",
        "category": "Crecimiento", "unit": "%", "frequency": "Mensual",
        "formula": "(Real / Presupuesto - 1) × 100",
        "objective": "Precisión del proceso de planificación financiera",
        "alert_red": Decimal("15"), "alert_yellow": Decimal("10"), "alert_green": Decimal("5"),
        "alert_direction": "lower", "target_value": Decimal("5"),
    },
    {
        "code": "F-030", "name": "Tasa de Quema (Burn Rate)", "perspective": "Financiera",
        "category": "Crecimiento", "unit": "CLP/mes", "frequency": "Semanal",
        "formula": "Egresos Operacionales Mensuales (solo si hay pérdidas netas)",
        "objective": "Velocidad de consumo de caja en período de pérdidas",
        "alert_red": Decimal("20000000"), "alert_yellow": Decimal("12000000"), "alert_green": Decimal("5000000"),
        "alert_direction": "lower", "target_value": Decimal("8000000"),
    },
    # ── Perspectiva Clientes ───────────────────────────────────────────────────
    {
        "code": "C-001", "name": "ARPU — Ingreso Promedio por Cliente", "perspective": "Clientes",
        "category": "Valor Cliente", "unit": "CLP", "frequency": "Mensual",
        "formula": "Ventas Totales / Número de Clientes Activos",
        "objective": "Monetización promedio por cliente activo",
        "alert_red": Decimal("500000"), "alert_yellow": Decimal("800000"), "alert_green": Decimal("1500000"),
        "alert_direction": "higher", "target_value": Decimal("1000000"),
    },
    {
        "code": "C-002", "name": "CLV — Customer Lifetime Value", "perspective": "Clientes",
        "category": "Valor Cliente", "unit": "CLP", "frequency": "Trimestral",
        "formula": "ARPU × Margen Bruto × (1 / Tasa de Churn)",
        "objective": "Valor total esperado de un cliente durante su vida útil",
        "alert_red": Decimal("2000000"), "alert_yellow": Decimal("5000000"), "alert_green": Decimal("12000000"),
        "alert_direction": "higher", "target_value": Decimal("8000000"),
    },
    {
        "code": "C-003", "name": "CAC — Costo de Adquisición de Cliente", "perspective": "Clientes",
        "category": "Valor Cliente", "unit": "CLP", "frequency": "Mensual",
        "formula": "(Gasto Marketing + Ventas) / Nuevos Clientes del Período",
        "objective": "Costo de conseguir un nuevo cliente",
        "alert_red": Decimal("3000000"), "alert_yellow": Decimal("1500000"), "alert_green": Decimal("500000"),
        "alert_direction": "lower", "target_value": Decimal("1000000"),
    },
    {
        "code": "C-004", "name": "Ratio CLV / CAC", "perspective": "Clientes",
        "category": "Valor Cliente", "unit": "Ratio", "frequency": "Trimestral",
        "formula": "Customer Lifetime Value / Costo de Adquisición Cliente",
        "objective": "Eficiencia de la inversión en adquisición de clientes (>3 es saludable)",
        "alert_red": Decimal("1"), "alert_yellow": Decimal("2"), "alert_green": Decimal("4"),
        "alert_direction": "higher", "target_value": Decimal("3"),
    },
    {
        "code": "C-005", "name": "Tasa de Retención de Clientes", "perspective": "Clientes",
        "category": "Retención", "unit": "%", "frequency": "Mensual",
        "formula": "(Clientes_fin - Nuevos) / Clientes_inicio × 100",
        "objective": "Proporción de clientes retenidos período a período",
        "alert_red": Decimal("70"), "alert_yellow": Decimal("80"), "alert_green": Decimal("90"),
        "alert_direction": "higher", "target_value": Decimal("85"),
    },
    {
        "code": "C-006", "name": "Tasa de Churn (Abandono)", "perspective": "Clientes",
        "category": "Retención", "unit": "%", "frequency": "Mensual",
        "formula": "Clientes Perdidos / Clientes Inicio del Período × 100",
        "objective": "Tasa de pérdida de clientes (indicador crítico a minimizar)",
        "alert_red": Decimal("10"), "alert_yellow": Decimal("7"), "alert_green": Decimal("3"),
        "alert_direction": "lower", "target_value": Decimal("5"),
    },
    {
        "code": "C-007", "name": "NPS — Net Promoter Score", "perspective": "Clientes",
        "category": "Satisfacción", "unit": "Puntos", "frequency": "Trimestral",
        "formula": "% Promotores (9-10) - % Detractores (0-6)",
        "objective": "Probabilidad de que los clientes recomienden la empresa",
        "alert_red": Decimal("0"), "alert_yellow": Decimal("20"), "alert_green": Decimal("50"),
        "alert_direction": "higher", "target_value": Decimal("40"),
    },
    {
        "code": "C-008", "name": "Concentración Top 10 Clientes", "perspective": "Clientes",
        "category": "Riesgo", "unit": "%", "frequency": "Mensual",
        "formula": "Ingresos Top 10 Clientes / Ingresos Totales × 100",
        "objective": "Riesgo de concentración de cartera (>60% es peligroso)",
        "alert_red": Decimal("70"), "alert_yellow": Decimal("55"), "alert_green": Decimal("35"),
        "alert_direction": "lower", "target_value": Decimal("50"),
    },
    {
        "code": "C-009", "name": "CxC Vencidas (>60 días)", "perspective": "Clientes",
        "category": "Riesgo", "unit": "%", "frequency": "Semanal",
        "formula": "CxC con vencimiento >60 días / CxC Total × 100",
        "objective": "Riesgo de incobrabilidad en la cartera",
        "alert_red": Decimal("20"), "alert_yellow": Decimal("10"), "alert_green": Decimal("3"),
        "alert_direction": "lower", "target_value": Decimal("5"),
    },
    # ── Perspectiva Procesos Internos ──────────────────────────────────────────
    {
        "code": "P-001", "name": "Tiempo Ciclo Pedido-Entrega", "perspective": "Procesos",
        "category": "Operaciones", "unit": "Días", "frequency": "Semanal",
        "formula": "Fecha entrega - Fecha pedido (promedio)",
        "objective": "Velocidad del proceso comercial desde pedido hasta entrega",
        "alert_red": Decimal("10"), "alert_yellow": Decimal("7"), "alert_green": Decimal("3"),
        "alert_direction": "lower", "target_value": Decimal("5"),
    },
    {
        "code": "P-002", "name": "Tasa de Procesos BPM en SLA", "perspective": "Procesos",
        "category": "BPM", "unit": "%", "frequency": "Diario",
        "formula": "Tareas completadas en tiempo / Total tareas × 100",
        "objective": "Adherencia a los tiempos comprometidos en los procesos BPM",
        "alert_red": Decimal("70"), "alert_yellow": Decimal("85"), "alert_green": Decimal("95"),
        "alert_direction": "higher", "target_value": Decimal("90"),
    },
    {
        "code": "P-003", "name": "Procesos BPM Activos", "perspective": "Procesos",
        "category": "BPM", "unit": "Unidades", "frequency": "Diario",
        "formula": "Número de instancias de proceso en estado running",
        "objective": "Monitorear la carga de trabajo operacional en BPM",
        "alert_red": Decimal("0"), "alert_yellow": Decimal("5"), "alert_green": Decimal("15"),
        "alert_direction": "higher", "target_value": Decimal("10"),
    },
    {
        "code": "P-004", "name": "Tiempo Promedio de Aprobación de Compras", "perspective": "Procesos",
        "category": "BPM", "unit": "Horas", "frequency": "Semanal",
        "formula": "Tiempo promedio desde generación hasta aprobación de OC",
        "objective": "Eficiencia del proceso de aprobación de compras",
        "alert_red": Decimal("48"), "alert_yellow": Decimal("24"), "alert_green": Decimal("8"),
        "alert_direction": "lower", "target_value": Decimal("16"),
    },
    {
        "code": "P-005", "name": "Tasa de Error en Facturación", "perspective": "Procesos",
        "category": "Calidad", "unit": "%", "frequency": "Mensual",
        "formula": "Facturas con error o nota de crédito / Total facturas × 100",
        "objective": "Calidad del proceso de facturación",
        "alert_red": Decimal("5"), "alert_yellow": Decimal("3"), "alert_green": Decimal("0.5"),
        "alert_direction": "lower", "target_value": Decimal("1"),
    },
    {
        "code": "P-006", "name": "Eficiencia de Compras", "perspective": "Procesos",
        "category": "Operaciones", "unit": "%", "frequency": "Mensual",
        "formula": "COGS Real / COGS Presupuestado × 100",
        "objective": "Desviación del costo de compras respecto al presupuesto",
        "alert_red": Decimal("115"), "alert_yellow": Decimal("110"), "alert_green": Decimal("100"),
        "alert_direction": "lower", "target_value": Decimal("105"),
    },
    {
        "code": "P-007", "name": "Tasa de Devoluciones", "perspective": "Procesos",
        "category": "Calidad", "unit": "%", "frequency": "Mensual",
        "formula": "Devoluciones $ / Ventas $ × 100",
        "objective": "Tasa de retorno de productos (proxy de calidad)",
        "alert_red": Decimal("5"), "alert_yellow": Decimal("3"), "alert_green": Decimal("1"),
        "alert_direction": "lower", "target_value": Decimal("2"),
    },
    {
        "code": "P-008", "name": "Productividad por Empleado", "perspective": "Procesos",
        "category": "Operaciones", "unit": "CLP", "frequency": "Mensual",
        "formula": "Ventas Totales / Número de Empleados",
        "objective": "Ingresos generados por empleado como proxy de productividad",
        "alert_red": Decimal("3000000"), "alert_yellow": Decimal("6000000"), "alert_green": Decimal("12000000"),
        "alert_direction": "higher", "target_value": Decimal("8000000"),
    },
    # ── Perspectiva Aprendizaje y Crecimiento ──────────────────────────────────
    {
        "code": "A-001", "name": "Tasa de Adopción del Sistema ERP", "perspective": "Aprendizaje",
        "category": "Digital", "unit": "%", "frequency": "Mensual",
        "formula": "Usuarios activos mensualmente / Usuarios licenciados × 100",
        "objective": "Adopción del ERP como herramienta de trabajo diaria",
        "alert_red": Decimal("50"), "alert_yellow": Decimal("70"), "alert_green": Decimal("90"),
        "alert_direction": "higher", "target_value": Decimal("80"),
    },
    {
        "code": "A-002", "name": "Costo RRHH / Ingresos", "perspective": "Aprendizaje",
        "category": "Capital Humano", "unit": "%", "frequency": "Mensual",
        "formula": "Costo Total RRHH (sueldos + beneficios) / Ingresos × 100",
        "objective": "Proporción del ingreso destinada a capital humano",
        "alert_red": Decimal("35"), "alert_yellow": Decimal("28"), "alert_green": Decimal("18"),
        "alert_direction": "lower", "target_value": Decimal("22"),
    },
    {
        "code": "A-003", "name": "Tasa de Rotación de Personal", "perspective": "Aprendizaje",
        "category": "Capital Humano", "unit": "%", "frequency": "Mensual",
        "formula": "Salidas voluntarias / Dotación promedio × 100",
        "objective": "Estabilidad del capital humano",
        "alert_red": Decimal("15"), "alert_yellow": Decimal("10"), "alert_green": Decimal("5"),
        "alert_direction": "lower", "target_value": Decimal("7"),
    },
    {
        "code": "A-004", "name": "Horas de Capacitación por Empleado", "perspective": "Aprendizaje",
        "category": "Capital Humano", "unit": "Horas", "frequency": "Trimestral",
        "formula": "Total horas capacitación / Número de empleados",
        "objective": "Inversión en desarrollo de competencias del equipo",
        "alert_red": Decimal("4"), "alert_yellow": Decimal("8"), "alert_green": Decimal("20"),
        "alert_direction": "higher", "target_value": Decimal("12"),
    },
    {
        "code": "A-005", "name": "eNPS — Employee Net Promoter Score", "perspective": "Aprendizaje",
        "category": "Satisfacción Interna", "unit": "Puntos", "frequency": "Semestral",
        "formula": "% Promotores internos (9-10) - % Detractores (0-6)",
        "objective": "Satisfacción y compromiso del equipo interno",
        "alert_red": Decimal("0"), "alert_yellow": Decimal("20"), "alert_green": Decimal("50"),
        "alert_direction": "higher", "target_value": Decimal("35"),
    },
    {
        "code": "A-006", "name": "Tasa de Automatización de Procesos", "perspective": "Aprendizaje",
        "category": "Digital", "unit": "%", "frequency": "Trimestral",
        "formula": "Procesos automatizados vía BPM / Total procesos identificados × 100",
        "objective": "Avance en transformación digital y automatización operacional",
        "alert_red": Decimal("10"), "alert_yellow": Decimal("30"), "alert_green": Decimal("60"),
        "alert_direction": "higher", "target_value": Decimal("50"),
    },
]


async def seed_kpis(tenant_id: uuid.UUID, db) -> None:
    """Insert all KPI definitions for a given tenant if they don't exist."""
    from sqlalchemy import select
    from app.models import BscIndicator

    for kpi in KPI_CATALOG:
        # Check if already exists
        q = select(BscIndicator).where(
            BscIndicator.tenant_id == tenant_id,
            BscIndicator.code == kpi["code"],
        )
        existing = (await db.execute(q)).scalar_one_or_none()
        if existing:
            # Update extended fields
            for field in ("formula", "frequency", "category", "alert_red", "alert_yellow",
                          "alert_green", "alert_direction", "target_value"):
                if field in kpi:
                    setattr(existing, field, kpi[field])
        else:
            indicator = BscIndicator(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                code=kpi["code"],
                name=kpi["name"],
                perspective=kpi["perspective"],
                category=kpi.get("category"),
                unit=kpi.get("unit"),
                frequency=kpi.get("frequency", "Mensual"),
                formula=kpi.get("formula"),
                objective=kpi.get("objective"),
                target_value=kpi.get("target_value"),
                alert_red=kpi.get("alert_red"),
                alert_yellow=kpi.get("alert_yellow"),
                alert_green=kpi.get("alert_green"),
                alert_direction=kpi.get("alert_direction", "higher"),
                is_active=True,
            )
            db.add(indicator)

    await db.commit()
    print(f"✅ {len(KPI_CATALOG)} KPIs seeded for tenant {tenant_id}")


if __name__ == "__main__":
    import asyncio
    from app.core.database import get_db, async_session

    async def main():
        if len(sys.argv) < 2:
            print("Usage: python -m app.services.kpi_seed <tenant_uuid>")
            sys.exit(1)
        tid = uuid.UUID(sys.argv[1])
        async with async_session() as session:
            await seed_kpis(tid, session)

    asyncio.run(main())
