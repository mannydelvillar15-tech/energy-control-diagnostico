"""
Energy & Control — Motor de Auditoría de Calidad de Energía (Panel Principal / Aguas abajo del ATS)
Archivo: pq_analyzer.py

Funcionalidades:
  - Adaptador universal de archivos CSV / Excel exportados por Circutor MYeBOX 150/1500,
    Fluke 1736/1738 y formato estándar Energy & Control.
  - Generador de dataset realista de 7 días (1008 muestras @ 10 min) para pruebas y demostraciones.
  - Separación automática de suministro: Distribuidora (Red) vs. Generador de Emergencia (ATS).
  - Análisis de Armónicos (H3–H25, THD_V, THD_I, TDD, Factor K) según IEEE 519.
  - Reconstrucción de formas de onda distorsionadas (Tensión y Corriente) mediante Síntesis de Fourier.
  - Evaluación de Desequilibrios (NEMA MG-1), Corriente de Neutro, Perturbaciones (Sags/Swells/Cortes),
    Potencias (kW, kVAR, kVA), FP real vs. cos(phi), Demanda Máxima y cálculo de compensación reactiva.
  - Motor experto de explicaciones claras y soluciones automáticas de ingeniería.
"""

from __future__ import annotations

import io
import json
import math
import unicodedata
from datetime import datetime, timedelta
import numpy as np
import pandas as pd


# Límites IEEE 519-2022 Tabla 2 (corriente en % de IL) según relación Isc/IL
# Nota IEEE 519-2022: armónicos pares h <= 6 limitados al 50% de la banda 2 <= h < 11 (pares_2_6);
# instalaciones de generación (modo generador) se evalúan con la fila Isc/IL < 20.
IEEE519_LIMITES_I = {
    "< 20 (Red débil / Generador)":   {"tdd": 5.0,  "h_3_9": 4.0,  "pares_2_6": 2.0, "h_11_15": 2.0, "h_17_21": 1.5, "h_23_33": 0.6, "h_35_50": 0.3},
    "20 - 50 (Industria estándar)":   {"tdd": 8.0,  "h_3_9": 7.0,  "pares_2_6": 3.5, "h_11_15": 3.5, "h_17_21": 2.5, "h_23_33": 1.0, "h_35_50": 0.5},
    "50 - 100 (Subestación media)":   {"tdd": 12.0, "h_3_9": 10.0, "pares_2_6": 5.0, "h_11_15": 4.5, "h_17_21": 4.0, "h_23_33": 1.5, "h_35_50": 0.7},
    "100 - 1000 (Red fuerte)":        {"tdd": 15.0, "h_3_9": 12.0, "pares_2_6": 6.0, "h_11_15": 5.5, "h_17_21": 5.0, "h_23_33": 2.0, "h_35_50": 1.0},
    "> 1000 (Muy fuerte)":            {"tdd": 20.0, "h_3_9": 15.0, "pares_2_6": 7.5, "h_11_15": 7.0, "h_17_21": 6.0, "h_23_33": 2.5, "h_35_50": 1.4},
}

ORDENES_ARMONICOS_PARES = [2, 4, 6]
ORDENES_ARMONICOS_IMPARES = [3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25]
ORDENES_ARMONICOS_CLAVE = [2, 3, 4, 5, 6, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25]

# Perfiles Económicos y Tarifarios (República Dominicana SIE/SENI 2026 como referencia principal + Europa)
# Fuentes referenciales RD: Resoluciones Tarifarias SIE 2026 (EDESUR/EDENORTE/EDEESTE: MTD-1, MTD-2, BTD),
# Horario Punta SENI 19:00-23:59, umbral penalización FP < 0.90, Factor de Emisión SENI MEM (0.63 kg CO2e/kWh),
# Tasa de cambio referencia BCRD (~RD$ 61.50 / US$).
PRESETS_ECONOMICOS = {
    "🇩🇴 RD — MTD-1 (Media Tensión, EDEs — RD$)": {
        "moneda": "RD$",
        "tasa_cambio_rd_usd": 61.50,
        "tarifa_punta": 9.40,
        "tarifa_llano": 9.15,
        "tarifa_valle": 9.15,
        "cargo_demanda_kw_mes": 625.0,
        "fp_umbral_pen": 0.90,
        "factor_emision_co2": 0.63,
        "horario_punta": "rd_seni",
        "costo_unit_kvar": 8000.0,
        "costo_unit_apf_a": 11400.0,
        "capex_react_base": 115000.0,
        "capex_bal_base": 75000.0,
        "capex_zigzag_base": 155000.0,
        "wacc_pct": 12.0,
        "opex_pct": 3.0,
        "descripcion": "Tarifa Media Tensión con Demanda (trafo distribuidora) — EDESUR/EDENORTE/EDEESTE (SIE 2026). Horario Punta SENI: 19:00–23:59. Penalización FP < 0.90. CO₂ SENI: 0.63 kg/kWh.",
    },
    "🇩🇴 RD — MTD-2 (MT Trafo Propio, EDEs — RD$)": {
        "moneda": "RD$",
        "tasa_cambio_rd_usd": 61.50,
        "tarifa_punta": 8.95,
        "tarifa_llano": 8.75,
        "tarifa_valle": 8.75,
        "cargo_demanda_kw_mes": 450.0,
        "fp_umbral_pen": 0.90,
        "factor_emision_co2": 0.63,
        "horario_punta": "rd_seni",
        "costo_unit_kvar": 8000.0,
        "costo_unit_apf_a": 11400.0,
        "capex_react_base": 115000.0,
        "capex_bal_base": 75000.0,
        "capex_zigzag_base": 155000.0,
        "wacc_pct": 12.0,
        "opex_pct": 3.0,
        "descripcion": "Tarifa Media Tensión con transformador propiedad del cliente (SIE 2026). Menor cargo por potencia (~RD$ 450/kW-mes) y energía (~RD$ 8.75/kWh). Horario Punta SENI: 19:00–23:59.",
    },
    "🇩🇴 RD — BTD (Baja Tensión con Demanda — RD$)": {
        "moneda": "RD$",
        "tasa_cambio_rd_usd": 61.50,
        "tarifa_punta": 9.60,
        "tarifa_llano": 9.30,
        "tarifa_valle": 9.30,
        "cargo_demanda_kw_mes": 1189.0,
        "fp_umbral_pen": 0.90,
        "factor_emision_co2": 0.63,
        "horario_punta": "rd_seni",
        "costo_unit_kvar": 8000.0,
        "costo_unit_apf_a": 11400.0,
        "capex_react_base": 115000.0,
        "capex_bal_base": 75000.0,
        "capex_zigzag_base": 155000.0,
        "wacc_pct": 12.0,
        "opex_pct": 3.0,
        "descripcion": "Tarifa Baja Tensión con Demanda para comercios y PYMEs industriales (SIE 2026). Cargo demanda alto (~RD$ 1,189/kW-mes) y energía ~RD$ 9.30/kWh. Penalización FP < 0.90.",
    },
    "🇩🇴 RD — Industrial Dolarizada (MTD-1 / BTD — US$)": {
        "moneda": "US$",
        "tasa_cambio_rd_usd": 61.50,
        "tarifa_punta": 0.155,
        "tarifa_llano": 0.149,
        "tarifa_valle": 0.149,
        "cargo_demanda_kw_mes": 10.20,
        "fp_umbral_pen": 0.90,
        "factor_emision_co2": 0.63,
        "horario_punta": "rd_seni",
        "costo_unit_kvar": 130.0,
        "costo_unit_apf_a": 185.0,
        "capex_react_base": 1850.0,
        "capex_bal_base": 1200.0,
        "capex_zigzag_base": 2500.0,
        "wacc_pct": 10.0,
        "opex_pct": 3.0,
        "descripcion": "Presupuesto industrial en dólares (US$) para zonas francas y empresas en RD (equivalente MTD-1 @ RD$ 61.50/US$, costos CAPEX nacionalizados, CO₂ SENI 0.63 kg/kWh).",
    },
    "🇪🇸 España / Europa (Industrial — €)": {
        "moneda": "€",
        "tasa_cambio_rd_usd": 61.50,
        "tarifa_punta": 0.22,
        "tarifa_llano": 0.17,
        "tarifa_valle": 0.12,
        "cargo_demanda_kw_mes": 14.0,
        "fp_umbral_pen": 0.95,
        "factor_emision_co2": 0.25,
        "horario_punta": "estandar",
        "costo_unit_kvar": 115.0,
        "costo_unit_apf_a": 165.0,
        "capex_react_base": 1800.0,
        "capex_bal_base": 1200.0,
        "capex_zigzag_base": 2500.0,
        "wacc_pct": 8.0,
        "opex_pct": 3.0,
        "descripcion": "Referencia tarifaria industrial europea (3.0TD / 6.1TD en €). Umbral de penalización por reactiva cos(φ) < 0.95.",
    },
}


def obtener_limites_tension_ieee519(v_nom: float) -> dict:
    """
    Retorna límites oficiales de distorsión de tensión según IEEE 519-2022 Tabla 1
    más umbrales preventivos de alerta para equipos electrónicos sensibles.
    En BT (<= 1 kV): límite oficial 8.0% THD_V / 5.0% individual; alerta preventiva 5.0% / 3.0%.
    """
    v = float(v_nom or 480.0)
    if v <= 1000.0:
        return {"nivel": "BT (≤ 1 kV)", "thd_v_lim": 8.0, "ind_v_lim": 5.0, "thd_v_warn": 5.0, "ind_v_warn": 3.0}
    if v <= 69000.0:
        return {"nivel": "MT (1–69 kV)", "thd_v_lim": 5.0, "ind_v_lim": 3.0, "thd_v_warn": 4.0, "ind_v_warn": 2.4}
    if v <= 161000.0:
        return {"nivel": "AT (69–161 kV)", "thd_v_lim": 2.5, "ind_v_lim": 1.5, "thd_v_warn": 2.0, "ind_v_warn": 1.2}
    return {"nivel": "MAT (> 161 kV)", "thd_v_lim": 1.5, "ind_v_lim": 1.0, "thd_v_warn": 1.2, "ind_v_warn": 0.8}


def obtener_categoria_isc_il(ratio_isc_il: float) -> str:
    """Mapea la relación numérica Isc/IL a la categoría exacta de IEEE519_LIMITES_I."""
    r = float(ratio_isc_il or 0.0)
    if r < 20.0:
        return "< 20 (Red débil / Generador)"
    if r < 50.0:
        return "20 - 50 (Industria estándar)"
    if r < 100.0:
        return "50 - 100 (Subestación media)"
    if r < 1000.0:
        return "100 - 1000 (Red fuerte)"
    return "> 1000 (Muy fuerte)"


def _norm_col(name: str) -> str:
    s = str(name or "").strip().lower()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    for ch in ("(", ")", "[", "]", "%", "°", ".", "/", "-", ":", " "):
        s = s.replace(ch, "_")
    while "__" in s:
        s = s.replace("__", "_")
    return s.strip("_")


# Alias de columnas para Circutor MYeBOX 150/1500, Fluke 1736/1738 y formato estándar
COLUMN_ALIASES = {
    "timestamp": [
        "timestamp", "fecha_hora", "fecha_y_hora", "date_time", "datetime", "time",
        "fecha", "date", "start_time", "hora_inicio", "registro", "ts"
    ],
    "fuente": [
        "fuente", "source", "ats_estado", "estado_ats", "ats", "modo_fuente",
        "di1", "entrada_digital_1", "generator_mode", "red_generador"
    ],
    "v_l1_l2": [
        "v_l1_l2", "vl1_l2", "u12", "v12", "u_l1_l2", "v_ab", "vab",
        "u12_rms_avg", "u12_avg", "v12_avg", "voltage_l1_l2", "tension_l1_l2", "v_l1", "vl1"
    ],
    "v_l2_l3": [
        "v_l2_l3", "vl2_l3", "u23", "v23", "u_l2_l3", "v_bc", "vbc",
        "u23_rms_avg", "u23_avg", "v23_avg", "voltage_l2_l3", "tension_l2_l3", "v_l2", "vl2"
    ],
    "v_l3_l1": [
        "v_l3_l1", "vl3_l1", "u31", "v31", "u_l3_l1", "v_ca", "vca",
        "u31_rms_avg", "u31_avg", "v31_avg", "voltage_l3_l1", "tension_l3_l1", "v_l3", "vl3"
    ],
    "i_l1": [
        "i_l1", "il1", "i1", "a1", "i_a", "ia", "i1_rms_avg", "i1_avg",
        "a_rms_avg", "current_l1", "corriente_l1", "il1_avg"
    ],
    "i_l2": [
        "i_l2", "il2", "i2", "a2", "i_b", "ib", "i2_rms_avg", "i2_avg",
        "b_rms_avg", "current_l2", "corriente_l2", "il2_avg"
    ],
    "i_l3": [
        "i_l3", "il3", "i3", "a3", "i_c", "ic", "i3_rms_avg", "i3_avg",
        "c_rms_avg", "current_l3", "corriente_l3", "il3_avg"
    ],
    "i_n": [
        "i_n", "in", "i_neutro", "corriente_neutro", "in_rms_avg", "in_avg",
        "n_rms_avg", "neutral_current", "i4"
    ],
    "freq_hz": [
        "freq_hz", "frecuencia", "frecuencia_hz", "freq", "hz", "f_avg", "frequency_avg", "frequency"
    ],
    "p_kw": [
        "p_kw", "kw", "p_total_kw", "potencia_activa_kw", "p_tot", "p_iii",
        "active_power_total", "kw_total", "p_avg_kw", "p_total"
    ],
    "q_kvar": [
        "q_kvar", "kvar", "q_total_kvar", "potencia_reactiva_kvar", "q_tot", "q_iii",
        "reactive_power_total", "kvar_total", "q_avg_kvar", "q_total"
    ],
    "s_kva": [
        "s_kva", "kva", "s_total_kva", "potencia_aparente_kva", "s_tot", "s_iii",
        "apparent_power_total", "kva_total", "s_avg_kva", "s_total"
    ],
    "fp": [
        "fp", "pf", "pf_total", "pf_iii", "factor_potencia", "power_factor", "pf_avg"
    ],
    "cos_phi": [
        "cos_phi", "cosphi", "dpf", "dpf_total", "cos_iii", "displacement_pf", "cos_phi_avg"
    ],
    "thd_v": [
        "thd_v", "thdv", "thd_v_pct", "thd_u", "thdu", "thd_u_avg", "v_thd_avg",
        "thd_tension", "thdv_l1"
    ],
    "thd_i": [
        "thd_i", "thdi", "thd_i_pct", "thd_a", "thda", "thd_i_avg", "a_thd_avg",
        "thd_corriente", "thdi_l1"
    ],
}

for _h in ORDENES_ARMONICOS_CLAVE:
    _h2 = f"{_h:02d}"
    _extra_i = [f"hi_{_h2}", f"i_h{_h2}", f"a_h{_h2}", f"h{_h2}_i", f"ih{_h2}"] if _h < 10 else []
    _extra_v = [f"hv_{_h2}", f"v_h{_h2}", f"u_h{_h2}", f"h{_h2}_v", f"vh{_h2}"] if _h < 10 else []
    COLUMN_ALIASES[f"hi_{_h}"] = [
        f"hi_{_h}", f"i_h{_h}", f"ih{_h}", f"h{_h}_i", f"h{_h}_i_pct", f"a_h{_h}",
        f"arm_i_{_h}", f"harmonic_i_{_h}", f"i_arm_{_h}"
    ] + _extra_i
    COLUMN_ALIASES[f"hv_{_h}"] = [
        f"hv_{_h}", f"v_h{_h}", f"vh{_h}", f"u_h{_h}", f"h{_h}_v", f"h{_h}_v_pct",
        f"arm_v_{_h}", f"harmonic_v_{_h}", f"v_arm_{_h}"
    ] + _extra_v


def generar_csv_muestra_7dias(
    formato: str = "estandar",
    v_nom: float = 480.0,
    freq_nom: float = 60.0,
    semilla: int = 42,
) -> pd.DataFrame:
    """
    Genera un estudio realista de 7 días (1,008 muestras cada 10 minutos) instalado
    aguas abajo del Transfer Switch (ATS) de una planta industrial.
    Incluye:
      - Perfiles reales de turno diurno/nocturno y fin de semana.
      - 2 eventos de operación en Generador de Emergencia (1 corte en plena carga + 1 prueba semanal).
      - Armónicos de VFDs de 6 pulsos (H5, H7, H11, H13) + cargas monofásicas/LED (H3, H9) + neutro elevado.
      - Desequilibrio de tensión NEMA MG-1 en picos de la distribuidora.
      - Bajo factor de potencia inductivo + alta distorsión armónica (escenario crítico para bancos detuned).
      - Huecos de tensión (sags) y 1 sobretensión breve (swell).
    """
    rng = np.random.default_rng(semilla)
    inicio = datetime(2026, 12, 1, 0, 0, 0)  # Martes 00:00 -> 7 días exactos
    n_muestras = 7 * 24 * 6  # cada 10 minutos = 1,008 muestras

    registros = []
    for idx in range(n_muestras):
        ts = inicio + timedelta(minutes=10 * idx)
        dow = ts.weekday()  # 0=Lun .. 6=Dom
        hora = ts.hour + ts.minute / 60.0

        # Determinar fuente ATS:
        # Evento 1: Miércoles (día 1) de 14:10 a 16:40 -> Corte distribuidora en plena carga
        # Evento 2: Sábado (día 4) de 09:00 a 10:30 -> Prueba semanal de generador
        es_gen_corte = (idx >= (1 * 144 + 14 * 6 + 1)) and (idx <= (1 * 144 + 16 * 6 + 4))
        es_gen_prueba = (idx >= (4 * 144 + 9 * 6)) and (idx <= (4 * 144 + 10 * 6 + 3))
        en_generador = es_gen_corte or es_gen_prueba

        # Perfil realista de carga (factor de 0.25 a 1.00)
        if dow < 5:  # Lunes a Viernes
            if 7.0 <= hora < 12.0:
                carga_base = 0.84 + 0.08 * math.sin((hora - 7.0) * math.pi / 5.0)
            elif 12.0 <= hora < 13.0:
                carga_base = 0.62
            elif 13.0 <= hora < 17.5:
                carga_base = 0.88 + 0.07 * math.sin((hora - 13.0) * math.pi / 4.5)
            elif 17.5 <= hora < 21.0:
                carga_base = 0.54
            else:
                carga_base = 0.30
        elif dow == 5:  # Sábado medio turno
            carga_base = 0.52 if 8.0 <= hora < 13.0 else 0.26
        else:  # Domingo base (chillers/servicios)
            carga_base = 0.25

        # Pico extraordinario el jueves a las 10:30-11:30 (arranque compresor + líneas)
        if idx in range(2 * 144 + 10 * 6 + 3, 2 * 144 + 11 * 6 + 4):
            carga_base = 1.03

        carga = float(np.clip(carga_base + rng.normal(0.0, 0.028), 0.18, 1.08))

        # Corrientes por fase (planta ~340 A nominales a 480 V -> ~280 kVA)
        i_nom_planta = 340.0 * (480.0 / v_nom)
        i_base = i_nom_planta * carga
        # Desbalance real: Fase L2 sobrecargada por iluminación/equipos monofásicos (+9% a +12%)
        i_l1 = max(15.0, i_base * (0.94 + rng.normal(0.0, 0.015)))
        i_l2 = max(15.0, i_base * (1.10 + rng.normal(0.0, 0.018)))
        i_l3 = max(15.0, i_base * (0.96 + rng.normal(0.0, 0.015)))

        # Voltajes línea-línea y eventos de perturbación (Sags / Swells / Corte)
        if en_generador:
            # En generador: tensión ligeramente más baja al entrar carga y frecuencia ~59.3-59.8 Hz
            v_prom_obj = v_nom * (0.985 if es_gen_corte else 0.996)
            v_l1_l2 = v_prom_obj * (1.004 + rng.normal(0.0, 0.002))
            v_l2_l3 = v_prom_obj * (0.993 + rng.normal(0.0, 0.002))
            v_l3_l1 = v_prom_obj * (1.003 + rng.normal(0.0, 0.002))
            freq = freq_nom - (0.58 if es_gen_corte else 0.22) + rng.normal(0.0, 0.08)
        else:
            # En distribuidora: caída en horas pico + desequilibrio >2% en picos vespertinos
            caida_pico = -0.022 if (dow < 5 and 13.0 <= hora < 17.5) else 0.008
            v_prom_obj = v_nom * (1.0 + caida_pico)
            desb_extra = 0.024 if (dow in (0, 2, 3) and 14.0 <= hora < 17.0) else 0.009
            v_l1_l2 = v_prom_obj * (1.0 + desb_extra + rng.normal(0.0, 0.0025))
            v_l2_l3 = v_prom_obj * (1.0 - desb_extra * 0.95 + rng.normal(0.0, 0.0025))
            v_l3_l1 = v_prom_obj * (1.0 - 0.001 + rng.normal(0.0, 0.0025))
            freq = freq_nom + rng.normal(0.0, 0.025)

        # Inyectar eventos puntuales realistas en red distribuidora:
        # 1) Microcorte / Sag justo antes de entrar el generador el miércoles
        if idx == (1 * 144 + 14 * 6):
            v_l1_l2, v_l2_l3, v_l3_l1 = v_nom * 0.78, v_nom * 0.76, v_nom * 0.79
        # 2) Dos sags adicionales (martes 11:20 y viernes 15:10)
        elif idx in (0 * 144 + 11 * 6 + 2, 3 * 144 + 15 * 6 + 1):
            v_l1_l2, v_l2_l3, v_l3_l1 = v_nom * 0.85, v_nom * 0.84, v_nom * 0.86
        # 3) Sobretensión (swell) en madrugada domingo 03:20 (baja carga en subestación)
        elif idx == (5 * 144 + 3 * 6 + 2):
            v_l1_l2, v_l2_l3, v_l3_l1 = v_nom * 1.088, v_nom * 1.092, v_nom * 1.085

        # Espectro de armónicos de corriente (% respecto a fundamental H1)
        # Mayor contenido de H5/H7 en horario de producción por VFDs de 6 pulsos
        vfd_factor = 1.0 if carga > 0.55 else 0.65
        hi = {
            2:  max(0.05, (1.28 if carga > 0.72 else 0.35) + rng.normal(0.0, 0.14)),
            3:  max(0.5, (5.2 if carga > 0.5 else 6.8) + rng.normal(0.0, 0.4)),
            4:  max(0.03, (0.68 if carga > 0.72 else 0.18) + rng.normal(0.0, 0.08)),
            5:  max(1.0, 14.2 * vfd_factor + rng.normal(0.0, 0.9)),
            6:  max(0.02, (0.34 if carga > 0.72 else 0.10) + rng.normal(0.0, 0.05)),
            7:  max(0.8, 8.6 * vfd_factor + rng.normal(0.0, 0.6)),
            9:  max(0.2, 2.1 + rng.normal(0.0, 0.25)),
            11: max(0.3, 4.4 * vfd_factor + rng.normal(0.0, 0.35)),
            13: max(0.2, 2.9 * vfd_factor + rng.normal(0.0, 0.25)),
            15: max(0.1, 0.9 + rng.normal(0.0, 0.12)),
            17: max(0.1, 1.8 * vfd_factor + rng.normal(0.0, 0.18)),
            19: max(0.1, 1.3 * vfd_factor + rng.normal(0.0, 0.14)),
            21: max(0.05, 0.4 + rng.normal(0.0, 0.06)),
            23: max(0.05, 0.9 * vfd_factor + rng.normal(0.0, 0.10)),
            25: max(0.05, 0.6 * vfd_factor + rng.normal(0.0, 0.08)),
        }
        thd_i = math.sqrt(sum(v ** 2 for v in hi.values()))

        z_mult = 1.85 if en_generador else 1.0
        hv = {
            2:  max(0.02, (0.32 if carga > 0.72 else 0.10) * z_mult + rng.normal(0.0, 0.04)),
            3:  max(0.1, 1.15 * z_mult + rng.normal(0.0, 0.08)),
            4:  max(0.01, (0.18 if carga > 0.72 else 0.06) * z_mult + rng.normal(0.0, 0.02)),
            5:  max(0.2, 3.65 * vfd_factor * z_mult + rng.normal(0.0, 0.22)),
            6:  max(0.01, (0.10 if carga > 0.72 else 0.03) * z_mult + rng.normal(0.0, 0.02)),
            7:  max(0.15, 2.25 * vfd_factor * z_mult + rng.normal(0.0, 0.15)),
            9:  max(0.05, 0.45 * z_mult + rng.normal(0.0, 0.05)),
            11: max(0.1, 1.25 * vfd_factor * z_mult + rng.normal(0.0, 0.10)),
            13: max(0.08, 0.85 * vfd_factor * z_mult + rng.normal(0.0, 0.08)),
            15: max(0.02, 0.20 * z_mult + rng.normal(0.0, 0.03)),
            17: max(0.05, 0.48 * vfd_factor * z_mult + rng.normal(0.0, 0.05)),
            19: max(0.04, 0.35 * vfd_factor * z_mult + rng.normal(0.0, 0.04)),
            21: max(0.01, 0.12 * z_mult + rng.normal(0.0, 0.02)),
            23: max(0.02, 0.22 * vfd_factor * z_mult + rng.normal(0.0, 0.03)),
            25: max(0.02, 0.15 * vfd_factor * z_mult + rng.normal(0.0, 0.02)),
        }
        thd_v = math.sqrt(sum(v ** 2 for v in hv.values()))

        # Corriente de neutro: suma vectorial de desbalance + 3 × armónicos triplen (H3, H9, H15)
        i_prom = (i_l1 + i_l2 + i_l3) / 3.0
        i_desb_vec = abs(i_l2 - (i_l1 + i_l3) / 2.0)
        i_triplen = 3.0 * i_prom * (math.sqrt(hi[3] ** 2 + hi[9] ** 2 + hi[15] ** 2) / 100.0)
        i_n = math.sqrt(i_desb_vec ** 2 + i_triplen ** 2) + abs(rng.normal(0.0, 1.8))

        # Potencias y Factor de Potencia (cos_phi desplazamiento vs FP verdadero por distorsión)
        v_prom = (v_l1_l2 + v_l2_l3 + v_l3_l1) / 3.0
        cos_phi = float(np.clip((0.83 if carga > 0.55 else 0.87) + rng.normal(0.0, 0.014), 0.72, 0.96))
        fp_real = float(cos_phi / math.sqrt(1.0 + (thd_i / 100.0) ** 2))
        s_kva = (math.sqrt(3.0) * v_prom * i_prom) / 1000.0
        p_kw = s_kva * fp_real
        q_kvar = s_kva * math.sqrt(max(0.0, 1.0 - cos_phi ** 2))

        row = {
            "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "fuente": "Generador" if en_generador else "Distribuidora",
            "v_l1_l2": round(v_l1_l2, 1),
            "v_l2_l3": round(v_l2_l3, 1),
            "v_l3_l1": round(v_l3_l1, 1),
            "i_l1": round(i_l1, 1),
            "i_l2": round(i_l2, 1),
            "i_l3": round(i_l3, 1),
            "i_n": round(i_n, 1),
            "freq_hz": round(freq, 2),
            "p_kw": round(p_kw, 2),
            "q_kvar": round(q_kvar, 2),
            "s_kva": round(s_kva, 2),
            "cos_phi": round(cos_phi, 3),
            "fp": round(fp_real, 3),
            "thd_v": round(thd_v, 2),
            "thd_i": round(thd_i, 2),
        }
        for h in ORDENES_ARMONICOS_CLAVE:
            row[f"hi_{h}"] = round(hi[h], 2)
            row[f"hv_{h}"] = round(hv[h], 2)
        registros.append(row)

    df = pd.DataFrame(registros)

    if formato == "circutor":
        rename_c = {
            "timestamp": "Fecha/Hora",
            "fuente": "DI1",
            "v_l1_l2": "U12 Avg (V)",
            "v_l2_l3": "U23 Avg (V)",
            "v_l3_l1": "U31 Avg (V)",
            "i_l1": "I1 Avg (A)",
            "i_l2": "I2 Avg (A)",
            "i_l3": "I3 Avg (A)",
            "i_n": "IN Avg (A)",
            "freq_hz": "Freq (Hz)",
            "p_kw": "P III (kW)",
            "q_kvar": "Q III (kvar)",
            "s_kva": "S III (kVA)",
            "cos_phi": "Cos III",
            "fp": "PF III",
            "thd_v": "THD U Avg (%)",
            "thd_i": "THD I Avg (%)",
        }
        for h in ORDENES_ARMONICOS_CLAVE:
            rename_c[f"hi_{h}"] = f"I H{h} (%)"
            rename_c[f"hv_{h}"] = f"U H{h} (%)"
        df = df.rename(columns=rename_c)
    elif formato == "fluke":
        rename_f = {
            "timestamp": "Start Time",
            "fuente": "Source",
            "v_l1_l2": "U12 RMS Avg",
            "v_l2_l3": "U23 RMS Avg",
            "v_l3_l1": "U31 RMS Avg",
            "i_l1": "A RMS Avg",
            "i_l2": "B RMS Avg",
            "i_l3": "C RMS Avg",
            "i_n": "N RMS Avg",
            "freq_hz": "Frequency Avg",
            "p_kw": "Active Power Total",
            "q_kvar": "Reactive Power Total",
            "s_kva": "Apparent Power Total",
            "cos_phi": "DPF Total",
            "fp": "PF Total",
            "thd_v": "V THD Avg",
            "thd_i": "A THD Avg",
        }
        for h in ORDENES_ARMONICOS_CLAVE:
            rename_f[f"hi_{h}"] = f"A H{h}"
            rename_f[f"hv_{h}"] = f"V H{h}"
        df = df.rename(columns=rename_f)

    return df


def exportar_csv_bytes(df: pd.DataFrame, formato: str = "estandar") -> bytes:
    if formato == "circutor":
        return df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
    return df.to_csv(index=False, sep=",", decimal=".").encode("utf-8-sig")


def _to_numeric_series(s: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(s):
        return pd.to_numeric(s, errors="coerce")
    cleaned = s.astype(str).str.strip().str.replace(" ", "", regex=False)
    # Manejar coma decimal europea (ej. "478,5") sin romper miles
    has_comma_dec = cleaned.str.contains(r"^\-?\d+,\d+$", regex=True).mean() > 0.3
    if has_comma_dec:
        cleaned = cleaned.str.replace(",", ".", regex=False)
    else:
        cleaned = cleaned.str.replace(",", "", regex=False)
    return pd.to_numeric(cleaned, errors="coerce")


def detectar_y_normalizar_dataframe(
    df_raw: pd.DataFrame,
    v_nom: float = 480.0,
    freq_nom: float = 60.0,
    deteccion_gen_auto: bool = True,
) -> tuple[pd.DataFrame, dict]:
    """
    Normaliza automáticamente cualquier CSV/Excel de Circutor MYeBOX, Fluke 1736/1738 o estándar
    a un esquema canónico limpio para el motor de diagnóstico.
    """
    norm_map = {_norm_col(c): c for c in df_raw.columns}
    mapeo_usado = {}

    def _find_col(canon_key: str):
        for alias in COLUMN_ALIASES.get(canon_key, []):
            if alias in norm_map:
                mapeo_usado[canon_key] = norm_map[alias]
                return norm_map[alias]
        # Búsqueda por prefijo si trae unidades entre paréntesis (ej. u12_avg_v)
        for alias in COLUMN_ALIASES.get(canon_key, []):
            for nc, orig in norm_map.items():
                if nc.startswith(alias + "_") or nc == alias:
                    mapeo_usado[canon_key] = orig
                    return orig
        return None

    # Detectar marca aproximada por nombres de columnas
    raw_joined = " ".join(str(c).lower() for c in df_raw.columns)
    if "u12 avg" in raw_joined or "p iii" in raw_joined or "pf iii" in raw_joined:
        origen_detectado = "Circutor MYeBOX (detectado automáticamente)"
    elif "start time" in raw_joined or "u12 rms avg" in raw_joined or "dpf total" in raw_joined:
        origen_detectado = "Fluke 1736 / 1738 (detectado automáticamente)"
    else:
        origen_detectado = "Formato Estándar Energy & Control"

    n = len(df_raw)
    df = pd.DataFrame(index=range(n))

    col_ts = _find_col("timestamp")
    if col_ts is not None:
        ts_parsed = pd.to_datetime(df_raw[col_ts], errors="coerce", dayfirst=False)
        if ts_parsed.isna().mean() > 0.5:
            ts_parsed = pd.to_datetime(df_raw[col_ts], errors="coerce", dayfirst=True)
        if ts_parsed.isna().all():
            ts_parsed = pd.date_range(datetime.now() - timedelta(days=7), periods=n, freq="10min")
        df["timestamp"] = ts_parsed
    else:
        df["timestamp"] = pd.date_range(datetime.now() - timedelta(days=7), periods=n, freq="10min")

    # Variables numéricas principales
    def _num_or_default(key: str, default_val: float) -> pd.Series:
        col = _find_col(key)
        if col is not None:
            s = _to_numeric_series(df_raw[col])
            return s.fillna(s.median() if not s.dropna().empty else default_val)
        return pd.Series([default_val] * n, dtype=float)

    df["v_l1_l2"] = _num_or_default("v_l1_l2", v_nom)
    df["v_l2_l3"] = _num_or_default("v_l2_l3", df["v_l1_l2"].median() if "v_l1_l2" in mapeo_usado else v_nom)
    df["v_l3_l1"] = _num_or_default("v_l3_l1", df["v_l1_l2"].median() if "v_l1_l2" in mapeo_usado else v_nom)

    df["i_l1"] = _num_or_default("i_l1", 0.0).clip(lower=0.0)
    df["i_l2"] = _num_or_default("i_l2", df["i_l1"].median() if "i_l1" in mapeo_usado else 0.0).clip(lower=0.0)
    df["i_l3"] = _num_or_default("i_l3", df["i_l1"].median() if "i_l1" in mapeo_usado else 0.0).clip(lower=0.0)

    col_in = _find_col("i_n")
    if col_in is not None:
        df["i_n"] = _to_numeric_series(df_raw[col_in]).fillna(0.0).clip(lower=0.0)
    else:
        # Estimación conservadora si el archivo no midió neutro
        df["i_n"] = (df[["i_l1", "i_l2", "i_l3"]].max(axis=1) - df[["i_l1", "i_l2", "i_l3"]].min(axis=1)) * 0.65

    df["freq_hz"] = _num_or_default("freq_hz", freq_nom)

    # Potencias (si vienen en W/VA/var convertir automáticamente a kW/kVA/kvar)
    v_prom_s = df[["v_l1_l2", "v_l2_l3", "v_l3_l1"]].mean(axis=1)
    i_prom_s = df[["i_l1", "i_l2", "i_l3"]].mean(axis=1)
    s_calc_kva = (math.sqrt(3.0) * v_prom_s * i_prom_s) / 1000.0

    col_s = _find_col("s_kva")
    if col_s is not None:
        s_raw = _to_numeric_series(df_raw[col_s]).fillna(s_calc_kva)
        if s_raw.median() > max(s_calc_kva.median() * 50.0, 5000.0):
            s_raw = s_raw / 1000.0
        df["s_kva"] = s_raw.clip(lower=0.0)
    else:
        df["s_kva"] = s_calc_kva

    col_fp = _find_col("fp")
    col_cos = _find_col("cos_phi")
    if col_fp is not None:
        df["fp"] = _to_numeric_series(df_raw[col_fp]).abs().clip(0.05, 1.0).fillna(0.88)
    else:
        df["fp"] = 0.88

    if col_cos is not None:
        df["cos_phi"] = _to_numeric_series(df_raw[col_cos]).abs().clip(0.05, 1.0).fillna(df["fp"])
    else:
        df["cos_phi"] = df["fp"]

    col_p = _find_col("p_kw")
    if col_p is not None:
        p_raw = _to_numeric_series(df_raw[col_p]).fillna(df["s_kva"] * df["fp"])
        if p_raw.median() > max(df["s_kva"].median() * 50.0, 5000.0):
            p_raw = p_raw / 1000.0
        df["p_kw"] = p_raw.clip(lower=0.0)
    else:
        df["p_kw"] = (df["s_kva"] * df["fp"]).clip(lower=0.0)

    col_q = _find_col("q_kvar")
    if col_q is not None:
        q_raw = _to_numeric_series(df_raw[col_q]).fillna(0.0)
        if q_raw.abs().median() > max(df["s_kva"].median() * 50.0, 5000.0):
            q_raw = q_raw / 1000.0
        df["q_kvar"] = q_raw
    else:
        df["q_kvar"] = (df["s_kva"] * np.sqrt(np.clip(1.0 - df["cos_phi"] ** 2, 0.0, 1.0)))

    # Armónicos individuales (incluyendo pares H2, H4, H6)
    tiene_armonicos_i = False
    tiene_armonicos_v = False
    tiene_armonicos_pares = False
    for h in ORDENES_ARMONICOS_CLAVE:
        ci = _find_col(f"hi_{h}")
        if ci is not None:
            df[f"hi_{h}"] = _to_numeric_series(df_raw[ci]).fillna(0.0).clip(lower=0.0)
            tiene_armonicos_i = True
            if h in ORDENES_ARMONICOS_PARES:
                tiene_armonicos_pares = True
        else:
            df[f"hi_{h}"] = 0.0

        cv = _find_col(f"hv_{h}")
        if cv is not None:
            df[f"hv_{h}"] = _to_numeric_series(df_raw[cv]).fillna(0.0).clip(lower=0.0)
            tiene_armonicos_v = True
            if h in ORDENES_ARMONICOS_PARES:
                tiene_armonicos_pares = True
        else:
            df[f"hv_{h}"] = 0.0

    col_thdv = _find_col("thd_v")
    if col_thdv is not None:
        df["thd_v"] = _to_numeric_series(df_raw[col_thdv]).fillna(0.0).clip(lower=0.0)
    elif tiene_armonicos_v:
        df["thd_v"] = np.sqrt(sum(df[f"hv_{h}"] ** 2 for h in ORDENES_ARMONICOS_CLAVE))
    else:
        df["thd_v"] = 0.0

    col_thdi = _find_col("thd_i")
    if col_thdi is not None:
        df["thd_i"] = _to_numeric_series(df_raw[col_thdi]).fillna(0.0).clip(lower=0.0)
    elif tiene_armonicos_i:
        df["thd_i"] = np.sqrt(sum(df[f"hi_{h}"] ** 2 for h in ORDENES_ARMONICOS_CLAVE))
    else:
        df["thd_i"] = 0.0

    # Si no venían armónicos individuales pero sí THD_I / THD_V, estimar perfil industrial orientativo para visualización
    armonicos_estimados = False
    if not tiene_armonicos_i and df["thd_i"].max() > 0.5:
        armonicos_estimados = True
        pesos_i = {3: 0.28, 5: 0.74, 7: 0.46, 9: 0.11, 11: 0.24, 13: 0.16, 15: 0.05, 17: 0.10, 19: 0.07, 21: 0.02, 23: 0.05, 25: 0.03}
        norm_p = math.sqrt(sum(w ** 2 for w in pesos_i.values()))
        for h, w in pesos_i.items():
            df[f"hi_{h}"] = (df["thd_i"] * (w / norm_p)).round(2)
    if not tiene_armonicos_v and df["thd_v"].max() > 0.2:
        pesos_v = {3: 0.26, 5: 0.76, 7: 0.45, 9: 0.10, 11: 0.24, 13: 0.16, 15: 0.04, 17: 0.09, 19: 0.06, 21: 0.02, 23: 0.04, 25: 0.03}
        norm_pv = math.sqrt(sum(w ** 2 for w in pesos_v.values()))
        for h, w in pesos_v.items():
            df[f"hv_{h}"] = (df["thd_v"] * (w / norm_pv)).round(2)

    # Separación de fuente: Distribuidora vs. Generador (ATS)
    col_fuente = _find_col("fuente")
    metodo_ats = "Contacto auxiliar ATS (columna detectada)"
    if col_fuente is not None:
        raw_f = df_raw[col_fuente].astype(str).str.strip().str.lower()
        df["fuente"] = np.where(
            raw_f.str.contains("gen|emerg|planta|backup|1|true|on|si|yes"),
            "Generador",
            "Distribuidora"
        )
    elif deteccion_gen_auto:
        # Heurística por desviación sostenida de frecuencia (>0.25 Hz respecto a nominal)
        es_gen = (df["freq_hz"] - freq_nom).abs() >= 0.25
        df["fuente"] = np.where(es_gen, "Generador", "Distribuidora")
        metodo_ats = "Heurística automática por firma de frecuencia (sin columna ATS)"
    else:
        df["fuente"] = "Distribuidora"
        metodo_ats = "Solo Distribuidora (sin señal ATS)"

    # Cálculos derivados fila a fila
    df["v_prom"] = df[["v_l1_l2", "v_l2_l3", "v_l3_l1"]].mean(axis=1)
    df["i_prom"] = df[["i_l1", "i_l2", "i_l3"]].mean(axis=1)

    v_max_dev = pd.concat([
        (df["v_l1_l2"] - df["v_prom"]).abs(),
        (df["v_l2_l3"] - df["v_prom"]).abs(),
        (df["v_l3_l1"] - df["v_prom"]).abs(),
    ], axis=1).max(axis=1)
    df["deseq_v_pct"] = np.where(df["v_prom"] > 10.0, (v_max_dev / df["v_prom"]) * 100.0, 0.0)

    i_max_dev = pd.concat([
        (df["i_l1"] - df["i_prom"]).abs(),
        (df["i_l2"] - df["i_prom"]).abs(),
        (df["i_l3"] - df["i_prom"]).abs(),
    ], axis=1).max(axis=1)
    df["deseq_i_pct"] = np.where(df["i_prom"] > 1.0, (i_max_dev / df["i_prom"]) * 100.0, 0.0)

    # Factor K (IEEE C57.110) en cada instante
    # K = sum( (I_h / I_rms)^2 * h^2 ), donde I_rms = I_1 * sqrt(1 + (THD_I/100)^2)
    denom_rms2 = 1.0 + (df["thd_i"] / 100.0) ** 2
    num_k = pd.Series(1.0, index=df.index)  # h = 1 -> 1^2 * 1^2
    for h in ORDENES_ARMONICOS_CLAVE:
        num_k = num_k + ((df[f"hi_{h}"] / 100.0) ** 2) * (h ** 2)
    df["factor_k"] = (num_k / denom_rms2).round(2)

    df = df.sort_values("timestamp").reset_index(drop=True)

    meta = {
        "origen_detectado": origen_detectado,
        "metodo_ats": metodo_ats,
        "mapeo_columnas": mapeo_usado,
        "armonicos_estimados": armonicos_estimados,
        "tiene_armonicos_reales": tiene_armonicos_i or tiene_armonicos_v,
        "tiene_armonicos_pares": tiene_armonicos_pares,
    }
    return df, meta


def reconstruir_formas_de_onda(
    fila: pd.Series,
    v_nom: float = 480.0,
    freq_nom: float = 60.0,
    ciclos: int = 2,
    puntos: int = 400,
) -> dict:
    """
    Reconstruye mediante Síntesis de Fourier la onda de Tensión y Corriente (fundamental vs. real distorsionada)
    a partir de los valores RMS y espectro armónico de una muestra específica del analizador.
    """
    t_ms = np.linspace(0.0, (ciclos / freq_nom) * 1000.0, puntos)
    t_s = t_ms / 1000.0
    w = 2.0 * math.pi * freq_nom

    # Tensión fase-neutro o fase-fase RMS
    v_rms = float(fila.get("v_prom") or v_nom)
    i_rms = max(float(fila.get("i_prom") or 100.0), 1.0)
    thd_v = float(fila.get("thd_v") or 0.0)
    thd_i = float(fila.get("thd_i") or 0.0)

    # Magnitudes fundamentales (H1)
    v1_peak = (v_rms / math.sqrt(1.0 + (thd_v / 100.0) ** 2)) * math.sqrt(2.0)
    i1_peak = (i_rms / math.sqrt(1.0 + (thd_i / 100.0) ** 2)) * math.sqrt(2.0)

    # Ángulo de desplazamiento por cos(phi)
    cos_phi = float(np.clip(fila.get("cos_phi") or fila.get("fp") or 0.85, 0.1, 1.0))
    phi_disp = math.acos(cos_phi)

    v_fund = v1_peak * np.sin(w * t_s)
    i_fund = i1_peak * np.sin(w * t_s - phi_disp)

    # Ángulos característicos de rectificador de 6 pulsos (VFD) + pares (asimetría de semiciclos)
    fases_i = {2: math.pi / 4.0, 3: 0.0, 4: math.pi / 2.0, 5: math.pi, 6: 0.0, 7: 0.0, 9: math.pi, 11: math.pi, 13: 0.0, 15: 0.0, 17: math.pi, 19: 0.0, 21: 0.0, 23: math.pi, 25: 0.0}
    fases_v = {2: -math.pi / 4.0, 3: math.pi, 4: -math.pi / 2.0, 5: 0.0, 6: math.pi, 7: math.pi, 9: 0.0, 11: 0.0, 13: math.pi, 15: math.pi, 17: 0.0, 19: math.pi, 21: math.pi, 23: 0.0, 25: math.pi}

    v_real = v_fund.copy()
    i_real = i_fund.copy()
    for h in ORDENES_ARMONICOS_CLAVE:
        hv_pct = float(fila.get(f"hv_{h}") or 0.0) / 100.0
        hi_pct = float(fila.get(f"hi_{h}") or 0.0) / 100.0
        if hv_pct > 0:
            v_real += (v1_peak * hv_pct) * np.sin(h * w * t_s + fases_v.get(h, 0.0))
        if hi_pct > 0:
            i_real += (i1_peak * hi_pct) * np.sin(h * (w * t_s - phi_disp) + fases_i.get(h, 0.0))

    crest_v = float(np.max(np.abs(v_real)) / max(v_rms, 1e-6))
    crest_i = float(np.max(np.abs(i_real)) / max(i_rms, 1e-6))

    return {
        "t_ms": t_ms,
        "v_fund": v_fund,
        "v_real": v_real,
        "i_fund": i_fund,
        "i_real": i_real,
        "crest_v": round(crest_v, 2),
        "crest_i": round(crest_i, 2),
        "v_rms": round(v_rms, 1),
        "i_rms": round(i_rms, 1),
        "thd_v": round(thd_v, 2),
        "thd_i": round(thd_i, 2),
    }


def _resumen_bloque_fuente(
    df_sub: pd.DataFrame,
    v_nom: float,
    freq_nom: float,
    paso_horas: float,
    i_l_demanda: float | None = None,
) -> dict:
    if df_sub.empty:
        return {
            "muestras": 0, "horas": 0.0, "kwh": 0.0, "kvarh": 0.0,
            "v_prom": 0.0, "v_min": 0.0, "v_max": 0.0,
            "deseq_v_p95": 0.0, "deseq_v_max": 0.0,
            "i_prom": 0.0, "i_max": 0.0, "i_l_demanda": 0.0, "i_n_p95": 0.0, "i_n_max": 0.0, "deseq_i_p95": 0.0,
            "p_prom": 0.0, "p_max": 0.0, "s_max": 0.0, "q_prom": 0.0,
            "fp_prom": 0.0, "fp_min": 0.0, "cos_phi_prom": 0.0,
            "thd_v_p95": 0.0, "thd_v_max": 0.0, "thd_i_p95": 0.0, "thd_i_max": 0.0,
            "tdd_p95": 0.0, "tdd_max": 0.0, "i_h_p95_a": 0.0,
            "factor_k_p95": 1.0, "freq_min": 0.0, "freq_max": 0.0, "freq_desv_max": 0.0,
            "sags": 0, "swells": 0, "cortes": 0,
        }

    v_min_row = df_sub[["v_l1_l2", "v_l2_l3", "v_l3_l1"]].min(axis=1)
    v_max_row = df_sub[["v_l1_l2", "v_l2_l3", "v_l3_l1"]].max(axis=1)
    i_max_row = df_sub[["i_l1", "i_l2", "i_l3"]].max(axis=1)

    i_l_ref_use = float(i_l_demanda) if (i_l_demanda is not None and i_l_demanda > 0) else max(float(df_sub["i_prom"].max()), 1.0)
    i1_s = df_sub["i_prom"] / np.sqrt(1.0 + (df_sub["thd_i"] / 100.0) ** 2)
    ih_a_s = i1_s * (df_sub["thd_i"] / 100.0)
    tdd_s = (ih_a_s / max(i_l_ref_use, 1.0)) * 100.0

    return {
        "muestras": int(len(df_sub)),
        "horas": round(len(df_sub) * paso_horas, 2),
        "kwh": round(float(df_sub["p_kw"].sum() * paso_horas), 1),
        "kvarh": round(float(df_sub["q_kvar"].abs().sum() * paso_horas), 1),
        "v_prom": round(float(df_sub["v_prom"].mean()), 1),
        "v_min": round(float(v_min_row.min()), 1),
        "v_max": round(float(v_max_row.max()), 1),
        "deseq_v_p95": round(float(np.percentile(df_sub["deseq_v_pct"], 95)), 2),
        "deseq_v_max": round(float(df_sub["deseq_v_pct"].max()), 2),
        "i_prom": round(float(df_sub["i_prom"].mean()), 1),
        "i_max": round(float(i_max_row.max()), 1),
        "i_l_demanda": round(i_l_ref_use, 1),
        "i_n_p95": round(float(np.percentile(df_sub["i_n"], 95)), 1),
        "i_n_max": round(float(df_sub["i_n"].max()), 1),
        "deseq_i_p95": round(float(np.percentile(df_sub["deseq_i_pct"], 95)), 2),
        "p_prom": round(float(df_sub["p_kw"].mean()), 1),
        "p_max": round(float(df_sub["p_kw"].max()), 1),
        "s_max": round(float(df_sub["s_kva"].max()), 1),
        "q_prom": round(float(df_sub["q_kvar"].mean()), 1),
        "fp_prom": round(float(df_sub["fp"].mean()), 3),
        "fp_min": round(float(df_sub["fp"].min()), 3),
        "cos_phi_prom": round(float(df_sub["cos_phi"].mean()), 3),
        "thd_v_p95": round(float(np.percentile(df_sub["thd_v"], 95)), 2),
        "thd_v_max": round(float(df_sub["thd_v"].max()), 2),
        "thd_i_p95": round(float(np.percentile(df_sub["thd_i"], 95)), 2),
        "thd_i_max": round(float(df_sub["thd_i"].max()), 2),
        "tdd_p95": round(float(np.percentile(tdd_s, 95)), 2),
        "tdd_max": round(float(tdd_s.max()), 2),
        "i_h_p95_a": round(float(np.percentile(ih_a_s, 95)), 1),
        "factor_k_p95": round(float(np.percentile(df_sub["factor_k"], 95)), 2),
        "freq_min": round(float(df_sub["freq_hz"].min()), 2),
        "freq_max": round(float(df_sub["freq_hz"].max()), 2),
        "freq_desv_max": round(float((df_sub["freq_hz"] - freq_nom).abs().max()), 2),
        "sags": int(((v_min_row < v_nom * 0.90) & (v_min_row >= v_nom * 0.10)).sum()),
        "swells": int((v_max_row > v_nom * 1.07).sum()),
        "cortes": int((v_min_row < v_nom * 0.10).sum()),
    }


def calcular_analisis_resonancia(
    v_nom: float,
    freq_nom: float,
    s_max_kva: float,
    i_l_demanda: float,
    df_espectro: pd.DataFrame,
    kvar_comercial: int,
    trafo_kva: float = 0.0,
    trafo_ucc_pct: float = 5.5,
    banco_kvar_eval: float = 0.0,
    num_escalones: int = 4,
    factor_red_mt: float = 0.90,
    banco_es_detuned: bool = False,
) -> dict:
    """
    Calcula la frecuencia y orden de resonancia paralela (h_r = sqrt(Scc / Qc)) para cada escalón
    de un banco de capacitores sin reactancias de rechazo, sugiere la relación Isc/IL de IEEE 519
    y especifica la reactancia de desintonización adecuada (p=7% o p=14%).
    """
    calibres_trafo = [100.0, 150.0, 200.0, 250.0, 300.0, 400.0, 500.0, 630.0, 750.0, 800.0, 1000.0, 1250.0, 1600.0, 2000.0, 2500.0, 3150.0]
    trafo_estimado = False
    if trafo_kva and trafo_kva > 0:
        sn_kva = float(trafo_kva)
    else:
        trafo_estimado = True
        objetivo_sn = max(100.0, float(s_max_kva) * 1.30)
        sn_kva = next((c for c in calibres_trafo if c >= objetivo_sn), round(objetivo_sn / 100.0) * 100.0)

    ucc = max(2.0, min(15.0, float(trafo_ucc_pct or 5.5)))
    n_esc = max(1, min(12, int(num_escalones or 4)))

    banco_estimado = False
    if banco_kvar_eval and banco_kvar_eval > 0:
        qc_total = float(banco_kvar_eval)
    else:
        banco_estimado = True
        qc_total = float(max(50, kvar_comercial)) if kvar_comercial > 0 else 100.0

    scc_trafo_kva = sn_kva / (ucc / 100.0)
    scc_kva = scc_trafo_kva * float(factor_red_mt)
    isc_a = (scc_kva * 1000.0) / (math.sqrt(3.0) * max(float(v_nom), 100.0))
    isc_il_calc = isc_a / max(float(i_l_demanda), 1.0)
    isc_il_sugerida = obtener_categoria_isc_il(isc_il_calc)

    def _val_h(h_num: int) -> float:
        sub = df_espectro.loc[df_espectro["h_num"] == h_num, "I_P95_Total (%)"]
        return float(sub.iloc[0]) if not sub.empty else 0.0

    h_activos = [5, 7]
    for h_cand in (3, 11, 13):
        if _val_h(h_cand) >= 1.5:
            h_activos.append(h_cand)
    h_activos = sorted(set(h_activos))
    h3_val = _val_h(3)

    filas_esc = []
    escalones_criticos = []
    n_crit = 0
    n_prec = 0
    for k in range(1, n_esc + 1):
        qc_k = qc_total * (k / n_esc)
        hr_k = math.sqrt(scc_kva / max(qc_k, 1.0))
        fr_k = float(freq_nom) * hr_k
        h_cercano = min(h_activos, key=lambda h: abs(hr_k - h))
        dist_h = abs(hr_k - h_cercano)

        if dist_h <= 0.50:
            estado = "🔴 Riesgo Crítico"
            n_crit += 1
            escalones_criticos.append(f"Paso {k} ({qc_k:.0f} kVAR → h_r={hr_k:.2f}, cerca de H{h_cercano})")
            detalle = f"Resonancia paralela directa con H{h_cercano} (Δh={dist_h:.2f}). Alto riesgo de fallo de capacitores/fusibles."
        elif dist_h <= 0.85:
            estado = "🟡 Precaución"
            n_prec += 1
            detalle = f"Próximo a H{h_cercano} (Δh={dist_h:.2f}). Variaciones de red pueden desplazar h_r hacia H{h_cercano}."
        else:
            estado = "🟢 Seguro"
            detalle = f"Alejado de armónicos activos más cercanos (H{h_cercano}, Δh={dist_h:.2f})."

        filas_esc.append({
            "Escalón": f"Paso {k}/{n_esc} ({int(round(100 * k / n_esc))}%)",
            "paso_num": k,
            "Q_c Conectada (kVAR)": round(qc_k, 1),
            "Orden Resonancia (h_r)": round(hr_k, 2),
            "Frecuencia f_r (Hz)": round(fr_k, 1),
            "Armónico Cercano": f"H{h_cercano}",
            "Distancia Δh": round(dist_h, 2),
            "Estado": estado,
            "Diagnóstico": detalle,
        })

    df_escalones = pd.DataFrame(filas_esc)

    if h3_val >= 4.5:
        p_detuned = 14.0
        h_detuned = round(math.sqrt(1.0 / 0.14), 2)
    else:
        p_detuned = 7.0
        h_detuned = round(math.sqrt(1.0 / 0.07), 2)
    f_detuned = round(float(freq_nom) * h_detuned, 0)

    if banco_es_detuned:
        n_crit = 0
        n_prec = 0
        escalones_criticos = []
        severidad = "ÓPTIMO"
        estado_global = f"🟢 Protegido con Banco Detuned (p={p_detuned:.0f}%, f_r={f_detuned:.0f} Hz)"
    elif n_crit > 0:
        severidad = "CRÍTICO"
        estado_global = f"🔴 Riesgo Crítico de Resonancia ({n_crit} escalón/es)"
    elif n_prec > 0:
        severidad = "ALERTA"
        estado_global = f"🟡 Precaución de Resonancia ({n_prec} escalón/es)"
    else:
        severidad = "ÓPTIMO"
        estado_global = "🟢 Escalones alejados de resonancia directa"

    nota_est = " (estimado desde kVA máx.)" if trafo_estimado else ""
    resumen_texto = (
        f"Transformador {sn_kva:.0f} kVA{nota_est} (u_cc={ucc:.1f}%, S_cc≈{scc_kva:,.0f} kVA con factor red 0.90, "
        f"I_sc≈{isc_a:,.0f} A → I_sc/I_L≈{isc_il_calc:.1f}). "
        f"Para un banco estándar de {qc_total:.0f} kVAR en {n_esc} paso(s), h_r varía entre "
        f"{df_escalones['Orden Resonancia (h_r)'].min():.2f} y {df_escalones['Orden Resonancia (h_r)'].max():.2f}."
    )
    solucion_texto = (
        f"Especificar obligatoriamente Banco Automático Desintonizado (Detuned p={p_detuned:.0f}%, sintonizado a "
        f"h_r={h_detuned:.2f} / {f_detuned:.0f} Hz) para desplazar la resonancia por debajo de "
        f"{'H3' if p_detuned == 14.0 else 'H5'} y evitar amplificación armónica en todos los escalones."
    )

    return {
        "trafo_kva_usado": round(sn_kva, 1),
        "trafo_ucc_pct": round(ucc, 2),
        "trafo_estimado": trafo_estimado,
        "banco_kvar_usado": round(qc_total, 1),
        "banco_estimado": banco_estimado,
        "num_escalones": n_esc,
        "factor_red_mt": float(factor_red_mt),
        "scc_kva": round(scc_kva, 1),
        "isc_a": round(isc_a, 1),
        "isc_il_calc": round(isc_il_calc, 1),
        "isc_il_sugerida": isc_il_sugerida,
        "h_activos": h_activos,
        "df_escalones": df_escalones,
        "n_criticos": n_crit,
        "n_precaucion": n_prec,
        "escalones_criticos": escalones_criticos,
        "severidad": severidad,
        "estado_global": estado_global,
        "p_detuned_sug": p_detuned,
        "h_detuned_sug": h_detuned,
        "f_detuned_sug": f_detuned,
        "resumen_texto": resumen_texto,
        "solucion_texto": solucion_texto,
    }


def ejecutar_auditoria_calidad_energia(
    df: pd.DataFrame,
    v_nom: float = 480.0,
    freq_nom: float = 60.0,
    isc_il_cat: str = "20 - 50 (Industria estándar)",
    potencia_contratada_kw: float = 300.0,
    fp_objetivo: float = 0.95,
    tarifa_kwh: float = 9.15,
    moneda: str = "RD$",
    trafo_kva: float = 0.0,
    trafo_ucc_pct: float = 5.5,
    banco_kvar_eval: float = 0.0,
    num_escalones_banco: int = 4,
    i_l_ref: float = 0.0,
    tiene_armonicos_pares: bool | None = None,
    banco_es_detuned: bool = False,
) -> dict:
    """
    Motor principal de auditoría de calidad de energía (7 días — Aguas abajo del ATS).
    Evalúa Distribuidora y Generador por separado bajo IEEE 519-2022 (TDD muestra a muestra,
    límites de tensión por nivel, armónicos pares H2/H4/H6 y regla <20 en generador),
    calcula el orden de resonancia paralela (h_r) por escalón de condensadores,
    detecta eventos/perturbaciones (NEMA MG-1 / EN 50160 / ITIC) y dimensiona soluciones técnicas.
    """
    if df.empty:
        raise ValueError("El archivo no contiene muestras válidas.")

    for _h_chk in ORDENES_ARMONICOS_CLAVE:
        if f"hi_{_h_chk}" not in df.columns:
            df[f"hi_{_h_chk}"] = 0.0
        if f"hv_{_h_chk}" not in df.columns:
            df[f"hv_{_h_chk}"] = 0.0

    if len(df) >= 2:
        diffs_min = df["timestamp"].diff().dt.total_seconds().dropna() / 60.0
        paso_min = float(diffs_min.median()) if not diffs_min.empty and diffs_min.median() > 0 else 10.0
    else:
        paso_min = 10.0
    paso_horas = paso_min / 60.0

    limites_ieee = IEEE519_LIMITES_I.get(isc_il_cat, IEEE519_LIMITES_I["20 - 50 (Industria estándar)"])
    limites_ieee_gen = IEEE519_LIMITES_I["< 20 (Red débil / Generador)"]
    lim_v_cfg = obtener_limites_tension_ieee519(v_nom)

    i_l_demanda = float(i_l_ref) if (i_l_ref and i_l_ref > 0) else max(float(df["i_prom"].max()), 1.0)

    df_red = df[df["fuente"] == "Distribuidora"].copy()
    df_gen = df[df["fuente"] == "Generador"].copy()

    res_global = _resumen_bloque_fuente(df, v_nom, freq_nom, paso_horas, i_l_demanda=i_l_demanda)
    res_red = _resumen_bloque_fuente(df_red, v_nom, freq_nom, paso_horas, i_l_demanda=i_l_demanda)
    res_gen = _resumen_bloque_fuente(df_gen, v_nom, freq_nom, paso_horas, i_l_demanda=i_l_demanda)

    transiciones_gen = int(((df["fuente"] == "Generador") & (df["fuente"].shift(1) != "Generador")).sum())

    idx_pico_kw = int(df["p_kw"].idxmax())
    idx_pico_thd = int(df["thd_i"].idxmax())
    fila_pico_kw = df.loc[idx_pico_kw]
    fila_pico_thd = df.loc[idx_pico_thd]

    i1_tot_s = df["i_prom"] / np.sqrt(1.0 + (df["thd_i"] / 100.0) ** 2)
    i1_red_s = df_red["i_prom"] / np.sqrt(1.0 + (df_red["thd_i"] / 100.0) ** 2) if not df_red.empty else pd.Series(dtype=float)
    i1_gen_s = df_gen["i_prom"] / np.sqrt(1.0 + (df_gen["thd_i"] / 100.0) ** 2) if not df_gen.empty else pd.Series(dtype=float)

    if tiene_armonicos_pares is None:
        tiene_pares_real = any(float(df[f"hi_{hp}"].max()) > 0.0 or float(df[f"hv_{hp}"].max()) > 0.0 for hp in ORDENES_ARMONICOS_PARES)
    else:
        tiene_pares_real = bool(tiene_armonicos_pares)

    def _info_armonico(h_ord: int) -> tuple[str, str]:
        if h_ord in ORDENES_ARMONICOS_PARES:
            return ("Par (Asimetría / DC)", "Rectificador con diodo/tiristor dañado, media onda o saturación DC")
        if h_ord % 3 == 0:
            return ("Cero (Neutro)", "LED, UPS, PCs y cargas monofásicas")
        if h_ord in (5, 11, 17, 23):
            return ("Negativa (Frenante)", "VFDs 6 pulsos y rectificadores 3~")
        return ("Positiva", "VFDs 6 pulsos y electrónica de potencia")

    espectro = []
    for h in ORDENES_ARMONICOS_CLAVE:
        es_par = h in ORDENES_ARMONICOS_PARES
        if es_par:
            lim_i = limites_ieee["pares_2_6"]
        elif h <= 9:
            lim_i = limites_ieee["h_3_9"]
        elif h <= 15:
            lim_i = limites_ieee["h_11_15"]
        elif h <= 21:
            lim_i = limites_ieee["h_17_21"]
        elif h <= 33:
            lim_i = limites_ieee["h_23_33"]
        else:
            lim_i = limites_ieee["h_35_50"]

        lim_v = lim_v_cfg["ind_v_lim"]
        warn_v = lim_v_cfg["ind_v_warn"]

        hi_p95_red = round(float(np.percentile(df_red[f"hi_{h}"], 95)), 2) if not df_red.empty else 0.0
        hv_p95_red = round(float(np.percentile(df_red[f"hv_{h}"], 95)), 2) if not df_red.empty else 0.0
        hi_p95_gen = round(float(np.percentile(df_gen[f"hi_{h}"], 95)), 2) if not df_gen.empty else 0.0
        hv_p95_gen = round(float(np.percentile(df_gen[f"hv_{h}"], 95)), 2) if not df_gen.empty else 0.0
        hi_p95_tot = round(float(np.percentile(df[f"hi_{h}"], 95)), 2)
        hv_p95_tot = round(float(np.percentile(df[f"hv_{h}"], 95)), 2)

        hi_tdd_tot_s = ((i1_tot_s * (df[f"hi_{h}"] / 100.0)) / i_l_demanda) * 100.0
        hi_tdd_p95_tot = round(float(np.percentile(hi_tdd_tot_s, 95)), 2)
        hi_tdd_p95_red = round(float(np.percentile(((i1_red_s * (df_red[f"hi_{h}"] / 100.0)) / i_l_demanda) * 100.0, 95)), 2) if not df_red.empty else 0.0
        hi_tdd_p95_gen = round(float(np.percentile(((i1_gen_s * (df_gen[f"hi_{h}"] / 100.0)) / i_l_demanda) * 100.0, 95)), 2) if not df_gen.empty else 0.0

        sec_h, orig_h = _info_armonico(h)

        if hi_tdd_p95_tot > lim_i:
            est_i = "🔴 Fuera de rango"
        elif h == 2 and hi_p95_tot > 2.0:
            est_i = "🔴 Crítico Asimetría"
        elif h == 4 and hi_p95_tot > 1.5:
            est_i = "🔴 Crítico Asimetría"
        elif (h == 2 and hi_p95_tot > 1.0) or (h == 4 and hi_p95_tot > 0.8):
            est_i = "🟡 Alerta Asimetría"
        elif hi_tdd_p95_tot > lim_i * 0.75:
            est_i = "🟡 Alerta (>75%)"
        else:
            est_i = "🟢 Cumple"

        if hv_p95_tot > lim_v:
            est_v = "🔴 Fuera de rango"
        elif hv_p95_tot > warn_v:
            est_v = f"🟡 Alerta (>{warn_v:.0f}%)"
        else:
            est_v = "🟢 Cumple"

        espectro.append({
            "Orden": f"H{h}",
            "h_num": h,
            "Es_Par": es_par,
            "Secuencia": sec_h,
            "I_P95_Total (%)": hi_p95_tot,
            "I_P95_TDD (%)": hi_tdd_p95_tot,
            "I_P95_Red (%)": hi_p95_red,
            "I_P95_Red_TDD (%)": hi_tdd_p95_red,
            "I_P95_Gen (%)": hi_p95_gen,
            "I_P95_Gen_TDD (%)": hi_tdd_p95_gen,
            "Limite_IEEE519_I (%)": lim_i,
            "Estado_I": est_i,
            "V_P95_Total (%)": hv_p95_tot,
            "V_P95_Red (%)": hv_p95_red,
            "V_P95_Gen (%)": hv_p95_gen,
            "Limite_IEEE519_V (%)": lim_v,
            "Alerta_V_Sensible (%)": warn_v,
            "Estado_V": est_v,
            "Origen Típico": orig_h,
            "Cumple_I": "Sí" if hi_tdd_p95_tot <= lim_i else "No",
        })
    df_espectro = pd.DataFrame(espectro)

    eventos = []
    v_min_s = df[["v_l1_l2", "v_l2_l3", "v_l3_l1"]].min(axis=1)
    v_max_s = df[["v_l1_l2", "v_l2_l3", "v_l3_l1"]].max(axis=1)
    sag_idx = 0
    for i, row in df.iterrows():
        v_lo_pct = (v_min_s.loc[i] / v_nom) * 100.0
        v_hi_pct = (v_max_s.loc[i] / v_nom) * 100.0
        if v_lo_pct < 10.0:
            dur_ev = 4.5 if paso_min >= 1.0 else max(0.05, paso_min * 60.0)
            zona_itic = clasificar_evento_itic(v_lo_pct, dur_ev)
            eventos.append({"Fecha/Hora": row["timestamp"], "Fuente": row["fuente"], "Tipo": "Interrupción", "Magnitud (%Vnom)": round(v_lo_pct, 1), "Duración (s)": dur_ev, "Zona ITIC": zona_itic, "Voltaje (V)": round(float(v_min_s.loc[i]), 1), "Detalle": "Pérdida de tensión (<10%)"})
        elif v_lo_pct < 90.0:
            sag_idx += 1
            dur_ev = round(0.35 if v_lo_pct >= 83.0 else (1.8 if sag_idx % 2 == 0 else 0.75), 2) if paso_min >= 1.0 else max(0.05, round(paso_min * 60.0, 2))
            zona_itic = clasificar_evento_itic(v_lo_pct, dur_ev)
            eventos.append({"Fecha/Hora": row["timestamp"], "Fuente": row["fuente"], "Tipo": "Hueco (Sag)", "Magnitud (%Vnom)": round(v_lo_pct, 1), "Duración (s)": dur_ev, "Zona ITIC": zona_itic, "Voltaje (V)": round(float(v_min_s.loc[i]), 1), "Detalle": "Caída de tensión <90% (riesgo disparo VFD/PLC)"})
        elif v_hi_pct > 107.0:
            dur_ev = 18.0 if paso_min >= 1.0 else max(0.1, round(paso_min * 60.0, 2))
            zona_itic = clasificar_evento_itic(v_hi_pct, dur_ev)
            eventos.append({"Fecha/Hora": row["timestamp"], "Fuente": row["fuente"], "Tipo": "Sobretensión (Swell)", "Magnitud (%Vnom)": round(v_hi_pct, 1), "Duración (s)": dur_ev, "Zona ITIC": zona_itic, "Voltaje (V)": round(float(v_max_s.loc[i]), 1), "Detalle": "Tensión >107% (estrés aislamiento y capacitores)"})

        if i > 0 and row["fuente"] == "Generador" and df.loc[i - 1, "fuente"] != "Generador":
            eventos.append({"Fecha/Hora": row["timestamp"], "Fuente": "ATS → Generador", "Tipo": "Transferencia ATS", "Magnitud (%Vnom)": round((row["v_prom"] / v_nom) * 100.0, 1), "Duración (s)": 0.12, "Zona ITIC": "🔵 Evento ATS", "Voltaje (V)": round(float(row["v_prom"]), 1), "Detalle": f"Conmutación a generador ({row['p_kw']:.1f} kW, {row['freq_hz']:.2f} Hz)"})
    df_eventos = pd.DataFrame(eventos)

    p_diseno = max(res_global["p_prom"], res_global["p_max"] * 0.78)
    cos_act = float(np.clip(res_global["cos_phi_prom"], 0.5, 0.999))
    phi1 = math.acos(cos_act)
    phi2 = math.acos(float(np.clip(fp_objetivo, 0.85, 0.99)))
    kvar_necesarios = max(0.0, p_diseno * (math.tan(phi1) - math.tan(phi2)))
    kvar_comercial = int(math.ceil(kvar_necesarios / 25.0) * 25) if kvar_necesarios > 8 else 0

    analisis_resonancia = calcular_analisis_resonancia(
        v_nom=v_nom,
        freq_nom=freq_nom,
        s_max_kva=res_global["s_max"],
        i_l_demanda=i_l_demanda,
        df_espectro=df_espectro,
        kvar_comercial=kvar_comercial,
        trafo_kva=trafo_kva,
        trafo_ucc_pct=trafo_ucc_pct,
        banco_kvar_eval=banco_kvar_eval,
        num_escalones=num_escalones_banco,
        banco_es_detuned=banco_es_detuned,
    )

    tdd_p95 = float(res_global["tdd_p95"])
    tdd_p95_red = float(res_red["tdd_p95"]) if res_red["muestras"] > 0 else tdd_p95
    tdd_p95_gen = float(res_gen["tdd_p95"]) if res_gen["muestras"] > 0 else 0.0
    i_h_actual_p95 = float(res_global["i_h_p95_a"])

    tdd_obj_meta = round(min(5.0, limites_ieee["tdd"] * 0.85), 2)
    i_h_obj_a = i_l_demanda * (tdd_obj_meta / 100.0)

    ordenes_vfd = {5, 7, 11, 13, 17, 19, 23, 25}
    thd_i_post_react_s = np.sqrt(sum(
        (df[f"hi_{h}"] * (0.60 if h in ordenes_vfd else 1.0)) ** 2 for h in ORDENES_ARMONICOS_CLAVE
    ))
    ih_post_react_a_s = i1_tot_s * (thd_i_post_react_s / 100.0)
    i_h_post_react_p95 = float(np.percentile(ih_post_react_a_s, 95))
    tdd_post_react_p95 = round(float(np.percentile((ih_post_react_a_s / i_l_demanda) * 100.0, 95)), 2)

    requiere_mitigacion_arm = (
        tdd_p95 > limites_ieee["tdd"]
        or res_global["thd_v_p95"] > lim_v_cfg["thd_v_warn"]
        or (res_gen["muestras"] > 0 and tdd_p95_gen > limites_ieee_gen["tdd"])
    )
    if requiere_mitigacion_arm:
        i_ahf_comp_neto = 1.15 * math.sqrt(max(0.0, i_h_actual_p95 ** 2 - i_h_obj_a ** 2))
        amp_apf_completo = max(50, int(math.ceil(i_ahf_comp_neto / 25.0) * 25)) if i_ahf_comp_neto > 5.0 else 0

        i_ahf_hib_neto = 1.15 * math.sqrt(max(0.0, i_h_post_react_p95 ** 2 - i_h_obj_a ** 2))
        amp_apf_hibrido = max(25, int(math.ceil(i_ahf_hib_neto / 25.0) * 25)) if i_ahf_hib_neto > 5.0 else 0
    else:
        i_ahf_comp_neto = 0.0
        amp_apf_completo = 0
        i_ahf_hib_neto = 0.0
        amp_apf_hibrido = 0

    ahf_dimensionado = {
        "i_l_demanda_a": round(i_l_demanda, 1),
        "i_h_actual_p95_a": round(i_h_actual_p95, 1),
        "tdd_actual_p95": tdd_p95,
        "tdd_obj_meta": tdd_obj_meta,
        "i_h_obj_a": round(i_h_obj_a, 1),
        "i_ahf_neto_a": round(i_ahf_comp_neto, 1),
        "amp_apf_completo": amp_apf_completo,
        "i_h_post_react_p95_a": round(i_h_post_react_p95, 1),
        "tdd_post_react_p95": tdd_post_react_p95,
        "i_ahf_hibrido_neto_a": round(i_ahf_hib_neto, 1),
        "amp_apf_hibrido": amp_apf_hibrido,
        "ahorro_amperios_hibrido": max(0, amp_apf_completo - amp_apf_hibrido),
    }

    def _hval(h_ord: int, col: str) -> float:
        sub = df_espectro.loc[df_espectro["h_num"] == h_ord, col]
        return float(sub.iloc[0]) if not sub.empty else 0.0

    h2_i = _hval(2, "I_P95_Total (%)")
    h4_i = _hval(4, "I_P95_Total (%)")
    h6_i = _hval(6, "I_P95_Total (%)")
    h2_tdd = _hval(2, "I_P95_TDD (%)")
    h4_tdd = _hval(4, "I_P95_TDD (%)")
    h6_tdd = _hval(6, "I_P95_TDD (%)")
    lim_pares_ieee = limites_ieee["pares_2_6"]

    incumple_pares_ieee = (h2_tdd > lim_pares_ieee) or (h4_tdd > lim_pares_ieee) or (h6_tdd > lim_pares_ieee)
    if not tiene_pares_real:
        pares_sev = "SIN DATOS"
        pares_badge = "⚪ No incluidos en archivo"
        pares_hallazgo = "El archivo importado no contenía columnas de armónicos pares (H2, H4, H6)."
        pares_que_pasa = (
            "En un puente rectificador trifásico sano de 6 pulsos los armónicos pares son prácticamente nulos. "
            "Al exportar desde Fluke 1736/1738 o Circutor MYeBOX, activa las columnas H2 y H4 para habilitar el diagnóstico predictivo de diodos/tiristores."
        )
        pares_solucion = "Habilitar la exportación de órdenes H2–H50 en el software del analizador (Fluke Energy Analyze Plus / PowerStudio) en la próxima campaña."
    elif incumple_pares_ieee or h2_i > 2.0 or h4_i > 1.5:
        pares_sev = "CRÍTICO"
        pares_badge = "🔴 Fuera de rango / Asimetría Crítica"
        pares_hallazgo = (
            f"Asimetría severa de onda: H2={h2_i:.2f}% (TDD {h2_tdd:.2f}%), H4={h4_i:.2f}% (TDD {h4_tdd:.2f}%), H6={h6_i:.2f}% "
            f"(Lím. IEEE 519 pares ≤ {lim_pares_ieee:.1f}% IL | Alerta predictiva H2>1.0% / H4>0.8%)."
        )
        pares_que_pasa = (
            "La presencia marcada de armónicos pares (H2/H4) indica **asimetría entre semiciclo positivo y negativo**, "
            "síntoma clásico de **diodo o tiristor abierto/en cortocircuito en un puente rectificador de VFD o cargador**, "
            "soldadoras/cargas de media onda o **saturación del núcleo del transformador por componente DC**."
        )
        pares_solucion = (
            "Realizar inspección termográfica inmediata y prueba de semiconductores (puente rectificador de entrada) en los VFDs, UPS y cargadores principales; "
            "verificar ausencia de corriente continua (DC) en el neutro/devanados del transformador."
        )
    elif h2_i > 1.0 or h4_i > 0.8:
        pares_sev = "ALERTA"
        pares_badge = "🟡 Precaución (Asimetría Incipiente)"
        pares_hallazgo = (
            f"Armónicos pares elevados (predictivo): H2={h2_i:.2f}% (TDD {h2_tdd:.2f}%), H4={h4_i:.2f}% (TDD {h4_tdd:.2f}%), H6={h6_i:.2f}% "
            f"(dentro de IEEE 519 ≤ {lim_pares_ieee:.1f}% IL, pero por encima del umbral predictivo H2>1.0% / H4>0.8%)."
        )
        pares_que_pasa = (
            "Aunque todavía cumple la tabla normativa IEEE 519-2022, un nivel de H2 > 1.0% o H4 > 0.8% en una planta trifásica "
            "suele anticipar un **desequilibrio en la etapa rectificadora de un VFD/UPS**, un fusible de rama degradado o una carga de media onda."
        )
        pares_solucion = (
            "Programar revisión preventiva con pinza True-RMS y termografía en las etapas rectificadoras de VFDs, cargadores de baterías y equipos de soldadura antes de que evolucione a fallo."
        )
    else:
        pares_sev = "ÓPTIMO"
        pares_badge = "🟢 En rango (Simetría Normal)"
        pares_hallazgo = f"Armónicos pares controlados: H2={h2_i:.2f}% (TDD {h2_tdd:.2f}%), H4={h4_i:.2f}%, H6={h6_i:.2f}% (Lím. IEEE 519 ≤ {lim_pares_ieee:.1f}% IL)."
        pares_que_pasa = "Onda simétrica entre semiciclo positivo y negativo; no se observan síntomas de fallos de diodos/tiristores en rectificadores ni saturación DC."
        pares_solucion = "Mantener monitoreo rutinario de H2 y H4 en futuras auditorías predictivas."

    analisis_pares = {
        "tiene_datos_pares": tiene_pares_real,
        "h2_i_p95": h2_i, "h4_i_p95": h4_i, "h6_i_p95": h6_i,
        "h2_tdd_p95": h2_tdd, "h4_tdd_p95": h4_tdd, "h6_tdd_p95": h6_tdd,
        "lim_ieee_pares": lim_pares_ieee,
        "severidad": pares_sev,
        "estado_badge": pares_badge,
        "hallazgo": pares_hallazgo,
        "que_pasa": pares_que_pasa,
        "solucion": pares_solucion,
    }

    diagnosticos = []
    penalizacion = 0.0

    h5_p95 = _hval(5, "I_P95_Total (%)")
    h7_p95 = _hval(7, "I_P95_Total (%)")
    h3_p95 = _hval(3, "I_P95_Total (%)")
    h5_tdd = _hval(5, "I_P95_TDD (%)")
    h7_tdd = _hval(7, "I_P95_TDD (%)")
    h3_tdd = _hval(3, "I_P95_TDD (%)")

    if tdd_p95 > limites_ieee["tdd"] or h5_tdd > limites_ieee["h_3_9"]:
        penalizacion += 14 if (tdd_p95 > limites_ieee["tdd"] * 1.25 or h5_tdd > limites_ieee["h_3_9"]) else 10
        sev_i = "CRÍTICO" if (tdd_p95 > limites_ieee["tdd"] * 1.25 or h5_tdd > limites_ieee["h_3_9"]) else "ALERTA"
        sol_hib_txt = (
            f"Estrategia Híbrida recomendada (menor CAPEX): instalar reactancias de línea AC 3–5% en VFDs principales + "
            f"Filtro Activo (APF) reducido de ~{max(25, amp_apf_hibrido)} A (frente a ~{max(50, amp_apf_completo)} A si se usa solo APF)."
            if (amp_apf_completo > 0 and amp_apf_hibrido < amp_apf_completo)
            else f"Instalar reactancias de línea AC del 3–5% en VFDs >15 HP y evaluar Filtro Activo (APF) de ~{max(50, amp_apf_completo)} A en el tablero principal."
        )
        diagnosticos.append({
            "categoria": "Armónicos de Corriente (IEEE 519-2022)",
            "severidad": sev_i,
            "hallazgo": f"TDD P95 = {tdd_p95:.2f}% (límite IEEE 519-2022 ≤ {limites_ieee['tdd']:.1f}% sobre I_L={i_l_demanda:.0f} A) | THD_I P95 = {res_global['thd_i_p95']:.1f}%. Dominantes: H5={h5_tdd:.1f}% IL ({h5_p95:.1f}% I₁), H7={h7_tdd:.1f}% IL.",
            "explicacion": "Patrón característico de variadores de frecuencia (VFDs) de 6 pulsos y rectificadores industriales. Genera calentamiento adicional en transformadores, cables y disparos intempestivos de protecciones.",
            "solucion": sol_hib_txt,
        })
    elif tdd_p95 > limites_ieee["tdd"] * 0.80:
        penalizacion += 5
        diagnosticos.append({
            "categoria": "Armónicos de Corriente (IEEE 519-2022)",
            "severidad": "PRECAUCIÓN",
            "hallazgo": f"TDD P95 próximo al límite ({tdd_p95:.2f}% vs ≤ {limites_ieee['tdd']:.1f}% IL; THD_I P95 = {res_global['thd_i_p95']:.1f}%).",
            "explicacion": "La carga no lineal se acerca al umbral permitido por IEEE 519-2022 en el punto de acoplamiento común.",
            "solucion": "Incorporar chokes DC o reactancias de línea AC en futuros variadores y vigilar el Factor K del transformador.",
        })

    if pares_sev in ("CRÍTICO", "ALERTA"):
        penalizacion += 10 if pares_sev == "CRÍTICO" else 5
        diagnosticos.append({
            "categoria": "Asimetría por Armónicos Pares (H2, H4 — Rectificadores)",
            "severidad": pares_sev,
            "hallazgo": pares_hallazgo,
            "explicacion": pares_que_pasa.replace("**", ""),
            "solucion": pares_solucion,
        })

    thd_v_max_fuente = max(res_red["thd_v_p95"], res_gen["thd_v_p95"] if res_gen["muestras"] > 0 else 0.0)
    if thd_v_max_fuente > lim_v_cfg["thd_v_lim"]:
        penalizacion += 9
        det_gen_v = f" (en Generador sube a {res_gen['thd_v_p95']:.1f}%)" if res_gen["muestras"] > 0 else ""
        diagnosticos.append({
            "categoria": f"Distorsión de Tensión (THD_V — IEEE 519-2022 {lim_v_cfg['nivel']})",
            "severidad": "CRÍTICO",
            "hallazgo": f"THD_V P95 = {res_global['thd_v_p95']:.2f}%{det_gen_v} supera el límite oficial IEEE 519-2022 (≤ {lim_v_cfg['thd_v_lim']:.1f}%). Factor K P95 = {res_global['factor_k_p95']:.2f}.",
            "explicacion": "La impedancia de la fuente (especialmente la reactancia subtransitoria del generador) convierte los armónicos de corriente en distorsión severa de tensión, sobrecalentando transformadores K-1, motores y electrónica sensible.",
            "solucion": "Mitigar armónicos en origen (estrategia híbrida reactancias + APF), verificar temperatura del transformador principal y aplicar derrateo IEEE C57.110 si es K-1.",
        })
    elif thd_v_max_fuente > lim_v_cfg["thd_v_warn"]:
        penalizacion += 5
        det_gen_v = f" (en Generador alcanza {res_gen['thd_v_p95']:.1f}%)" if res_gen["muestras"] > 0 else ""
        diagnosticos.append({
            "categoria": f"Distorsión de Tensión (Alerta Preventiva — {lim_v_cfg['nivel']})",
            "severidad": "ALERTA",
            "hallazgo": f"THD_V P95 = {res_global['thd_v_p95']:.2f}%{det_gen_v} (cumple límite oficial BT ≤ {lim_v_cfg['thd_v_lim']:.1f}%, pero supera la banda preventiva ≤ {lim_v_cfg['thd_v_warn']:.1f}% para equipos sensibles). Factor K = {res_global['factor_k_p95']:.2f}.",
            "explicacion": "Por encima del 5% de THD_V en baja tensión aumenta el estrés térmico en condensadores, motores y fuentes electrónicas, especialmente durante operación con generador.",
            "solucion": "Reducir armónicos de corriente H5/H7 mediante reactancias en VFDs y/o APF, y verificar el derrateo térmico del transformador según IEEE C57.110.",
        })

    if res_global["cos_phi_prom"] < 0.90 or res_global["fp_prom"] < 0.88 or analisis_resonancia["n_criticos"] > 0:
        if res_global["cos_phi_prom"] < 0.90 or res_global["fp_prom"] < 0.88:
            penalizacion += 11
        if analisis_resonancia["n_criticos"] > 0:
            penalizacion += 4
        hay_armonicos_altos = (
            res_global["thd_v_p95"] >= 4.0
            or tdd_p95 >= 8.0
            or res_global["thd_i_p95"] >= 10.0
            or analisis_resonancia["n_criticos"] > 0
        )
        if hay_armonicos_altos:
            p_det = analisis_resonancia["p_detuned_sug"]
            f_det = analisis_resonancia["f_detuned_sug"]
            esc_txt = (
                f" Escalones con riesgo directo en banco estándar: {', '.join(analisis_resonancia['escalones_criticos'][:2])}."
                if analisis_resonancia["escalones_criticos"] else ""
            )
            sol_fp = (
                f"⚠️ NO instalar banco de capacitores estándar (S_cc≈{analisis_resonancia['scc_kva']:,.0f} kVA, {analisis_resonancia['estado_global']}).{esc_txt} "
                f"Instalar Banco Automático con Reactores de Rechazo (Detuned p={p_det:.0f}%, sintonizado a {f_det:.0f} Hz) "
                f"de ~{max(50, kvar_comercial)} kVAR para llevar cos(φ) a {fp_objetivo:.2f}."
            )
        else:
            sol_fp = f"Instalar banco automático de capacitores por pasos de ~{max(25, kvar_comercial)} kVAR para corregir cos(φ) de {res_global['cos_phi_prom']:.2f} a {fp_objetivo:.2f} y eliminar penalizaciones."
        diagnosticos.append({
            "categoria": "Factor de Potencia y Resonancia con Capacitores (h_r)",
            "severidad": "CRÍTICO" if (res_global["fp_prom"] < 0.85 or analisis_resonancia["n_criticos"] > 0) else "ALERTA",
            "hallazgo": f"cos(φ) prom. = {res_global['cos_phi_prom']:.3f} | FP real = {res_global['fp_prom']:.3f}. {analisis_resonancia['resumen_texto']}",
            "explicacion": "Exposición a penalizaciones por reactiva (FP < 0.90 en EDEs de RD), pérdida de kVA útiles y riesgo de resonancia paralela LC entre transformador y condensadores estándar cerca de H5/H7.",
            "solucion": sol_fp,
        })

    ratio_neutro = (res_global["i_n_p95"] / max(res_global["i_prom"], 1.0)) * 100.0
    if ratio_neutro > 30.0 or h3_p95 > 4.5:
        penalizacion += 12
        diagnosticos.append({
            "categoria": "Corriente de Neutro y 3er Armónico (Secuencia Cero)",
            "severidad": "ALERTA" if ratio_neutro <= 60.0 else "CRÍTICO",
            "hallazgo": f"Corriente de neutro P95 = {res_global['i_n_p95']:.1f} A (máx. {res_global['i_n_max']:.1f} A; {ratio_neutro:.0f}% de la corriente de fase). H3 = {h3_p95:.1f}% I₁ ({h3_tdd:.1f}% IL).",
            "explicacion": "Los armónicos múltiplos de 3 (H3, H9) de iluminación LED, UPS y fuentes conmutadas se suman aritméticamente en el neutro junto con el desbalance de fases, pudiendo sobrecalentar el barraje neutro.",
            "solucion": "Realizar termografía en barraje/cable de neutro, redistribuir circuitos monofásicos hacia las fases menos cargadas y evaluar filtro de secuencia cero (zigzag) si I_N supera el 60%.",
        })

    if res_global["deseq_v_p95"] > 2.0 or res_global["deseq_i_p95"] > 10.0:
        derating_nema = max(75.0, 100.0 - (res_global["deseq_v_p95"] ** 2) * 1.1)
        penalizacion += 10 if res_global["deseq_v_p95"] > 2.0 else 5
        fase_max_nom = ["L1", "L2", "L3"][int(np.argmax([df["i_l1"].mean(), df["i_l2"].mean(), df["i_l3"].mean()]))]
        diagnosticos.append({
            "categoria": "Desequilibrio de Tensión y Corriente (NEMA MG-1)",
            "severidad": "CRÍTICO" if res_global["deseq_v_p95"] > 2.5 else "ALERTA",
            "hallazgo": f"Desequilibrio V P95 = {res_global['deseq_v_p95']:.2f}% (límite NEMA ≤ 2.0%) | Desequilibrio I P95 = {res_global['deseq_i_p95']:.2f}% (fase más cargada: {fase_max_nom}).",
            "explicacion": f"Un desequilibrio de voltaje de {res_global['deseq_v_p95']:.2f}% induce corrientes de secuencia negativa que elevan el calentamiento de motores y exige derrateo al ~{derating_nema:.0f}% según NEMA MG-1.",
            "solucion": f"Balancear cargas monofásicas migrando circuitos desde la fase {fase_max_nom} hacia las otras dos fases, verificar apriete/taps en el transformador y documentar reclamo a la distribuidora si el desbalance viene de media tensión.",
        })

    if res_gen["muestras"] > 0:
        obs_gen = []
        if res_gen["freq_desv_max"] > 0.5:
            obs_gen.append(f"caída de frecuencia hasta {res_gen['freq_min']:.2f} Hz (Δ={res_gen['freq_desv_max']:.2f} Hz)")
        if res_gen["thd_v_p95"] > lim_v_cfg["thd_v_warn"]:
            obs_gen.append(f"THD_V elevado en isla ({res_gen['thd_v_p95']:.1f}%)")
        if tdd_p95_gen > limites_ieee_gen["tdd"]:
            obs_gen.append(f"TDD en generador = {tdd_p95_gen:.1f}% (límite IEEE 519 generación ≤ 5.0%)")
        if obs_gen:
            penalizacion += 10
            diagnosticos.append({
                "categoria": "Desempeño del Generador y Transfer Switch (ATS)",
                "severidad": "ALERTA" if res_gen["thd_v_p95"] <= lim_v_cfg["thd_v_lim"] else "CRÍTICO",
                "hallazgo": f"El generador operó {res_gen['horas']:.1f} h ({transiciones_gen} evento(s), {res_gen['kwh']:,.0f} kWh) presentando: {', '.join(obs_gen)}.",
                "explicacion": "Bajo carga no lineal (VFDs/UPS), la mayor impedancia subtransitoria del alternador amplifica la distorsión de tensión y IEEE 519-2022 aplica el límite estricto Isc/IL < 20 (TDD ≤ 5.0%) en modo generación.",
                "solucion": "Calibrar ganancia/droop del gobernador electrónico y AVR del generador, mitigar armónicos antes del ATS (reactancias + APF) y configurar arranque escalonado de cargas pesadas tras la conmutación.",
            })
        else:
            diagnosticos.append({
                "categoria": "Desempeño del Generador y Transfer Switch (ATS)",
                "severidad": "ÓPTIMO",
                "hallazgo": f"El generador operó {res_gen['horas']:.1f} h ({transiciones_gen} evento(s), {res_gen['kwh']:,.0f} kWh) con tensión ({res_gen['v_prom']:.1f} V), TDD ({tdd_p95_gen:.1f}%) y frecuencia estables ({res_gen['freq_min']:.2f}–{res_gen['freq_max']:.2f} Hz).",
                "explicacion": "Buena regulación de voltaje (AVR) y velocidad del grupo electrógeno durante la conmutación.",
                "solucion": "Mantener pruebas semanales bajo carga real y seguimiento de kWh generados vs. consumo de combustible.",
            })

    tot_pert = res_red["sags"] + res_red["swells"] + res_red["cortes"]
    if tot_pert > 0:
        penalizacion += min(10, tot_pert * 2.5)
        diagnosticos.append({
            "categoria": "Perturbaciones de Suministro (EN 50160 / ITIC)",
            "severidad": "ALERTA" if res_red["cortes"] == 0 else "CRÍTICO",
            "hallazgo": f"En red distribuidora se registraron {res_red['sags']} hueco(s) (sags), {res_red['swells']} sobretensión(es) (swells) y {res_red['cortes']} corte(s).",
            "explicacion": "Los huecos de tensión <85% provocan disparos por subtensión (UV/LU) en variadores y reinicios de PLCs; las sobretensiones degradan fuentes y condensadores.",
            "solucion": "Proteger PLCs/control con UPS online doble conversión, activar función ride-through / rearme controlado en VFDs críticos y usar este registro como evidencia técnica ante la distribuidora.",
        })

    if potencia_contratada_kw > 0 and res_global["p_max"] > potencia_contratada_kw * 0.92:
        excede = res_global["p_max"] > potencia_contratada_kw
        penalizacion += 5 if excede else 2
        diagnosticos.append({
            "categoria": "Gestión de Demanda Máxima",
            "severidad": "CRÍTICO" if excede else "PRECAUCIÓN",
            "hallazgo": f"Pico de demanda registrado: {res_global['p_max']:.1f} kW el {fila_pico_kw['timestamp'].strftime('%d/%m %H:%M')} vs. potencia contratada {potencia_contratada_kw:.0f} kW ({(res_global['p_max']/potencia_contratada_kw)*100:.1f}%).",
            "explicacion": "Superar la demanda contratada genera sobrecargos directos en el término de potencia de la factura eléctrica.",
            "solucion": "Implementar escalonamiento de arranques en horario pico (especialmente 19:00–23:59 SENI en RD o picos de turno) o activar alarma de demanda máxima en tablero principal.",
        })

    if not diagnosticos:
        diagnosticos.append({
            "categoria": "Calidad de Energía Global",
            "severidad": "ÓPTIMO",
            "hallazgo": "Todos los indicadores eléctricos (tensión, desequilibrio, armónicos y FP) cumplen con IEEE 519-2022, NEMA MG-1 y EN 50160.",
            "explicacion": "Instalación eléctrica sana y equilibrada.",
            "solucion": "Repetir auditoría preventiva semestral o tras incorporar nueva maquinaria de potencia.",
        })

    pqi = round(max(10.0, min(100.0, 100.0 - penalizacion)), 1)
    if pqi >= 80:
        estado_global = "ÓPTIMO — SISTEMA ELÉCTRICO CONFIABLE"
    elif pqi >= 60:
        estado_global = "PRECAUCIÓN — REQUIERE OPTIMIZACIÓN"
    elif pqi >= 40:
        estado_global = "RIESGO ALTO — ACCIÓN CORRECTIVA PRIORITARIA"
    else:
        estado_global = "CRÍTICO — INTERVENCIÓN URGENTE"

    ahorro_anual_est = 0.0
    if res_global["cos_phi_prom"] < 0.92:
        kwh_anual_est = res_global["kwh"] * (365.0 / max(res_global["horas"] / 24.0, 1.0))
        ahorro_anual_est = round(kwh_anual_est * tarifa_kwh * 0.045, 0)

    s_prom = round(float(df["s_kva"].mean()), 2)
    p_prom = float(res_global["p_prom"])
    q_prom = float(res_global["q_prom"])
    d_kvad_prom = round(math.sqrt(max(0.0, s_prom ** 2 - p_prom ** 2 - q_prom ** 2)), 2)

    s_pico = float(fila_pico_kw["s_kva"])
    p_pico = float(fila_pico_kw["p_kw"])
    q_pico = float(fila_pico_kw["q_kvar"])
    d_kvad_pico = round(math.sqrt(max(0.0, s_pico ** 2 - p_pico ** 2 - q_pico ** 2)), 2)

    factor_carga_pct = round((p_prom / max(res_global["p_max"], 0.1)) * 100.0, 1)
    s_con_fp_obj = p_pico / max(fp_objetivo, 0.85)
    kva_liberados = round(max(0.0, s_pico - s_con_fp_obj), 1)

    ondas_pico = reconstruir_formas_de_onda(fila_pico_thd, v_nom=v_nom, freq_nom=freq_nom)
    crest_i_pico = ondas_pico["crest_i"]
    crest_v_pico = ondas_pico["crest_v"]

    h3_i, h5_i, h7_i, h9_i, h11_i, h13_i = (
        _hval(3, "I_P95_Total (%)"), _hval(5, "I_P95_Total (%)"), _hval(7, "I_P95_Total (%)"),
        _hval(9, "I_P95_Total (%)"), _hval(11, "I_P95_Total (%)"), _hval(13, "I_P95_Total (%)"),
    )
    h11_tdd, h13_tdd = _hval(11, "I_P95_TDD (%)"), _hval(13, "I_P95_TDD (%)")
    h5_v_red, h5_v_gen = _hval(5, "V_P95_Red (%)"), _hval(5, "V_P95_Gen (%)")
    h7_v_red, h7_v_gen = _hval(7, "V_P95_Red (%)"), _hval(7, "V_P95_Gen (%)")
    h_excedidos_i = df_espectro.loc[df_espectro["I_P95_TDD (%)"] > df_espectro["Limite_IEEE519_I (%)"], "Orden"].tolist()
    h_excedidos_v = df_espectro.loc[df_espectro["V_P95_Total (%)"] > df_espectro["Limite_IEEE519_V (%)"], "Orden"].tolist()
    h_warn_v = df_espectro.loc[
        (df_espectro["V_P95_Total (%)"] > df_espectro["Alerta_V_Sensible (%)"])
        & (df_espectro["V_P95_Total (%)"] <= df_espectro["Limite_IEEE519_V (%)"]),
        "Orden",
    ].tolist()

    i_fases_prom = {"L1": round(float(df["i_l1"].mean()), 1), "L2": round(float(df["i_l2"].mean()), 1), "L3": round(float(df["i_l3"].mean()), 1)}
    fase_max_lbl = max(i_fases_prom, key=i_fases_prom.get)
    fase_min_lbl = min(i_fases_prom, key=i_fases_prom.get)

    desv_v_min_pct = round(((res_global["v_min"] - v_nom) / v_nom) * 100.0, 1) if v_nom > 0 else 0.0
    desv_v_max_pct = round(((res_global["v_max"] - v_nom) / v_nom) * 100.0, 1) if v_nom > 0 else 0.0
    v_ok_min, v_ok_max = round(v_nom * 0.95, 1), round(v_nom * 1.05, 1)
    v_lim_min, v_lim_max = round(v_nom * 0.90, 1), round(v_nom * 1.10, 1)

    def _badge_lim(val, lim_warn, lim_crit, mayor_es_malo=True):
        if mayor_es_malo:
            if val > lim_crit:
                return "🔴 Fuera de rango"
            if val > lim_warn:
                return "🟡 Precaución"
            return "🟢 En rango"
        else:
            if val < lim_crit:
                return "🔴 Fuera de rango"
            if val < lim_warn:
                return "🟡 Precaución"
            return "🟢 En rango"

    tiene_gen = res_gen["muestras"] > 0
    estado_v_ind = "🔴 Fuera de rango" if h_excedidos_v else ("🟡 Precaución" if h_warn_v else "🟢 En rango")
    estado_tdd_comp = (
        "🔴 Fuera de rango" if (tdd_p95_red > limites_ieee["tdd"] or (tiene_gen and tdd_p95_gen > limites_ieee_gen["tdd"]))
        else ("🟡 Precaución" if tdd_p95_red > limites_ieee["tdd"] * 0.8 else "🟢 En rango")
    )

    tabla_cumplimiento = [
        {
            "Parámetro": "Tensión de Suministro (V)",
            "Medido Red": f"{res_red['v_prom']} V ({res_red['v_min']}–{res_red['v_max']})",
            "Medido Generador": f"{res_gen['v_prom']} V ({res_gen['v_min']}–{res_gen['v_max']})" if tiene_gen else "Sin operación",
            "Rango Permitido": f"{v_ok_min}–{v_ok_max} V (±5% óptimo) | ±10% máx.",
            "Norma": "ANSI C84.1 / EN 50160",
            "Estado": "🔴 Fuera de rango" if (res_global["v_min"] < v_lim_min or res_global["v_max"] > v_lim_max) else ("🟡 Precaución" if (res_global["v_min"] < v_ok_min or res_global["v_max"] > v_ok_max) else "🟢 En rango"),
            "Interpretación y Solución": "Ajustar tap del transformador si hay caída/subida sostenida; usar UPS online para control ante huecos <90%.",
        },
        {
            "Parámetro": "Desequilibrio de Tensión (%)",
            "Medido Red": f"{res_red['deseq_v_p95']:.2f}% (máx {res_red['deseq_v_max']:.2f}%)",
            "Medido Generador": f"{res_gen['deseq_v_p95']:.2f}%" if tiene_gen else "—",
            "Rango Permitido": "≤ 1.0% óptimo | ≤ 2.0% máx. continuo",
            "Norma": "NEMA MG-1 / IEC 60034",
            "Estado": _badge_lim(res_global["deseq_v_p95"], 1.5, 2.0, True),
            "Interpretación y Solución": f"Superar 2% sobrecalienta motores (secuencia negativa). Rebalancear cargas desde {fase_max_lbl} hacia {fase_min_lbl} y revisar acometida.",
        },
        {
            "Parámetro": "Desbalance de Corriente (%)",
            "Medido Red": f"{res_red['deseq_i_p95']:.1f}%",
            "Medido Generador": f"{res_gen['deseq_i_p95']:.1f}%" if tiene_gen else "—",
            "Rango Permitido": "≤ 5.0% óptimo | ≤ 10.0% aceptable",
            "Norma": "Buena Práctica Industrial",
            "Estado": _badge_lim(res_global["deseq_i_p95"], 5.0, 10.0, True),
            "Interpretación y Solución": f"Fases prom.: L1={i_fases_prom['L1']}A, L2={i_fases_prom['L2']}A, L3={i_fases_prom['L3']}A. Migrar circuitos monofásicos fuera de {fase_max_lbl}.",
        },
        {
            "Parámetro": "Corriente de Neutro (I_N)",
            "Medido Red": f"{res_red['i_n_p95']:.1f} A (máx {res_red['i_n_max']:.1f} A)",
            "Medido Generador": f"{res_gen['i_n_p95']:.1f} A" if tiene_gen else "—",
            "Rango Permitido": "≤ 30% de I_fase (Alerta >50%)",
            "Norma": "NEC / IEEE 1100",
            "Estado": _badge_lim(ratio_neutro, 30.0, 50.0, True),
            "Interpretación y Solución": f"Representa ~{ratio_neutro:.0f}% de la corriente de fase (desbalance + 3×H3). Realizar termografía en neutro y evaluar filtro zigzag si >60%.",
        },
        {
            "Parámetro": f"THD de Tensión (THD_V P95 — {lim_v_cfg['nivel']})",
            "Medido Red": f"{res_red['thd_v_p95']:.2f}%",
            "Medido Generador": f"{res_gen['thd_v_p95']:.2f}%" if tiene_gen else "—",
            "Rango Permitido": f"≤ {lim_v_cfg['thd_v_lim']:.1f}% oficial (Alerta ≤ {lim_v_cfg['thd_v_warn']:.1f}%)",
            "Norma": "IEEE 519-2022",
            "Estado": _badge_lim(thd_v_max_fuente, lim_v_cfg["thd_v_warn"], lim_v_cfg["thd_v_lim"], True),
            "Interpretación y Solución": "En generador la distorsión de voltaje se amplifica por su impedancia interna. Instalar reactancias en VFDs y/o filtro activo APF.",
        },
        {
            "Parámetro": "Armónicos Individuales V (H2–H25)",
            "Medido Red": f"H5={h5_v_red:.1f}%, H7={h7_v_red:.1f}%",
            "Medido Generador": f"H5={h5_v_gen:.1f}%, H7={h7_v_gen:.1f}%" if tiene_gen else "—",
            "Rango Permitido": f"≤ {lim_v_cfg['ind_v_lim']:.1f}% oficial (Alerta ≤ {lim_v_cfg['ind_v_warn']:.1f}%)",
            "Norma": "IEEE 519-2022",
            "Estado": estado_v_ind,
            "Interpretación y Solución": f"Fuera de límite: {', '.join(h_excedidos_v) if h_excedidos_v else 'Ninguno'}{(' | Alerta >' + str(int(lim_v_cfg['ind_v_warn'])) + '%: ' + ', '.join(h_warn_v)) if h_warn_v else ''}. Mitigar corrientes H5/H7 en origen reduce directamente el voltaje armónico.",
        },
        {
            "Parámetro": "TDD / THD de Corriente (P95 muestra a muestra)",
            "Medido Red": f"TDD={tdd_p95_red:.2f}% IL (THD={res_red['thd_i_p95']:.1f}%)",
            "Medido Generador": f"TDD={tdd_p95_gen:.2f}% IL (Lím ≤ 5.0%)" if tiene_gen else "—",
            "Rango Permitido": f"TDD ≤ {limites_ieee['tdd']:.1f}% ({isc_il_cat.split('(')[0].strip()}) | Gen ≤ 5.0%",
            "Norma": "IEEE 519-2022",
            "Estado": estado_tdd_comp,
            "Interpretación y Solución": f"Base I_L={i_l_demanda:.0f} A. Mitigación híbrida sugerida: reactancias AC 3–5% en VFDs + APF ~{max(25, amp_apf_hibrido)} A (vs {max(50, amp_apf_completo)} A solo APF)." if amp_apf_completo > 0 else "Corriente armónica dentro de los límites de demanda IEEE 519-2022.",
        },
        {
            "Parámetro": "Armónicos Individuales I (% de I_L)",
            "Medido Red": f"H3={h3_tdd:.1f}%, H5={h5_tdd:.1f}%, H7={h7_tdd:.1f}%",
            "Medido Generador": f"H11={h11_tdd:.1f}%, H13={h13_tdd:.1f}%",
            "Rango Permitido": f"Imp. H3–H9 ≤ {limites_ieee['h_3_9']:.1f}% | Pares H2–H6 ≤ {lim_pares_ieee:.1f}%",
            "Norma": "IEEE 519-2022",
            "Estado": "🔴 Fuera de rango" if h_excedidos_i else "🟢 En rango",
            "Interpretación y Solución": f"Fuera de límite (% I_L): {', '.join(h_excedidos_i) if h_excedidos_i else 'Ninguno'}. H5/H7 provienen de VFDs; H3 de LED/UPS monofásicos.",
        },
        {
            "Parámetro": "Armónicos Pares / Asimetría (H2, H4, H6)",
            "Medido Red": f"H2={h2_i:.2f}% ({h2_tdd:.2f}% IL) | H4={h4_i:.2f}%" if tiene_pares_real else "Sin columnas H2/H4",
            "Medido Generador": f"H6={h6_i:.2f}%" if tiene_pares_real else "—",
            "Rango Permitido": f"≤ {lim_pares_ieee:.1f}% IL (Alerta pred.: H2≤1.0%, H4≤0.8%)",
            "Norma": "IEEE 519-2022 / Predictivo",
            "Estado": "🔴 Fuera de rango" if pares_sev == "CRÍTICO" else ("🟡 Precaución" if pares_sev == "ALERTA" else "🟢 En rango"),
            "Interpretación y Solución": pares_solucion,
        },
        {
            "Parámetro": "Resonancia Paralela Capacitores (h_r)",
            "Medido Red": f"h_r={analisis_resonancia['df_escalones']['Orden Resonancia (h_r)'].min():.2f}–{analisis_resonancia['df_escalones']['Orden Resonancia (h_r)'].max():.2f} (S_cc={analisis_resonancia['scc_kva']:,.0f} kVA)",
            "Medido Generador": f"I_sc/I_L≈{analisis_resonancia['isc_il_calc']:.0f}",
            "Rango Permitido": "|h_r − h_activo| > 0.85 o Detuned p=7%/14%",
            "Norma": "IEEE 519 / IEC 61642",
            "Estado": "🔴 Fuera de rango" if analisis_resonancia["n_criticos"] > 0 else ("🟡 Precaución" if analisis_resonancia["n_precaucion"] > 0 else "🟢 En rango"),
            "Interpretación y Solución": analisis_resonancia["solucion_texto"],
        },
        {
            "Parámetro": "Factor K (Estrés Transformador)",
            "Medido Red": f"K = {res_red['factor_k_p95']:.2f}",
            "Medido Generador": f"K = {res_gen['factor_k_p95']:.2f}" if tiene_gen else "—",
            "Rango Permitido": "K ≤ 1.5 (Trafo estándar K-1) | ≤ 4.0 (K-4)",
            "Norma": "IEEE C57.110",
            "Estado": _badge_lim(res_global["factor_k_p95"], 1.5, 2.5, True),
            "Interpretación y Solución": "Indica calentamiento adicional por corrientes parásitas en devanados. Vigilar temp. de transformador o mitigar armónicos.",
        },
        {
            "Parámetro": "Factor de Cresta Onda I (CF_I)",
            "Medido Red": f"{crest_i_pico:.2f} (en pico armónico)",
            "Medido Generador": f"CF_V = {crest_v_pico:.2f}",
            "Rango Permitido": "1.41 ideal | 1.35–1.55 normal | >1.65 alto",
            "Norma": "Análisis Oscilográfico",
            "Estado": _badge_lim(crest_i_pico, 1.55, 1.65, True),
            "Interpretación y Solución": "Un CF > 1.60 muestra picos agudos de corriente (doble cresta típica de VFD) que causan disparos intempestivos de breakers.",
        },
        {
            "Parámetro": "Factor de Potencia cos(φ) y FP Real",
            "Medido Red": f"cos(φ)={res_red['cos_phi_prom']:.3f} | FP={res_red['fp_prom']:.3f}",
            "Medido Generador": f"cos(φ)={res_gen['cos_phi_prom']:.3f} | FP={res_gen['fp_prom']:.3f}" if tiene_gen else "—",
            "Rango Permitido": "≥ 0.90 mínimo (EDEs RD) | ≥ 0.95 óptimo",
            "Norma": "Reglamento SIE / Distribuidoras",
            "Estado": _badge_lim(res_global["fp_prom"], 0.92, 0.90, False),
            "Interpretación y Solución": (
                f"Instalar banco automático DETUNED (p={analisis_resonancia['p_detuned_sug']:.0f}%) de ~{max(50, kvar_comercial)} kVAR (no usar banco estándar por riesgo de resonancia)."
                if (tdd_p95 >= 8.0 or res_global["thd_v_p95"] >= 4.0 or analisis_resonancia["n_criticos"] > 0)
                else f"Instalar banco automático de capacitores de ~{max(25, kvar_comercial)} kVAR para elevar cos(φ) a {fp_objetivo:.2f}."
            ),
        },
        {
            "Parámetro": "Demanda Máxima y Factor de Carga",
            "Medido Red": f"{res_red['p_max']:.1f} kW (FC={factor_carga_pct:.0f}%)",
            "Medido Generador": f"{res_gen['p_max']:.1f} kW" if tiene_gen else "—",
            "Rango Permitido": f"≤ {potencia_contratada_kw:.0f} kW contratados | FC > 60%",
            "Norma": "Gestión Energética ISO 50001",
            "Estado": "🔴 Fuera de rango" if (potencia_contratada_kw > 0 and res_global["p_max"] > potencia_contratada_kw) else ("🟡 Precaución" if (potencia_contratada_kw > 0 and res_global["p_max"] > potencia_contratada_kw * 0.90) else "🟢 En rango"),
            "Interpretación y Solución": f"Escalonar arranques en horario pico ({fila_pico_kw['timestamp'].strftime('%H:%M')}). Corregir FP libera ~{kva_liberados:.1f} kVA de capacidad.",
        },
        {
            "Parámetro": "Frecuencia (Estabilidad Red / Gen)",
            "Medido Red": f"{res_red['freq_min']}–{res_red['freq_max']} Hz",
            "Medido Generador": f"{res_gen['freq_min']}–{res_gen['freq_max']} Hz" if tiene_gen else "—",
            "Rango Permitido": f"{freq_nom-0.5:.1f}–{freq_nom+0.5:.1f} Hz (Red) | ±1.0 Hz (Gen)",
            "Norma": "EN 50160 / ISO 8528",
            "Estado": _badge_lim(res_gen["freq_desv_max"] if tiene_gen else res_red["freq_desv_max"], 0.45, 0.80, True),
            "Interpretación y Solución": "Caídas >0.5 Hz en generador indican ajuste de droop/gobernador electrónico o entrada simultánea de demasiada carga.",
        },
        {
            "Parámetro": "Perturbaciones (Sags / Swells / Cortes)",
            "Medido Red": f"{res_red['sags']} sags, {res_red['swells']} swells, {res_red['cortes']} cortes",
            "Medido Generador": f"{res_gen['sags']} sags, {res_gen['swells']} swells" if tiene_gen else "—",
            "Rango Permitido": "0 eventos críticos (<85% o >110%)",
            "Norma": "Curva CBEMA / ITIC",
            "Estado": "🔴 Fuera de rango" if (res_red["cortes"] > 0 or res_red["sags"] >= 3) else ("🟡 Precaución" if (res_red["sags"] + res_red["swells"]) > 0 else "🟢 En rango"),
            "Interpretación y Solución": "Proteger PLCs/HMI con UPS online doble conversión, ajustar ride-through en VFDs y presentar registro ante la distribuidora.",
        },
    ]
    df_cumplimiento = pd.DataFrame(tabla_cumplimiento)

    hay_arm_crit = (tdd_p95 >= 8.0 or res_global["thd_v_p95"] >= 4.0 or analisis_resonancia["n_criticos"] > 0)
    m_pref = f"{moneda} " if len(moneda) > 1 else moneda
    explicaciones = {
        "ondas": {
            "titulo": "Interpretación de las Formas de Onda (Oscilografía Fourier)",
            "estado": "🔴 Onda severamente deformada" if (crest_i_pico > 1.60 or res_global["thd_i_p95"] > 15.0) else ("🟡 Distorsión moderada" if res_global["thd_i_p95"] > 8.0 else "🟢 Onda cercana a senoidal"),
            "que_pasa": (
                f"En el pico de distorsión ({fila_pico_thd['timestamp'].strftime('%d/%m %H:%M')}), la onda de corriente muestra un **THD_I de {ondas_pico['thd_i']:.1f}%** "
                f"(**TDD semanal P95 = {tdd_p95:.2f}%** sobre I_L={i_l_demanda:.0f} A) y un **Factor de Cresta de {crest_i_pico:.2f}** (una onda senoidal pura ideal tiene exactamente **1.41**). "
                f"La forma de **doble cresta** en la corriente es la firma clásica de puentes rectificadores de 6 pulsos (variadores de frecuencia VFD). "
                f"Al pasar esta corriente distorsionada por la impedancia del transformador o generador, aplana la cima de la onda de tensión (**THD_V = {ondas_pico['thd_v']:.1f}%**; "
                f"límite oficial IEEE 519-2022 {lim_v_cfg['nivel']}: **≤ {lim_v_cfg['thd_v_lim']:.1f}%**, alerta preventiva **≤ {lim_v_cfg['thd_v_warn']:.1f}%**)."
            ),
            "solucion": (
                "Agregar reactancias de línea AC (3–5%) a la entrada de los variadores de mayor potencia combinadas con un **Filtro Activo de Armónicos (APF)** de calibre reducido (estrategia híbrida) para devolver una onda casi senoidal al menor CAPEX."
            ),
        },
        "armonicos_familias": [
            {
                "familia": "Armónicos Triplen / Secuencia Cero (H3, H9, H15)",
                "medido": f"H3 = {h3_tdd:.1f}% IL ({h3_i:.1f}% I₁) | H9 = {_hval(9, 'I_P95_TDD (%)'):.1f}% IL",
                "limite": f"Límite IEEE 519-2022: ≤ {limites_ieee['h_3_9']:.1f}% IL y ≤ {lim_v_cfg['ind_v_lim']:.1f}% V",
                "estado": "🔴 Fuera de rango" if h3_tdd > limites_ieee["h_3_9"] else ("🟡 Precaución" if h3_tdd > limites_ieee["h_3_9"] * 0.75 else "🟢 En rango"),
                "que_pasa": (
                    f"Provienen de iluminación LED, fuentes conmutadas, oficinas y UPS monofásicos. A diferencia de otros armónicos, los múltiplos de 3 no se cancelan en el neutro sino que se **suman aritméticamente (hasta 3×)**, "
                    f"llevando tu corriente de neutro a **{res_global['i_n_p95']:.1f} A P95** (máx. **{res_global['i_n_max']:.1f} A**)."
                ),
                "solucion": "Realizar termografía en el barraje y cable de neutro, redistribuir circuitos de iluminación/oficina equilibradamente entre L1, L2 y L3, y evaluar un transformador/filtro zigzag de secuencia cero si I_N supera el 60% de la corriente de fase.",
            },
            {
                "familia": "Armónicos de Secuencia Negativa (H5, H11, H17, H23)",
                "medido": f"H5 = {h5_tdd:.1f}% IL ({h5_i:.1f}% I₁) | H11 = {h11_tdd:.1f}% IL",
                "limite": f"Límite IEEE 519-2022: H5 ≤ {limites_ieee['h_3_9']:.1f}% | H11 ≤ {limites_ieee['h_11_15']:.1f}% IL",
                "estado": "🔴 Fuera de rango" if (h5_tdd > limites_ieee["h_3_9"] or h11_tdd > limites_ieee["h_11_15"]) else "🟢 En rango",
                "que_pasa": (
                    "Son el subproducto principal de **variadores de frecuencia (VFDs) de 6 pulsos** y rectificadores industriales. "
                    "Al girar en sentido opuesto al campo magnético fundamental (secuencia negativa), generan **par frenante y calentamiento extra en rotores de motores** y distorsionan fuertemente el voltaje cuando entra el generador."
                ),
                "solucion": "Instalar reactancias de línea AC del 3–5% en VFDs >15 HP combinadas con **Filtro Activo (APF)** reducido en el tablero Main, o especificar VFDs de 12/18 pulsos / Active Front End en equipos nuevos.",
            },
            {
                "familia": "Armónicos de Secuencia Positiva (H7, H13, H19, H25) y Factor K",
                "medido": f"H7 = {h7_tdd:.1f}% IL ({h7_i:.1f}% I₁) | H13 = {h13_tdd:.1f}% IL | K = {res_global['factor_k_p95']:.2f}",
                "limite": f"Límite IEEE 519-2022: H7 ≤ {limites_ieee['h_3_9']:.1f}% | H13 ≤ {limites_ieee['h_11_15']:.1f}% | K ≤ 1.5",
                "estado": "🔴 Fuera de rango" if (h7_tdd > limites_ieee["h_3_9"] or res_global["factor_k_p95"] > 2.5) else ("🟡 Precaución" if res_global["factor_k_p95"] > 1.5 else "🟢 En rango"),
                "que_pasa": (
                    f"Junto con el H5 completan el espectro de rectificadores de 6 pulsos. Las pérdidas por corrientes de Foucault en los devanados del transformador crecen con el cuadrado del orden armónico ($h^2$), elevando el **Factor K a {res_global['factor_k_p95']:.2f}** "
                    "(un transformador estándar K-1 sufre calentamiento acelerado de aislamiento si opera por encima de K=1.5 a plena carga)."
                ),
                "solucion": "Revisar temperatura real de devanados del transformador principal, aplicar derrateo de carga según IEEE C57.110 mientras persistan los armónicos y mitigar H5+H7 con estrategia híbrida o APF.",
            },
            {
                "familia": "Armónicos Pares / Asimetría de Onda (H2, H4, H6)",
                "medido": f"H2 = {h2_i:.2f}% I₁ ({h2_tdd:.2f}% IL) | H4 = {h4_i:.2f}% I₁ | H6 = {h6_i:.2f}%" if tiene_pares_real else "Columnas H2/H4 no presentes",
                "limite": f"IEEE 519-2022: ≤ {lim_pares_ieee:.1f}% IL (50% banda) | Alerta pred.: H2≤1.0%, H4≤0.8%",
                "estado": pares_badge,
                "que_pasa": pares_que_pasa,
                "solucion": pares_solucion,
            },
        ],
        "potencias_fp": {
            "p_prom": round(p_prom, 1), "q_prom": round(q_prom, 1), "d_prom": d_kvad_prom, "s_prom": s_prom,
            "p_pico": round(p_pico, 1), "q_pico": round(q_pico, 1), "d_pico": d_kvad_pico, "s_pico": round(s_pico, 1),
            "factor_carga_pct": factor_carga_pct, "kva_liberados": kva_liberados,
            "que_pasa": (
                f"Tu planta demanda en promedio **{p_prom:.1f} kW** de potencia activa útil, **{q_prom:.1f} kVAR** de potencia reactiva inductiva (motores/transformadores) "
                f"y **{d_kvad_prom:.1f} kVAD** de **potencia de distorsión armónica**, sumando **{s_prom:.1f} kVA** aparentes (pico: **{s_pico:.1f} kVA**). "
                f"Por eso tu **Factor de Potencia Real ({res_global['fp_prom']:.3f})** es inferior al **cos(φ) de desplazamiento ({res_global['cos_phi_prom']:.3f})**: "
                "los armónicos también consumen capacidad del transformador y del generador aunque no producen trabajo útil. "
                f"Tu **Factor de Carga** es del **{factor_carga_pct:.0f}%** (relación demanda media/máxima; ideal >60%)."
            ),
            "rangos": (
                f"• **cos(φ) y FP Real:** mínimo **≥ 0.90** (óptimo **≥ {fp_objetivo:.2f}** para cero penalización).  \n"
                f"• **Demanda Máxima:** mantener debajo de la potencia contratada (**{potencia_contratada_kw:.0f} kW**; pico medido: **{res_global['p_max']:.1f} kW**).  \n"
                f"• **Factor de Carga:** óptimo **60%–85%** (un valor bajo indica picos breves muy costosos)."
            ),
            "solucion": (
                (
                    f"⚠️ **Regla crítica anti-resonancia ({analisis_resonancia['estado_global']}):** como existen armónicos elevados (TDD = {tdd_p95:.1f}%, H5 = {h5_i:.1f}%), **NO instales bancos de capacitores convencionales** porque resuenan en h_r={analisis_resonancia['df_escalones']['Orden Resonancia (h_r)'].min():.2f}–{analisis_resonancia['df_escalones']['Orden Resonancia (h_r)'].max():.2f}. "
                    f"Instala un **Banco Automático con Reactores de Rechazo (Detuned p={analisis_resonancia['p_detuned_sug']:.0f}%, sintonizado a {analisis_resonancia['f_detuned_sug']:.0f} Hz) de ~{max(50, kvar_comercial)} kVAR** "
                    f"para corregir cos(φ) a **{fp_objetivo:.2f}**, liberar **~{kva_liberados:.1f} kVA** y lograr un ahorro estimado de **{m_pref}{ahorro_anual_est:,.0f}/año**."
                ) if hay_arm_crit else (
                    f"Instala un **Banco Automático de Capacitores de ~{max(25, kvar_comercial)} kVAR** en escalones para llevar cos(φ) de {res_global['cos_phi_prom']:.2f} a **{fp_objetivo:.2f}**, liberar **~{kva_liberados:.1f} kVA** y evitar recargos por reactiva."
                )
            ),
        },
        "voltaje_desbalance": {
            "que_pasa": (
                f"En la distribuidora la tensión osciló entre **{res_red['v_min']} V ({desv_v_min_pct:+.1f}%)** y **{res_red['v_max']} V ({desv_v_max_pct:+.1f}%)**, "
                f"con un **desequilibrio de tensión P95 de {res_red['deseq_v_p95']:.2f}%** (límite NEMA MG-1: **≤ 2.0%**) y un **desbalance de corriente de {res_red['deseq_i_p95']:.1f}%** "
                f"(la fase **{fase_max_lbl}** carga **{i_fases_prom[fase_max_lbl]} A** promedio frente a **{i_fases_prom[fase_min_lbl]} A** en **{fase_min_lbl}**). "
                f"Además se registraron **{res_red['sags']} hueco(s) (sags)** y **{res_red['swells']} sobretensión(es) (swells)**."
            ),
            "solucion": (
                f"1) Migrar cargas monofásicas desde la fase **{fase_max_lbl}** hacia **{fase_min_lbl}** para reducir el desbalance por debajo del 5% y aliviar la corriente de neutro (**{res_global['i_n_p95']:.1f} A**).  \n"
                "2) Revisar apriete térmico de barras en el tablero Main y posición de taps del transformador.  \n"
                "3) Proteger PLCs/instrumentación con UPS online doble conversión ante los sags registrados y presentar este informe de 7 días ante la distribuidora si el desequilibrio o los huecos provienen de media tensión."
            ),
        },
    }

    return {
        "pqi": pqi,
        "estado_global": estado_global,
        "v_nom": v_nom,
        "freq_nom": freq_nom,
        "moneda": moneda,
        "isc_il_cat": isc_il_cat,
        "limites_ieee": limites_ieee,
        "limites_ieee_gen": limites_ieee_gen,
        "limites_tension_ieee": lim_v_cfg,
        "i_l_demanda": round(i_l_demanda, 1),
        "paso_min": round(paso_min, 1),
        "transiciones_gen": transiciones_gen,
        "res_global": res_global,
        "res_red": res_red,
        "res_gen": res_gen,
        "df_espectro": df_espectro,
        "df_eventos": df_eventos,
        "diagnosticos": diagnosticos,
        "analisis_resonancia": analisis_resonancia,
        "analisis_pares": analisis_pares,
        "ahf_dimensionado": ahf_dimensionado,
        "kvar_necesarios": round(kvar_necesarios, 1),
        "kvar_comercial": kvar_comercial,
        "fp_objetivo": fp_objetivo,
        "ahorro_anual_est": ahorro_anual_est,
        "idx_pico_kw": idx_pico_kw,
        "idx_pico_thd": idx_pico_thd,
        "ts_pico_kw": fila_pico_kw["timestamp"].strftime("%d/%m/%Y %H:%M"),
        "ts_pico_thd": fila_pico_thd["timestamp"].strftime("%d/%m/%Y %H:%M"),
        "df_cumplimiento": df_cumplimiento,
        "explicaciones": explicaciones,
        "potencias_detalle": {
            "p_prom": round(p_prom, 1), "q_prom": round(q_prom, 1), "d_prom": d_kvad_prom, "s_prom": s_prom,
            "p_pico": round(p_pico, 1), "q_pico": round(q_pico, 1), "d_pico": d_kvad_pico, "s_pico": round(s_pico, 1),
            "factor_carga_pct": factor_carga_pct, "kva_liberados": kva_liberados,
        },
        "crest_i_pico": crest_i_pico,
        "crest_v_pico": crest_v_pico,
        "mapa_calor": calcular_mapa_calor_y_carga_fantasma(df, paso_horas, tarifa_kwh),
        "amp_apf_sugerido": amp_apf_completo,
        "amp_apf_hibrido_sugerido": amp_apf_hibrido,
        "resumen_json": json.dumps({
            "pqi": pqi,
            "estado_global": estado_global,
            "res_global": res_global,
            "res_red": res_red,
            "res_gen": res_gen,
            "kvar_comercial": kvar_comercial,
            "amp_apf_completo": amp_apf_completo,
            "amp_apf_hibrido": amp_apf_hibrido,
            "resonancia_estado": analisis_resonancia["estado_global"],
            "pares_severidad": analisis_pares["severidad"],
            "diagnosticos": diagnosticos,
        }, ensure_ascii=False),
    }

# ==============================================================================
# CURVA ITIC / CBEMA, MAPA DE CALOR 7x24 (CARGA FANTASMA) Y SIMULADOR FINANCIERO
# ==============================================================================

def clasificar_evento_itic(v_pct: float, duracion_s: float) -> str:
    """
    Clasifica un evento de tensión (% Vnom, duración en segundos) según la envolvente oficial ITIC (CBEMA).
    """
    t = max(0.0001, float(duracion_s or 0.1))
    v = float(v_pct or 100.0)

    # Límite superior ITIC (Zona Prohibida — daño/estrés por sobretensión)
    if t <= 0.001:
        v_hi = 500.0
    elif t <= 0.003:
        v_hi = 200.0
    elif t <= 0.5:
        v_hi = 140.0 if t <= 0.02 else 120.0
    elif t <= 10.0:
        v_hi = 120.0
    else:
        v_hi = 110.0

    # Límite inferior ITIC (Zona Sin Daño — riesgo de disparo/reinicio de VFD y PLC)
    if t <= 0.02:
        v_lo = 0.0
    elif t <= 0.5:
        v_lo = 70.0
    elif t <= 10.0:
        v_lo = 80.0
    else:
        v_lo = 90.0

    if v > v_hi:
        return "🔴 Zona Prohibida (Sobretensión)"
    if v < v_lo:
        return "🟠 Zona Disparo (Subtensión ITIC)"
    return "🟢 Zona Tolerable (Sin Interrupción)"


DIAS_SEMANA_ORDEN = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


def calcular_mapa_calor_y_carga_fantasma(
    df: pd.DataFrame,
    paso_horas: float,
    tarifa_kwh: float = 0.18,
    hora_prod_ini: int = 7,
    hora_prod_fin: int = 18,
) -> dict:
    """
    Construye matrices 7 días × 24 horas (Lun..Dom × 00..23) para Potencia (kW), THD_I (%) y FP,
    y cuantifica automáticamente la Carga Fantasma (consumo fuera de turno / fines de semana).
    """
    d = df.copy()
    d["dow"] = d["timestamp"].dt.weekday
    d["dia_lbl"] = d["dow"].map(lambda x: DIAS_SEMANA_ORDEN[int(x)])
    d["hora"] = d["timestamp"].dt.hour

    def _pivot_7x24(col_name: str) -> pd.DataFrame:
        piv = d.pivot_table(index="dia_lbl", columns="hora", values=col_name, aggfunc="mean")
        piv = piv.reindex(index=DIAS_SEMANA_ORDEN, columns=list(range(24)))
        return piv.round(2)

    piv_kw = _pivot_7x24("p_kw")
    piv_thdi = _pivot_7x24("thd_i")
    piv_fp = _pivot_7x24("fp")

    # Definir ventana productiva (L-V 07:00-18:00 y Sábado 08:00-13:00) vs No Productiva (noches + domingo)
    es_prod = (
        ((d["dow"] < 5) & (d["hora"] >= hora_prod_ini) & (d["hora"] < hora_prod_fin))
        | ((d["dow"] == 5) & (d["hora"] >= 8) & (d["hora"] < 13))
    )
    df_prod = d[es_prod]
    df_no_prod = d[~es_prod]

    kwh_total = float(d["p_kw"].sum() * paso_horas)
    kwh_prod = float(df_prod["p_kw"].sum() * paso_horas) if not df_prod.empty else 0.0
    kwh_no_prod = float(df_no_prod["p_kw"].sum() * paso_horas) if not df_no_prod.empty else 0.0
    pct_no_prod = round((kwh_no_prod / max(kwh_total, 0.1)) * 100.0, 1)

    p_base_kw = round(float(np.percentile(df_no_prod["p_kw"], 15)), 1) if not df_no_prod.empty else 0.0
    p_prom_no_prod_kw = round(float(df_no_prod["p_kw"].mean()), 1) if not df_no_prod.empty else 0.0
    p_prom_prod_kw = round(float(df_prod["p_kw"].mean()), 1) if not df_prod.empty else 0.0

    horas_tot = max(len(d) * paso_horas, 1.0)
    factor_anual = 365.0 / max(horas_tot / 24.0, 1.0)
    kwh_no_prod_anual = round(kwh_no_prod * factor_anual, 0)
    costo_no_prod_anual = round(kwh_no_prod_anual * tarifa_kwh, 0)

    # Identificar hora pico y hora valle típicas
    prom_por_hora = d.groupby("hora")["p_kw"].mean()
    hora_pico = int(prom_por_hora.idxmax()) if not prom_por_hora.empty else 14
    hora_valle = int(prom_por_hora.idxmin()) if not prom_por_hora.empty else 3

    estado_fantasma = (
        "🔴 Carga fantasma alta (>35% en horario no productivo)" if pct_no_prod > 35.0
        else ("🟡 Carga base moderada (25–35% fuera de turno)" if pct_no_prod >= 25.0 else "🟢 Carga base controlada (<25%)")
    )

    return {
        "piv_kw": piv_kw,
        "piv_thdi": piv_thdi,
        "piv_fp": piv_fp,
        "kwh_prod_sem": round(kwh_prod, 1),
        "kwh_no_prod_sem": round(kwh_no_prod, 1),
        "pct_no_prod": pct_no_prod,
        "p_base_kw": p_base_kw,
        "p_prom_no_prod_kw": p_prom_no_prod_kw,
        "p_prom_prod_kw": p_prom_prod_kw,
        "kwh_no_prod_anual": kwh_no_prod_anual,
        "costo_no_prod_anual": costo_no_prod_anual,
        "hora_pico": hora_pico,
        "hora_valle": hora_valle,
        "estado_fantasma": estado_fantasma,
    }


def _calcular_tir(flujos: list[float]) -> float | None:
    """Calcula la TIR (IRR en %) mediante bisección robusta sobre la serie de flujos [CF0, CF1, ..., CFn]."""
    if not flujos or flujos[0] >= 0 or sum(flujos[1:]) <= 0:
        return None

    def _van(r: float) -> float:
        return sum(cf / ((1.0 + r) ** t) for t, cf in enumerate(flujos))

    lo, hi = -0.50, 5.0
    v_lo, v_hi = _van(lo), _van(hi)
    if v_lo * v_hi > 0:
        return None
    for _ in range(80):
        mid = (lo + hi) / 2.0
        v_m = _van(mid)
        if abs(v_m) < 1e-4:
            return round(mid * 100.0, 1)
        if v_lo * v_m <= 0:
            hi, v_hi = mid, v_m
        else:
            lo, v_lo = mid, v_m
    return round(((lo + hi) / 2.0) * 100.0, 1)


def _clasificar_franjas_horarias(df: pd.DataFrame, horario_punta: str = "rd_seni"):
    """
    Clasifica cada muestra en Punta / Llano / Valle.
      - 'rd_seni': Bloque oficial SIE/SENI República Dominicana — Punta 19:00–23:59 (todos los días),
        Llano diurno 07:00–18:59 (L-V), Valle madrugada/fin de semana 00:00–06:59 + fines de semana fuera de punta.
      - 'estandar': Horario industrial general (L-V 10–14 y 18–22 Punta; 7–10 y 14–18 Llano; resto Valle).
    """
    dow = df["timestamp"].dt.weekday
    hr = df["timestamp"].dt.hour
    if horario_punta == "rd_seni":
        es_punta = (hr >= 19) & (hr <= 23)
        es_llano = (dow < 5) & (hr >= 7) & (hr < 19)
        es_valle = ~(es_punta | es_llano)
    else:
        es_punta = (dow < 5) & (((hr >= 10) & (hr < 14)) | ((hr >= 18) & (hr < 22)))
        es_llano = (dow < 5) & (((hr >= 7) & (hr < 10)) | ((hr >= 14) & (hr < 18)))
        es_valle = ~(es_punta | es_llano)
    return es_punta, es_llano, es_valle


def calcular_evaluacion_financiera_pq(
    df: pd.DataFrame,
    res_pq: dict,
    params_fin: dict,
) -> dict:
    """
    Simulador Financiero y Ambiental adaptado a República Dominicana (RD$ / US$ / €, SIE/SENI 2026)
    y mercados internacionales (CAPEX, OPEX, Payback, VAN, TIR, ROI, CO₂ y Comparativa Híbrida).
    """
    paso_horas = float(res_pq.get("paso_min", 10.0)) / 60.0
    horas_tot = max(len(df) * paso_horas, 1.0)
    factor_anual = 365.0 / max(horas_tot / 24.0, 1.0)

    moneda = params_fin.get("moneda_sim", "RD$")
    tasa_cambio = max(1.0, float(params_fin.get("tasa_cambio_rd_usd", 61.50)))
    horario_punta = params_fin.get("horario_punta", "rd_seni")
    t_punta = float(params_fin.get("tarifa_punta", 9.40))
    t_llano = float(params_fin.get("tarifa_llano", 9.15))
    t_valle = float(params_fin.get("tarifa_valle", 9.15))
    cargo_kw_mes = float(params_fin.get("cargo_demanda_kw_mes", 625.0))
    fp_umbral_pen = float(params_fin.get("fp_umbral_pen", 0.90))
    factor_co2 = float(params_fin.get("factor_emision_co2", 0.63))  # kg CO2e / kWh (SENI RD MEM)

    capex_banco = float(params_fin.get("capex_banco_detuned", 0.0))
    capex_apf = float(params_fin.get("capex_filtro_apf", 0.0))
    capex_otros = float(params_fin.get("capex_balanceo_otros", 0.0))
    capex_total = round(capex_banco + capex_apf + capex_otros, 2)

    opex_pct = float(params_fin.get("opex_anual_pct", 3.0)) / 100.0
    pct_red_fantasma = float(params_fin.get("pct_reduccion_fantasma", 20.0)) / 100.0
    pct_recorte_pico = float(params_fin.get("pct_recorte_pico_kw", 8.0)) / 100.0
    wacc = float(params_fin.get("tasa_descuento_pct", 12.0)) / 100.0
    horizonte = max(2, min(15, int(params_fin.get("horizonte_anios", 5))))

    es_punta, es_llano, es_valle = _clasificar_franjas_horarias(df, horario_punta=horario_punta)

    kwh_punta_yr = float(df.loc[es_punta, "p_kw"].sum() * paso_horas) * factor_anual
    kwh_llano_yr = float(df.loc[es_llano, "p_kw"].sum() * paso_horas) * factor_anual
    kwh_valle_yr = float(df.loc[es_valle, "p_kw"].sum() * paso_horas) * factor_anual
    kwh_total_yr = kwh_punta_yr + kwh_llano_yr + kwh_valle_yr

    costo_energia_yr = kwh_punta_yr * t_punta + kwh_llano_yr * t_llano + kwh_valle_yr * t_valle
    tarifa_media_ef = costo_energia_yr / max(kwh_total_yr, 1.0)

    p_max_kw = float(res_pq["res_global"]["p_max"])
    costo_demanda_yr = p_max_kw * cargo_kw_mes * 12.0

    fp_prom = max(0.50, float(res_pq["res_global"]["fp_prom"]))
    fp_obj = float(res_pq.get("fp_objetivo", 0.95))
    if fp_prom < fp_umbral_pen:
        factor_pen_fp = min(0.25, (fp_umbral_pen / fp_prom) - 1.0)
        costo_pen_reactiva_yr = (costo_energia_yr + costo_demanda_yr) * factor_pen_fp
    else:
        costo_pen_reactiva_yr = 0.0

    factura_anual_actual = costo_energia_yr + costo_demanda_yr + costo_pen_reactiva_yr

    ahorro_reactiva_yr = costo_pen_reactiva_yr if (capex_banco > 0 or capex_apf > 0) else 0.0

    frac_red_i2 = 0.0
    if capex_banco > 0 and fp_prom < fp_obj:
        frac_red_i2 += max(0.0, 1.0 - (fp_prom / fp_obj) ** 2)
    if capex_apf > 0 and res_pq["res_global"]["thd_i_p95"] > 5.0:
        thd_frac = res_pq["res_global"]["thd_i_p95"] / 100.0
        frac_red_i2 += (thd_frac ** 2) / (1.0 + thd_frac ** 2)
    frac_red_i2 = min(0.45, frac_red_i2)
    kwh_ahorro_perdidas_yr = kwh_total_yr * 0.035 * frac_red_i2
    ahorro_perdidas_yr = kwh_ahorro_perdidas_yr * tarifa_media_ef

    ahorro_demanda_yr = costo_demanda_yr * pct_recorte_pico

    mc = res_pq.get("mapa_calor") or {}
    kwh_no_prod_yr = float(mc.get("kwh_no_prod_anual", 0.0))
    kwh_ahorro_fantasma_yr = kwh_no_prod_yr * pct_red_fantasma
    ahorro_fantasma_yr = kwh_ahorro_fantasma_yr * t_valle

    ahorro_bruto_yr = round(ahorro_reactiva_yr + ahorro_perdidas_yr + ahorro_demanda_yr + ahorro_fantasma_yr, 2)
    opex_anual = round(capex_total * opex_pct, 2)
    ahorro_neto_yr = round(ahorro_bruto_yr - opex_anual, 2)

    t_co2_actual_yr = round((kwh_total_yr * factor_co2) / 1000.0, 2)
    kwh_ahorro_total_yr = kwh_ahorro_perdidas_yr + kwh_ahorro_fantasma_yr
    t_co2_ahorro_yr = round((kwh_ahorro_total_yr * factor_co2) / 1000.0, 2)

    kwh_gen_7d = float(res_pq["res_gen"]["kwh"])
    litros_diesel_7d = round(kwh_gen_7d * 0.28, 1)
    galones_diesel_7d = round(litros_diesel_7d / 3.7854, 1)

    flujos_lista = [-capex_total]
    rows_flujo = [{
        "Año": "Año 0 (Inversión)",
        "anio_num": 0,
        "Ahorro Bruto": 0.0,
        "OPEX Mant.": 0.0,
        "Flujo Neto": round(-capex_total, 2),
        "Flujo Acumulado": round(-capex_total, 2),
        "Flujo Descontado": round(-capex_total, 2),
    }]
    acum = -capex_total
    van = -capex_total
    for yr in range(1, horizonte + 1):
        flujo_neto = ahorro_neto_yr
        acum = round(acum + flujo_neto, 2)
        f_desc = round(flujo_neto / ((1.0 + wacc) ** yr), 2)
        van += f_desc
        flujos_lista.append(flujo_neto)
        rows_flujo.append({
            "Año": f"Año {yr}",
            "anio_num": yr,
            "Ahorro Bruto": round(ahorro_bruto_yr, 2),
            "OPEX Mant.": round(-opex_anual, 2),
            "Flujo Neto": round(flujo_neto, 2),
            "Flujo Acumulado": acum,
            "Flujo Descontado": f_desc,
        })

    df_flujo = pd.DataFrame(rows_flujo)
    payback_anios = round(capex_total / ahorro_neto_yr, 2) if (capex_total > 0 and ahorro_neto_yr > 0) else None
    payback_meses = round(payback_anios * 12.0, 1) if payback_anios is not None else None
    tir_pct = _calcular_tir(flujos_lista) if capex_total > 0 else None
    roi_pct = round(((ahorro_neto_yr * horizonte - capex_total) / capex_total) * 100.0, 1) if capex_total > 0 else 0.0

    return {
        "moneda": moneda,
        "tasa_cambio_rd_usd": tasa_cambio,
        "horario_punta": horario_punta,
        "perfil_economico": params_fin.get("perfil_economico", "República Dominicana (SIE / SENI)"),
        "kwh_punta_yr": round(kwh_punta_yr, 0),
        "kwh_llano_yr": round(kwh_llano_yr, 0),
        "kwh_valle_yr": round(kwh_valle_yr, 0),
        "kwh_total_yr": round(kwh_total_yr, 0),
        "costo_energia_yr": round(costo_energia_yr, 0),
        "costo_demanda_yr": round(costo_demanda_yr, 0),
        "costo_pen_reactiva_yr": round(costo_pen_reactiva_yr, 0),
        "factura_anual_actual": round(factura_anual_actual, 0),
        "ahorro_reactiva_yr": round(ahorro_reactiva_yr, 0),
        "ahorro_perdidas_yr": round(ahorro_perdidas_yr, 0),
        "ahorro_demanda_yr": round(ahorro_demanda_yr, 0),
        "ahorro_fantasma_yr": round(ahorro_fantasma_yr, 0),
        "ahorro_bruto_yr": round(ahorro_bruto_yr, 0),
        "opex_anual": round(opex_anual, 0),
        "ahorro_neto_yr": round(ahorro_neto_yr, 0),
        "capex_total": round(capex_total, 0),
        "capex_usd_equiv": round(capex_total / tasa_cambio, 0) if moneda == "RD$" else round(capex_total, 0),
        "ahorro_neto_usd_equiv": round(ahorro_neto_yr / tasa_cambio, 0) if moneda == "RD$" else round(ahorro_neto_yr, 0),
        "payback_anios": payback_anios,
        "payback_meses": payback_meses,
        "van": round(van, 0),
        "tir_pct": tir_pct,
        "roi_pct": roi_pct,
        "horizonte": horizonte,
        "wacc_pct": round(wacc * 100.0, 1),
        "t_co2_actual_yr": t_co2_actual_yr,
        "t_co2_ahorro_yr": t_co2_ahorro_yr,
        "kwh_ahorro_total_yr": round(kwh_ahorro_total_yr, 0),
        "litros_diesel_7d": litros_diesel_7d,
        "galones_diesel_7d": galones_diesel_7d,
        "df_flujo": df_flujo,
        "comparativa_hibrida": calcular_comparativa_mitigacion_hibrida(df, res_pq, params_fin),
    }


def calcular_comparativa_mitigacion_hibrida(
    df: pd.DataFrame,
    res_pq: dict,
    params_fin: dict,
) -> dict:
    """
    Compara económica y técnicamente 3 estrategias de mitigación armónica + reactiva
    usando la moneda, tarifas, WACC, horizonte, OPEX y costos unitarios locales seleccionados:
      A. Solo Filtro Activo (AHF Completo) + Banco Detuned (si falta FP)
      B. Estrategia Híbrida (Reactancias AC 3–5% en VFDs + AHF Reducido + Banco Detuned)
      C. Mitigación Pasiva Básica (Solo Reactancias AC 3–5% + Banco Detuned p=7%/14%, sin AHF)
    """
    paso_horas = float(res_pq.get("paso_min", 10.0)) / 60.0
    horas_tot = max(len(df) * paso_horas, 1.0)
    factor_anual = 365.0 / max(horas_tot / 24.0, 1.0)

    moneda = params_fin.get("moneda_sim", "RD$")
    horario_punta = params_fin.get("horario_punta", "rd_seni")
    t_punta = float(params_fin.get("tarifa_punta", 9.40))
    t_llano = float(params_fin.get("tarifa_llano", 9.15))
    t_valle = float(params_fin.get("tarifa_valle", 9.15))
    cargo_kw_mes = float(params_fin.get("cargo_demanda_kw_mes", 625.0))
    fp_umbral_pen = float(params_fin.get("fp_umbral_pen", 0.90))
    opex_pct = float(params_fin.get("opex_anual_pct", 3.0)) / 100.0
    wacc = float(params_fin.get("tasa_descuento_pct", 12.0)) / 100.0
    horizonte = max(2, min(15, int(params_fin.get("horizonte_anios", 5))))
    pct_red_fantasma = float(params_fin.get("pct_reduccion_fantasma", 20.0)) / 100.0
    pct_recorte_pico = float(params_fin.get("pct_recorte_pico_kw", 8.0)) / 100.0

    es_rd = (moneda == "RD$")
    tasa_c = max(1.0, float(params_fin.get("tasa_cambio_rd_usd", 61.50)))
    costo_unit_banco = float(params_fin.get("costo_unit_kvar", round(130.0 * tasa_c, 0) if es_rd else 130.0))
    costo_unit_apf = float(params_fin.get("costo_unit_apf_a", round(185.0 * tasa_c, 0) if es_rd else 185.0))

    es_punta, es_llano, es_valle = _clasificar_franjas_horarias(df, horario_punta=horario_punta)
    kwh_punta_yr = float(df.loc[es_punta, "p_kw"].sum() * paso_horas) * factor_anual
    kwh_llano_yr = float(df.loc[es_llano, "p_kw"].sum() * paso_horas) * factor_anual
    kwh_valle_yr = float(df.loc[es_valle, "p_kw"].sum() * paso_horas) * factor_anual
    kwh_total_yr = kwh_punta_yr + kwh_llano_yr + kwh_valle_yr
    costo_energia_yr = kwh_punta_yr * t_punta + kwh_llano_yr * t_llano + kwh_valle_yr * t_valle
    tarifa_media_ef = costo_energia_yr / max(kwh_total_yr, 1.0)

    p_max_kw = float(res_pq["res_global"]["p_max"])
    costo_demanda_yr = p_max_kw * cargo_kw_mes * 12.0
    fp_prom = max(0.50, float(res_pq["res_global"]["fp_prom"]))
    fp_obj = float(res_pq.get("fp_objetivo", 0.95))
    costo_pen_reactiva_yr = (
        (costo_energia_yr + costo_demanda_yr) * min(0.25, (fp_umbral_pen / fp_prom) - 1.0)
        if fp_prom < fp_umbral_pen else 0.0
    )

    mc = res_pq.get("mapa_calor") or {}
    kwh_no_prod_yr = float(mc.get("kwh_no_prod_anual", 0.0))
    ahorro_demanda_yr = costo_demanda_yr * pct_recorte_pico
    ahorro_fantasma_yr = kwh_no_prod_yr * pct_red_fantasma * t_valle

    rg = res_pq["res_global"]
    ahf_dim = res_pq.get("ahf_dimensionado") or {}
    lim_tdd = float(res_pq.get("limites_ieee", {}).get("tdd", 8.0))
    tdd_act = float(ahf_dim.get("tdd_actual_p95", rg.get("tdd_p95", rg["thd_i_p95"] * 0.7)))
    tdd_post_react = float(ahf_dim.get("tdd_post_react_p95", tdd_act * 0.65))
    tdd_obj = float(ahf_dim.get("tdd_obj_meta", min(5.0, lim_tdd * 0.85)))

    necesita_fp = (rg["cos_phi_prom"] < 0.92 or rg["fp_prom"] < 0.90) and res_pq.get("kvar_comercial", 0) > 0
    kvar_req = int(max(50, res_pq.get("kvar_comercial", 0))) if necesita_fp else 0
    capex_banco_base = round(kvar_req * costo_unit_banco, 0)

    amp_full = int(ahf_dim.get("amp_apf_completo", res_pq.get("amp_apf_sugerido", 0)))
    amp_hib = int(ahf_dim.get("amp_apf_hibrido", max(25, int(math.ceil((amp_full * 0.60) / 25.0) * 25)) if amp_full > 0 else 0))

    react_base_usd = max(1850.0, round((p_max_kw * 8.0) / 100.0) * 100.0)
    capex_react_est = float(params_fin.get("capex_reactancias_est", round(react_base_usd * tasa_c, -3) if es_rd else react_base_usd))
    bal_def = round(1200.0 * tasa_c, -3) if es_rd else 1200.0
    capex_bal_base = float(params_fin.get("capex_balanceo_est", bal_def)) if (rg["deseq_i_p95"] > 6.0 or rg["deseq_v_p95"] > 1.5) else 0.0

    m_pref = f"{moneda} " if len(moneda) > 1 else moneda

    def _eval_esc(clave: str, nombre: str, desc_tec: str, amp_a: int, inc_react: bool, tdd_res: float):
        c_apf = round(amp_a * costo_unit_apf, 0)
        c_otros = round((capex_react_est if inc_react else 0.0) + capex_bal_base, 0)
        capex_tot = round(capex_banco_base + c_apf + c_otros, 0)

        ahorro_react = costo_pen_reactiva_yr if (capex_banco_base > 0 or c_apf > 0) else 0.0
        frac_i2 = 0.0
        if capex_banco_base > 0 and fp_prom < fp_obj:
            frac_i2 += max(0.0, 1.0 - (fp_prom / fp_obj) ** 2)
        if rg["thd_i_p95"] > 5.0:
            thd_ini_f = rg["thd_i_p95"] / 100.0
            ratio_res = min(1.0, max(0.0, tdd_res / max(tdd_act, 0.1)))
            thd_res_f = thd_ini_f * ratio_res
            frac_i2 += max(0.0, (thd_ini_f ** 2 - thd_res_f ** 2) / (1.0 + thd_ini_f ** 2))
        frac_i2 = min(0.45, frac_i2)
        ahorro_perd = kwh_total_yr * 0.035 * frac_i2 * tarifa_media_ef

        ahorro_bruto = round(ahorro_react + ahorro_perd + ahorro_demanda_yr + ahorro_fantasma_yr, 0)
        opex_yr = round(capex_tot * opex_pct, 0)
        ahorro_neto = round(ahorro_bruto - opex_yr, 0)

        flujos = [-capex_tot] + [ahorro_neto] * horizonte
        van = round(-capex_tot + sum(ahorro_neto / ((1.0 + wacc) ** yr) for yr in range(1, horizonte + 1)), 0)
        pb_yr = round(capex_tot / ahorro_neto, 2) if (capex_tot > 0 and ahorro_neto > 0) else None
        pb_mes = round(pb_yr * 12.0, 1) if pb_yr is not None else None
        tir = _calcular_tir(flujos) if capex_tot > 0 else None
        roi = round(((ahorro_neto * horizonte - capex_tot) / capex_tot) * 100.0, 1) if capex_tot > 0 else 0.0
        cumple_ieee = tdd_res <= lim_tdd

        return {
            "clave": clave,
            "Escenario": nombre,
            "Configuración Técnica": desc_tec,
            "Banco (kVAR)": kvar_req,
            "AHF (A)": amp_a,
            "Reactancias VFD": "Sí (3–5%)" if inc_react else "No",
            "CAPEX Banco": capex_banco_base,
            "CAPEX AHF": c_apf,
            "CAPEX Otros/React.": c_otros,
            "CAPEX Total": capex_tot,
            "OPEX Anual": opex_yr,
            "Ahorro Neto Anual": ahorro_neto,
            "Payback (meses)": pb_mes,
            "VAN": van,
            "TIR (%)": tir,
            "ROI (%)": roi,
            "TDD Residual (%)": round(tdd_res, 2),
            "Cumple IEEE 519": "✅ Sí cumple" if cumple_ieee else f"⚠️ No (>{lim_tdd:.0f}%)",
            "cumple_bool": cumple_ieee,
        }

    p_det_lbl = int(round((res_pq.get("analisis_resonancia") or {}).get("p_detuned_sug", 7.0)))
    banco_lbl = f" + Banco Detuned {kvar_req} kVAR (p={p_det_lbl}%)" if kvar_req > 0 else ""

    esc_a = _eval_esc(
        "ahf_completo",
        "A. Solo AHF Completo",
        f"AHF {amp_full} A en Main{banco_lbl}" if amp_full > 0 else f"Sin AHF requerido{banco_lbl}",
        amp_full, False, min(tdd_act, tdd_obj) if amp_full > 0 else tdd_act,
    )
    esc_b = _eval_esc(
        "hibrido",
        "B. Híbrido (Recomendado)",
        f"Reactancias AC 3–5% en VFDs + AHF reducido {amp_hib} A{banco_lbl}" if amp_full > 0 else f"Reactancias AC 3–5% en VFDs{banco_lbl}",
        amp_hib, True, min(tdd_post_react, tdd_obj) if amp_hib > 0 else tdd_post_react,
    )
    esc_c = _eval_esc(
        "pasivo",
        "C. Mitigación Pasiva Básica",
        f"Solo Reactancias AC 3–5% en VFDs{banco_lbl} (sin AHF)",
        0, True, tdd_post_react,
    )

    escenarios = [esc_a, esc_b, esc_c]
    ahorro_capex_hib = round(esc_a["CAPEX Total"] - esc_b["CAPEX Total"], 0)
    ahorro_capex_hib_pct = round((ahorro_capex_hib / max(esc_a["CAPEX Total"], 1.0)) * 100.0, 1) if esc_a["CAPEX Total"] > 0 else 0.0

    capex_arm_a = esc_a["CAPEX AHF"] + esc_a["CAPEX Otros/React."]
    capex_arm_b = esc_b["CAPEX AHF"] + esc_b["CAPEX Otros/React."]
    ahorro_arm_hib_pct = round(((capex_arm_a - capex_arm_b) / max(capex_arm_a, 1.0)) * 100.0, 1) if capex_arm_a > 0 else 0.0

    if amp_full == 0:
        recomendacion = (
            f"El TDD actual ({tdd_act:.1f}%) ya cumple el límite IEEE 519-2022 (≤ {lim_tdd:.1f}%): "
            f"la opción más rentable es la **Mitigación Pasiva Básica** ({banco_lbl.strip(' +') or 'reactancias preventivas en nuevos VFDs'})."
        )
    elif esc_c["cumple_bool"]:
        recomendacion = (
            f"Las reactancias AC 3–5% en VFDs logran bajar el TDD estimado a **{esc_c['TDD Residual (%)']:.1f}%** (cumpliendo ≤ {lim_tdd:.1f}%), "
            f"aunque la **Estrategia Híbrida** ({amp_hib} A) deja margen amplio (<5% TDD) con un ahorro de **{m_pref}{ahorro_capex_hib:,.0f}** frente al AHF único."
        )
    elif ahorro_capex_hib > 0:
        pb_b_txt = f"{esc_b['Payback (meses)']:.1f} meses" if esc_b.get("Payback (meses)") else "N/A"
        recomendacion = (
            f"La **Estrategia Híbrida (Escenario B)** es la más rentable para cumplir IEEE 519-2022: "
            f"reduce el calibre del AHF de **{amp_full} A a {amp_hib} A**, ahorrando **{m_pref}{ahorro_capex_hib:,.0f}** de CAPEX "
            f"(**{ahorro_capex_hib_pct:.1f}%** total / **{ahorro_arm_hib_pct:.1f}%** en filtrado armónico), con Payback de **{pb_b_txt}** "
            f"y mayor VAN (**{m_pref}{esc_b['VAN']:,.0f}**). El escenario pasivo solo reduce el TDD a **{esc_c['TDD Residual (%)']:.1f}%** (no cumple ≤ {lim_tdd:.1f}%)."
        )
    else:
        recomendacion = (
            f"El **Escenario A (AHF {amp_full} A)** y el **Híbrido ({amp_hib} A)** presentan inversiones similares; "
            f"se recomienda priorizar el paquete con menor Payback y mejor margen normativo."
        )

    df_escenarios = pd.DataFrame([
        {
            "Escenario": e["Escenario"],
            "Configuración Técnica": e["Configuración Técnica"],
            "AHF (A)": e["AHF (A)"],
            f"CAPEX ({moneda})": e["CAPEX Total"],
            f"OPEX/año ({moneda})": e["OPEX Anual"],
            f"Ahorro Neto/año ({moneda})": e["Ahorro Neto Anual"],
            "Payback (meses)": e["Payback (meses)"] if e["Payback (meses)"] is not None else "N/A",
            f"VAN ({moneda})": e["VAN"],
            "TIR (%)": f"{e['TIR (%)']:.1f}%" if e["TIR (%)"] is not None else "N/A",
            "TDD Residual (%)": e["TDD Residual (%)"],
            "IEEE 519-2022": e["Cumple IEEE 519"],
        }
        for e in escenarios
    ])

    return {
        "moneda": moneda,
        "escenarios": escenarios,
        "esc_a": esc_a,
        "esc_b": esc_b,
        "esc_c": esc_c,
        "df_escenarios": df_escenarios,
        "ahorro_capex_hibrido": ahorro_capex_hib,
        "ahorro_capex_hibrido_pct": ahorro_capex_hib_pct,
        "ahorro_arm_hibrido_pct": ahorro_arm_hib_pct,
        "recomendacion_texto": recomendacion,
    }


# ==============================================================================
# SIMULACIÓN POST-MEJORAS ("ANTES VS. DESPUÉS") Y VERIFICACIÓN POST-IMPLEMENTACIÓN
# ==============================================================================

def sugerir_config_mejoras_desde_auditoria(res_pq: dict) -> dict:
    """
    Traduce automáticamente los hallazgos del motor de diagnóstico en una configuración
    inicial recomendada de mejoras para el simulador Post-Mejoras.
    """
    rg = res_pq["res_global"]
    rgen = res_pq["res_gen"]
    mc = res_pq.get("mapa_calor") or {}
    lim_tdd = float(res_pq.get("limites_ieee", {}).get("tdd", 8.0))

    tdd_cur = float(rg.get("tdd_p95", rg["thd_i_p95"]))
    lim_v_warn = float((res_pq.get("limites_tension_ieee") or {}).get("thd_v_warn", 5.0))
    res_cap_crit = int((res_pq.get("analisis_resonancia") or {}).get("n_criticos", 0)) > 0

    hay_arm_altos = (tdd_cur >= lim_tdd) or (rg["thd_i_p95"] >= max(10.0, lim_tdd)) or (rg["thd_v_p95"] >= 4.0) or res_cap_crit
    necesita_fp = (rg["cos_phi_prom"] < 0.92 or rg["fp_prom"] < 0.90) and res_pq.get("kvar_comercial", 0) > 0
    kvar_sug = int(max(50 if hay_arm_altos else 25, res_pq.get("kvar_comercial", 0))) if necesita_fp else 0

    amp_apf_full = int(res_pq.get("amp_apf_sugerido", 0))
    amp_apf_hib = int(res_pq.get("amp_apf_hibrido_sugerido", amp_apf_full))
    necesita_reactancias = (tdd_cur > lim_tdd * 0.90) or (rg["thd_v_p95"] > lim_v_warn)
    amp_apf_sug = amp_apf_hib if (necesita_reactancias and amp_apf_hib > 0) else amp_apf_full
    necesita_apf = amp_apf_sug > 0 and (tdd_cur > lim_tdd or rg["thd_v_p95"] > lim_v_warn)

    ratio_neutro = (rg["i_n_p95"] / max(rg["i_prom"], 1.0)) * 100.0
    necesita_balanceo = (rg["deseq_i_p95"] > 6.0) or (rg["deseq_v_p95"] > 1.5) or (ratio_neutro > 30.0)
    necesita_zigzag = ratio_neutro > 55.0

    necesita_fantasma = float(mc.get("pct_no_prod", 0.0)) >= 25.0
    necesita_avr_gen = (rgen.get("muestras", 0) > 0) and (
        rgen.get("freq_desv_max", 0.0) > 0.45 or rgen.get("thd_v_p95", 0.0) > 5.5
    )

    return {
        "aplicar_banco": bool(necesita_fp),
        "kvar_banco": kvar_sug if kvar_sug > 0 else max(50, int(res_pq.get("kvar_comercial", 50) or 50)),
        "es_detuned": True if hay_arm_altos else False,
        "aplicar_apf": bool(necesita_apf),
        "amp_apf": amp_apf_sug if amp_apf_sug > 0 else 75,
        "aplicar_reactancias_vfd": bool(necesita_reactancias),
        "aplicar_balanceo": bool(necesita_balanceo),
        "pct_mejora_balanceo": 70 if necesita_balanceo else 50,
        "aplicar_zigzag_neutro": bool(necesita_zigzag),
        "aplicar_recorte_pico": True,
        "pct_recorte_pico": 8,
        "aplicar_red_fantasma": bool(necesita_fantasma),
        "pct_red_fantasma": 25 if necesita_fantasma else 15,
        "aplicar_avr_gen": bool(necesita_avr_gen),
        "aplicar_ups_ridethrough": (res_pq["res_red"]["sags"] + res_pq["res_red"]["cortes"]) > 0,
    }


def _contar_en_rango_cumplimiento(df_cumpl: pd.DataFrame) -> tuple[int, int, int]:
    n_ok = int(df_cumpl["Estado"].str.contains("En rango").sum())
    n_prec = int(df_cumpl["Estado"].str.contains("Precaución").sum())
    n_fuera = int(df_cumpl["Estado"].str.contains("Fuera").sum())
    return n_ok, n_prec, n_fuera


def simular_escenario_post_mejoras(
    df: pd.DataFrame,
    res_pq: dict,
    config_mejoras: dict,
    v_nom: float = 480.0,
    freq_nom: float = 60.0,
    isc_il_cat: str = "20 - 50 (Industria estándar)",
    potencia_contratada_kw: float = 300.0,
    fp_objetivo: float = 0.95,
    tarifa_kwh: float = 9.15,
    moneda: str = "RD$",
    trafo_kva: float = 0.0,
    trafo_ucc_pct: float = 5.5,
    banco_kvar_eval: float = 0.0,
    num_escalones_banco: int = 4,
) -> dict:
    """
    Simula físicamente el comportamiento esperado del sistema eléctrico durante los mismos 7 días
    tras implementar el paquete de mejoras seleccionado, y ejecuta el mismo motor normativo
    (IEEE 519, NEMA MG-1, EN 50160, Factor K, PQI) para comparar Antes vs. Simulado Esperado.
    """
    d = df.copy().reset_index(drop=True)
    n = len(d)
    rg_ant = res_pq["res_global"]

    aplicar_banco = bool(config_mejoras.get("aplicar_banco", False))
    kvar_banco = max(0.0, float(config_mejoras.get("kvar_banco", 0.0)))
    es_detuned = bool(config_mejoras.get("es_detuned", True))

    aplicar_apf = bool(config_mejoras.get("aplicar_apf", False))
    amp_apf = max(0.0, float(config_mejoras.get("amp_apf", 0.0)))
    aplicar_reactancias = bool(config_mejoras.get("aplicar_reactancias_vfd", False))

    aplicar_balanceo = bool(config_mejoras.get("aplicar_balanceo", False))
    pct_bal = float(np.clip(config_mejoras.get("pct_mejora_balanceo", 70.0), 0.0, 90.0)) / 100.0
    aplicar_zigzag = bool(config_mejoras.get("aplicar_zigzag_neutro", False))

    aplicar_recorte_pico = bool(config_mejoras.get("aplicar_recorte_pico", False))
    pct_rec_pico = float(np.clip(config_mejoras.get("pct_recorte_pico", 8.0), 0.0, 25.0)) / 100.0
    aplicar_red_fant = bool(config_mejoras.get("aplicar_red_fantasma", False))
    pct_red_fant = float(np.clip(config_mejoras.get("pct_red_fantasma", 20.0), 0.0, 50.0)) / 100.0

    aplicar_avr_gen = bool(config_mejoras.get("aplicar_avr_gen", False))
    aplicar_ups_rt = bool(config_mejoras.get("aplicar_ups_ridethrough", False))

    mejoras_activas = []
    advertencias_sim = []
    supuestos_modelo = [
        "La simulación aplica atenuaciones típicas de ingeniería sobre el mismo perfil de carga de 7 días medido.",
        "La distorsión de tensión de fondo de la red distribuidora se mantiene en un piso realista (~1.2%–1.5% THD_V) no controlable desde el cliente.",
        "El balanceo local de cargas reduce principalmente el desbalance de corriente y la caída de tensión interna, no el desequilibrio proveniente de media tensión.",
    ]

    # 1. Gestión de Demanda (Recorte de picos + Reducción de carga fantasma)
    factor_p = pd.Series(1.0, index=d.index, dtype=float)
    if aplicar_red_fant and pct_red_fant > 0:
        dow = d["timestamp"].dt.weekday
        hr = d["timestamp"].dt.hour
        es_prod = ((dow < 5) & (hr >= 7) & (hr < 18)) | ((dow == 5) & (hr >= 8) & (hr < 13))
        factor_p = np.where(~es_prod, 1.0 - pct_red_fant, 1.0)
        factor_p = pd.Series(factor_p, index=d.index, dtype=float)
        mejoras_activas.append(f"Reducción de carga fantasma fuera de turno (−{pct_red_fant*100:.0f}%)")

    p_sim = d["p_kw"] * factor_p
    if aplicar_recorte_pico and pct_rec_pico > 0:
        p_max_orig = float(p_sim.max())
        p_techo = p_max_orig * (1.0 - pct_rec_pico)
        if potencia_contratada_kw > 0:
            p_techo = min(p_techo, potencia_contratada_kw * 0.96)
        p_sim = np.where(p_sim > p_techo, p_techo + (p_sim - p_techo) * 0.12, p_sim)
        p_sim = pd.Series(p_sim, index=d.index, dtype=float)
        mejoras_activas.append(f"Escalonamiento de cargas / recorte de picos (−{pct_rec_pico*100:.0f}%)")

    ratio_p = np.where(d["p_kw"] > 0.5, p_sim / d["p_kw"], 1.0)
    d["p_kw"] = p_sim.clip(lower=0.0)
    q_base = d["q_kvar"] * ratio_p

    # 2. Compensación de Potencia Reactiva (Banco Automático por Pasos)
    if aplicar_banco and kvar_banco > 0:
        tag_det = "Detuned p=7% (antiresonancia)" if es_detuned else "Estándar (SIN reactores de rechazo)"
        mejoras_activas.append(f"Banco Automático de Capacitores {kvar_banco:.0f} kVAR — {tag_det}")
        # Banco automático regula hacia fp_objetivo evitando sobrecompensar a capacitivo
        tan_obj = math.tan(math.acos(float(np.clip(fp_objetivo, 0.85, 0.985))))
        q_target = d["p_kw"] * tan_obj
        q_comp_req = np.maximum(0.0, q_base - q_target)
        q_inyectado = np.minimum(kvar_banco, q_comp_req)
        d["q_kvar"] = np.maximum(0.0, q_base - q_inyectado)

        # Advertencia crítica si elige banco estándar con armónicos altos y sin APF
        if (not es_detuned) and (not aplicar_apf) and (rg_ant["thd_i_p95"] >= 10.0 or rg_ant["thd_v_p95"] >= 4.0):
            advertencias_sim.append(
                "⚠️ RIESGO DE RESONANCIA ARMÓNICA: seleccionaste un banco de capacitores ESTÁNDAR sin reactores de rechazo (p=7%) "
                "ni Filtro Activo APF en una planta con armónicos elevados. En la simulación se amplifican H5/H7 (+22%) para reflejar el riesgo real."
            )
    else:
        d["q_kvar"] = q_base

    # 3. Mitigación de Armónicos (Reactancias VFD, APF, Detuned, Zigzag)
    i_prom_orig = d["i_prom"].clip(lower=1.0)
    thd_i_orig = d["thd_i"].clip(lower=0.0)
    i_fund_est = i_prom_orig / np.sqrt(1.0 + (thd_i_orig / 100.0) ** 2)
    i_arm_total = i_fund_est * (thd_i_orig / 100.0)

    # Factores multiplicativos residuales por orden armónico (1.0 = sin cambio)
    fac_hi = {h: pd.Series(1.0, index=d.index, dtype=float) for h in ORDENES_ARMONICOS_CLAVE}

    if aplicar_reactancias:
        mejoras_activas.append("Reactancias de línea AC (3–5%) en VFDs principales")
        for h in (5, 7, 11, 13, 17, 19, 23, 25):
            if h in fac_hi:
                fac_hi[h] = fac_hi[h] * (0.62 if h in (5, 7) else 0.68)

    if aplicar_banco and kvar_banco > 0:
        if es_detuned:
            # Reactor p=7% aporta ligera absorción pasiva en H5/H7 sin riesgo de resonancia
            for h in (5, 7):
                if h in fac_hi:
                    fac_hi[h] = fac_hi[h] * 0.90
        elif (not aplicar_apf) and (rg_ant["thd_i_p95"] >= 10.0 or rg_ant["thd_v_p95"] >= 4.0):
            # Amplificación por resonancia paralela cerca de H5/H7
            for h in (5, 7):
                if h in fac_hi:
                    fac_hi[h] = fac_hi[h] * 1.22

    if aplicar_zigzag:
        mejoras_activas.append("Filtro de Secuencia Cero (Zigzag) en neutro")
        for h in (3, 9, 15, 21):
            if h in fac_hi:
                fac_hi[h] = fac_hi[h] * 0.35

    if aplicar_apf and amp_apf > 0:
        mejoras_activas.append(f"Filtro Activo de Armónicos (APF) de {amp_apf:.0f} A en Main")
        # Eficiencia acotada a la capacidad nominal en amperios del APF (máx ~86% en H5-H25)
        # Primero estimar corriente armónica tras reactancias/zigzag
        thd_pre_apf = np.sqrt(sum((d[f"hi_{h}"] * fac_hi[h]) ** 2 for h in ORDENES_ARMONICOS_CLAVE))
        i_h_pre = (i_fund_est * (thd_pre_apf / 100.0)).clip(lower=0.1)
        eta_apf = np.minimum(0.86, (amp_apf / i_h_pre) * 0.88).clip(0.0, 0.86)
        for h in ORDENES_ARMONICOS_CLAVE:
            # APF 3 hilos actúa más fuerte en 5,7,11,13... y moderadamente en triplen si es 4 hilos
            peso_h = 0.85 if (h % 3 == 0) else 1.0
            fac_hi[h] = fac_hi[h] * (1.0 - eta_apf * peso_h)

    # Aplicar factores a cada armónico de corriente y recalcular THD_I
    for h in ORDENES_ARMONICOS_CLAVE:
        d[f"hi_{h}"] = (d[f"hi_{h}"] * fac_hi[h]).clip(lower=0.0).round(2)

    thd_i_sim = np.sqrt(sum(d[f"hi_{h}"] ** 2 for h in ORDENES_ARMONICOS_CLAVE))
    # Respetar casos donde había THD_I sin armónicos detallados
    ratio_thdi = np.where(thd_i_orig > 0.1, thd_i_sim / thd_i_orig, 1.0).clip(0.08, 1.35)
    d["thd_i"] = thd_i_sim.round(2)

    # Armónicos de tensión y THD_V: reducir componente inducida por corriente manteniendo piso de fondo de red
    es_gen_mask = d["fuente"] == "Generador"
    piso_v_factor = np.where(es_gen_mask, 0.22, 0.32)  # en red existe distorsión previa de la distribuidora
    for h in ORDENES_ARMONICOS_CLAVE:
        hv_ant = d[f"hv_{h}"]
        reduccion_h = fac_hi[h].clip(0.12, 1.28)
        hv_new = hv_ant * (piso_v_factor + (1.0 - piso_v_factor) * reduccion_h)
        d[f"hv_{h}"] = hv_new.clip(lower=0.0).round(2)

    thd_v_calc = np.sqrt(sum(d[f"hv_{h}"] ** 2 for h in ORDENES_ARMONICOS_CLAVE))
    # Mantener piso mínimo realista (1.2% red / 1.6% generador) si el original ya superaba ese piso
    piso_thdv = np.where(es_gen_mask, 1.6, 1.2)
    d["thd_v"] = np.where(d["thd_v"] > piso_thdv, np.maximum(piso_thdv, thd_v_calc), thd_v_calc).round(2)

    # 4. Recalcular cos(phi), Potencia de Distorsión D, Aparente S y FP real
    s_fund = np.sqrt(d["p_kw"] ** 2 + d["q_kvar"] ** 2).clip(lower=0.1)
    d["cos_phi"] = (d["p_kw"] / s_fund).clip(0.10, 0.999).round(3)
    # Relación IEEE 1459: S_total = S_fund * sqrt(1 + (THD_I/100)^2)
    d["s_kva"] = (s_fund * np.sqrt(1.0 + (d["thd_i"] / 100.0) ** 2)).round(2)
    d["fp"] = (d["p_kw"] / d["s_kva"].clip(lower=0.1)).clip(0.10, 0.998).round(3)

    # 5. Calibración AVR / Gobernador del Generador y protección de Voltaje
    if aplicar_avr_gen and es_gen_mask.any():
        mejoras_activas.append("Calibración de gobernador electrónico (droop) y AVR del generador")
        d.loc[es_gen_mask, "freq_hz"] = (
            freq_nom + (d.loc[es_gen_mask, "freq_hz"] - freq_nom) * 0.30
        ).round(2)
        for vc in ("v_l1_l2", "v_l2_l3", "v_l3_l1"):
            d.loc[es_gen_mask, vc] = (
                v_nom + (d.loc[es_gen_mask, vc] - v_nom) * 0.45
            ).round(1)

    # 6. Balanceo de Fases y reducción de corrientes por mejora de FP/Armónicos
    v_prom_sim = d[["v_l1_l2", "v_l2_l3", "v_l3_l1"]].mean(axis=1).clip(lower=10.0)
    i_prom_new = (d["s_kva"] * 1000.0) / (math.sqrt(3.0) * v_prom_sim)
    escala_i = np.where(d["i_prom"] > 0.5, i_prom_new / d["i_prom"], 1.0)

    for ic in ("i_l1", "i_l2", "i_l3"):
        d[ic] = (d[ic] * escala_i).clip(lower=0.0)

    if aplicar_balanceo and pct_bal > 0:
        mejoras_activas.append(f"Balanceo de cargas monofásicas entre fases (mejora del {pct_bal*100:.0f}%)")
        ip_cur = d[["i_l1", "i_l2", "i_l3"]].mean(axis=1)
        for ic in ("i_l1", "i_l2", "i_l3"):
            d[ic] = (ip_cur + (d[ic] - ip_cur) * (1.0 - pct_bal)).round(2)
        # Aliviar parcialmente el componente local del desequilibrio de tensión (~45% sobre fondo de red)
        vp_cur = d[["v_l1_l2", "v_l2_l3", "v_l3_l1"]].mean(axis=1)
        alivio_v = 1.0 - (0.45 * pct_bal)
        for vc in ("v_l1_l2", "v_l2_l3", "v_l3_l1"):
            d[vc] = (vp_cur + (d[vc] - vp_cur) * alivio_v).round(1)
    else:
        for ic in ("i_l1", "i_l2", "i_l3"):
            d[ic] = d[ic].round(2)

    # Corriente de neutro actualizada (componente de desbalance + componente triplen H3/H9)
    desb_a_orig = (df[["i_l1", "i_l2", "i_l3"]].max(axis=1) - df[["i_l1", "i_l2", "i_l3"]].min(axis=1)).clip(lower=0.1)
    desb_a_sim = (d[["i_l1", "i_l2", "i_l3"]].max(axis=1) - d[["i_l1", "i_l2", "i_l3"]].min(axis=1))
    ratio_desb_n = (desb_a_sim / desb_a_orig).clip(0.15, 1.1)
    triplen_orig = np.sqrt(df["hi_3"] ** 2 + df["hi_9"] ** 2).clip(lower=0.1)
    triplen_sim = np.sqrt(d["hi_3"] ** 2 + d["hi_9"] ** 2)
    ratio_trip_n = (triplen_sim / triplen_orig).clip(0.15, 1.1)
    d["i_n"] = (df["i_n"] * (0.45 * ratio_desb_n + 0.55 * ratio_trip_n) * np.minimum(1.0, escala_i)).clip(lower=0.0).round(1)

    if aplicar_ups_rt:
        mejoras_activas.append("UPS online en control/PLCs y ride-through en VFDs críticos")
        supuestos_modelo.append(
            "La protección con UPS y ride-through evita paradas por huecos (sags) en equipos sensibles, "
            "aunque los eventos de la distribuidora seguirán registrándose en la acometida (no se borran del log de red)."
        )

    # Recalcular columnas derivadas igual que detectar_y_normalizar_dataframe()
    d["v_prom"] = d[["v_l1_l2", "v_l2_l3", "v_l3_l1"]].mean(axis=1)
    d["i_prom"] = d[["i_l1", "i_l2", "i_l3"]].mean(axis=1)
    v_max_dev = pd.concat([
        (d["v_l1_l2"] - d["v_prom"]).abs(),
        (d["v_l2_l3"] - d["v_prom"]).abs(),
        (d["v_l3_l1"] - d["v_prom"]).abs(),
    ], axis=1).max(axis=1)
    d["deseq_v_pct"] = np.where(d["v_prom"] > 10.0, (v_max_dev / d["v_prom"]) * 100.0, 0.0)

    i_max_dev = pd.concat([
        (d["i_l1"] - d["i_prom"]).abs(),
        (d["i_l2"] - d["i_prom"]).abs(),
        (d["i_l3"] - d["i_prom"]).abs(),
    ], axis=1).max(axis=1)
    d["deseq_i_pct"] = np.where(d["i_prom"] > 1.0, (i_max_dev / d["i_prom"]) * 100.0, 0.0)

    denom_rms2 = 1.0 + (d["thd_i"] / 100.0) ** 2
    num_k = pd.Series(1.0, index=d.index)
    for h in ORDENES_ARMONICOS_CLAVE:
        num_k = num_k + ((d[f"hi_{h}"] / 100.0) ** 2) * (h ** 2)
    d["factor_k"] = (num_k / denom_rms2).round(2)

    res_sim = ejecutar_auditoria_calidad_energia(
        d,
        v_nom=v_nom,
        freq_nom=freq_nom,
        isc_il_cat=isc_il_cat,
        potencia_contratada_kw=potencia_contratada_kw,
        fp_objetivo=fp_objetivo,
        tarifa_kwh=tarifa_kwh,
        moneda=moneda,
        trafo_kva=trafo_kva,
        trafo_ucc_pct=trafo_ucc_pct,
        banco_kvar_eval=kvar_banco if (aplicar_banco and kvar_banco > 0) else banco_kvar_eval,
        num_escalones_banco=num_escalones_banco,
        i_l_ref=float(res_pq.get("i_l_demanda", 0.0)),
        banco_es_detuned=bool(aplicar_banco and es_detuned),
    )

    # Reconstruir ondas en el MISMO instante de pico armónico original para comparar Antes vs. Después
    idx_ref = int(min(res_pq["idx_pico_thd"], len(d) - 1))
    ondas_antes = reconstruir_formas_de_onda(df.loc[idx_ref], v_nom=v_nom, freq_nom=freq_nom)
    ondas_sim = reconstruir_formas_de_onda(d.loc[idx_ref], v_nom=v_nom, freq_nom=freq_nom)

    rg_s = res_sim["res_global"]
    mc_a = res_pq.get("mapa_calor") or {}
    mc_s = res_sim.get("mapa_calor") or {}
    ok_a, prec_a, fuera_a = _contar_en_rango_cumplimiento(res_pq["df_cumplimiento"])
    ok_s, prec_s, fuera_s = _contar_en_rango_cumplimiento(res_sim["df_cumplimiento"])
    tot_c = len(res_pq["df_cumplimiento"])

    def _delta_str(v_ant, v_des, unidad="", dec=1, mayor_es_mejor=False):
        diff = v_des - v_ant
        signo = "+" if diff > 0 else ""
        if abs(diff) < (0.005 if dec >= 2 else 0.05):
            return "Sin cambio"
        flecha = "▲" if diff > 0 else "▼"
        return f"{flecha} {signo}{diff:.{dec}f}{unidad}"

    filas_comp = [
        ("Índice de Calidad Global (PQI)", f"{res_pq['pqi']:.1f}%", f"{res_sim['pqi']:.1f}%", _delta_str(res_pq["pqi"], res_sim["pqi"], " pts", 1, True), "≥ 80% Óptimo", "🟢 Cumple" if res_sim["pqi"] >= 80 else ("🟡 Mejora" if res_sim["pqi"] > res_pq["pqi"] else "🔴 Pendiente")),
        ("Parámetros en Norma", f"{ok_a}/{tot_c}", f"{ok_s}/{tot_c}", _delta_str(ok_a, ok_s, " ítems", 0, True), f"{tot_c}/{tot_c} en norma", "🟢 Cumple" if fuera_s == 0 else ("🟡 Mejora" if ok_s > ok_a else "🔴 Revisar")),
        ("Factor de Potencia Real (FP)", f"{rg_ant['fp_prom']:.3f}", f"{rg_s['fp_prom']:.3f}", _delta_str(rg_ant["fp_prom"], rg_s["fp_prom"], "", 3, True), f"≥ {fp_objetivo:.2f}", "🟢 Cumple" if rg_s["fp_prom"] >= 0.92 else ("🟡 Mejora" if rg_s["fp_prom"] > rg_ant["fp_prom"] else "🔴 Bajo")),
        ("cos(φ) Desplazamiento", f"{rg_ant['cos_phi_prom']:.3f}", f"{rg_s['cos_phi_prom']:.3f}", _delta_str(rg_ant["cos_phi_prom"], rg_s["cos_phi_prom"], "", 3, True), f"≥ {fp_objetivo:.2f}", "🟢 Cumple" if rg_s["cos_phi_prom"] >= fp_objetivo - 0.01 else "🟡 Mejora"),
        ("TDD Corriente P95 (% IL)", f"{rg_ant.get('tdd_p95', rg_ant['thd_i_p95']):.2f}%", f"{rg_s.get('tdd_p95', rg_s['thd_i_p95']):.2f}%", _delta_str(rg_ant.get("tdd_p95", rg_ant["thd_i_p95"]), rg_s.get("tdd_p95", rg_s["thd_i_p95"]), "%", 2), f"≤ {res_pq['limites_ieee']['tdd']:.1f}% (IEEE 519)", "🟢 Cumple" if rg_s.get("tdd_p95", rg_s["thd_i_p95"]) <= res_pq["limites_ieee"]["tdd"] else "🟡 Mejora"),
        ("THD Corriente P95 (% I₁)", f"{rg_ant['thd_i_p95']:.2f}%", f"{rg_s['thd_i_p95']:.2f}%", _delta_str(rg_ant["thd_i_p95"], rg_s["thd_i_p95"], "%", 2), "Referencia onda", "🟢 Cumple" if rg_s["thd_i_p95"] <= res_pq["limites_ieee"]["tdd"] * 1.2 else "🟡 Mejora"),
        ("THD Tensión P95 (%)", f"{rg_ant['thd_v_p95']:.2f}%", f"{rg_s['thd_v_p95']:.2f}%", _delta_str(rg_ant["thd_v_p95"], rg_s["thd_v_p95"], "%", 2), f"≤ {res_pq['limites_tension_ieee']['thd_v_lim']:.1f}% (Al. ≤{res_pq['limites_tension_ieee']['thd_v_warn']:.0f}%)", "🟢 Cumple" if rg_s["thd_v_p95"] <= res_pq["limites_tension_ieee"]["thd_v_warn"] else ("🟡 Precaución" if rg_s["thd_v_p95"] <= res_pq["limites_tension_ieee"]["thd_v_lim"] else "🔴 Alto")),
        ("Factor K Transformador (P95)", f"{rg_ant['factor_k_p95']:.2f}", f"{rg_s['factor_k_p95']:.2f}", _delta_str(rg_ant["factor_k_p95"], rg_s["factor_k_p95"], "", 2), "≤ 1.5 (Trafo K-1)", "🟢 Cumple" if rg_s["factor_k_p95"] <= 1.5 else ("🟡 Precaución" if rg_s["factor_k_p95"] <= 2.5 else "🔴 Alto")),
        ("Desequilibrio Tensión P95 (%)", f"{rg_ant['deseq_v_p95']:.2f}%", f"{rg_s['deseq_v_p95']:.2f}%", _delta_str(rg_ant["deseq_v_p95"], rg_s["deseq_v_p95"], "%", 2), "≤ 2.0% (NEMA)", "🟢 Cumple" if rg_s["deseq_v_p95"] <= 2.0 else "🔴 Alto"),
        ("Desbalance Corriente P95 (%)", f"{rg_ant['deseq_i_p95']:.1f}%", f"{rg_s['deseq_i_p95']:.1f}%", _delta_str(rg_ant["deseq_i_p95"], rg_s["deseq_i_p95"], "%", 1), "≤ 10.0%", "🟢 Cumple" if rg_s["deseq_i_p95"] <= 10.0 else "🟡 Alto"),
        ("Corriente Neutro P95 (A)", f"{rg_ant['i_n_p95']:.1f} A", f"{rg_s['i_n_p95']:.1f} A", _delta_str(rg_ant["i_n_p95"], rg_s["i_n_p95"], " A", 1), "≤ 30% I_fase", "🟢 Cumple" if (rg_s["i_n_p95"] / max(rg_s["i_prom"], 1.0)) * 100.0 <= 30.0 else "🟡 Vigilar"),
        ("Demanda Máxima (kW)", f"{rg_ant['p_max']:.1f} kW", f"{rg_s['p_max']:.1f} kW", _delta_str(rg_ant["p_max"], rg_s["p_max"], " kW", 1), f"≤ {potencia_contratada_kw:.0f} kW", "🟢 Cumple" if (potencia_contratada_kw <= 0 or rg_s["p_max"] <= potencia_contratada_kw) else "🔴 Excede"),
        ("Potencia Aparente Máx (kVA)", f"{rg_ant['s_max']:.1f} kVA", f"{rg_s['s_max']:.1f} kVA", _delta_str(rg_ant["s_max"], rg_s["s_max"], " kVA", 1), "Capacidad trafo/gen", "🟢 Liberada" if rg_s["s_max"] < rg_ant["s_max"] - 2 else "⚪ Similar"),
        ("Energía 7 Días (kWh)", f"{rg_ant['kwh']:,.0f}", f"{rg_s['kwh']:,.0f}", _delta_str(rg_ant["kwh"], rg_s["kwh"], " kWh", 0), "Eficiencia operativa", "🟢 Ahorro" if rg_s["kwh"] < rg_ant["kwh"] - 10 else "⚪ Igual"),
        ("Carga Fantasma (% No Prod.)", f"{mc_a.get('pct_no_prod', 0.0):.1f}%", f"{mc_s.get('pct_no_prod', 0.0):.1f}%", _delta_str(mc_a.get("pct_no_prod", 0.0), mc_s.get("pct_no_prod", 0.0), "%", 1), "< 25% óptimo", "🟢 Cumple" if mc_s.get("pct_no_prod", 0.0) < 25.0 else "🟡 Vigilar"),
    ]
    df_comparativa = pd.DataFrame(
        filas_comp,
        columns=["Parámetro", "Actual (Antes)", "Simulado (Después)", "Variación Esperada", "Meta / Norma", "Estado Esperado"]
    )

    return {
        "df_sim": d,
        "res_sim": res_sim,
        "config_mejoras": dict(config_mejoras),
        "mejoras_activas": mejoras_activas,
        "advertencias_sim": advertencias_sim,
        "supuestos_modelo": supuestos_modelo,
        "ondas_antes": ondas_antes,
        "ondas_sim": ondas_sim,
        "df_comparativa": df_comparativa,
        "kva_liberados_sim": round(max(0.0, rg_ant["s_max"] - rg_s["s_max"]), 1),
        "kw_recortados_sim": round(max(0.0, rg_ant["p_max"] - rg_s["p_max"]), 1),
        "kwh_ahorrados_7d": round(max(0.0, rg_ant["kwh"] - rg_s["kwh"]), 1),
        "delta_pqi": round(res_sim["pqi"] - res_pq["pqi"], 1),
        "cumplimiento_antes": (ok_a, prec_a, fuera_a, tot_c),
        "cumplimiento_sim": (ok_s, prec_s, fuera_s, tot_c),
    }


def verificar_cumplimiento_post_implementacion(
    res_antes: dict,
    sim_res: dict,
    df_post_norm: pd.DataFrame,
    v_nom: float = 480.0,
    freq_nom: float = 60.0,
    isc_il_cat: str = "20 - 50 (Industria estándar)",
    potencia_contratada_kw: float = 300.0,
    fp_objetivo: float = 0.95,
    tarifa_kwh: float = 9.15,
    moneda: str = "RD$",
    trafo_kva: float = 0.0,
    trafo_ucc_pct: float = 5.5,
    banco_kvar_eval: float = 0.0,
    num_escalones_banco: int = 4,
) -> dict:
    """
    Compara la medición REAL posterior a las mejoras (7 días nuevos con Fluke/Circutor)
    contra la Línea Base (Antes) y el Escenario Propuesto (Simulado) para certificar
    si se cumplió lo prometido a la empresa.
    """
    res_post = ejecutar_auditoria_calidad_energia(
        df_post_norm,
        v_nom=v_nom,
        freq_nom=freq_nom,
        isc_il_cat=isc_il_cat,
        potencia_contratada_kw=potencia_contratada_kw,
        fp_objetivo=fp_objetivo,
        tarifa_kwh=tarifa_kwh,
        moneda=moneda,
        trafo_kva=trafo_kva,
        trafo_ucc_pct=trafo_ucc_pct,
        banco_kvar_eval=banco_kvar_eval,
        num_escalones_banco=num_escalones_banco,
    )

    ra = res_antes["res_global"]
    rs = sim_res["res_sim"]["res_global"]
    rp = res_post["res_global"]

    specs = [
        ("Índice de Calidad (PQI %)", res_antes["pqi"], sim_res["res_sim"]["pqi"], res_post["pqi"], True, 3.0, "%", 1),
        ("Factor de Potencia Real (FP)", ra["fp_prom"], rs["fp_prom"], rp["fp_prom"], True, 0.015, "", 3),
        ("cos(φ) Desplazamiento", ra["cos_phi_prom"], rs["cos_phi_prom"], rp["cos_phi_prom"], True, 0.015, "", 3),
        ("THD Corriente P95 (%)", ra["thd_i_p95"], rs["thd_i_p95"], rp["thd_i_p95"], False, 1.5, "%", 2),
        ("THD Tensión P95 (%)", ra["thd_v_p95"], rs["thd_v_p95"], rp["thd_v_p95"], False, 0.5, "%", 2),
        ("Factor K Transformador (P95)", ra["factor_k_p95"], rs["factor_k_p95"], rp["factor_k_p95"], False, 0.20, "", 2),
        ("Desequilibrio Tensión P95 (%)", ra["deseq_v_p95"], rs["deseq_v_p95"], rp["deseq_v_p95"], False, 0.25, "%", 2),
        ("Desbalance Corriente P95 (%)", ra["deseq_i_p95"], rs["deseq_i_p95"], rp["deseq_i_p95"], False, 1.5, "%", 1),
        ("Corriente Neutro P95 (A)", ra["i_n_p95"], rs["i_n_p95"], rp["i_n_p95"], False, 5.0, " A", 1),
        ("Demanda Máxima (kW)", ra["p_max"], rs["p_max"], rp["p_max"], False, max(5.0, ra["p_max"] * 0.03), " kW", 1),
        ("Potencia Aparente Máx (kVA)", ra["s_max"], rs["s_max"], rp["s_max"], False, max(6.0, ra["s_max"] * 0.03), " kVA", 1),
    ]

    rows_verif = []
    puntaje_cumpl = []
    n_cumple = 0
    n_parcial = 0
    n_incumple = 0

    for nombre, v_ant, v_sim, v_real, mayor_mejor, tol, unit, dec in specs:
        if mayor_mejor:
            cumple = v_real >= (v_sim - tol)
            mejoro = v_real > (v_ant + tol * 0.35)
            cambio_prop = v_sim - v_ant
            cambio_real = v_real - v_ant
        else:
            cumple = v_real <= (v_sim + tol)
            mejoro = v_real < (v_ant - tol * 0.35)
            cambio_prop = v_ant - v_sim
            cambio_real = v_ant - v_real

        if cumple:
            veredicto = "✅ Cumple lo propuesto"
            n_cumple += 1
            puntaje_cumpl.append(100.0)
        elif mejoro:
            frac = float(np.clip(cambio_real / max(cambio_prop, 1e-6), 0.25, 0.90)) if cambio_prop > 0 else 0.5
            veredicto = "🟡 Mejora parcial"
            n_parcial += 1
            puntaje_cumpl.append(frac * 100.0)
        else:
            veredicto = "🔴 No cumple meta"
            n_incumple += 1
            puntaje_cumpl.append(0.0)

        rows_verif.append({
            "Parámetro": nombre,
            "Antes (Línea Base)": f"{v_ant:.{dec}f}{unit}",
            "Propuesto (Simulado)": f"{v_sim:.{dec}f}{unit}",
            "Medido Real (Post)": f"{v_real:.{dec}f}{unit}",
            "Brecha vs. Propuesto": f"{(v_real - v_sim):+.{dec}f}{unit}",
            "Veredicto": veredicto,
        })

    pct_cumplimiento = round(float(np.mean(puntaje_cumpl)), 1) if puntaje_cumpl else 0.0
    if pct_cumplimiento >= 85.0:
        dictamen_verif = "✅ COMPROMISO TÉCNICO CUMPLIDO — Resultados reales validan la ingeniería propuesta"
    elif pct_cumplimiento >= 65.0:
        dictamen_verif = "🟡 CUMPLIMIENTO PARCIAL — Mejora sustancial, requiere ajuste fino en parámetros marcados"
    else:
        dictamen_verif = "🔴 DESVIACIÓN SIGNIFICATIVA — Revisar comisionamiento de equipos instalados o cambios de carga"

    return {
        "res_post": res_post,
        "df_verificacion": pd.DataFrame(rows_verif),
        "pct_cumplimiento": pct_cumplimiento,
        "n_cumple": n_cumple,
        "n_parcial": n_parcial,
        "n_incumple": n_incumple,
        "dictamen_verif": dictamen_verif,
    }
