import io
import json
import pandas as pd

NOMBRES_COLUMNAS_ES = {
    "fecha": "Fecha y Hora",
    "equipo_tag": "TAG Equipo",
    "health_index": "Índice de Salud (%)",
    "estado": "Estado Operativo",
    "causa_raiz": "Causa Raíz Diagnosticada",
    "accion_recomendada": "Dictamen Recomendado",
    "vida_restante_anios": "Vida Útil Remanente (Años)",
    "v_l1": "Tensión L1-L2 / L1 (V)",
    "v_l2": "Tensión L2-L3 (V)",
    "v_l3": "Tensión L3-L1 (V)",
    "i_l1": "Corriente L1 (A)",
    "i_l2": "Corriente L2 (A)",
    "i_l3": "Corriente L3 (A)",
    "fp": "Factor de Potencia",
    "temp_amb": "Temp. Ambiente (°C)",
    "temp_equipo": "Temp. Equipo (°C)",
    "temp_borne_max": "Temp. Máx. Borne (°C)",
    "delta_t_fases": "ΔT Máx. Fases (°C)",
    "vibracion_rms": "Vibración RMS (mm/s)",
    "thd_i": "THD Corriente (%)",
    "ir_1min_mohm": "Megger R_1min (MΩ)",
    "ir_10min_mohm": "Megger R_10min (MΩ)",
    "dar_ratio": "Relación DAR",
    "capacitancia_nom": "Capacitancia Nom. (µF)",
    "capacitancia_medida": "Capacitancia Med. (µF)",
    "presion_medida": "Presión Medida (bar)",
    "caudal_medido": "Caudal Medido (m³/h)",
    "v_bus_dc": "Tensión Bus DC (V)",
    "rizado_dc_pct": "Rizado Bus DC (%)",
}

def _extraer_texto_json(cadena_json: str, clave: str) -> str:
    if not cadena_json:
        return ""
    try:
        data = json.loads(cadena_json)
        items = data.get(clave, [])
        if isinstance(items, list):
            return " | ".join(items)
        return str(items)
    except Exception:
        return ""

def preparar_dataframe_exportacion(df_hist: pd.DataFrame) -> pd.DataFrame:
    df = df_hist.copy()

    if "detalles_json" in df.columns:
        df["Hallazgos Técnicos"] = df["detalles_json"].apply(lambda x: _extraer_texto_json(x, "hallazgos"))
        df["Acciones Sugeridas"] = df["detalles_json"].apply(lambda x: _extraer_texto_json(x, "acciones_puntuales"))

    orden_preferido = [
        "fecha", "equipo_tag", "health_index", "estado", "causa_raiz",
        "accion_recomendada", "vida_restante_anios",
        "v_l1", "v_l2", "v_l3", "i_l1", "i_l2", "i_l3",
        "fp", "temp_amb", "temp_equipo", "temp_borne_max", "delta_t_fases",
        "vibracion_rms", "thd_i", "ir_1min_mohm", "ir_10min_mohm", "dar_ratio",
        "presion_medida", "caudal_medido", "v_bus_dc", "rizado_dc_pct",
        "capacitancia_nom", "capacitancia_medida"
    ]
    cols_existentes = [c for c in orden_preferido if c in df.columns]
    df_limpio = df[cols_existentes].rename(columns=NOMBRES_COLUMNAS_ES)

    if "Hallazgos Técnicos" in df.columns:
        df_limpio["Hallazgos Técnicos"] = df["Hallazgos Técnicos"]
    if "Acciones Sugeridas" in df.columns:
        df_limpio["Acciones Sugeridas"] = df["Acciones Sugeridas"]

    return df_limpio

def generar_csv_excel_compatible(df_hist: pd.DataFrame) -> bytes:
    df_limpio = preparar_dataframe_exportacion(df_hist)
    return df_limpio.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")

def generar_excel_formateado(equipo: dict, df_hist: pd.DataFrame, df_repuestos: pd.DataFrame = None) -> bytes:
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    df_limpio = preparar_dataframe_exportacion(df_hist)
    output = io.BytesIO()

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_limpio.to_excel(writer, sheet_name="Historial_Inspecciones", index=False)

        ficha_df = pd.DataFrame([
            {"Parámetro de Placa": "TAG / Código", "Valor": equipo.get("tag", "")},
            {"Parámetro de Placa": "Descripción / Ubicación", "Valor": equipo.get("nombre", "")},
            {"Parámetro de Placa": "Tipo de Equipo", "Valor": equipo.get("tipo", "")},
            {"Parámetro de Placa": "Criticidad Operacional", "Valor": equipo.get("criticidad", "B - Esencial")},
            {"Parámetro de Placa": "Potencia Nominal", "Valor": f"{equipo.get('potencia_nom', '')} {equipo.get('unidad_potencia', '')}"},
            {"Parámetro de Placa": "Tensión Nominal (V)", "Valor": equipo.get("tension_nom", "")},
            {"Parámetro de Placa": "Corriente Nominal (A)", "Valor": equipo.get("corriente_nom", "")},
            {"Parámetro de Placa": "Frecuencia (Hz)", "Valor": equipo.get("frecuencia", "")},
            {"Parámetro de Placa": "Clase Térmica / Aislamiento", "Valor": equipo.get("clase_aislamiento", "")},
            {"Parámetro de Placa": "Clase de Eficiencia", "Valor": equipo.get("eficiencia_clase", "")},
            {"Parámetro de Placa": "Horas de Operación Anual", "Valor": equipo.get("horas_anuales", "")},
            {"Parámetro de Placa": "Costo Reposición Estimado", "Valor": equipo.get("costo_reposicion", "")},
        ])
        ficha_df.to_excel(writer, sheet_name="Ficha_Tecnica_Activo", index=False)

        if df_repuestos is not None and not df_repuestos.empty:
            rep_export = df_repuestos.drop(columns=["id", "equipo_tag"], errors="ignore").rename(columns={
                "nombre_repuesto": "Repuesto Crítico",
                "codigo_fabricante": "Código / Referencia",
                "stock_actual": "Stock Actual",
                "stock_minimo": "Stock Mínimo",
                "lead_time_dias": "Tiempo Entrega (Días)",
                "costo_unitario": "Costo Unitario"
            })
            rep_export.to_excel(writer, sheet_name="Repuestos_Criticos", index=False)

        wb = writer.book
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True, size=10)
        borde_fino = Border(
            left=Side(style="thin", color="D9D9D9"),
            right=Side(style="thin", color="D9D9D9"),
            top=Side(style="thin", color="D9D9D9"),
            bottom=Side(style="thin", color="D9D9D9"),
        )

        for nombre_hoja in wb.sheetnames:
            ws = wb[nombre_hoja]
            ws.freeze_panes = "A2"
            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

            for col_idx, col in enumerate(ws.columns, start=1):
                col_letter = get_column_letter(col_idx)
                max_len = 0
                for cell in col:
                    cell.border = borde_fino
                    if cell.row > 1:
                        cell.alignment = Alignment(vertical="center", wrap_text=True)
                    val_str = str(cell.value or "")
                    max_len = max(max_len, len(val_str))
                ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 48)

    return output.getvalue()

# ==============================================================================
# EXPORTACIÓN DE AUDITORÍA DE CALIDAD DE ENERGÍA (EXCEL MULTI-HOJA + PDF VECTORIAL CON GRÁFICAS)
# ==============================================================================

def generar_excel_calidad_energia(
    meta_estudio: dict,
    res_pq: dict,
    df_mediciones: pd.DataFrame,
    fin_res: dict | None = None,
    sim_res: dict | None = None,
    verif_res: dict | None = None,
) -> bytes:
    """Genera un informe completo en Excel (.xlsx) del Estudio de Calidad de Energía de 7 Días."""
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    output = io.BytesIO()
    rg = res_pq["res_global"]
    rr = res_pq["res_red"]
    rgen = res_pq["res_gen"]

    df_resumen = pd.DataFrame([
        {"Indicador": "Cliente / Industria", "Global (7 días)": meta_estudio.get("cliente", ""), "Distribuidora (Red)": "", "Generador (ATS)": ""},
        {"Indicador": "Punto de Medición", "Global (7 días)": meta_estudio.get("punto_medicion", ""), "Distribuidora (Red)": "", "Generador (ATS)": ""},
        {"Indicador": "Analizador Utilizado", "Global (7 días)": meta_estudio.get("analizador", ""), "Distribuidora (Red)": f"N/S: {meta_estudio.get('serie_analizador', 'N/D')}", "Generador (ATS)": f"Calibración: {meta_estudio.get('fecha_calibracion', 'N/D')}"},
        {"Indicador": "Ingeniero Auditor", "Global (7 días)": meta_estudio.get("ingeniero_auditor", ""), "Distribuidora (Red)": f"Reg./Col.: {meta_estudio.get('registro_auditor', '')}", "Generador (ATS)": ""},
        {"Indicador": "Índice de Calidad (PQI)", "Global (7 días)": f"{res_pq['pqi']}% — {res_pq['estado_global']}", "Distribuidora (Red)": "", "Generador (ATS)": ""},
        {"Indicador": "Horas Analizadas", "Global (7 días)": rg["horas"], "Distribuidora (Red)": rr["horas"], "Generador (ATS)": rgen["horas"]},
        {"Indicador": "Energía Activa (kWh)", "Global (7 días)": rg["kwh"], "Distribuidora (Red)": rr["kwh"], "Generador (ATS)": rgen["kwh"]},
        {"Indicador": "Demanda Máxima (kW)", "Global (7 días)": rg["p_max"], "Distribuidora (Red)": rr["p_max"], "Generador (ATS)": rgen["p_max"]},
        {"Indicador": "Potencia Aparente Máx (kVA)", "Global (7 días)": rg["s_max"], "Distribuidora (Red)": rr["s_max"], "Generador (ATS)": rgen["s_max"]},
        {"Indicador": "Voltaje Promedio (V)", "Global (7 días)": rg["v_prom"], "Distribuidora (Red)": rr["v_prom"], "Generador (ATS)": rgen["v_prom"]},
        {"Indicador": "Voltaje Mín / Máx (V)", "Global (7 días)": f"{rg['v_min']} / {rg['v_max']}", "Distribuidora (Red)": f"{rr['v_min']} / {rr['v_max']}", "Generador (ATS)": f"{rgen['v_min']} / {rgen['v_max']}"},
        {"Indicador": "Desequilibrio Voltaje P95 (%)", "Global (7 días)": rg["deseq_v_p95"], "Distribuidora (Red)": rr["deseq_v_p95"], "Generador (ATS)": rgen["deseq_v_p95"]},
        {"Indicador": "Desbalance Corriente P95 (%)", "Global (7 días)": rg["deseq_i_p95"], "Distribuidora (Red)": rr["deseq_i_p95"], "Generador (ATS)": rgen["deseq_i_p95"]},
        {"Indicador": "Corriente Neutro P95 / Máx (A)", "Global (7 días)": f"{rg['i_n_p95']} / {rg['i_n_max']}", "Distribuidora (Red)": f"{rr['i_n_p95']} / {rr['i_n_max']}", "Generador (ATS)": f"{rgen['i_n_p95']} / {rgen['i_n_max']}"},
        {"Indicador": "cos(φ) Promedio / FP Real", "Global (7 días)": f"{rg['cos_phi_prom']} / {rg['fp_prom']}", "Distribuidora (Red)": f"{rr['cos_phi_prom']} / {rr['fp_prom']}", "Generador (ATS)": f"{rgen['cos_phi_prom']} / {rgen['fp_prom']}"},
        {"Indicador": "THD Voltaje P95 / Máx (%)", "Global (7 días)": f"{rg['thd_v_p95']} / {rg['thd_v_max']}", "Distribuidora (Red)": f"{rr['thd_v_p95']} / {rr['thd_v_max']}", "Generador (ATS)": f"{rgen['thd_v_p95']} / {rgen['thd_v_max']}"},
        {"Indicador": "THD Corriente P95 / Máx (% I₁)", "Global (7 días)": f"{rg['thd_i_p95']} / {rg['thd_i_max']}", "Distribuidora (Red)": f"{rr['thd_i_p95']} / {rr['thd_i_max']}", "Generador (ATS)": f"{rgen['thd_i_p95']} / {rgen['thd_i_max']}"},
        {"Indicador": "TDD Corriente P95 (% I_L — IEEE 519)", "Global (7 días)": f"{rg.get('tdd_p95', 0):.2f}% (I_L={res_pq.get('i_l_demanda', 0):.0f} A)", "Distribuidora (Red)": f"{rr.get('tdd_p95', 0):.2f}%", "Generador (ATS)": f"{rgen.get('tdd_p95', 0):.2f}% (Lím ≤ 5.0%)" if rgen["muestras"] else "—"},
        {"Indicador": "Resonancia Paralela Capacitores (h_r)", "Global (7 días)": (res_pq.get("analisis_resonancia") or {}).get("estado_global", "N/D"), "Distribuidora (Red)": f"S_cc={(res_pq.get('analisis_resonancia') or {}).get('scc_kva', 0):,.0f} kVA", "Generador (ATS)": f"I_sc/I_L≈{(res_pq.get('analisis_resonancia') or {}).get('isc_il_calc', 0):.1f}"},
        {"Indicador": "Asimetría Armónicos Pares (H2, H4, H6)", "Global (7 días)": (res_pq.get("analisis_pares") or {}).get("estado_badge", "N/D"), "Distribuidora (Red)": f"H2={(res_pq.get('analisis_pares') or {}).get('h2_i_p95', 0):.2f}% | H4={(res_pq.get('analisis_pares') or {}).get('h4_i_p95', 0):.2f}%", "Generador (ATS)": f"Lím IEEE ≤ {(res_pq.get('analisis_pares') or {}).get('lim_ieee_pares', 3.5):.1f}% IL"},
        {"Indicador": "Factor K P95 (Transformador)", "Global (7 días)": rg["factor_k_p95"], "Distribuidora (Red)": rr["factor_k_p95"], "Generador (ATS)": rgen["factor_k_p95"]},
        {"Indicador": "Frecuencia Mín / Máx (Hz)", "Global (7 días)": f"{rg['freq_min']} / {rg['freq_max']}", "Distribuidora (Red)": f"{rr['freq_min']} / {rr['freq_max']}", "Generador (ATS)": f"{rgen['freq_min']} / {rgen['freq_max']}"},
        {"Indicador": "Perturbaciones (Sags / Swells / Cortes)", "Global (7 días)": f"{rg['sags']} / {rg['swells']} / {rg['cortes']}", "Distribuidora (Red)": f"{rr['sags']} / {rr['swells']} / {rr['cortes']}", "Generador (ATS)": f"{rgen['sags']} / {rgen['swells']} / {rgen['cortes']}"},
        {"Indicador": "Compensación Reactiva Sugerida (kVAR)", "Global (7 días)": f"{res_pq['kvar_comercial']} kVAR (FP obj. {res_pq['fp_objetivo']})", "Distribuidora (Red)": "", "Generador (ATS)": ""},
    ])

    df_diag = pd.DataFrame([
        {
            "Severidad": d["severidad"],
            "Área de Análisis": d["categoria"],
            "Hallazgo Medido": d["hallazgo"],
            "Explicación e Impacto en Planta": d["explicacion"],
            "Solución Técnica Recomendada": d["solucion"],
        }
        for d in res_pq["diagnosticos"]
    ])

    df_esp_exp = res_pq["df_espectro"].drop(columns=["h_num", "Es_Par"], errors="ignore")
    df_ev_exp = res_pq["df_eventos"].copy()
    if not df_ev_exp.empty and "Fecha/Hora" in df_ev_exp.columns:
        df_ev_exp["Fecha/Hora"] = df_ev_exp["Fecha/Hora"].astype(str)

    df_datos_exp = df_mediciones.copy()
    if "timestamp" in df_datos_exp.columns:
        df_datos_exp["timestamp"] = df_datos_exp["timestamp"].astype(str)

    df_cumpl_exp = res_pq.get("df_cumplimiento")
    mc = res_pq.get("mapa_calor") or {}
    piv_kw = mc.get("piv_kw")

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_resumen.to_excel(writer, sheet_name="Resumen_Red_vs_Gen", index=False)
        if df_cumpl_exp is not None and not df_cumpl_exp.empty:
            df_cumpl_exp.to_excel(writer, sheet_name="Cumplimiento_y_Limites", index=False)
        df_diag.to_excel(writer, sheet_name="Diagnostico_y_Soluciones", index=False)
        df_esp_exp.to_excel(writer, sheet_name="Espectro_Armonicos_IEEE519", index=False)
        ares = res_pq.get("analisis_resonancia") or {}
        apar = res_pq.get("analisis_pares") or {}
        if ares and isinstance(ares.get("df_escalones"), pd.DataFrame):
            df_res_hdr = pd.DataFrame([
                {"Parámetro de Resonancia / Asimetría": "Transformador de Referencia (kVA)", "Valor": f"{ares['trafo_kva_usado']:.0f} kVA ({'Estimado' if ares.get('trafo_estimado') else 'Ingresado'}) | u_cc={ares['trafo_ucc_pct']:.1f}%"},
                {"Parámetro de Resonancia / Asimetría": "Potencia / Corriente de Cortocircuito (S_cc / I_sc)", "Valor": f"S_cc={ares['scc_kva']:,.0f} kVA (f_red=0.90) | I_sc={ares['isc_a']:,.0f} A"},
                {"Parámetro de Resonancia / Asimetría": "Relación I_sc / I_L Calculada y Categoría Sugerida", "Valor": f"{ares['isc_il_calc']:.1f} → {ares['isc_il_sugerida']}"},
                {"Parámetro de Resonancia / Asimetría": "Banco Evaluado / Estado Global", "Valor": f"{ares['banco_kvar_usado']:.0f} kVAR ({ares['num_escalones']} pasos) — {ares['estado_global']}"},
                {"Parámetro de Resonancia / Asimetría": "Reactor Desintonizado Recomendado", "Valor": f"Detuned p={ares['p_detuned_sug']:.0f}% (h_r={ares['h_detuned_sug']:.2f} / {ares['f_detuned_sug']:.0f} Hz)"},
                {"Parámetro de Resonancia / Asimetría": "Diagnóstico Armónicos Pares (H2, H4, H6)", "Valor": f"{apar.get('estado_badge', 'N/D')} — {apar.get('hallazgo', '')}"},
            ])
            df_res_hdr.to_excel(writer, sheet_name="Resonancia_y_Pares", index=False, startrow=0)
            ares["df_escalones"].drop(columns=["paso_num"], errors="ignore").to_excel(
                writer, sheet_name="Resonancia_y_Pares", index=False, startrow=len(df_res_hdr) + 3
            )
        if not df_ev_exp.empty:
            df_ev_exp.to_excel(writer, sheet_name="Eventos_ITIC_ATS", index=False)
        if piv_kw is not None and not piv_kw.empty:
            piv_exp = piv_kw.copy()
            piv_exp.columns = [f"{int(h):02d}:00" for h in piv_exp.columns]
            piv_exp.index.name = "Día"
            piv_exp.reset_index().to_excel(writer, sheet_name="Mapa_Calor_7x24_kW", index=False)
        if fin_res is not None:
            m_raw = fin_res.get("moneda", "RD$")
            m = f"{m_raw} " if len(str(m_raw)) > 1 else m_raw
            df_fin_kpi = pd.DataFrame([
                {"Indicador Financiero / Ambiental": "Factura Eléctrica Anual Actual Est.", "Valor": f"{m}{fin_res['factura_anual_actual']:,.0f} / año"},
                {"Indicador Financiero / Ambiental": "Inversión Total Propuesta (CAPEX)", "Valor": f"{m}{fin_res['capex_total']:,.0f}"},
                {"Indicador Financiero / Ambiental": "Ahorro Bruto Anual Estimado", "Valor": f"{m}{fin_res['ahorro_bruto_yr']:,.0f} / año"},
                {"Indicador Financiero / Ambiental": "OPEX Mantenimiento Anual", "Valor": f"{m}{fin_res['opex_anual']:,.0f} / año"},
                {"Indicador Financiero / Ambiental": "Ahorro Neto Anual", "Valor": f"{m}{fin_res['ahorro_neto_yr']:,.0f} / año"},
                {"Indicador Financiero / Ambiental": "Periodo de Recuperación (Payback)", "Valor": f"{fin_res['payback_meses']:.1f} meses ({fin_res['payback_anios']:.2f} años)" if fin_res.get("payback_meses") else "N/A"},
                {"Indicador Financiero / Ambiental": f"VAN (NPV @ {fin_res['wacc_pct']}% en {fin_res['horizonte']} años)", "Valor": f"{m}{fin_res['van']:,.0f}"},
                {"Indicador Financiero / Ambiental": "TIR (IRR)", "Valor": f"{fin_res['tir_pct']:.1f}%" if fin_res.get("tir_pct") is not None else "N/A"},
                {"Indicador Financiero / Ambiental": f"ROI Acumulado ({fin_res['horizonte']} años)", "Valor": f"{fin_res['roi_pct']:.1f}%"},
                {"Indicador Financiero / Ambiental": "Huella de Carbono Actual", "Valor": f"{fin_res['t_co2_actual_yr']:.2f} t CO2e/año"},
                {"Indicador Financiero / Ambiental": "Reducción Estimada de CO2", "Valor": f"{fin_res['t_co2_ahorro_yr']:.2f} t CO2e/año"},
            ])
            df_fin_kpi.to_excel(writer, sheet_name="Analisis_Financiero_ROI", index=False, startrow=0)
            fin_res["df_flujo"].drop(columns=["anio_num"], errors="ignore").to_excel(
                writer, sheet_name="Analisis_Financiero_ROI", index=False, startrow=len(df_fin_kpi) + 3
            )
            comp_hib_ex = fin_res.get("comparativa_hibrida")
            if comp_hib_ex and isinstance(comp_hib_ex.get("df_escenarios"), pd.DataFrame):
                start_hib = len(df_fin_kpi) + len(fin_res["df_flujo"]) + 6
                comp_hib_ex["df_escenarios"].to_excel(
                    writer, sheet_name="Analisis_Financiero_ROI", index=False, startrow=start_hib
                )
        if sim_res is not None:
            sim_res["df_comparativa"].to_excel(writer, sheet_name="Simulacion_Post_Mejoras", index=False, startrow=0)
            df_mej_act = pd.DataFrame([
                {"Mejoras Incluidas en la Simulación": m_txt}
                for m_txt in (sim_res.get("mejoras_activas") or ["Sin mejoras activas seleccionadas"])
            ])
            df_mej_act.to_excel(
                writer,
                sheet_name="Simulacion_Post_Mejoras",
                index=False,
                startrow=len(sim_res["df_comparativa"]) + 3,
            )
        if verif_res is not None:
            df_v_hdr = pd.DataFrame([
                {"Resumen Verificación Post-Implementación": "Cumplimiento del Compromiso Técnico (%)", "Valor": f"{verif_res['pct_cumplimiento']:.1f}%"},
                {"Resumen Verificación Post-Implementación": "Dictamen de Verificación", "Valor": verif_res["dictamen_verif"]},
                {"Resumen Verificación Post-Implementación": "KPIs Cumplidos / Parciales / No Cumplidos", "Valor": f"{verif_res['n_cumple']} / {verif_res['n_parcial']} / {verif_res['n_incumple']}"},
            ])
            df_v_hdr.to_excel(writer, sheet_name="Verificacion_Post_Real", index=False, startrow=0)
            verif_res["df_verificacion"].to_excel(
                writer, sheet_name="Verificacion_Post_Real", index=False, startrow=len(df_v_hdr) + 3
            )
        df_datos_exp.head(5000).to_excel(writer, sheet_name="Datos_Medidos", index=False)

        wb = writer.book
        header_fill = PatternFill(start_color="0B2239", end_color="0B2239", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True, size=10)
        borde = Border(
            left=Side(style="thin", color="D9D9D9"), right=Side(style="thin", color="D9D9D9"),
            top=Side(style="thin", color="D9D9D9"), bottom=Side(style="thin", color="D9D9D9"),
        )
        for ws_name in wb.sheetnames:
            ws = wb[ws_name]
            ws.freeze_panes = "A2"
            ws.row_dimensions[1].height = 24
            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            for col_idx, col in enumerate(ws.columns, start=1):
                max_len = 0
                for cell in col:
                    cell.border = borde
                    if cell.row > 1:
                        cell.alignment = Alignment(vertical="center", wrap_text=True)
                    max_len = max(max_len, len(str(cell.value or "")))
                ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 3, 12), 48)

    return output.getvalue()


def _preparar_logo_jpeg(logo_bytes: bytes | None) -> tuple[bytes, int, int] | None:
    """Convierte un logo subido (PNG/JPG/WEBP) a JPEG RGB compacto para incrustar en PDF sin dependencias extra."""
    if not logo_bytes:
        return None
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(logo_bytes))
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            im_rgba = im.convert("RGBA")
            bg.paste(im_rgba, mask=im_rgba.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        im.thumbnail((420, 180))
        out = io.BytesIO()
        im.save(out, format="JPEG", quality=88)
        return out.getvalue(), im.width, im.height
    except Exception:
        return None


class _PQReportPDF:
    """
    Generador PDF 1.4 vectorial corporativo sin dependencias externas.
    Soporta gráficas vectoriales de precisión infinita (Oscilografía, Espectro Armónico,
    Curva ITIC/CBEMA, Mapa de Calor 7x24, Flujo de Caja) e incrustación nativa de logos JPEG.
    """

    def __init__(self, width=595.28, height=841.89):
        self.W = float(width)
        self.H = float(height)
        self.pages = []
        self._cur = []
        self.images = []  # lista de dicts {name, data, w_px, h_px}
        self.new_page()

    def new_page(self):
        self._cur = []
        self.pages.append(self._cur)

    def register_jpeg(self, jpeg_bytes: bytes, w_px: int, h_px: int) -> str:
        img_name = f"Im{len(self.images) + 1}"
        self.images.append({"name": img_name, "data": jpeg_bytes, "w_px": int(w_px), "h_px": int(h_px)})
        return img_name

    def draw_image(self, img_name: str, x: float, y_top: float, w_pt: float, h_pt: float):
        y_pdf = self._y(y_top + h_pt)
        self._cur.append(f"q {w_pt:.2f} 0 0 {h_pt:.2f} {x:.2f} {y_pdf:.2f} cm /{img_name} Do Q")

    @staticmethod
    def _clean(text):
        s = str(text or "")
        repl = {
            "\u2014": "-", "\u2013": "-", "\u2022": "-", "\u2192": "->",
            "\u2264": "<=", "\u2265": ">=", "\u0394": "Delta", "\u03c6": "phi",
            "\u2248": "~", "\u2081": "1", "\u2082": "2", "\u20ac": "EUR ",
        }
        for k, v in repl.items():
            s = s.replace(k, v)
        s_clean = s.encode("cp1252", errors="ignore").decode("cp1252")
        return s_clean.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    @staticmethod
    def _rgb(hex_color):
        hc = str(hex_color or "#0f172a").lstrip("#")
        if len(hc) != 6:
            return (0.06, 0.09, 0.16)
        return (int(hc[0:2], 16) / 255.0, int(hc[2:4], 16) / 255.0, int(hc[4:6], 16) / 255.0)

    def _y(self, y_top):
        return self.H - float(y_top)

    def rect(self, x, y_top, w, h, fill=None, stroke=None, lw=0.7):
        cmds = []
        if fill:
            r, g, b = self._rgb(fill)
            cmds.append(f"{r:.3f} {g:.3f} {b:.3f} rg")
        if stroke:
            r, g, b = self._rgb(stroke)
            cmds.append(f"{r:.3f} {g:.3f} {b:.3f} RG {lw:.2f} w")
        y_pdf = self._y(y_top + h)
        op = "B" if (fill and stroke) else ("f" if fill else "S")
        cmds.append(f"{x:.2f} {y_pdf:.2f} {w:.2f} {h:.2f} re {op}")
        self._cur.append(" ".join(cmds))

    def line(self, x1, y1_top, x2, y2_top, color="#94a3b8", lw=0.8, dash=None):
        r, g, b = self._rgb(color)
        dash_cmd = f"[{dash}] 0 d " if dash else "[] 0 d "
        self._cur.append(
            f"q {r:.3f} {g:.3f} {b:.3f} RG {lw:.2f} w {dash_cmd}"
            f"{x1:.2f} {self._y(y1_top):.2f} m {x2:.2f} {self._y(y2_top):.2f} l S Q"
        )

    def polyline(self, pts: list[tuple[float, float]], color="#0284c7", lw=1.4, dash=None):
        if len(pts) < 2:
            return
        r, g, b = self._rgb(color)
        dash_cmd = f"[{dash}] 0 d " if dash else "[] 0 d "
        seg = [f"{pts[0][0]:.2f} {self._y(pts[0][1]):.2f} m"]
        for px, py in pts[1:]:
            seg.append(f"{px:.2f} {self._y(py):.2f} l")
        self._cur.append(f"q {r:.3f} {g:.3f} {b:.3f} RG {lw:.2f} w {dash_cmd}" + " ".join(seg) + " S Q")

    def polygon(self, pts: list[tuple[float, float]], fill=None, stroke=None, lw=0.7):
        if len(pts) < 3:
            return
        cmds = ["q"]
        if fill:
            r, g, b = self._rgb(fill)
            cmds.append(f"{r:.3f} {g:.3f} {b:.3f} rg")
        if stroke:
            r, g, b = self._rgb(stroke)
            cmds.append(f"{r:.3f} {g:.3f} {b:.3f} RG {lw:.2f} w")
        cmds.append(f"{pts[0][0]:.2f} {self._y(pts[0][1]):.2f} m")
        for px, py in pts[1:]:
            cmds.append(f"{px:.2f} {self._y(py):.2f} l")
        op = "b" if (fill and stroke) else ("f" if fill else "s")
        cmds.append(f"h {op} Q")
        self._cur.append(" ".join(cmds))

    def diamond(self, cx: float, cy_top: float, r: float = 4.0, fill="#ef4444", stroke="#0b2239"):
        pts = [(cx, cy_top - r), (cx + r, cy_top), (cx, cy_top + r), (cx - r, cy_top)]
        self.polygon(pts, fill=fill, stroke=stroke, lw=0.8)

    def text(self, x, y_top, txt, size=9.5, bold=False, color="#0f172a", max_chars=None):
        s = str(txt or "")
        if max_chars and len(s) > max_chars:
            s = s[: max_chars - 2] + ".."
        safe = self._clean(s)
        font = "F2" if bold else "F1"
        r, g, b = self._rgb(color)
        self._cur.append(
            f"BT /{font} {size:.1f} Tf {r:.3f} {g:.3f} {b:.3f} rg 1 0 0 1 {x:.2f} {self._y(y_top):.2f} Tm ({safe}) Tj ET"
        )

    def text_wrapped(self, x, y_top, txt, max_chars=92, size=8.6, line_h=11.8, bold=False, color="#334155"):
        words = str(txt or "").split()
        lines, cur = [], ""
        for w in words:
            if len(cur) + len(w) + (1 if cur else 0) <= max_chars:
                cur = (cur + " " + w).strip()
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        y = y_top
        for ln in (lines or ["-"]):
            self.text(x, y, ln, size=size, bold=bold, color=color)
            y += line_h
        return y

    def draw_header(self, title, subtitle, badge_right="", logo_info=None):
        self.rect(0, 0, self.W, 74, fill="#0b2239")
        self.rect(0, 74, self.W, 4, fill="#0284c7")
        x_txt = 36
        if logo_info is not None:
            img_name, w_px, h_px = logo_info
            max_h, max_w = 46.0, 96.0
            scale = min(max_w / max(w_px, 1), max_h / max(h_px, 1))
            dw, dh = w_px * scale, h_px * scale
            self.rect(32, 12, dw + 8, dh + 8, fill="#ffffff")
            self.draw_image(img_name, 36, 16, dw, dh)
            x_txt = 36 + dw + 16
        self.text(x_txt, 30, title, size=13.5, bold=True, color="#ffffff", max_chars=52)
        self.text(x_txt, 50, subtitle, size=8.6, bold=False, color="#cbd5e1", max_chars=74)
        if badge_right:
            self.rect(self.W - 142, 22, 108, 26, fill="#0284c7")
            self.text(self.W - 134, 38, badge_right, size=8.8, bold=True, color="#ffffff", max_chars=20)

    def draw_footer(self):
        tot = len(self.pages)
        for idx, p_cmds in enumerate(self.pages, start=1):
            r, g, b = self._rgb("#64748b")
            p_cmds.append(f"0.800 0.835 0.882 RG 0.6 w 36 36 m {self.W - 36:.2f} 36 l S")
            p_cmds.append(
                f"BT /F1 7.8 Tf {r:.3f} {g:.3f} {b:.3f} rg 1 0 0 1 36 22 Tm ({self._clean('Energy & Control - Auditoria de Calidad de Energia (IEEE 519 / NEMA MG-1 / EN 50160 / ITIC)')}) Tj ET"
            )
            p_cmds.append(
                f"BT /F1 7.8 Tf {r:.3f} {g:.3f} {b:.3f} rg 1 0 0 1 {self.W - 90:.2f} 22 Tm (Pag. {idx} / {tot}) Tj ET"
            )

    def to_bytes(self):
        objs = []
        n_imgs = len(self.images)
        first_img_id = 5
        first_page_id = first_img_id + n_imgs
        page_ids = [first_page_id + i * 2 for i in range(len(self.pages))]

        objs.append((1, b"<< /Type /Catalog /Pages 2 0 R >>"))
        kids = " ".join(f"{pid} 0 R" for pid in page_ids).encode("ascii")
        objs.append((2, b"<< /Type /Pages /Kids [ " + kids + b" ] /Count " + str(len(self.pages)).encode("ascii") + b" >>"))
        objs.append((3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"))
        objs.append((4, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"))

        xobj_entries = []
        for idx_i, im in enumerate(self.images):
            iid = first_img_id + idx_i
            xobj_entries.append(f"/{im['name']} {iid} 0 R")
            img_dict = (
                f"<< /Type /XObject /Subtype /Image /Width {im['w_px']} /Height {im['h_px']} "
                f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(im['data'])} >>\nstream\n"
            ).encode("ascii") + im["data"] + b"\nendstream"
            objs.append((iid, img_dict))

        xobj_str = f" /XObject << {' '.join(xobj_entries)} >>" if xobj_entries else ""

        for idx, cmds in enumerate(self.pages):
            pid = page_ids[idx]
            cid = pid + 1
            stream_data = "\n".join(cmds).encode("cp1252", errors="ignore")
            page_dict = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.W:.2f} {self.H:.2f}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >>{xobj_str} >> /Contents {cid} 0 R >>"
            ).encode("ascii")
            stream_obj = f"<< /Length {len(stream_data)} >>\nstream\n".encode("ascii") + stream_data + b"\nendstream"
            objs.append((pid, page_dict))
            objs.append((cid, stream_obj))

        out = io.BytesIO()
        out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = {0: 0}
        for oid, content in objs:
            offsets[oid] = out.tell()
            out.write(f"{oid} 0 obj\n".encode("ascii") + content + b"\nendobj\n")
        xref_pos = out.tell()
        n_objs = len(objs) + 1
        out.write(f"xref\n0 {n_objs}\n0000000000 65535 f \n".encode("ascii"))
        for oid in range(1, n_objs):
            out.write(f"{offsets[oid]:010d} 00000 n \n".encode("ascii"))
        out.write(f"trailer\n<< /Size {n_objs} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
        return out.getvalue()


def _dibujar_oscilografia_pdf(pdf: _PQReportPDF, x0: float, y0: float, w: float, h: float, ondas: dict):
    """Dibuja la gráfica vectorial de Oscilografía (Corriente y Tensión) dentro del PDF."""
    pdf.rect(x0, y0, w, h, fill="#f8fafc", stroke="#cbd5e1", lw=0.6)
    half_h = (h - 32.0) / 2.0

    def _subwave(sy, sh, y_fund, y_real, col_real, lbl, unit):
        px0, px1 = x0 + 42.0, x0 + w - 12.0
        py0, py1 = sy + 14.0, sy + sh - 8.0
        ymax = max(1.0, float(max(abs(y_fund).max(), abs(y_real).max())) * 1.15)
        pdf.text(px0, sy + 10.0, lbl, size=8.0, bold=True, color="#0b2239")
        # Grid horizontal + eje cero
        ymid = (py0 + py1) / 2.0
        pdf.line(px0, py0, px1, py0, "#e2e8f0", 0.5)
        pdf.line(px0, ymid, px1, ymid, "#94a3b8", 0.7)
        pdf.line(px0, py1, px1, py1, "#e2e8f0", 0.5)
        pdf.text(x0 + 4, py0 + 3, f"+{ymax:.0f}{unit}", size=6.6, color="#64748b")
        pdf.text(x0 + 14, ymid + 2, "0", size=6.6, color="#64748b")
        pdf.text(x0 + 4, py1 + 2, f"-{ymax:.0f}{unit}", size=6.6, color="#64748b")

        n_pts = len(y_fund)
        step = max(1, n_pts // 140)
        pts_f, pts_r = [], []
        for idx in range(0, n_pts, step):
            fx = px0 + (idx / max(n_pts - 1, 1)) * (px1 - px0)
            yf = ymid - (float(y_fund[idx]) / ymax) * (ymid - py0)
            yr = ymid - (float(y_real[idx]) / ymax) * (ymid - py0)
            pts_f.append((fx, yf))
            pts_r.append((fx, yr))
        pdf.polyline(pts_f, color="#94a3b8", lw=1.0, dash="3 2")
        pdf.polyline(pts_r, color=col_real, lw=1.6)

    _subwave(
        y0 + 6.0, half_h, ondas["i_fund"], ondas["i_real"], "#ef4444",
        f"Corriente Distorsionada vs. Ideal (H1)  |  THD_I = {ondas['thd_i']:.1f}%  |  Factor Cresta = {ondas['crest_i']:.2f}", "A"
    )
    _subwave(
        y0 + 16.0 + half_h, half_h, ondas["v_fund"], ondas["v_real"], "#0284c7",
        f"Tension Distorsionada vs. Ideal (H1)  |  THD_V = {ondas['thd_v']:.1f}%  |  Factor Cresta = {ondas['crest_v']:.2f}", "V"
    )
    # Leyenda inferior
    ly = y0 + h - 8.0
    pdf.line(x0 + 42, ly - 3, x0 + 60, ly - 3, "#94a3b8", 1.1, dash="3 2")
    pdf.text(x0 + 64, ly, "Onda Senoidal Ideal (H1)", size=7.2, color="#475569")
    pdf.line(x0 + 185, ly - 3, x0 + 203, ly - 3, "#ef4444", 1.6)
    pdf.text(x0 + 207, ly, "Corriente Real", size=7.2, color="#475569")
    pdf.line(x0 + 290, ly - 3, x0 + 308, ly - 3, "#0284c7", 1.6)
    pdf.text(x0 + 312, ly, "Tension Real", size=7.2, color="#475569")


def _dibujar_espectro_pdf(pdf: _PQReportPDF, x0: float, y0: float, w: float, h: float, df_espectro: pd.DataFrame):
    """Dibuja el espectro armónico vectorial H2-H25 (% I_L — TDD) con barras coloreadas y límite IEEE 519-2022."""
    pdf.rect(x0, y0, w, h, fill="#f8fafc", stroke="#cbd5e1", lw=0.6)
    px0, px1 = x0 + 36.0, x0 + w - 14.0
    py0, py1 = y0 + 22.0, y0 + h - 26.0
    col_val = "I_P95_TDD (%)" if "I_P95_TDD (%)" in df_espectro.columns else "I_P95_Total (%)"
    vals = df_espectro[col_val].tolist()
    lims = df_espectro["Limite_IEEE519_I (%)"].tolist()
    ords = df_espectro["Orden"].tolist()
    ests = df_espectro["Estado_I"].tolist() if "Estado_I" in df_espectro.columns else [""] * len(vals)
    pares = df_espectro["Es_Par"].tolist() if "Es_Par" in df_espectro.columns else [False] * len(vals)
    ymax = max([10.0] + vals + lims) * 1.22

    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        gy = py1 - frac * (py1 - py0)
        pdf.line(px0, gy, px1, gy, "#e2e8f0", 0.5)
        pdf.text(x0 + 5, gy + 2.5, f"{ymax * frac:.0f}%", size=6.8, color="#64748b")

    n_b = len(ords)
    slot = (px1 - px0) / max(n_b, 1)
    bw = slot * 0.58
    lim_pts = []
    for i, (ord_s, v, l, est_s, ep) in enumerate(zip(ords, vals, lims, ests, pares)):
        bx = px0 + i * slot + (slot - bw) / 2.0
        bh = (v / ymax) * (py1 - py0)
        if v > l or "Crítico" in str(est_s):
            col = "#ef4444"
        elif ep and "Asimetría" in str(est_s):
            col = "#9333ea"
        elif v > l * 0.75 or "Alerta" in str(est_s):
            col = "#f59e0b"
        elif ep:
            col = "#6366f1"
        else:
            col = "#0284c7"
        pdf.rect(bx, py1 - bh, bw, bh, fill=col)
        pdf.text(bx, py1 - bh - 3.5, f"{v:.1f}", size=6.1, bold=True, color="#0b2239")
        pdf.text(bx + 1, py1 + 10, ord_s, size=6.8, bold=True, color="#334155")
        ly = py1 - (l / ymax) * (py1 - py0)
        lim_pts.append((px0 + i * slot, ly))
        lim_pts.append((px0 + (i + 1) * slot, ly))

    pdf.polyline(lim_pts, color="#0b2239", lw=1.4, dash="4 2")
    pdf.text(px0, y0 + 13, "Espectro Armonico de Corriente P95 (% IL - TDD, H2-H25) vs. Limite IEEE 519-2022", size=7.8, bold=True, color="#0b2239")


def _dibujar_curva_itic_pdf(pdf: _PQReportPDF, x0: float, y0: float, w: float, h: float, df_eventos: pd.DataFrame):
    """Dibuja la curva vectorial ITIC / CBEMA (escala logarítmica) con los eventos de la planta."""
    import math as _m
    pdf.rect(x0, y0, w, h, fill="#f8fafc", stroke="#cbd5e1", lw=0.6)
    px0, px1 = x0 + 38.0, x0 + w - 14.0
    py0, py1 = y0 + 22.0, y0 + h - 26.0

    def _map_x(t_s: float) -> float:
        lt = max(-3.0, min(3.0, _m.log10(max(0.001, t_s))))
        return px0 + ((lt + 3.0) / 6.0) * (px1 - px0)

    def _map_y(v_pct: float) -> float:
        vv = max(0.0, min(180.0, v_pct))
        return py1 - (vv / 180.0) * (py1 - py0)

    # Zonas sombreadas suaves
    hi_pts = [(_map_x(t), _map_y(v)) for t, v in [(0.001, 180), (0.003, 180), (0.003, 140), (0.5, 120), (10.0, 120), (10.0, 110), (1000.0, 110)]]
    lo_pts = [(_map_x(t), _map_y(v)) for t, v in [(0.001, 0), (0.02, 0), (0.02, 70), (0.5, 70), (0.5, 80), (10.0, 80), (10.0, 90), (1000.0, 90)]]

    pdf.polygon(hi_pts + [(_map_x(1000.0), _map_y(180)), (_map_x(0.001), _map_y(180))], fill="#fee2e2")
    pdf.polygon(lo_pts + [(_map_x(1000.0), _map_y(0)), (_map_x(0.001), _map_y(0))], fill="#fef3c7")
    pdf.polygon(hi_pts + lo_pts[::-1], fill="#dcfce7")

    # Grid log X y lineal Y
    for dec, lbl in [(0.001, "1ms"), (0.01, "10ms"), (0.1, "0.1s"), (1.0, "1s"), (10.0, "10s"), (100.0, "100s"), (1000.0, "1000s")]:
        gx = _map_x(dec)
        pdf.line(gx, py0, gx, py1, "#cbd5e1", 0.45)
        pdf.text(gx - 8, py1 + 10, lbl, size=6.6, color="#475569")
    for vv in (0, 40, 80, 100, 120, 160):
        gy = _map_y(vv)
        pdf.line(px0, gy, px1, gy, "#cbd5e1" if vv != 100 else "#64748b", 0.45 if vv != 100 else 0.7, dash="2 2" if vv == 100 else None)
        pdf.text(x0 + 4, gy + 2.5, f"{vv}%", size=6.6, color="#475569")

    # Envolventes nítidas
    pdf.polyline(hi_pts, color="#dc2626", lw=1.6)
    pdf.polyline(lo_pts, color="#d97706", lw=1.6)

    # Eventos medidos
    if df_eventos is not None and not df_eventos.empty and "Duración (s)" in df_eventos.columns:
        df_v = df_eventos[df_eventos["Tipo"].isin(["Hueco (Sag)", "Sobretensión (Swell)", "Interrupción"])]
        for _, r in df_v.iterrows():
            ex = _map_x(float(r["Duración (s)"]))
            ey = _map_y(float(r["Magnitud (%Vnom)"]))
            z = str(r.get("Zona ITIC", ""))
            col = "#ef4444" if "Prohibida" in z else ("#f59e0b" if "Disparo" in z else "#0284c7")
            pdf.diamond(ex, ey, r=4.2, fill=col, stroke="#0b2239")
            pdf.text(ex + 5.5, ey + 2.5, f"{float(r['Magnitud (%Vnom)']):.0f}%", size=6.6, bold=True, color="#0b2239")

    pdf.text(px0, y0 + 13, "Curva ITIC / CBEMA: Eventos de Tension Medidos vs. Limites de Tolerancia (VFDs / PLCs)", size=8.0, bold=True, color="#0b2239")
    pdf.text(px0 + 8, py0 + 12, "Zona Prohibida (Sobretension)", size=6.8, bold=True, color="#b91c1c")
    pdf.text(px0 + 170, _map_y(104), "Zona Tolerable (Sin Interrupcion)", size=6.8, bold=True, color="#047857")
    pdf.text(px0 + 170, _map_y(32), "Zona Disparo (Subtension ITIC)", size=6.8, bold=True, color="#b45309")


def _dibujar_mapa_calor_pdf(pdf: _PQReportPDF, x0: float, y0: float, w: float, h: float, mapa_calor: dict):
    """Dibuja el Mapa de Calor 7 días × 24 horas (kW) vectorialmente dentro del PDF."""
    piv = mapa_calor.get("piv_kw")
    if piv is None or piv.empty:
        return
    pdf.rect(x0, y0, w, h, fill="#ffffff", stroke="#cbd5e1", lw=0.6)
    pdf.text(x0 + 10, y0 + 13, f"Mapa de Calor 7x24 (Potencia Activa kW)  |  Carga No Productiva: {mapa_calor['pct_no_prod']:.1f}%  |  Base Standby: {mapa_calor['p_base_kw']:.1f} kW", size=7.8, bold=True, color="#0b2239")

    gx0, gy0 = x0 + 34.0, y0 + 22.0
    gw, gh = w - 44.0, h - 38.0
    cw, ch = gw / 24.0, gh / 7.0
    vals = piv.values
    vmax = max(1.0, float(pd.DataFrame(vals).max().max()))
    vmin = max(0.0, float(pd.DataFrame(vals).min().min()))

    def _heat_hex(val: float) -> str:
        t = (val - vmin) / max(vmax - vmin, 1e-6)
        t = max(0.0, min(1.0, t))
        # Gradiente claro crema -> ámbar -> rojo intenso
        if t < 0.5:
            u = t * 2.0
            r = int(254 - u * 4)
            g = int(249 - u * 74)
            b = int(195 - u * 155)
        else:
            u = (t - 0.5) * 2.0
            r = int(250 - u * 30)
            g = int(175 - u * 137)
            b = int(40 - u * 2)
        return f"#{r:02x}{g:02x}{b:02x}"

    for r_i, dia in enumerate(piv.index):
        cy = gy0 + r_i * ch
        pdf.text(x0 + 8, cy + ch * 0.68, str(dia), size=7.0, bold=True, color="#334155")
        for c_i in range(24):
            cx = gx0 + c_i * cw
            v = vals[r_i, c_i]
            if pd.notna(v):
                col_hex = _heat_hex(float(v))
                pdf.rect(cx, cy, cw - 0.8, ch - 0.8, fill=col_hex)
                txt_col = "#ffffff" if (float(v) - vmin) / max(vmax - vmin, 1.0) > 0.65 else "#1e293b"
                pdf.text(cx + 2.0, cy + ch * 0.68, f"{float(v):.0f}", size=5.6, color=txt_col)
    for c_i in range(0, 24, 2):
        pdf.text(gx0 + c_i * cw + 2, gy0 + gh + 10, f"{c_i:02d}h", size=6.4, color="#475569")


def generar_pdf_calidad_energia(
    meta_estudio: dict,
    res_pq: dict,
    df_mediciones: pd.DataFrame | None = None,
    fin_res: dict | None = None,
    sim_res: dict | None = None,
    verif_res: dict | None = None,
) -> bytes:
    """
    Genera un Informe Ejecutivo Profesional en PDF (tipo Fluke / Circutor) con:
      - Logo del cliente (opcional) y trazabilidad metrológica completa (N/S analizador, calibración, auditor).
      - Gráficas vectoriales incrustadas: Oscilografía Fourier, Espectro Armónico IEEE 519, Curva ITIC/CBEMA y Mapa de Calor 7x24.
      - Plan explicativo de soluciones reales, Matriz de Cumplimiento Normativo y Análisis Financiero (CAPEX/Payback/VAN/TIR/CO2).
    """
    from datetime import datetime as _dt
    import pq_analyzer as _pq

    pdf = _PQReportPDF()
    rg = res_pq["res_global"]
    rr = res_pq["res_red"]
    rgen = res_pq["res_gen"]

    # Registrar logo del cliente si se adjuntó
    logo_info = None
    prep_logo = _preparar_logo_jpeg(meta_estudio.get("logo_cliente_bytes"))
    if prep_logo is not None:
        j_bytes, w_px, h_px = prep_logo
        img_name = pdf.register_jpeg(j_bytes, w_px, h_px)
        logo_info = (img_name, w_px, h_px)

    # =========================================================================
    # PÁGINA 1: PORTADA EJECUTIVA + TRAZABILIDAD METROLÓGICA + RED VS GENERADOR
    # =========================================================================
    pdf.draw_header(
        "INFORME DE AUDITORIA DE CALIDAD DE ENERGIA",
        f"Cliente: {meta_estudio.get('cliente', 'Planta')}  |  Punto: {meta_estudio.get('punto_medicion', 'Panel Main ATS')}  |  {_dt.now().strftime('%d/%m/%Y')}",
        badge_right=f"PQI: {res_pq['pqi']:.0f}%",
        logo_info=logo_info,
    )

    y = 90
    # Banda de trazabilidad metrológica
    pdf.rect(36, y, 523, 36, fill="#f1f5f9", stroke="#cbd5e1", lw=0.6)
    pdf.text(44, y + 13, f"Analizador: {meta_estudio.get('analizador', 'N/D')}   |   N/S: {meta_estudio.get('serie_analizador', 'No especificado')}   |   Calibracion Vigente: {meta_estudio.get('fecha_calibracion', 'No especificada')}", size=7.8, bold=True, color="#0b2239", max_chars=104)
    pdf.text(44, y + 27, f"Ingeniero Auditor: {meta_estudio.get('ingeniero_auditor', 'Ing. Del Villar')} ({meta_estudio.get('registro_auditor', 'Energy & Control')})   |   Normas: IEEE 519-2022, NEMA MG-1, EN 50160, ITIC", size=7.6, color="#334155", max_chars=106)
    y += 48

    pdf.text(36, y, f"1. RESUMEN EJECUTIVO — {res_pq['estado_global']}", size=10.5, bold=True, color="#0b2239")
    y += 12

    cards = [
        ("ENERGIA TOTAL (7D)", f"{rg['kwh']:,.0f} kWh", "#0284c7"),
        ("DEMANDA MAXIMA", f"{rg['p_max']:.1f} kW", "#0b2239"),
        ("FP REAL / COS(PHI)", f"{rg['fp_prom']:.2f} / {rg['cos_phi_prom']:.2f}", "#ef4444" if rg["fp_prom"] < 0.88 else "#10b981"),
        ("THD_V / THD_I (P95)", f"{rg['thd_v_p95']:.1f}% / {rg['thd_i_p95']:.1f}%", "#ef4444" if rg["thd_v_p95"] > 5 else "#f59e0b"),
        ("DESEQUIL. V (NEMA)", f"{rg['deseq_v_p95']:.2f}%", "#ef4444" if rg["deseq_v_p95"] > 2 else "#10b981"),
        ("FACTOR K / NEUTRO", f"K={rg['factor_k_p95']:.1f} | {rg['i_n_p95']:.0f} A", "#f59e0b"),
    ]
    cw, ch, gap = 166, 46, 12
    for idx, (lbl, val, acc) in enumerate(cards):
        cx = 36 + (idx % 3) * (cw + gap)
        cy = y + (idx // 3) * (ch + 8)
        pdf.rect(cx, cy, cw, ch, fill="#f8fafc", stroke="#cbd5e1", lw=0.7)
        pdf.rect(cx, cy, cw, 3.5, fill=acc)
        pdf.text(cx + 8, cy + 16, lbl, size=7.4, bold=True, color="#64748b")
        pdf.text(cx + 8, cy + 35, val, size=12.0, bold=True, color="#0f172a")

    y += 2 * (ch + 8) + 14

    pdf.text(36, y, "2. COMPARATIVA DE SUMINISTRO: DISTRIBUIDORA VS. GENERADOR (AGUAS ABAJO ATS)", size=10.2, bold=True, color="#0b2239")
    y += 10
    cols_w = [205, 106, 106, 106]
    hdrs = ["Parametro Electrico", "Global (7d)", "Distribuidora", "Generador (ATS)"]
    pdf.rect(36, y, sum(cols_w), 19, fill="#0b2239")
    cx = 36
    for h_t, w_c in zip(hdrs, cols_w):
        pdf.text(cx + 5, y + 12.5, h_t, size=8.0, bold=True, color="#ffffff")
        cx += w_c
    y += 19

    filas_comp = [
        ("Horas / Energia Activa", f"{rg['horas']:.1f}h / {rg['kwh']:,.0f} kWh", f"{rr['horas']:.1f}h / {rr['kwh']:,.0f} kWh", f"{rgen['horas']:.1f}h / {rgen['kwh']:,.0f} kWh" if rgen["muestras"] else "Sin eventos"),
        ("Demanda Prom / Max (kW)", f"{rg['p_prom']:.1f} / {rg['p_max']:.1f}", f"{rr['p_prom']:.1f} / {rr['p_max']:.1f}", f"{rgen['p_prom']:.1f} / {rgen['p_max']:.1f}" if rgen["muestras"] else "-"),
        ("Voltaje Prom (Min-Max)", f"{rg['v_prom']} V ({rg['v_min']}-{rg['v_max']})", f"{rr['v_prom']} V ({rr['v_min']}-{rr['v_max']})", f"{rgen['v_prom']} V ({rgen['v_min']}-{rgen['v_max']})" if rgen["muestras"] else "-"),
        ("Desequilibrio V / I (P95)", f"{rg['deseq_v_p95']}% / {rg['deseq_i_p95']}%", f"{rr['deseq_v_p95']}% / {rr['deseq_i_p95']}%", f"{rgen['deseq_v_p95']}% / {rgen['deseq_i_p95']}%" if rgen["muestras"] else "-"),
        ("THD_V / THD_I (P95)", f"{rg['thd_v_p95']}% / {rg['thd_i_p95']}%", f"{rr['thd_v_p95']}% / {rr['thd_i_p95']}%", f"{rgen['thd_v_p95']}% / {rgen['thd_i_p95']}%" if rgen["muestras"] else "-"),
        ("FP Real / cos(phi)", f"{rg['fp_prom']} / {rg['cos_phi_prom']}", f"{rr['fp_prom']} / {rr['cos_phi_prom']}", f"{rgen['fp_prom']} / {rgen['cos_phi_prom']}" if rgen["muestras"] else "-"),
        ("Factor K / Neutro P95", f"K={rg['factor_k_p95']} / {rg['i_n_p95']} A", f"K={rr['factor_k_p95']} / {rr['i_n_p95']} A", f"K={rgen['factor_k_p95']} / {rgen['i_n_p95']} A" if rgen["muestras"] else "-"),
        ("Frecuencia (Min-Max)", f"{rg['freq_min']}-{rg['freq_max']} Hz", f"{rr['freq_min']}-{rr['freq_max']} Hz", f"{rgen['freq_min']}-{rgen['freq_max']} Hz" if rgen["muestras"] else "-"),
        ("Sags / Swells / Cortes", f"{rg['sags']} / {rg['swells']} / {rg['cortes']}", f"{rr['sags']} / {rr['swells']} / {rr['cortes']}", f"{rgen['sags']} / {rgen['swells']} / {rgen['cortes']}" if rgen["muestras"] else "-"),
    ]
    for r_idx, row_v in enumerate(filas_comp):
        bg = "#f8fafc" if r_idx % 2 == 1 else "#ffffff"
        pdf.rect(36, y, sum(cols_w), 16.5, fill=bg, stroke="#e2e8f0", lw=0.4)
        cx = 36
        for v_t, w_c in zip(row_v, cols_w):
            pdf.text(cx + 5, y + 11.5, v_t, size=7.8, color="#1e293b", max_chars=34)
            cx += w_c
        y += 16.5

    y += 16
    pdet = res_pq.get("potencias_detalle") or {}
    if pdet:
        pdf.rect(36, y, 523, 54, fill="#f0f9ff", stroke="#0284c7", lw=0.7)
        pdf.text(46, y + 15, "RESUMEN DE POTENCIAS (P, Q, D, S) Y COMPENSACION SUGERIDA", size=8.6, bold=True, color="#0b2239")
        pdf.text(46, y + 30, f"Promedio: P = {pdet['p_prom']:.1f} kW  |  Q = {pdet['q_prom']:.1f} kVAR  |  Distorsion D = {pdet['d_prom']:.1f} kVAD  |  Aparente S = {pdet['s_prom']:.1f} kVA  (Factor Carga: {pdet['factor_carga_pct']:.0f}%)", size=7.8, color="#1e293b")
        ahf_h = res_pq.get("amp_apf_hibrido_sugerido", res_pq.get("amp_apf_sugerido", 0))
        pdf.text(46, y + 44, f"Compensacion: {res_pq['kvar_comercial']} kVAR  |  TDD P95: {rg.get('tdd_p95', 0):.1f}% (I_L={res_pq.get('i_l_demanda', 0):.0f}A)  |  APF Completo: {res_pq.get('amp_apf_sugerido', 0)} A / Hibrido: {ahf_h} A", size=7.5, bold=True, color="#0369a1")

    # =========================================================================
    # PÁGINA 2: GRÁFICAS INCRUSTADAS — OSCILOGRAFÍA FOURIER Y ESPECTRO IEEE 519
    # =========================================================================
    pdf.new_page()
    pdf.draw_header(
        "ANALISIS ARMONICO Y OSCILOGRAFIA DE ONDAS",
        f"Cliente: {meta_estudio.get('cliente', 'Planta')}  |  Pico Armonico: {res_pq['ts_pico_thd']}",
        badge_right=f"THD_I: {rg['thd_i_p95']:.1f}%"
    )
    y = 90
    pdf.text(36, y, "3. FORMAS DE ONDA RECONSTRUIDAS POR SINTESIS DE FOURIER (PICO DE DISTORSION)", size=10.2, bold=True, color="#0b2239")
    y += 10
    if df_mediciones is not None and not df_mediciones.empty:
        fila_pico = df_mediciones.loc[res_pq["idx_pico_thd"]]
        ondas_pdf = _pq.reconstruir_formas_de_onda(fila_pico, v_nom=res_pq["v_nom"], freq_nom=res_pq["freq_nom"])
        _dibujar_oscilografia_pdf(pdf, 36, y, 523, 255, ondas_pdf)
        y += 270
    else:
        y += 14

    pdf.text(36, y, "4. ESPECTRO ARMONICO DE CORRIENTE (H2-H25 EN % IL) VS. LIMITE IEEE 519-2022", size=10.0, bold=True, color="#0b2239")
    y += 10
    _dibujar_espectro_pdf(pdf, 36, y, 523, 200, res_pq["df_espectro"])
    y += 210

    ares_pdf = res_pq.get("analisis_resonancia") or {}
    apar_pdf = res_pq.get("analisis_pares") or {}
    if ares_pdf or apar_pdf:
        pdf.rect(36, y, 523, 128, fill="#f8fafc", stroke="#cbd5e1", lw=0.6)
        pdf.text(44, y + 13, "RESONANCIA PARALELA DE CAPACITORES (h_r) Y ASIMETRIA DE RECTIFICADORES (H2, H4, H6)", size=8.0, bold=True, color="#0b2239")
        ry = y + 25
        if ares_pdf:
            ry = pdf.text_wrapped(44, ry, f"Resonancia: {ares_pdf.get('estado_global', '')} | {ares_pdf.get('resumen_texto', '')}", max_chars=100, size=7.4, line_h=9.8, bold=True, color="#1e293b")
            ry = pdf.text_wrapped(44, ry + 1, f"Mitigacion anti-resonancia: {ares_pdf.get('solucion_texto', '')}", max_chars=100, size=7.3, line_h=9.6, color="#0369a1")
        if apar_pdf:
            ry = pdf.text_wrapped(44, ry + 3, f"Armonicos Pares (H2/H4/H6): [{apar_pdf.get('severidad', '')}] {apar_pdf.get('hallazgo', '')}", max_chars=100, size=7.4, line_h=9.8, bold=True, color="#7c2d12" if apar_pdf.get("severidad") in ("ALERTA", "CRÍTICO") else "#1e293b")
            ry = pdf.text_wrapped(44, ry + 1, f"Accion predictiva: {apar_pdf.get('solucion', '')}", max_chars=100, size=7.3, line_h=9.6, color="#334155")

    # =========================================================================
    # PÁGINA 3: CURVA ITIC / CBEMA Y MAPA DE CALOR 7x24 (CARGA FANTASMA)
    # =========================================================================
    pdf.new_page()
    pdf.draw_header(
        "TOLERANCIA ITIC / CBEMA Y PERFIL TERMICO 7x24",
        f"Cliente: {meta_estudio.get('cliente', 'Planta')}  |  Perturbaciones y Carga Fantasma Semanal",
        badge_right=f"EVENTOS: {len(res_pq['df_eventos'])}"
    )
    y = 90
    pdf.text(36, y, "5. CURVA ITIC / CBEMA — EVALUACION DE PERTURBACIONES (SAGS, SWELLS Y CORTES)", size=10.2, bold=True, color="#0b2239")
    y += 10
    _dibujar_curva_itic_pdf(pdf, 36, y, 523, 250, res_pq["df_eventos"])
    y += 268

    mapa_calor_pdf = res_pq.get("mapa_calor") or {}
    if mapa_calor_pdf:
        pdf.text(36, y, "6. MAPA DE CALOR SEMANAL 7x24 (POTENCIA kW) Y DETECCION DE CARGA FANTASMA", size=10.2, bold=True, color="#0b2239")
        y += 10
        _dibujar_mapa_calor_pdf(pdf, 36, y, 523, 215, mapa_calor_pdf)
        y += 226
        pdf.rect(36, y, 523, 46, fill="#fffbeb", stroke="#f59e0b", lw=0.7)
        pdf.text(44, y + 14, f"ANALISIS DE CARGA FANTASMA: {mapa_calor_pdf['estado_fantasma']}", size=8.4, bold=True, color="#92400e")
        pdf.text(44, y + 28, f"Energia en horario no productivo (noches/domingo): {mapa_calor_pdf['kwh_no_prod_sem']:,.0f} kWh/sem ({mapa_calor_pdf['pct_no_prod']:.1f}% del total) | Potencia base minima: {mapa_calor_pdf['p_base_kw']:.1f} kW", size=7.8, color="#334155")
        pdf.text(44, y + 40, f"Proyeccion anual fuera de turno: {mapa_calor_pdf['kwh_no_prod_anual']:,.0f} kWh/ano | Hora pico tipica: {mapa_calor_pdf['hora_pico']:02d}:00h | Hora valle: {mapa_calor_pdf['hora_valle']:02d}:00h", size=7.8, color="#334155")

    # =========================================================================
    # PÁGINA 4: DIAGNÓSTICO EXPLICATIVO Y PLAN DE SOLUCIONES
    # =========================================================================
    pdf.new_page()
    pdf.draw_header(
        "DIAGNOSTICO EXPLICATIVO Y PLAN DE SOLUCIONES",
        f"Cliente: {meta_estudio.get('cliente', 'Planta')}  |  Analizador: {meta_estudio.get('analizador', '')}",
        badge_right=f"kVAR REC: {res_pq['kvar_comercial']}"
    )
    y = 90
    pdf.text(36, y, "7. HALLAZGOS DETECTADOS Y SOLUCIONES TECNICAS RECOMENDADAS", size=10.5, bold=True, color="#0b2239")
    y += 14

    sev_colors = {
        "CRÍTICO": ("#fef2f2", "#ef4444", "#991b1b"),
        "ALERTA": ("#fffbeb", "#f59e0b", "#92400e"),
        "PRECAUCIÓN": ("#f0f9ff", "#0284c7", "#075985"),
        "ÓPTIMO": ("#ecfdf5", "#10b981", "#065f46"),
    }
    for d in res_pq["diagnosticos"]:
        if y > 690:
            pdf.new_page()
            y = 52
        bg_c, bd_c, tx_c = sev_colors.get(d["severidad"], ("#f8fafc", "#64748b", "#1e293b"))
        y_start = y
        pdf.rect(36, y_start, 523, 18, fill=bg_c, stroke=bd_c, lw=0.7)
        pdf.text(44, y_start + 12, f"[{d['severidad']}]  {d['categoria']}", size=8.8, bold=True, color=tx_c)
        y = y_start + 27
        y = pdf.text_wrapped(44, y, f"Hallazgo: {d['hallazgo']}", max_chars=96, size=8.1, line_h=10.8, bold=True, color="#0f172a")
        y = pdf.text_wrapped(44, y + 2, f"Que ocurre: {d['explicacion']}", max_chars=96, size=8.0, line_h=10.6, color="#334155")
        y = pdf.text_wrapped(44, y + 2, f"Solucion recomendada: {d['solucion']}", max_chars=96, size=8.1, line_h=10.8, bold=True, color="#0b2239")
        pdf.rect(36, y_start, 523, (y - y_start) + 4, stroke=bd_c, lw=0.6)
        y += 11

    # =========================================================================
    # PÁGINA 5: MATRIZ DE CUMPLIMIENTO NORMATIVO (RANGOS PERMITIDOS)
    # =========================================================================
    df_cumpl_pdf = res_pq.get("df_cumplimiento")
    if df_cumpl_pdf is not None and not df_cumpl_pdf.empty:
        pdf.new_page()
        pdf.draw_header(
            "MATRIZ DE CUMPLIMIENTO Y RANGOS LIMITES",
            f"Cliente: {meta_estudio.get('cliente', 'Planta')}  |  IEEE 519 / NEMA MG-1 / EN 50160 / IEEE C57.110",
            badge_right=f"PQI: {res_pq['pqi']:.0f}%"
        )
        y = 90
        pdf.text(36, y, "8. RANGOS LIMITES PERMITIDOS VS. VALORES MEDIDOS EN PLANTA", size=10.5, bold=True, color="#0b2239")
        y += 12

        cols_c = [132, 108, 128, 72, 83]
        hdrs_c = ["Parametro", "Valor Medido (Red)", "Rango Permitido", "Norma", "Estado"]
        pdf.rect(36, y, sum(cols_c), 19, fill="#0b2239")
        cx = 36
        for h_t, w_c in zip(hdrs_c, cols_c):
            pdf.text(cx + 4, y + 12.5, h_t, size=7.8, bold=True, color="#ffffff")
            cx += w_c
        y += 19

        for idx_c, r_c in df_cumpl_pdf.iterrows():
            if y > 740:
                pdf.new_page()
                y = 52
            est_raw = str(r_c.get("Estado", ""))
            if "Fuera" in est_raw:
                bg_r, col_e, est_txt = "#fef2f2", "#dc2626", "FUERA DE RANGO"
            elif "Precauci" in est_raw:
                bg_r, col_e, est_txt = "#fffbeb", "#d97706", "PRECAUCION"
            else:
                bg_r, col_e, est_txt = "#ffffff" if idx_c % 2 == 0 else "#f8fafc", "#059669", "EN RANGO"

            pdf.rect(36, y, sum(cols_c), 18, fill=bg_r, stroke="#e2e8f0", lw=0.4)
            vals_c = [
                str(r_c.get("Parámetro", "")),
                str(r_c.get("Medido Red", "")),
                str(r_c.get("Rango Permitido", "")),
                str(r_c.get("Norma", "")),
                est_txt,
            ]
            max_cs = [26, 22, 26, 15, 16]
            cx = 36
            for ci, (v_t, w_c, max_ch) in enumerate(zip(vals_c, cols_c, max_cs)):
                pdf.text(cx + 4, y + 12, v_t, size=7.2, bold=(ci in (0, 4)), color=(col_e if ci == 4 else "#1e293b"), max_chars=max_ch)
                cx += w_c
            y += 18

    # =========================================================================
    # PÁGINA 6: EVALUACIÓN FINANCIERA (CAPEX, PAYBACK, VAN, TIR, CO2) + FIRMA
    # =========================================================================
    if fin_res is not None:
        m_raw = fin_res.get("moneda", "RD$")
        m = f"{m_raw} " if len(str(m_raw)) > 1 else m_raw
        pdf.new_page()
        pdf.draw_header(
            "EVALUACION FINANCIERA Y SOSTENIBILIDAD (ROI / CO2)",
            f"Cliente: {meta_estudio.get('cliente', 'Planta')}  |  Perfil: {fin_res.get('perfil_economico', 'RD')}  |  WACC: {fin_res['wacc_pct']}%",
            badge_right=f"PAYBACK: {fin_res['payback_meses']:.0f}M" if fin_res.get("payback_meses") else "ROI"
        )
        y = 90
        pdf.text(36, y, "9. JUSTIFICACION ECONOMICA DE SOLUCIONES PROPUESTAS", size=10.5, bold=True, color="#0b2239")
        y += 12

        pb_str = f"{fin_res['payback_meses']:.1f} meses" if fin_res.get("payback_meses") else "N/A"
        tir_str = f"{fin_res['tir_pct']:.1f}%" if fin_res.get("tir_pct") is not None else "N/A"
        fin_cards = [
            ("INVERSION TOTAL (CAPEX)", f"{m}{fin_res['capex_total']:,.0f}", "#0b2239"),
            ("AHORRO NETO ANUAL", f"{m}{fin_res['ahorro_neto_yr']:,.0f} / ano", "#10b981"),
            ("PAYBACK SIMPLE", pb_str, "#0284c7"),
            (f"VAN ({fin_res['horizonte']} ANOS @ {fin_res['wacc_pct']}%)", f"{m}{fin_res['van']:,.0f}", "#10b981" if fin_res["van"] > 0 else "#ef4444"),
            ("TIR / ROI ACUMULADO", f"{tir_str}  |  {fin_res['roi_pct']:.0f}%", "#0284c7"),
            ("REDUCCION HUELLA CO2", f"-{fin_res['t_co2_ahorro_yr']:.1f} t CO2e/ano", "#059669"),
        ]
        for idx, (lbl, val, acc) in enumerate(fin_cards):
            cx = 36 + (idx % 3) * (cw + gap)
            cy = y + (idx // 3) * (ch + 8)
            pdf.rect(cx, cy, cw, ch, fill="#f8fafc", stroke="#cbd5e1", lw=0.7)
            pdf.rect(cx, cy, cw, 3.5, fill=acc)
            pdf.text(cx + 8, cy + 16, lbl, size=7.3, bold=True, color="#64748b")
            pdf.text(cx + 8, cy + 35, val, size=11.5, bold=True, color="#0f172a")
        y += 2 * (ch + 8) + 14

        # Desglose de factura actual y ahorros
        pdf.text(36, y, "DESGLOSE DE FACTURA ACTUAL Y AHORROS ANUALES PROYECTADOS", size=9.5, bold=True, color="#0b2239")
        y += 10
        cols_f = [275, 124, 124]
        pdf.rect(36, y, sum(cols_f), 18, fill="#0b2239")
        for h_t, cx_f in zip(["Concepto Economico / Energetico", "Costo Actual / ano", "Ahorro Estimado / ano"], [40, 315, 439]):
            pdf.text(cx_f, y + 12, h_t, size=7.8, bold=True, color="#ffffff")
        y += 18
        filas_fin = [
            ("Energia Activa (Punta + Llano + Valle)", f"{m}{fin_res['costo_energia_yr']:,.0f}", f"{m}{fin_res['ahorro_perdidas_yr']:,.0f} (Perdidas I2R)"),
            ("Cargo por Demanda Maxima (kW)", f"{m}{fin_res['costo_demanda_yr']:,.0f}", f"{m}{fin_res['ahorro_demanda_yr']:,.0f} (Recorte picos)"),
            ("Penalizacion por Energia Reactiva (FP)", f"{m}{fin_res['costo_pen_reactiva_yr']:,.0f}", f"{m}{fin_res['ahorro_reactiva_yr']:,.0f} (Correccion FP)"),
            ("Gestion de Carga Fantasma (Standby)", f"{m}{mapa_calor_pdf.get('costo_no_prod_anual', 0):,.0f} (no prod.)", f"{m}{fin_res['ahorro_fantasma_yr']:,.0f} (Apagado/timers)"),
            ("TOTAL FACTURA / AHORRO BRUTO ANUAL", f"{m}{fin_res['factura_anual_actual']:,.0f}", f"{m}{fin_res['ahorro_bruto_yr']:,.0f}"),
        ]
        for r_i, (c_lbl, c_act, c_aho) in enumerate(filas_fin):
            bg = "#e0f2fe" if r_i == len(filas_fin) - 1 else ("#f8fafc" if r_i % 2 == 1 else "#ffffff")
            pdf.rect(36, y, sum(cols_f), 17, fill=bg, stroke="#e2e8f0", lw=0.4)
            pdf.text(40, y + 11.5, c_lbl, size=7.8, bold=(r_i == len(filas_fin) - 1), color="#0f172a")
            pdf.text(315, y + 11.5, c_act, size=7.8, bold=(r_i == len(filas_fin) - 1), color="#1e293b")
            pdf.text(439, y + 11.5, c_aho, size=7.8, bold=True, color="#047857")
            y += 17

        y += 14
        # Tabla de Flujo de Caja año a año
        pdf.text(36, y, "PROYECCION DE FLUJO DE CAJA ACUMULADO", size=9.5, bold=True, color="#0b2239")
        y += 10
        cols_cf = [115, 102, 102, 102, 102]
        pdf.rect(36, y, sum(cols_cf), 18, fill="#0b2239")
        cx = 36
        for h_t, wc in zip(["Periodo", "Ahorro Bruto", "OPEX Mant.", "Flujo Neto", "Flujo Acumulado"], cols_cf):
            pdf.text(cx + 5, y + 12, h_t, size=7.6, bold=True, color="#ffffff")
            cx += wc
        y += 18
        for idx_f, rf in fin_res["df_flujo"].iterrows():
            bg = "#f8fafc" if idx_f % 2 == 1 else "#ffffff"
            pdf.rect(36, y, sum(cols_cf), 16.5, fill=bg, stroke="#e2e8f0", lw=0.4)
            vals_cf = [
                str(rf["Año"]),
                f"{m}{float(rf['Ahorro Bruto']):,.0f}",
                f"{m}{float(rf['OPEX Mant.']):,.0f}",
                f"{m}{float(rf['Flujo Neto']):,.0f}",
                f"{m}{float(rf['Flujo Acumulado']):,.0f}",
            ]
            cx = 36
            for ci, (vt, wc) in enumerate(zip(vals_cf, cols_cf)):
                col_t = "#dc2626" if (ci in (3, 4) and "-" in vt) else ("#047857" if ci == 4 else "#1e293b")
                pdf.text(cx + 5, y + 11.2, vt, size=7.6, bold=(ci in (0, 4)), color=col_t)
                cx += wc
            y += 16.5

        comp_hib_pdf = fin_res.get("comparativa_hibrida")
        if comp_hib_pdf and comp_hib_pdf.get("escenarios"):
            y += 14
            if y > 610:
                pdf.new_page()
                pdf.draw_header(
                    "COMPARATIVA ECONOMICA DE MITIGACION ARMONICA",
                    f"Cliente: {meta_estudio.get('cliente', 'Planta')}  |  Solo AHF vs. Estrategia Hibrida vs. Pasivo",
                    badge_right=f"AHORRO: {comp_hib_pdf['ahorro_capex_hibrido_pct']:.0f}%",
                    logo_info=logo_info,
                )
                y = 92
            pdf.text(36, y, "COMPARATIVA ECONOMICA: SOLO AHF VS. ESTRATEGIA HIBRIDA (REACTANCIAS + AHF REDUCIDO) VS. PASIVO", size=8.5, bold=True, color="#0b2239")
            y += 10
            cols_hb = [120, 42, 86, 86, 56, 52, 81]
            hdr_hb = ["Escenario", "AHF", f"CAPEX ({m_raw})", f"VAN ({m_raw})", "Payback", "TDD Res", "IEEE 519-2022"]
            pdf.rect(36, y, sum(cols_hb), 17, fill="#0b2239")
            cx = 36
            for ht, wc in zip(hdr_hb, cols_hb):
                pdf.text(cx + 3, y + 11.5, ht, size=7.0, bold=True, color="#ffffff")
                cx += wc
            y += 17
            for h_idx, he in enumerate(comp_hib_pdf["escenarios"]):
                bg_h = "#ecfdf5" if he["clave"] == "hibrido" else ("#f8fafc" if h_idx % 2 == 1 else "#ffffff")
                pdf.rect(36, y, sum(cols_hb), 16.5, fill=bg_h, stroke="#e2e8f0", lw=0.4)
                pb_h = f"{he['Payback (meses)']:.1f} m" if he.get("Payback (meses)") else "N/A"
                vals_hb = [
                    he["Escenario"],
                    f"{he['AHF (A)']} A",
                    f"{m}{he['CAPEX Total']:,.0f}",
                    f"{m}{he['VAN']:,.0f}",
                    pb_h,
                    f"{he['TDD Residual (%)']:.1f}%",
                    "CUMPLE" if he["cumple_bool"] else "NO CUMPLE",
                ]
                cx = 36
                for ci, (vt, wc) in enumerate(zip(vals_hb, cols_hb)):
                    c_t = "#047857" if (ci == 6 and he["cumple_bool"]) else ("#dc2626" if ci == 6 else "#0f172a")
                    pdf.text(cx + 3, y + 11.0, vt, size=6.9, bold=(ci in (0, 2, 6) or he["clave"] == "hibrido"), color=c_t, max_chars=24)
                    cx += wc
                y += 16.5
            y = pdf.text_wrapped(36, y + 10, comp_hib_pdf["recomendacion_texto"].replace("**", ""), max_chars=104, size=7.4, line_h=9.8, color="#334155")

        y += 18
    else:
        y += 28

    # =========================================================================
    # PÁGINA ADICIONAL: SIMULACIÓN POST-MEJORAS (ANTES VS. DESPUÉS) Y VERIFICACIÓN
    # =========================================================================
    if sim_res is not None:
        pdf.new_page()
        pdf.draw_header(
            "SIMULACION POST-MEJORAS (ANTES VS. DESPUES)",
            f"Cliente: {meta_estudio.get('cliente', 'Planta')}  |  Proyeccion Tecnica y Validacion de Compromiso",
            badge_right=f"PQI: {res_pq['pqi']:.0f}% -> {sim_res['res_sim']['pqi']:.0f}%",
            logo_info=logo_info,
        )
        y = 92
        mej_list = sim_res.get("mejoras_activas") or ["Sin mejoras activas seleccionadas"]
        pdf.text(36, y, "PAQUETE DE MEJORAS SIMULADO", size=9.5, bold=True, color="#0b2239")
        y += 12
        for m_item in mej_list[:6]:
            pdf.text(42, y, f"- {m_item}", size=7.9, color="#1e293b", max_chars=112)
            y += 10.5

        y += 6
        # Banda KPI de impacto
        ok_a, _, _, tot_c = sim_res["cumplimiento_antes"]
        ok_s, _, _, _ = sim_res["cumplimiento_sim"]
        cards_sim_pdf = [
            ("PQI ANTES -> DESPUES", f"{res_pq['pqi']:.0f}% -> {sim_res['res_sim']['pqi']:.0f}%", f"Mejora: {sim_res['delta_pqi']:+.1f} pts", "#047857"),
            ("CUMPLIMIENTO NORMA", f"{ok_a}/{tot_c} -> {ok_s}/{tot_c}", "Parametros en rango", "#0284c7"),
            ("CAPACIDAD LIBERADA", f"{sim_res['kva_liberados_sim']:.1f} kVA", f"Recorte pico: -{sim_res['kw_recortados_sim']:.1f} kW", "#0b2239"),
            ("AHORRO ENERGIA 7D", f"{sim_res['kwh_ahorrados_7d']:,.0f} kWh", "Reduccion carga base", "#0f766e"),
        ]
        cw_s = 124.5
        for idx_cs, (ct, cv, csub, ccol) in enumerate(cards_sim_pdf):
            cx = 36 + idx_cs * (cw_s + 8.3)
            pdf.rect(cx, y, cw_s, 46, fill="#f8fafc", stroke="#cbd5e1", lw=0.6)
            pdf.rect(cx, y, cw_s, 3.2, fill=ccol)
            pdf.text(cx + 6, y + 14, ct, size=6.7, bold=True, color="#475569")
            pdf.text(cx + 6, y + 29, cv, size=10.5, bold=True, color=ccol)
            pdf.text(cx + 6, y + 40, csub, size=6.8, color="#64748b")
        y += 58

        # Tabla comparativa Antes vs Simulado
        pdf.text(36, y, "TABLA COMPARATIVA: ESTADO ACTUAL VS. ESCENARIO POST-MEJORAS", size=9.2, bold=True, color="#0b2239")
        y += 10
        cols_sm = [148, 80, 84, 78, 72, 61]
        hdr_sm = ["Parametro", "Actual", "Simulado", "Variacion", "Meta/Norma", "Estado"]
        pdf.rect(36, y, sum(cols_sm), 17, fill="#0b2239")
        cx = 36
        for ht, wc in zip(hdr_sm, cols_sm):
            pdf.text(cx + 4, y + 11.5, ht, size=7.3, bold=True, color="#ffffff")
            cx += wc
        y += 17

        for r_idx, r_row in sim_res["df_comparativa"].iterrows():
            bg = "#f8fafc" if r_idx % 2 == 1 else "#ffffff"
            pdf.rect(36, y, sum(cols_sm), 15.5, fill=bg, stroke="#e2e8f0", lw=0.35)
            vals_sm = [
                str(r_row["Parámetro"]),
                str(r_row["Actual (Antes)"]),
                str(r_row["Simulado (Después)"]),
                str(r_row["Variación Esperada"]),
                str(r_row["Meta / Norma"]),
                str(r_row["Estado Esperado"]),
            ]
            cx = 36
            for ci, (vt, wc) in enumerate(zip(vals_sm, cols_sm)):
                c_txt = "#047857" if (ci == 5 and ("Cumple" in vt or "Ahorro" in vt or "Liberada" in vt)) else ("#dc2626" if (ci == 5 and ("Alto" in vt or "Bajo" in vt or "Excede" in vt or "Revisar" in vt)) else "#1e293b")
                pdf.text(cx + 4, y + 10.5, vt, size=7.0, bold=(ci in (0, 2, 5)), color=c_txt, max_chars=int(wc / 3.9))
                cx += wc
            y += 15.5

        y += 12
        # Si existe verificación real post-implementación, incluir el cuadro de validación
        if verif_res is not None:
            if y > 540:
                pdf.new_page()
                pdf.draw_header(
                    "VERIFICACION POST-IMPLEMENTACION (AUDITORIA REAL)",
                    f"Cliente: {meta_estudio.get('cliente', 'Planta')}  |  Antes vs. Propuesto vs. Medido Real",
                    badge_right=f"Cumpl.: {verif_res['pct_cumplimiento']:.0f}%",
                    logo_info=logo_info,
                )
                y = 92
            pdf.text(36, y, f"VERIFICACION REAL POST-IMPLEMENTACION — CUMPLIMIENTO DEL COMPROMISO: {verif_res['pct_cumplimiento']:.1f}%", size=9.0, bold=True, color="#047857" if verif_res["pct_cumplimiento"] >= 85 else "#b45309")
            y += 11
            pdf.text(36, y, verif_res["dictamen_verif"], size=7.8, bold=True, color="#1e293b", max_chars=115)
            y += 11
            cols_vr = [142, 72, 74, 74, 68, 93]
            hdr_vr = ["Parametro", "Antes", "Propuesto", "Real Post", "Brecha", "Veredicto"]
            pdf.rect(36, y, sum(cols_vr), 16.5, fill="#0b2239")
            cx = 36
            for ht, wc in zip(hdr_vr, cols_vr):
                pdf.text(cx + 4, y + 11, ht, size=7.2, bold=True, color="#ffffff")
                cx += wc
            y += 16.5
            for r_idx, r_row in verif_res["df_verificacion"].iterrows():
                bg = "#f8fafc" if r_idx % 2 == 1 else "#ffffff"
                pdf.rect(36, y, sum(cols_vr), 15.0, fill=bg, stroke="#e2e8f0", lw=0.35)
                vals_vr = [
                    str(r_row["Parámetro"]),
                    str(r_row["Antes (Línea Base)"]),
                    str(r_row["Propuesto (Simulado)"]),
                    str(r_row["Medido Real (Post)"]),
                    str(r_row["Brecha vs. Propuesto"]),
                    str(r_row["Veredicto"]),
                ]
                cx = 36
                for ci, (vt, wc) in enumerate(zip(vals_vr, cols_vr)):
                    c_txt = "#047857" if (ci == 5 and "Cumple" in vt) else ("#dc2626" if (ci == 5 and "No cumple" in vt) else "#1e293b")
                    pdf.text(cx + 4, y + 10.2, vt, size=6.9, bold=(ci in (0, 3, 5)), color=c_txt, max_chars=int(wc / 3.9))
                    cx += wc
                y += 15.0
            y += 12

    # =========================================================================
    # BLOQUE FINAL DE FIRMA Y CERTIFICACIÓN METROLÓGICA DEL AUDITOR
    # =========================================================================
    if y > 700:
        pdf.new_page()
        y = 80
    pdf.rect(36, y, 523, 86, fill="#f8fafc", stroke="#0b2239", lw=0.8)
    pdf.text(46, y + 16, "CERTIFICACION TECNICA Y TRAZABILIDAD METROLOGICA DE LA AUDITORIA", size=8.6, bold=True, color="#0b2239")
    pdf.text(46, y + 32, f"Instrumento: {meta_estudio.get('analizador', 'N/D')}  |  N/S: {meta_estudio.get('serie_analizador', 'No especificado')}  |  Calibracion: {meta_estudio.get('fecha_calibracion', 'No especificada')}", size=7.8, color="#334155")
    pdf.text(46, y + 45, f"Emitido el {_dt.now().strftime('%d/%m/%Y %H:%M')} por Energy & Control - Ingenieria de Confiabilidad y Calidad de Energia.", size=7.8, color="#334155")
    pdf.line(54, y + 70, 250, y + 70, "#0b2239", 0.8)
    pdf.text(54, y + 81, f"{meta_estudio.get('ingeniero_auditor', 'Ing. Del Villar')}  |  {meta_estudio.get('registro_auditor', 'Ingeniero Electrico')}", size=7.8, bold=True, color="#0b2239")
    pdf.line(330, y + 70, 535, y + 70, "#0b2239", 0.8)
    pdf.text(330, y + 81, f"Recibido por: {meta_estudio.get('cliente', 'Cliente / Gerencia de Planta')}", size=7.8, bold=True, color="#334155")

    pdf.draw_footer()
    return pdf.to_bytes()

# ==============================================================================
# EXPORTACIÓN DIRECTA DE DIAGNÓSTICO DE ACTIVO (PDF EJECUTIVO + EXCEL PUNTUAL)
# Ideal para Evaluación Rápida (Sin Guardar) y visitas técnicas en campo
# ==============================================================================

def generar_pdf_diagnostico_activo(
    equipo: dict,
    mediciones: dict,
    resultado: dict,
    cliente_nombre: str = "",
    ingeniero: str = "Ing. Manuelin R. Del Villar",
    modo_rapido: bool = False,
) -> bytes:
    """Genera un Informe Técnico de Diagnóstico de Activo en PDF (1 clic) sin requerir guardado en BD."""
    from datetime import datetime as _dt
    pdf = _PQReportPDF()

    tag_eq = equipo.get("tag", "ACTIVO")
    nom_eq = equipo.get("nombre", "Equipo Evaluado en Campo")
    tipo_eq = equipo.get("tipo", "Activo Industrial")
    cli_lbl = cliente_nombre.strip() or equipo.get("empresa") or "Evaluacion en Campo"
    hi = float(resultado.get("health_index", 0.0))

    pdf.draw_header(
        f"INFORME DE DIAGNOSTICO DE ACTIVO: {tag_eq}",
        f"Cliente: {cli_lbl}  |  {tipo_eq}  |  {_dt.now().strftime('%d/%m/%Y %H:%M')}",
        badge_right=f"SALUD HI: {hi:.0f}%",
    )

    y = 90
    if modo_rapido:
        pdf.rect(36, y, 523, 22, fill="#f0f9ff", stroke="#0284c7", lw=0.6)
        pdf.text(44, y + 14, "Evaluacion Rapida en Campo (Registro independiente — no almacenado en base de datos central)", size=7.8, bold=True, color="#0369a1")
        y += 30

    # 1. Datos de placa del activo
    pdf.text(36, y, "1. IDENTIFICACION Y DATOS DE PLACA DEL EQUIPO", size=10.2, bold=True, color="#0b2239")
    y += 10
    pdf.rect(36, y, 523, 52, fill="#f8fafc", stroke="#cbd5e1", lw=0.6)
    pdf.text(44, y + 14, f"TAG / Descripcion: {tag_eq} — {nom_eq}", size=8.3, bold=True, color="#0f172a", max_chars=96)
    pdf.text(44, y + 29, f"Tipo: {tipo_eq}   |   Criticidad: {equipo.get('criticidad', 'B - Esencial')}   |   Limite Termico: {equipo.get('clase_aislamiento', 'N/D')}", size=7.9, color="#334155", max_chars=102)
    pdf.text(44, y + 43, f"Potencia: {equipo.get('potencia_nom', 0)} {equipo.get('unidad_potencia', 'kW')}   |   Tension Nom.: {equipo.get('tension_nom', 0)} V   |   Corriente Nom.: {equipo.get('corriente_nom', 0)} A   |   Regimen: {float(equipo.get('horas_anuales') or 4500):.0f} h/ano", size=7.9, color="#334155", max_chars=104)
    y += 64

    # 2. Tarjetas KPI del diagnóstico
    pdf.text(36, y, f"2. RESULTADO DEL DIAGNOSTICO — {resultado.get('estado', '')}", size=10.2, bold=True, color="#0b2239")
    y += 11
    hi_col = "#10b981" if hi >= 80 else ("#f59e0b" if hi >= 55 else "#ef4444")
    lim_v = resultado.get("limite_deseq_v", 2.0)
    deseq_txt = f"{resultado.get('deseq_v', 0)}% / {resultado.get('deseq_i', 0)}%" if lim_v > 0 else "N/A (Monofasico)"
    cards = [
        ("INDICE DE SALUD (HI)", f"{hi:.1f}%", hi_col),
        ("NIVEL DE CARGA", f"{resultado.get('carga_pct', 0)}% (Lim <=100%)", "#ef4444" if resultado.get("carga_pct", 0) > 100 else "#0284c7"),
        ("TEMP. CRITICA EST.", f"{resultado.get('t_hotspot', 0)} C (Lim {resultado.get('t_max_aisl', 155)} C)", "#ef4444" if resultado.get("t_hotspot", 0) > resultado.get("t_max_aisl", 155) else "#10b981"),
        ("DESEQUILIBRIO V / I", deseq_txt, "#f59e0b" if (lim_v > 0 and resultado.get("deseq_v", 0) > lim_v) else "#10b981"),
        ("VIDA UTIL REMANENTE", f"{resultado.get('vida_restante_anios', 0)} anos ({resultado.get('factor_envejecimiento', 1)}x)", "#0b2239"),
        ("FACTOR POTENCIA / VIB.", f"FP {mediciones.get('fp', 0):.2f} | {mediciones.get('vibracion_rms', 0):.1f} mm/s", "#0284c7"),
    ]
    cw, ch, gap = 166, 44, 12
    for idx, (lbl, val, acc) in enumerate(cards):
        cx = 36 + (idx % 3) * (cw + gap)
        cy = y + (idx // 3) * (ch + 8)
        pdf.rect(cx, cy, cw, ch, fill="#f8fafc", stroke="#cbd5e1", lw=0.7)
        pdf.rect(cx, cy, cw, 3.5, fill=acc)
        pdf.text(cx + 8, cy + 15, lbl, size=7.2, bold=True, color="#64748b")
        pdf.text(cx + 8, cy + 33, val, size=10.5, bold=True, color="#0f172a", max_chars=26)
    y += 2 * (ch + 8) + 12

    # 3. Causa Raíz y Dictamen
    pdf.rect(36, y, 523, 66, fill="#fffbeb", stroke="#f59e0b", lw=0.7)
    pdf.text(44, y + 14, "3. CAUSA RAIZ PROBABLE Y DICTAMEN DE INGENIERIA", size=8.6, bold=True, color="#92400e")
    y_in = pdf.text_wrapped(44, y + 27, f"Causa Raiz: {resultado.get('causa_raiz', 'Operacion normal')}", max_chars=96, size=8.1, line_h=10.6, bold=True, color="#0f172a")
    y_in = pdf.text_wrapped(44, y_in + 2, f"Dictamen: {resultado.get('accion_recomendada', '')} — {resultado.get('justificacion_decision', '')}", max_chars=96, size=7.9, line_h=10.4, color="#334155")
    y = max(y + 76, y_in + 12)

    # 4. Valores Medidos en Campo
    pdf.text(36, y, "4. VARIABLES MEDIDAS EN CAMPO", size=10.0, bold=True, color="#0b2239")
    y += 10
    med_rows = [
        ("Tensiones (V)", f"L1-L2: {mediciones.get('v_l1', 0):.1f} V  |  L2-L3: {mediciones.get('v_l2', 0):.1f} V  |  L3-L1: {mediciones.get('v_l3', 0):.1f} V"),
        ("Corrientes (A)", f"L1: {mediciones.get('i_l1', 0):.1f} A  |  L2: {mediciones.get('i_l2', 0):.1f} A  |  L3: {mediciones.get('i_l3', 0):.1f} A"),
        ("Termica y Calidad", f"Temp. Amb: {mediciones.get('temp_amb', 0):.1f} C  |  Temp. Equipo: {mediciones.get('temp_equipo', 0):.1f} C  |  FP: {mediciones.get('fp', 0):.2f}  |  THD_I: {mediciones.get('thd_i', 0):.1f}%"),
        ("Mecanica / Ensayos", f"Vibracion: {mediciones.get('vibracion_rms', 0):.2f} mm/s  |  Borne Max: {mediciones.get('temp_borne_max', 0):.1f} C  |  Megger 1m: {mediciones.get('ir_1min_mohm', 0):.1f} MOhm"),
    ]
    for r_i, (k_m, v_m) in enumerate(med_rows):
        bg = "#f8fafc" if r_i % 2 == 1 else "#ffffff"
        pdf.rect(36, y, 523, 17, fill=bg, stroke="#e2e8f0", lw=0.4)
        pdf.text(44, y + 11.5, k_m, size=8.0, bold=True, color="#0b2239")
        pdf.text(160, y + 11.5, v_m, size=8.0, color="#1e293b", max_chars=78)
        y += 17
    y += 12

    # 5. Hallazgos y Acciones
    pdf.text(36, y, "5. HALLAZGOS TECNICOS DETECTADOS", size=9.8, bold=True, color="#0b2239")
    y += 12
    for h_txt in (resultado.get("hallazgos") or []):
        if y > 720:
            pdf.new_page()
            y = 54
        y = pdf.text_wrapped(44, y, f"- {h_txt}", max_chars=96, size=8.1, line_h=10.8, color="#1e293b")
        y += 2

    y += 8
    if y > 690:
        pdf.new_page()
        y = 54
    pdf.text(36, y, "6. ACCIONES TECNICAS RECOMENDADAS", size=9.8, bold=True, color="#0b2239")
    y += 12
    for a_txt in (resultado.get("acciones_puntuales") or []):
        if y > 730:
            pdf.new_page()
            y = 54
        y = pdf.text_wrapped(44, y, f"- {a_txt}", max_chars=96, size=8.1, line_h=10.8, bold=True, color="#0b2239")
        y += 2

    # Firma
    y += 14
    if y > 720:
        pdf.new_page()
        y = 70
    pdf.rect(36, y, 523, 62, fill="#f8fafc", stroke="#0b2239", lw=0.7)
    pdf.text(46, y + 14, "VALIDACION TECNICA — ENERGY & CONTROL", size=8.2, bold=True, color="#0b2239")
    pdf.line(50, y + 44, 245, y + 44, "#0b2239", 0.7)
    pdf.text(50, y + 55, f"Evaluador: {ingeniero}", size=7.8, bold=True, color="#0b2239")
    pdf.line(325, y + 44, 535, y + 44, "#0b2239", 0.7)
    pdf.text(325, y + 55, f"Cliente: {cli_lbl}", size=7.8, bold=True, color="#334155")

    pdf.draw_footer()
    return pdf.to_bytes()


def generar_excel_diagnostico_puntual(equipo: dict, mediciones: dict, resultado: dict, cliente_nombre: str = "") -> bytes:
    """Genera un Excel formateado (.xlsx) de una evaluación puntual (sin necesidad de tener historial en BD)."""
    from datetime import datetime as _dt
    df_puntual = pd.DataFrame([{
        **mediciones,
        "equipo_tag": equipo.get("tag", "ACTIVO"),
        "fecha": _dt.now().strftime("%Y-%m-%d %H:%M"),
        "health_index": resultado.get("health_index", 0.0),
        "vida_restante_anios": resultado.get("vida_restante_anios", 0.0),
        "estado": resultado.get("estado", ""),
        "causa_raiz": resultado.get("causa_raiz", ""),
        "accion_recomendada": resultado.get("accion_recomendada", ""),
        "detalles_json": resultado.get("detalles_json", "{}"),
    }])
    eq_copy = dict(equipo)
    if cliente_nombre:
        eq_copy["nombre"] = f"{eq_copy.get('nombre', '')} ({cliente_nombre})"
    return generar_excel_formateado(eq_copy, df_puntual, None)
