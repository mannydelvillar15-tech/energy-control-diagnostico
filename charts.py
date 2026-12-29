import plotly.graph_objects as go
from plotly.subplots import make_subplots
import numpy as np
import pandas as pd

def grafica_gauge_salud(health_index: float):
    color = "#2ecc71" if health_index >= 80 else ("#f39c12" if health_index >= 55 else "#e74c3c")
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=health_index,
        number={"suffix": "%", "font": {"size": 40}},
        title={"text": "Índice de Salud del Activo (HI)", "font": {"size": 16}},
        gauge={
            "axis": {"range": [0, 100], "tickwidth": 1},
            "bar": {"color": color},
            "steps": [
                {"range": [0, 30], "color": "rgba(231, 76, 60, 0.2)"},
                {"range": [30, 55], "color": "rgba(230, 126, 34, 0.2)"},
                {"range": [55, 80], "color": "rgba(241, 196, 15, 0.2)"},
                {"range": [80, 100], "color": "rgba(46, 204, 113, 0.2)"},
            ],
            "threshold": {
                "line": {"color": "black", "width": 3},
                "thickness": 0.75,
                "value": health_index
            }
        }
    ))
    fig.update_layout(height=280, margin=dict(l=20, r=20, t=40, b=10))
    return fig

def grafica_proyeccion_vida(
    vida_restante_actual: float,
    t_hotspot_actual: float,
    t_max_aisl: float,
    delta_temp_simulado: float = 0.0,
    tipo_equipo: str = "Motor",
    horas_ano: float = 4500.0,
    health_index: float = 100.0
):
    from diagnostic_engine import calcular_vida_remanente_realista

    vida_diseno = 12.0 if "Variador" in tipo_equipo else (15.0 if "Bomba" in tipo_equipo else 20.0)
    anios = np.linspace(0, 20, 100)

    # Curva 1: Operación nominal de diseño (equipo sano a temperatura nominal)
    salud_nominal = np.maximum(0, 100 * (1 - anios / vida_diseno))

    # Curva 2: Régimen actual medido
    vida_act = max(vida_restante_actual, 0.2)
    salud_actual = np.maximum(0, health_index * (1 - anios / vida_act))

    # Curva 3: Escenario simulado con slider
    t_sim = t_hotspot_actual + delta_temp_simulado
    vida_sim, _, _ = calcular_vida_remanente_realista(
        tipo=tipo_equipo,
        t_hotspot=t_sim,
        t_max_aisl=t_max_aisl,
        horas_ano=horas_ano,
        health_index=health_index
    )
    salud_simulada = np.maximum(0, health_index * (1 - anios / max(vida_sim, 0.2)))

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=anios, y=salud_nominal, mode="lines",
        name=f"Diseño Nominal ({vida_diseno:.0f} años)",
        line=dict(color="#2ecc71", dash="dash", width=2)
    ))
    fig.add_trace(go.Scatter(
        x=anios, y=salud_actual, mode="lines",
        name=f"Régimen Actual ({t_hotspot_actual:.1f} °C → {vida_act:.1f} años)",
        line=dict(color="#3498db", width=3)
    ))
    if delta_temp_simulado != 0:
        fig.add_trace(go.Scatter(
            x=anios, y=salud_simulada, mode="lines",
            name=f"Escenario Simulado ({t_sim:.1f} °C → {vida_sim:.1f} años)",
            line=dict(color="#e74c3c", width=3)
        ))

    fig.add_hline(y=20, line_dash="dot", line_color="red", annotation_text="Umbral Crítico de Fallo (20%)")
    fig.update_layout(
        title="Proyección de Vida Útil Remanente (Estado Actual + Modelo Arrhenius)",
        xaxis_title="Tiempo de Operación Futuro (Años)",
        yaxis_title="Índice de Salud Proyectado (%)",
        yaxis=dict(range=[0, 105]),
        height=380,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
    )
    return fig

def grafica_historial(df_hist: pd.DataFrame):
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True,
        subplot_titles=("Evolución del Índice de Salud (%)", "Tendencia Térmica (°C) y Vibración (mm/s)"),
        vertical_spacing=0.14
    )

    fig.add_trace(go.Scatter(
        x=df_hist["fecha"], y=df_hist["health_index"],
        mode="lines+markers", name="Health Index (%)",
        line=dict(color="#2980b9", width=3), marker=dict(size=8)
    ), row=1, col=1)

    fig.add_trace(go.Scatter(
        x=df_hist["fecha"], y=df_hist["temp_equipo"],
        mode="lines+markers", name="Temperatura Medida (°C)",
        line=dict(color="#e67e22", width=2)
    ), row=2, col=1)

    if df_hist["vibracion_rms"].sum() > 0:
        fig.add_trace(go.Scatter(
            x=df_hist["fecha"], y=df_hist["vibracion_rms"],
            mode="lines+markers", name="Vibración RMS (mm/s)",
            line=dict(color="#8e44ad", width=2)
        ), row=2, col=1)

    fig.update_yaxes(range=[0, 105], row=1, col=1)
    fig.update_layout(height=480, margin=dict(l=20, r=20, t=50, b=20))
    return fig
# ==============================================================================
# GRÁFICAS DE AUDITORÍA DE CALIDAD DE ENERGÍA (PANEL MAIN / AGUAS ABAJO ATS)
# ==============================================================================

def _agregar_franjas_generador(fig, df: pd.DataFrame, row=None, col=None):
    """Sombrea en ámbar las franjas temporales donde la planta operó con Generador (ATS)."""
    if df.empty or "fuente" not in df.columns:
        return
    en_gen = df["fuente"] == "Generador"
    if not en_gen.any():
        return
    inicios = df.index[en_gen & (~en_gen.shift(1, fill_value=False))].tolist()
    fines = df.index[en_gen & (~en_gen.shift(-1, fill_value=False))].tolist()
    for idx_b, (i0, i1) in enumerate(zip(inicios, fines)):
        x0 = df.loc[i0, "timestamp"]
        x1 = df.loc[i1, "timestamp"]
        kw = dict(
            x0=x0, x1=x1,
            fillcolor="rgba(245, 158, 11, 0.16)",
            line_width=0,
            layer="below",
        )
        if idx_b == 0:
            kw["annotation_text"] = "Generador (ATS)"
            kw["annotation_position"] = "top left"
            kw["annotation_font"] = dict(size=10, color="#b45309")
        if row is not None and col is not None:
            fig.add_vrect(row=row, col=col, **kw)
        else:
            fig.add_vrect(**kw)


def grafica_gauge_pqi(pqi: float):
    color = "#10b981" if pqi >= 80 else ("#f59e0b" if pqi >= 60 else ("#f97316" if pqi >= 40 else "#ef4444"))
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=pqi,
        number={"suffix": "%", "font": {"size": 38, "color": "#0b2239"}},
        title={"text": "<b>Índice de Calidad de Energía (PQI)</b>", "font": {"size": 15, "color": "#0b2239"}},
        gauge={
            "axis": {"range": [0, 100], "ticksuffix": "%", "tickfont": {"size": 11}},
            "bar": {"color": color, "thickness": 0.72},
            "bgcolor": "#f1f5f9",
            "borderwidth": 1,
            "bordercolor": "#cbd5e1",
            "steps": [
                {"range": [0, 40], "color": "rgba(239, 68, 68, 0.18)"},
                {"range": [40, 60], "color": "rgba(249, 115, 22, 0.18)"},
                {"range": [60, 80], "color": "rgba(245, 158, 11, 0.18)"},
                {"range": [80, 100], "color": "rgba(16, 185, 129, 0.18)"},
            ],
            "threshold": {"line": {"color": "#0b2239", "width": 3}, "thickness": 0.8, "value": pqi},
        }
    ))
    fig.update_layout(height=285, paper_bgcolor="rgba(0,0,0,0)", margin=dict(l=34, r=34, t=54, b=16))
    return fig


def grafica_comparativa_red_vs_gen(res_red: dict, res_gen: dict):
    """Comparativa visual de calidad eléctrica entre Distribuidora (Red) y Generador de Emergencia."""
    metricas = ["THD Voltaje (%)", "THD Corriente (%)", "Desb. Voltaje (%)", "Factor K", "FP (%)"]
    vals_red = [
        res_red["thd_v_p95"], res_red["thd_i_p95"], res_red["deseq_v_p95"],
        res_red["factor_k_p95"], round(res_red["fp_prom"] * 100.0, 1)
    ]
    vals_gen = [
        res_gen["thd_v_p95"], res_gen["thd_i_p95"], res_gen["deseq_v_p95"],
        res_gen["factor_k_p95"], round(res_gen["fp_prom"] * 100.0, 1)
    ]
    max_y = max([10.0] + vals_red + vals_gen)

    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Distribuidora (Red)",
        x=metricas, y=vals_red,
        marker=dict(color="#0284c7", line=dict(color="#0369a1", width=0.9)),
        text=[f"<b>{v:.1f}</b>" for v in vals_red],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=10.5, color="#0b2239"),
    ))
    if res_gen["muestras"] > 0:
        fig.add_trace(go.Bar(
            name="Generador (ATS)",
            x=metricas, y=vals_gen,
            marker=dict(color="#f59e0b", line=dict(color="#d97706", width=0.9)),
            text=[f"<b>{v:.1f}</b>" for v in vals_gen],
            textposition="outside", cliponaxis=False,
            textfont=dict(size=10.5, color="#92400e"),
        ))
    fig.update_layout(
        title=dict(text="<b>Comparativa: Distribuidora vs. Generador (P95)</b>", x=0.5, xanchor="center", font=dict(size=14.5, color="#0b2239")),
        barmode="group",
        bargap=0.26,
        bargroupgap=0.10,
        barcornerradius=7,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=315,
        margin=dict(l=38, r=20, t=68, b=36),
        yaxis=dict(range=[0, max_y * 1.24], gridcolor="#e2e8f0", zerolinecolor="#cbd5e1"),
        xaxis=dict(showgrid=False, showline=True, linecolor="#cbd5e1"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5, font=dict(size=11.5)),
    )
    return fig


def grafica_ondas_fourier(ondas: dict, titulo_instante: str = ""):
    """Grafica las formas de onda reconstruidas (Corriente y Tensión) comparando onda ideal vs. real distorsionada."""
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.16,
        subplot_titles=(
            f"<b>Corriente Real vs. Senoidal Pura</b> — THD_I = {ondas['thd_i']:.1f}% | Factor de Cresta = {ondas['crest_i']:.2f} (Ideal: 1.41)",
            f"<b>Tensión Real vs. Senoidal Pura</b> — THD_V = {ondas['thd_v']:.1f}% | Factor de Cresta = {ondas['crest_v']:.2f} (Ideal: 1.41)",
        )
    )

    # Corriente
    fig.add_trace(go.Scatter(
        x=ondas["t_ms"], y=ondas["i_fund"], mode="lines",
        name="Corriente Senoidal Ideal (H1)",
        line=dict(color="#64748b", width=1.9, dash="dash"),
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=ondas["t_ms"], y=ondas["i_real"], mode="lines",
        name="Corriente Real Distorsionada",
        line=dict(color="#ef4444", width=2.8),
        fill="tozeroy", fillcolor="rgba(239, 68, 68, 0.09)",
    ), row=1, col=1)

    # Tensión
    fig.add_trace(go.Scatter(
        x=ondas["t_ms"], y=ondas["v_fund"], mode="lines",
        name="Tensión Senoidal Ideal (H1)",
        line=dict(color="#94a3b8", width=1.9, dash="dot"),
    ), row=2, col=1)
    fig.add_trace(go.Scatter(
        x=ondas["t_ms"], y=ondas["v_real"], mode="lines",
        name="Tensión Real Distorsionada",
        line=dict(color="#0284c7", width=2.8),
        fill="tozeroy", fillcolor="rgba(2, 132, 199, 0.09)",
    ), row=2, col=1)

    fig.update_yaxes(title_text="Corriente (A)", gridcolor="#e2e8f0", zerolinecolor="#94a3b8", row=1, col=1)
    fig.update_yaxes(title_text="Tensión (V)", gridcolor="#e2e8f0", zerolinecolor="#94a3b8", row=2, col=1)
    fig.update_xaxes(title_text="Tiempo (ms — 2 ciclos)", gridcolor="#e2e8f0", row=2, col=1)
    fig.update_annotations(font=dict(size=12.5, color="#0b2239"))
    fig.update_layout(
        title=dict(
            text=f"<b>Oscilografía Reconstruida por Síntesis de Fourier</b> <span style='font-size:12px;color:#475569;'>({titulo_instante})</span>",
            x=0.0, y=0.98, xanchor="left", yanchor="top",
            font=dict(size=14.5, color="#0b2239")
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=540,
        margin=dict(l=58, r=24, t=72, b=88),
        legend=dict(
            orientation="h",
            yanchor="top", y=-0.16,
            xanchor="center", x=0.5,
            font=dict(size=11, color="#1e293b"),
            bgcolor="rgba(248,250,252,0.85)",
            bordercolor="#e2e8f0",
            borderwidth=1,
        ),
        hovermode="x unified",
    )
    return fig


def grafica_espectro_armonicos(df_espectro: pd.DataFrame, tipo: str = "corriente"):
    """
    Espectro armónico H2–H25 (incluyendo pares de asimetría H2, H4, H6) frente a límites IEEE 519-2022.
    En corriente muestra % de I_L (base oficial Tabla 2 IEEE 519-2022) con % I₁ en tooltip.
    En tensión incluye límite oficial IEEE 519-2022 y línea preventiva para equipos sensibles.
    """
    if tipo == "corriente":
        col_val = "I_P95_TDD (%)" if "I_P95_TDD (%)" in df_espectro.columns else "I_P95_Total (%)"
        col_lim = "Limite_IEEE519_I (%)"
        titulo = "Espectro Armónico de Corriente (P95 en % I_L) vs. IEEE 519-2022"
        y_lbl = "% de Demanda Máx. (I_L — TDD)"
    else:
        col_val = "V_P95_Total (%)"
        col_lim = "Limite_IEEE519_V (%)"
        titulo = "Espectro Armónico de Tensión (P95) vs. IEEE 519-2022"
        y_lbl = "% de la Fundamental (V₁)"

    vals = df_espectro[col_val].tolist()
    lims = df_espectro[col_lim].tolist()
    estados = df_espectro["Estado_I" if tipo == "corriente" else "Estado_V"].tolist() if ("Estado_I" in df_espectro.columns) else [""] * len(vals)
    es_pares = df_espectro["Es_Par"].tolist() if "Es_Par" in df_espectro.columns else [False] * len(vals)

    cols = []
    for v, l, est, ep in zip(vals, lims, estados, es_pares):
        if v > l or "Crítico" in str(est):
            cols.append("#ef4444")
        elif ep and "Asimetría" in str(est):
            cols.append("#9333ea")
        elif v > l * 0.75 or "Alerta" in str(est):
            cols.append("#f59e0b")
        elif ep:
            cols.append("#6366f1")
        else:
            cols.append("#0284c7")

    max_y = max([5.0] + vals + lims)
    if tipo == "corriente" and "I_P95_Total (%)" in df_espectro.columns:
        hover_txt = [
            f"<b>{r['Orden']}</b> ({r['Secuencia']})<br>P95 (% I_L): <b>{r[col_val]:.2f}%</b><br>"
            f"P95 (% I₁): {r['I_P95_Total (%)']:.2f}%<br>Límite IEEE 519: {r[col_lim]:.1f}%<br>Estado: {r['Estado_I']}"
            for _, r in df_espectro.iterrows()
        ]
    else:
        hover_txt = [
            f"<b>{r['Orden']}</b><br>Medido P95: <b>{r[col_val]:.2f}%</b><br>Límite IEEE 519: {r[col_lim]:.1f}%<br>Estado: {r['Estado_V']}"
            for _, r in df_espectro.iterrows()
        ]

    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Medido P95 (% I_L)" if tipo == "corriente" else "Medido P95 (% V₁)",
        x=df_espectro["Orden"], y=vals,
        marker=dict(color=cols, line=dict(color="rgba(11,34,57,0.22)", width=0.8)),
        text=[f"<b>{v:.1f}%</b>" for v in vals],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=9.5, color="#0b2239"),
        hovertext=hover_txt,
        hoverinfo="text",
    ))
    fig.add_trace(go.Scatter(
        name="Límite Oficial IEEE 519-2022",
        x=df_espectro["Orden"], y=lims,
        mode="lines",
        line=dict(color="#0b2239", width=2.2, dash="dash", shape="hvh"),
        hovertemplate="<b>%{x}</b><br>Límite IEEE 519-2022: %{y:.1f}%<extra></extra>",
    ))
    if tipo != "corriente" and "Alerta_V_Sensible (%)" in df_espectro.columns:
        warns = df_espectro["Alerta_V_Sensible (%)"].tolist()
        if warns and warns[0] < lims[0]:
            fig.add_trace(go.Scatter(
                name=f"Alerta Preventiva ({warns[0]:.0f}%)",
                x=df_espectro["Orden"], y=warns,
                mode="lines",
                line=dict(color="#f59e0b", width=1.6, dash="dot", shape="hvh"),
                hovertemplate="<b>%{x}</b><br>Alerta preventiva: %{y:.1f}%<extra></extra>",
            ))
    fig.update_layout(
        title=dict(text=f"<b>{titulo}</b>", x=0.0, y=0.97, font=dict(size=13.5, color="#0b2239")),
        barcornerradius=6,
        bargap=0.26,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=375,
        margin=dict(l=48, r=20, t=68, b=58),
        yaxis=dict(title=y_lbl, range=[0, max_y * 1.30], gridcolor="#e2e8f0", zerolinecolor="#cbd5e1"),
        xaxis=dict(title="Orden Armónico (Pares H2, H4, H6 incluidos)", showgrid=False, showline=True, linecolor="#cbd5e1"),
        legend=dict(orientation="h", yanchor="top", y=-0.22, xanchor="center", x=0.5, font=dict(size=10.5)),
    )
    return fig


def grafica_composicion_potencias(potencias_detalle: dict):
    """Gráfica ejecutiva de barras redondeadas comparando P (Activa), Q (Reactiva), D (Distorsión) y S (Aparente)."""
    cats = [
        "Potencia Activa<br>(P — kW)",
        "Potencia Reactiva<br>(Q — kVAR)",
        "Distorsión Armónica<br>(D — kVAD)",
        "Potencia Aparente<br>(S — kVA)",
    ]
    vals_prom = [
        potencias_detalle["p_prom"],
        potencias_detalle["q_prom"],
        potencias_detalle["d_prom"],
        potencias_detalle["s_prom"],
    ]
    vals_pico = [
        potencias_detalle["p_pico"],
        potencias_detalle["q_pico"],
        potencias_detalle["d_pico"],
        potencias_detalle["s_pico"],
    ]
    max_y = max([10.0] + vals_prom + vals_pico)

    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Promedio (7 días)",
        x=cats, y=vals_prom,
        marker=dict(color="#0284c7", line=dict(color="#0369a1", width=0.9)),
        text=[f"<b>{v:.1f}</b>" for v in vals_prom],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=11, color="#0b2239"),
    ))
    fig.add_trace(go.Bar(
        name="En Pico de Demanda",
        x=cats, y=vals_pico,
        marker=dict(color="#0b2239", line=dict(color="#1e293b", width=0.9)),
        text=[f"<b>{v:.1f}</b>" for v in vals_pico],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=11, color="#0b2239"),
    ))
    fig.update_layout(
        title=dict(text="<b>Descomposición de Potencias: Activa (P), Reactiva (Q), Distorsión (D) y Aparente (S)</b>", x=0.0, y=0.97, font=dict(size=14, color="#0b2239")),
        barmode="group",
        bargap=0.28,
        bargroupgap=0.10,
        barcornerradius=8,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=355,
        margin=dict(l=46, r=20, t=66, b=58),
        yaxis=dict(title="Magnitud (kW / kVAR / kVAD / kVA)", range=[0, max_y * 1.24], gridcolor="#e2e8f0", zerolinecolor="#cbd5e1"),
        xaxis=dict(showgrid=False, showline=True, linecolor="#cbd5e1"),
        legend=dict(orientation="h", yanchor="top", y=-0.20, xanchor="center", x=0.5, font=dict(size=11)),
    )
    return fig


def grafica_perfil_potencia_fp(df: pd.DataFrame, potencia_contratada_kw: float = 0.0):
    """Perfil de 7 días de Potencia Activa (kW), Aparente (kVA) y Factor de Potencia con franjas de Generador."""
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12,
        row_heights=[0.60, 0.40],
        subplot_titles=("Perfil de Demanda: Potencia Activa (kW) vs. Aparente (kVA)", "Factor de Potencia Real (FP) vs. Desplazamiento cos(φ)")
    )
    fig.add_trace(go.Scatter(
        x=df["timestamp"], y=df["s_kva"], mode="lines",
        name="Potencia Aparente (kVA)",
        line=dict(color="#94a3b8", width=1.8, dash="dot"),
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=df["timestamp"], y=df["p_kw"], mode="lines",
        name="Potencia Activa (kW)",
        line=dict(color="#0284c7", width=2.3),
        fill="tozeroy", fillcolor="rgba(2, 132, 199, 0.12)",
    ), row=1, col=1)

    if potencia_contratada_kw > 0:
        fig.add_hline(
            y=potencia_contratada_kw, line_dash="dash", line_color="#ef4444",
            annotation_text=f"Contratada ({potencia_contratada_kw:.0f} kW)",
            annotation_font=dict(size=10, color="#dc2626"),
            row=1, col=1
        )

    fig.add_trace(go.Scatter(
        x=df["timestamp"], y=df["cos_phi"], mode="lines",
        name="cos(φ) Desplazamiento",
        line=dict(color="#10b981", width=2.0),
    ), row=2, col=1)
    fig.add_trace(go.Scatter(
        x=df["timestamp"], y=df["fp"], mode="lines",
        name="FP Verdadero (con armónicos)",
        line=dict(color="#0b2239", width=2.2),
    ), row=2, col=1)
    fig.add_hline(
        y=0.90, line_dash="dash", line_color="#ef4444",
        annotation_text="Umbral Penalización (0.90)",
        annotation_font=dict(size=10, color="#dc2626"),
        row=2, col=1
    )

    _agregar_franjas_generador(fig, df, row=1, col=1)
    _agregar_franjas_generador(fig, df, row=2, col=1)

    fig.update_yaxes(title_text="kW / kVA", gridcolor="#e2e8f0", row=1, col=1)
    fig.update_yaxes(title_text="FP / cos(φ)", range=[0.60, 1.02], gridcolor="#e2e8f0", row=2, col=1)
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=520,
        margin=dict(l=52, r=24, t=46, b=78),
        legend=dict(orientation="h", yanchor="top", y=-0.13, xanchor="center", x=0.5, font=dict(size=11)),
        hovermode="x unified",
    )
    return fig


def grafica_voltajes_corrientes_desbalance(df: pd.DataFrame, v_nom: float = 480.0):
    """Tendencia de 7 días de Voltajes L-L, Desequilibrio NEMA MG-1 y Corrientes de Fase + Neutro."""
    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.10,
        subplot_titles=(
            f"Tensiones Línea-Línea (V) — Nominal {v_nom:.0f} V (±5% / ±10%)",
            "Desequilibrio de Tensión (% NEMA MG-1) y Desbalance de Corriente (%)",
            "Corrientes por Fase (L1, L2, L3) y Corriente de Neutro (I_N)",
        )
    )
    # 1. Voltajes
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["v_l1_l2"], mode="lines", name="V L1-L2", line=dict(color="#0284c7", width=1.8)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["v_l2_l3"], mode="lines", name="V L2-L3", line=dict(color="#10b981", width=1.8)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["v_l3_l1"], mode="lines", name="V L3-L1", line=dict(color="#f59e0b", width=1.8)), row=1, col=1)
    fig.add_hline(y=v_nom * 0.90, line_dash="dot", line_color="#ef4444", row=1, col=1)
    fig.add_hline(y=v_nom * 1.07, line_dash="dot", line_color="#ef4444", row=1, col=1)

    # 2. Desbalances
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["deseq_v_pct"], mode="lines", name="Desequilibrio V (%)", line=dict(color="#ef4444", width=2.2)), row=2, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["deseq_i_pct"], mode="lines", name="Desbalance I (%)", line=dict(color="#8b5cf6", width=1.8)), row=2, col=1)
    fig.add_hline(y=2.0, line_dash="dash", line_color="#ef4444", annotation_text="NEMA 2% (V)", annotation_font=dict(size=9.5, color="#dc2626"), row=2, col=1)

    # 3. Corrientes + Neutro
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["i_l1"], mode="lines", name="I L1 (A)", line=dict(color="#0284c7", width=1.7)), row=3, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["i_l2"], mode="lines", name="I L2 (A)", line=dict(color="#10b981", width=1.7)), row=3, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["i_l3"], mode="lines", name="I L3 (A)", line=dict(color="#f59e0b", width=1.7)), row=3, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["i_n"], mode="lines", name="I Neutro (A)", line=dict(color="#dc2626", width=2.2, dash="dash")), row=3, col=1)

    for r_i in (1, 2, 3):
        _agregar_franjas_generador(fig, df, row=r_i, col=1)

    fig.update_yaxes(title_text="Voltios (V)", gridcolor="#e2e8f0", row=1, col=1)
    fig.update_yaxes(title_text="Desbalance (%)", gridcolor="#e2e8f0", row=2, col=1)
    fig.update_yaxes(title_text="Amperios (A)", gridcolor="#e2e8f0", row=3, col=1)
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=680,
        margin=dict(l=52, r=24, t=46, b=82),
        legend=dict(orientation="h", yanchor="top", y=-0.10, xanchor="center", x=0.5, font=dict(size=10.5)),
        hovermode="x unified",
    )
    return fig

# ==============================================================================
# GRÁFICAS AVANZADAS: CURVA ITIC / CBEMA, MAPA DE CALOR 7x24 Y ANÁLISIS FINANCIERO
# ==============================================================================

def grafica_curva_itic(df_eventos: pd.DataFrame):
    """
    Grafica la curva oficial ITIC (CBEMA) en escala logarítmica de tiempo (0.001 s a 1000 s)
    con zonas sombreadas y los eventos registrados en planta (Sags, Swells, Cortes).
    """
    # Envolvente superior ITIC (límite de sobretensión — Zona Prohibida)
    t_hi = [0.001, 0.003, 0.003, 0.5, 0.5, 10.0, 10.0, 1000.0]
    v_hi = [200.0, 200.0, 140.0, 120.0, 120.0, 120.0, 110.0, 110.0]

    # Envolvente inferior ITIC (límite de subtensión — Zona de Disparo / Sin Daño)
    t_lo = [0.001, 0.02, 0.02, 0.5, 0.5, 10.0, 10.0, 1000.0]
    v_lo = [0.0,   0.0,  70.0, 70.0, 80.0, 80.0, 90.0, 90.0]

    fig = go.Figure()

    # Sombreado Zona Prohibida (arriba de v_hi hasta 220%)
    fig.add_trace(go.Scatter(
        x=t_hi + t_hi[::-1],
        y=v_hi + [220.0] * len(t_hi),
        fill="toself",
        fillcolor="rgba(239, 68, 68, 0.12)",
        line=dict(width=0),
        name="Zona Prohibida (Sobretensión)",
        hoverinfo="skip",
    ))

    # Sombreado Zona Tolerable (entre v_lo y v_hi)
    t_grid = [0.001, 0.003, 0.02, 0.5, 10.0, 1000.0]
    v_hi_g = [200.0, 140.0, 140.0, 120.0, 110.0, 110.0]
    v_lo_g = [0.0,   0.0,   70.0,  80.0,  90.0,  90.0]
    fig.add_trace(go.Scatter(
        x=t_grid + t_grid[::-1],
        y=v_hi_g + v_lo_g[::-1],
        fill="toself",
        fillcolor="rgba(16, 185, 129, 0.10)",
        line=dict(width=0),
        name="Zona Tolerable (Sin Interrupción)",
        hoverinfo="skip",
    ))

    # Sombreado Zona Disparo (debajo de v_lo hasta 0%)
    fig.add_trace(go.Scatter(
        x=t_lo + t_lo[::-1],
        y=v_lo + [0.0] * len(t_lo),
        fill="toself",
        fillcolor="rgba(245, 158, 11, 0.14)",
        line=dict(width=0),
        name="Zona Sin Daño (Riesgo Disparo VFD/PLC)",
        hoverinfo="skip",
    ))

    # Líneas nítidas ITIC
    fig.add_trace(go.Scatter(
        x=t_hi, y=v_hi, mode="lines",
        name="Límite Superior ITIC",
        line=dict(color="#dc2626", width=2.4),
        hovertemplate="Límite Sup. ITIC: %{y:.0f}% @ %{x:.3f}s<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=t_lo, y=v_lo, mode="lines",
        name="Límite Inferior ITIC",
        line=dict(color="#d97706", width=2.4),
        hovertemplate="Límite Inf. ITIC: %{y:.0f}% @ %{x:.3f}s<extra></extra>",
    ))
    fig.add_hline(y=100.0, line_dash="dot", line_color="#64748b", line_width=1.2)

    # Eventos medidos en planta (excluyendo transferencias puras para claridad, o en azul)
    if df_eventos is not None and not df_eventos.empty and "Duración (s)" in df_eventos.columns:
        df_v_ev = df_eventos[df_eventos["Tipo"].isin(["Hueco (Sag)", "Sobretensión (Swell)", "Interrupción"])].copy()
        if not df_v_ev.empty:
            colors_ev = [
                "#ef4444" if "Prohibida" in str(z) else ("#f59e0b" if "Disparo" in str(z) else "#0284c7")
                for z in df_v_ev["Zona ITIC"]
            ]
            hover_txt = [
                f"<b>{r['Tipo']}</b><br>Fecha: {str(r['Fecha/Hora'])[:16]}<br>"
                f"Voltaje: {r['Magnitud (%Vnom)']}% ({r['Voltaje (V)']} V)<br>"
                f"Duración est.: {r['Duración (s)']} s<br>Estado: {r['Zona ITIC']}"
                for _, r in df_v_ev.iterrows()
            ]
            fig.add_trace(go.Scatter(
                x=df_v_ev["Duración (s)"].clip(lower=0.001, upper=900.0),
                y=df_v_ev["Magnitud (%Vnom)"].clip(lower=0.0, upper=215.0),
                mode="markers+text",
                name="Eventos Medidos en Planta",
                marker=dict(size=12, color=colors_ev, symbol="diamond", line=dict(color="#0b2239", width=1.4)),
                text=[f"{r['Magnitud (%Vnom)']:.0f}%" for _, r in df_v_ev.iterrows()],
                textposition="top center",
                textfont=dict(size=10, color="#0b2239"),
                hovertext=hover_txt,
                hoverinfo="text",
            ))

    fig.update_layout(
        title=dict(
            text="<b>Curva ITIC / CBEMA — Tolerancia de Equipos Electrónicos (VFDs y PLCs)</b>",
            x=0.0, y=0.97, font=dict(size=14, color="#0b2239")
        ),
        xaxis=dict(
            type="log",
            title="Duración del Evento (segundos — escala logarítmica)",
            range=[-3, 3],
            gridcolor="#e2e8f0",
            tickvals=[0.001, 0.01, 0.1, 1, 10, 100, 1000],
            ticktext=["1 ms", "10 ms", "0.1 s", "1 s", "10 s", "100 s", "1000 s"],
        ),
        yaxis=dict(
            title="Tensión (% del Nominal)",
            range=[0, 180],
            ticksuffix="%",
            gridcolor="#e2e8f0",
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=430,
        margin=dict(l=54, r=22, t=64, b=82),
        legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="center", x=0.5, font=dict(size=10.5)),
    )
    return fig


def grafica_mapa_calor_7x24(piv_df: pd.DataFrame, titulo: str, unidad: str = "kW", colorscale: str = "YlOrRd", reversescale: bool = False):
    """Mapa de Calor 7 días × 24 horas para detectar picos horarios y carga fantasma nocturna/fin de semana."""
    z_vals = piv_df.values
    x_hrs = [f"{int(h):02d}h" for h in piv_df.columns]
    y_dias = list(piv_df.index)

    if unidad == "FP":
        txt_vals = [[f"{v:.2f}" if pd.notna(v) else "" for v in row] for row in z_vals]
        fmt_hover = "%{y} %{x}<br>Valor: %{z:.3f}<extra></extra>"
    else:
        txt_vals = [[f"{v:.0f}" if pd.notna(v) else "" for v in row] for row in z_vals]
        fmt_hover = f"%{{y}} %{{x}}<br>Valor: %{{z:.1f}} {unidad}<extra></extra>"

    fig = go.Figure(data=go.Heatmap(
        z=z_vals,
        x=x_hrs,
        y=y_dias,
        text=txt_vals,
        texttemplate="%{text}",
        textfont=dict(size=9.5),
        colorscale=colorscale,
        reversescale=reversescale,
        hovertemplate=fmt_hover,
        colorbar=dict(title=unidad, thickness=14, len=0.88),
        xgap=2,
        ygap=2,
    ))
    fig.update_layout(
        title=dict(text=f"<b>{titulo}</b>", x=0.0, y=0.97, font=dict(size=14, color="#0b2239")),
        xaxis=dict(title="Hora del Día (00h – 23h)", side="bottom", tickfont=dict(size=10)),
        yaxis=dict(autorange="reversed", tickfont=dict(size=11)),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#ffffff",
        height=355,
        margin=dict(l=46, r=24, t=58, b=46),
    )
    return fig


def grafica_desglose_ahorros_financieros(fin_res: dict):
    """Gráfica de barras redondeadas con el desglose de ahorros anuales recuperables por medida."""
    m = f"{fin_res['moneda']} " if len(str(fin_res["moneda"])) > 1 else fin_res["moneda"]
    cats = [
        "Penalización<br>Reactiva (FP)",
        "Pérdidas I²R<br>(Armónicos + FP)",
        "Recorte Pico<br>Demanda (kW)",
        "Reducción Carga<br>Fantasma",
    ]
    vals = [
        fin_res["ahorro_reactiva_yr"],
        fin_res["ahorro_perdidas_yr"],
        fin_res["ahorro_demanda_yr"],
        fin_res["ahorro_fantasma_yr"],
    ]
    colors = ["#0284c7", "#0b2239", "#10b981", "#f59e0b"]
    max_y = max([100.0] + vals)

    fig = go.Figure(go.Bar(
        x=cats, y=vals,
        marker=dict(color=colors, line=dict(color="rgba(11,34,57,0.22)", width=0.9)),
        text=[f"<b>{m}{v:,.0f}</b>" for v in vals],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=11.5, color="#0b2239"),
        hovertemplate=f"<b>%{{x}}</b><br>Ahorro anual: {m}%{{y:,.0f}}<extra></extra>",
    ))
    fig.update_layout(
        title=dict(text=f"<b>Ahorro Anual Bruto Recuperable por Concepto ({m}{fin_res['ahorro_bruto_yr']:,.0f}/año)</b>", x=0.0, y=0.97, font=dict(size=14, color="#0b2239")),
        barcornerradius=8,
        bargap=0.34,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=345,
        margin=dict(l=52, r=20, t=64, b=46),
        yaxis=dict(title=f"Ahorro Anual ({m})", range=[0, max_y * 1.25], gridcolor="#e2e8f0"),
        xaxis=dict(showgrid=False, showline=True, linecolor="#cbd5e1"),
    )
    return fig


def grafica_flujo_caja_financiero(fin_res: dict):
    """Flujo de caja neto por año y curva acumulada mostrando el punto exacto de Payback."""
    m = f"{fin_res['moneda']} " if len(str(fin_res["moneda"])) > 1 else fin_res["moneda"]
    df_f = fin_res["df_flujo"]
    bar_cols = ["#ef4444" if v < 0 else "#10b981" for v in df_f["Flujo Neto"]]

    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Flujo Neto Anual",
        x=df_f["Año"], y=df_f["Flujo Neto"],
        marker=dict(color=bar_cols, line=dict(color="rgba(11,34,57,0.2)", width=0.8)),
        text=[f"<b>{m}{v:,.0f}</b>" for v in df_f["Flujo Neto"]],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=10, color="#0b2239"),
    ))
    fig.add_trace(go.Scatter(
        name="Flujo de Caja Acumulado",
        x=df_f["Año"], y=df_f["Flujo Acumulado"],
        mode="lines+markers+text",
        line=dict(color="#0b2239", width=3.0),
        marker=dict(size=8, color="#0284c7", line=dict(color="#0b2239", width=1.5)),
        text=[f"{m}{v:,.0f}" for v in df_f["Flujo Acumulado"]],
        textposition="top center",
        textfont=dict(size=9.5, color="#0369a1"),
    ))
    fig.add_hline(y=0, line_dash="dash", line_color="#64748b", line_width=1.4)

    pb_txt = f"Payback: {fin_res['payback_meses']:.1f} meses ({fin_res['payback_anios']:.2f} años)" if fin_res["payback_meses"] else "Sin recuperación en horizonte"
    y_min = min(float(df_f["Flujo Neto"].min()), float(df_f["Flujo Acumulado"].min()))
    y_max = max(float(df_f["Flujo Neto"].max()), float(df_f["Flujo Acumulado"].max()))
    pad = max(1000.0, (y_max - y_min) * 0.22)

    fig.update_layout(
        title=dict(text=f"<b>Proyección de Flujo de Caja y Retorno de Inversión — {pb_txt}</b>", x=0.0, y=0.97, font=dict(size=14, color="#0b2239")),
        barcornerradius=7,
        bargap=0.35,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=370,
        margin=dict(l=58, r=24, t=64, b=72),
        yaxis=dict(title=f"Flujo ({m})", range=[y_min - pad, y_max + pad], gridcolor="#e2e8f0"),
        xaxis=dict(showgrid=False, showline=True, linecolor="#cbd5e1"),
        legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="center", x=0.5, font=dict(size=11)),
    )
    return fig


def grafica_comparativa_antes_despues(res_antes: dict, res_sim: dict, res_post: dict | None = None):
    """
    Gráfica comparativa en 2 paneles:
      - Izquierda: Índices de Salud y Eficiencia (PQI %, FP Real %, cos(φ) %)
      - Derecha: Distorsiones y Desbalances (THD_V %, THD_I %, Deseq. V %, Factor K)
    Soporta 2 series (Actual vs. Simulado Esperado) o 3 series (+ Medido Real Post-Mejora).
    """
    ra = res_antes["res_global"]
    rs = res_sim["res_global"]
    rp = res_post["res_global"] if res_post is not None else None

    fig = make_subplots(
        rows=1, cols=2,
        horizontal_spacing=0.10,
        subplot_titles=(
            "<b>Salud y Factor de Potencia (Mayor es Mejor)</b>",
            "<b>Armónicos, Desbalance y Estrés (Menor es Mejor)</b>",
        )
    )

    cats_izq = ["Índice PQI (%)", "FP Real (%)", "cos(φ) (%)"]
    v_izq_a = [round(res_antes["pqi"], 1), round(ra["fp_prom"] * 100.0, 1), round(ra["cos_phi_prom"] * 100.0, 1)]
    v_izq_s = [round(res_sim["pqi"], 1), round(rs["fp_prom"] * 100.0, 1), round(rs["cos_phi_prom"] * 100.0, 1)]

    cats_der = ["THD_V (%)", "THD_I (%)", "Deseq. V (%)", "Factor K"]
    v_der_a = [ra["thd_v_p95"], ra["thd_i_p95"], ra["deseq_v_p95"], ra["factor_k_p95"]]
    v_der_s = [rs["thd_v_p95"], rs["thd_i_p95"], rs["deseq_v_p95"], rs["factor_k_p95"]]

    # Serie 1: Actual (Antes)
    fig.add_trace(go.Bar(
        name="Actual (Antes)",
        x=cats_izq, y=v_izq_a,
        marker=dict(color="#ef4444", line=dict(color="#b91c1c", width=0.8)),
        text=[f"<b>{v:.1f}</b>" for v in v_izq_a],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=10, color="#991b1b"),
        legendgroup="antes",
    ), row=1, col=1)
    fig.add_trace(go.Bar(
        name="Actual (Antes)",
        x=cats_der, y=v_der_a,
        marker=dict(color="#ef4444", line=dict(color="#b91c1c", width=0.8)),
        text=[f"<b>{v:.1f}</b>" for v in v_der_a],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=10, color="#991b1b"),
        legendgroup="antes", showlegend=False,
    ), row=1, col=2)

    # Serie 2: Simulado (Propuesto)
    fig.add_trace(go.Bar(
        name="Simulado (Propuesto)",
        x=cats_izq, y=v_izq_s,
        marker=dict(color="#10b981", line=dict(color="#047857", width=0.8)),
        text=[f"<b>{v:.1f}</b>" for v in v_izq_s],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=10, color="#065f46"),
        legendgroup="sim",
    ), row=1, col=1)
    fig.add_trace(go.Bar(
        name="Simulado (Propuesto)",
        x=cats_der, y=v_der_s,
        marker=dict(color="#10b981", line=dict(color="#047857", width=0.8)),
        text=[f"<b>{v:.1f}</b>" for v in v_der_s],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=10, color="#065f46"),
        legendgroup="sim", showlegend=False,
    ), row=1, col=2)

    max_der = max([10.0] + v_der_a + v_der_s)

    # Serie 3 (opcional): Medido Real Post-Mejora
    if rp is not None:
        v_izq_p = [round(res_post["pqi"], 1), round(rp["fp_prom"] * 100.0, 1), round(rp["cos_phi_prom"] * 100.0, 1)]
        v_der_p = [rp["thd_v_p95"], rp["thd_i_p95"], rp["deseq_v_p95"], rp["factor_k_p95"]]
        max_der = max([max_der] + v_der_p)
        fig.add_trace(go.Bar(
            name="Medido Real (Post-Mejora)",
            x=cats_izq, y=v_izq_p,
            marker=dict(color="#0284c7", line=dict(color="#0369a1", width=0.8)),
            text=[f"<b>{v:.1f}</b>" for v in v_izq_p],
            textposition="outside", cliponaxis=False,
            textfont=dict(size=10, color="#075985"),
            legendgroup="post",
        ), row=1, col=1)
        fig.add_trace(go.Bar(
            name="Medido Real (Post-Mejora)",
            x=cats_der, y=v_der_p,
            marker=dict(color="#0284c7", line=dict(color="#0369a1", width=0.8)),
            text=[f"<b>{v:.1f}</b>" for v in v_der_p],
            textposition="outside", cliponaxis=False,
            textfont=dict(size=10, color="#075985"),
            legendgroup="post", showlegend=False,
        ), row=1, col=2)

    fig.update_yaxes(range=[0, 118], gridcolor="#e2e8f0", row=1, col=1)
    fig.update_yaxes(range=[0, max_der * 1.28], gridcolor="#e2e8f0", row=1, col=2)
    fig.update_xaxes(showgrid=False, showline=True, linecolor="#cbd5e1")
    fig.update_annotations(font=dict(size=12.5, color="#0b2239"))
    fig.update_layout(
        title=dict(
            text="<b>Impacto Técnico de las Mejoras: Estado Actual vs. Escenario Post-Mejora</b>",
            x=0.5, xanchor="center", font=dict(size=14.5, color="#0b2239")
        ),
        barmode="group",
        bargap=0.22,
        bargroupgap=0.08,
        barcornerradius=6,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=370,
        margin=dict(l=40, r=24, t=76, b=58),
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="center", x=0.5, font=dict(size=11.5)),
    )
    return fig


def grafica_ondas_antes_despues(ondas_antes: dict, ondas_sim: dict, titulo_instante: str = ""):
    """Compara la oscilografía Fourier Antes (distorsionada) vs. Después (mitigada) en el mismo instante pico."""
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.16,
        subplot_titles=(
            f"<b>Corriente:</b> Antes THD_I={ondas_antes['thd_i']:.1f}% (CF {ondas_antes['crest_i']:.2f})  →  Después THD_I={ondas_sim['thd_i']:.1f}% (CF {ondas_sim['crest_i']:.2f})",
            f"<b>Tensión:</b> Antes THD_V={ondas_antes['thd_v']:.1f}% (CF {ondas_antes['crest_v']:.2f})  →  Después THD_V={ondas_sim['thd_v']:.1f}% (CF {ondas_sim['crest_v']:.2f})",
        )
    )

    fig.add_trace(go.Scatter(
        x=ondas_antes["t_ms"], y=ondas_antes["i_real"], mode="lines",
        name="Corriente Actual (Antes)",
        line=dict(color="#ef4444", width=2.2, dash="dot"),
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=ondas_sim["t_ms"], y=ondas_sim["i_real"], mode="lines",
        name="Corriente Simulada (Después)",
        line=dict(color="#10b981", width=2.9),
        fill="tozeroy", fillcolor="rgba(16, 185, 129, 0.10)",
    ), row=1, col=1)

    fig.add_trace(go.Scatter(
        x=ondas_antes["t_ms"], y=ondas_antes["v_real"], mode="lines",
        name="Tensión Actual (Antes)",
        line=dict(color="#f59e0b", width=2.2, dash="dot"),
    ), row=2, col=1)
    fig.add_trace(go.Scatter(
        x=ondas_sim["t_ms"], y=ondas_sim["v_real"], mode="lines",
        name="Tensión Simulada (Después)",
        line=dict(color="#0284c7", width=2.8),
        fill="tozeroy", fillcolor="rgba(2, 132, 199, 0.08)",
    ), row=2, col=1)

    fig.update_yaxes(title_text="Corriente (A)", gridcolor="#e2e8f0", zerolinecolor="#94a3b8", row=1, col=1)
    fig.update_yaxes(title_text="Tensión (V)", gridcolor="#e2e8f0", zerolinecolor="#94a3b8", row=2, col=1)
    fig.update_xaxes(title_text="Tiempo (ms — 2 ciclos)", gridcolor="#e2e8f0", row=2, col=1)
    fig.update_annotations(font=dict(size=12, color="#0b2239"))
    fig.update_layout(
        title=dict(
            text=f"<b>Transformación de Formas de Onda (Antes vs. Después)</b> <span style='font-size:12px;color:#475569;'>({titulo_instante})</span>",
            x=0.0, y=0.98, xanchor="left", yanchor="top",
            font=dict(size=14, color="#0b2239")
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=490,
        margin=dict(l=58, r=24, t=70, b=82),
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="center", x=0.5, font=dict(size=11)),
        hovermode="x unified",
    )
    return fig


def grafica_espectro_antes_despues(
    df_esp_antes: pd.DataFrame,
    df_esp_sim: pd.DataFrame,
    tipo: str = "corriente",
    df_esp_post: pd.DataFrame | None = None,
):
    """Compara espectro armónico H3–H25 Antes vs. Simulado (y opcional Real Post) contra el límite IEEE 519."""
    if tipo == "corriente":
        col_val = "I_P95_TDD (%)" if "I_P95_TDD (%)" in df_esp_antes.columns else "I_P95_Total (%)"
        col_lim = "Limite_IEEE519_I (%)"
        titulo = "Espectro Armónico de Corriente (% I_L): Antes vs. Después"
        y_lbl = "% de Demanda Máx. (I_L — TDD)"
    else:
        col_val = "V_P95_Total (%)"
        col_lim = "Limite_IEEE519_V (%)"
        titulo = "Espectro Armónico de Tensión (P95): Antes vs. Después"
        y_lbl = "% de la Fundamental (V₁)"

    v_ant = df_esp_antes[col_val].tolist()
    v_sim = df_esp_sim[col_val].tolist()
    lims = df_esp_antes[col_lim].tolist()
    max_y = max([5.0] + v_ant + v_sim + lims)

    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Actual (Antes)",
        x=df_esp_antes["Orden"], y=v_ant,
        marker=dict(color="rgba(239, 68, 68, 0.78)", line=dict(color="#b91c1c", width=0.7)),
    ))
    fig.add_trace(go.Bar(
        name="Simulado (Después)",
        x=df_esp_sim["Orden"], y=v_sim,
        marker=dict(color="#10b981", line=dict(color="#047857", width=0.7)),
        text=[f"{v:.1f}%" for v in v_sim],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=9.5, color="#065f46"),
    ))
    if df_esp_post is not None:
        v_post = df_esp_post[col_val].tolist()
        max_y = max([max_y] + v_post)
        fig.add_trace(go.Bar(
            name="Medido Real (Post)",
            x=df_esp_post["Orden"], y=v_post,
            marker=dict(color="#0284c7", line=dict(color="#0369a1", width=0.7)),
        ))

    fig.add_trace(go.Scatter(
        name="Límite IEEE 519",
        x=df_esp_antes["Orden"], y=lims,
        mode="lines",
        line=dict(color="#0b2239", width=2.2, dash="dash", shape="hvh"),
    ))
    fig.update_layout(
        title=dict(text=f"<b>{titulo}</b>", x=0.0, y=0.97, font=dict(size=13.5, color="#0b2239")),
        barmode="group",
        bargap=0.22,
        barcornerradius=5,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=370,
        margin=dict(l=48, r=20, t=64, b=62),
        yaxis=dict(title=y_lbl, range=[0, max_y * 1.28], gridcolor="#e2e8f0"),
        xaxis=dict(title="Orden Armónico", showgrid=False, showline=True, linecolor="#cbd5e1"),
        legend=dict(orientation="h", yanchor="top", y=-0.22, xanchor="center", x=0.5, font=dict(size=11)),
    )
    return fig


def grafica_potencia_fp_antes_despues(df_antes: pd.DataFrame, df_sim: pd.DataFrame, potencia_contratada_kw: float = 0.0):
    """Compara la evolución de 7 días de Potencia Aparente (kVA) y Factor de Potencia Real (FP) Antes vs. Después."""
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.14,
        subplot_titles=(
            "<b>Demanda Aparente (kVA) — Liberación de Capacidad en Transformador / Generador</b>",
            "<b>Factor de Potencia Real (FP) — Antes vs. Post-Mejoras</b>",
        )
    )

    fig.add_trace(go.Scatter(
        x=df_antes["timestamp"], y=df_antes["s_kva"], mode="lines",
        name="Aparente Actual (kVA)",
        line=dict(color="#ef4444", width=1.8, dash="dot"),
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=df_sim["timestamp"], y=df_sim["s_kva"], mode="lines",
        name="Aparente Post-Mejoras (kVA)",
        line=dict(color="#10b981", width=2.3),
        fill="tozeroy", fillcolor="rgba(16, 185, 129, 0.10)",
    ), row=1, col=1)
    if potencia_contratada_kw > 0:
        fig.add_hline(
            y=potencia_contratada_kw, line_dash="dash", line_color="#0b2239", line_width=1.4,
            annotation_text=f"Pot. Contratada ({potencia_contratada_kw:.0f} kW)",
            annotation_position="top left", row=1, col=1
        )

    fig.add_trace(go.Scatter(
        x=df_antes["timestamp"], y=df_antes["fp"], mode="lines",
        name="FP Actual (Antes)",
        line=dict(color="#f59e0b", width=1.8, dash="dot"),
    ), row=2, col=1)
    fig.add_trace(go.Scatter(
        x=df_sim["timestamp"], y=df_sim["fp"], mode="lines",
        name="FP Simulado (Después)",
        line=dict(color="#0284c7", width=2.4),
    ), row=2, col=1)
    fig.add_hline(
        y=0.90, line_dash="dash", line_color="#dc2626", line_width=1.3,
        annotation_text="Límite Penalización (0.90)", annotation_position="bottom left", row=2, col=1
    )

    fig.update_yaxes(title_text="kVA", gridcolor="#e2e8f0", row=1, col=1)
    fig.update_yaxes(title_text="FP", range=[0.65, 1.03], gridcolor="#e2e8f0", row=2, col=1)
    fig.update_annotations(font=dict(size=12, color="#0b2239"))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=490,
        margin=dict(l=54, r=24, t=44, b=72),
        legend=dict(orientation="h", yanchor="top", y=-0.14, xanchor="center", x=0.5, font=dict(size=11)),
        hovermode="x unified",
    )
    return fig


def grafica_resonancia_escalones(analisis_res: dict, freq_nom: float = 60.0):
    """
    Visualiza el orden de resonancia paralela (h_r) de cada escalón del banco de capacitores estándar
    frente a las bandas peligrosas de armónicos activos (H3, H5, H7, H11, H13) y el punto seguro Detuned.
    """
    df_esc = analisis_res["df_escalones"]
    h_activos = analisis_res.get("h_activos", [5, 7, 11, 13])
    h_det = float(analisis_res.get("h_detuned_sug", 3.78))
    p_det = float(analisis_res.get("p_detuned_sug", 7.0))
    f_det = float(analisis_res.get("f_detuned_sug", round(freq_nom * h_det, 0)))

    hrs = df_esc["Orden Resonancia (h_r)"].tolist()
    labels = df_esc["Escalón"].tolist()
    qcs = df_esc["Q_c Conectada (kVAR)"].tolist()
    ests = df_esc["Estado"].tolist()
    frs = df_esc["Frecuencia f_r (Hz)"].tolist()

    cols = ["#ef4444" if "Crítico" in e else ("#f59e0b" if "Precaución" in e else "#10b981") for e in ests]
    max_x = max([15.0] + hrs) * 1.12

    fig = go.Figure()

    for h_ord in h_activos:
        fig.add_vrect(
            x0=h_ord - 0.50, x1=h_ord + 0.50,
            fillcolor="rgba(239, 68, 68, 0.14)",
            line=dict(color="rgba(220, 38, 38, 0.45)", width=1, dash="dot"),
            annotation_text=f"<b>H{h_ord}</b>",
            annotation_position="top",
            annotation_font=dict(size=10.5, color="#991b1b"),
            layer="below",
        )

    fig.add_vline(
        x=h_det,
        line=dict(color="#059669", width=2.4, dash="dash"),
        annotation_text=f"<b>Detuned p={p_det:.0f}% ({f_det:.0f} Hz)</b>",
        annotation_position="bottom right",
        annotation_font=dict(size=10, color="#047857"),
    )

    fig.add_trace(go.Scatter(
        x=hrs,
        y=labels,
        mode="markers+text",
        name="Orden h_r (Banco Estándar)",
        marker=dict(size=16, color=cols, symbol="diamond", line=dict(color="#0b2239", width=1.6)),
        text=[f"<b>h_r={hr:.2f}</b> ({qc:.0f} kVAR)" for hr, qc in zip(hrs, qcs)],
        textposition="top center",
        textfont=dict(size=10, color="#0b2239"),
        hovertemplate=(
            "<b>%{y}</b><br>Orden Resonancia h_r: <b>%{x:.2f}</b><br>"
            "Frecuencia f_r: %{customdata[0]:.1f} Hz<br>"
            "Q_c conectada: %{customdata[1]:.0f} kVAR<br>"
            "Estado: %{customdata[2]}<extra></extra>"
        ),
        customdata=list(zip(frs, qcs, ests)),
    ))

    fig.update_layout(
        title=dict(
            text=f"<b>Mapa de Resonancia Paralela (h_r = √(S_cc / Q_c))</b> — S_cc≈{analisis_res['scc_kva']:,.0f} kVA",
            x=0.0, y=0.97, font=dict(size=13.5, color="#0b2239"),
        ),
        xaxis=dict(title="Orden Armónico (h)", range=[1.5, max_x], gridcolor="#e2e8f0", dtick=1),
        yaxis=dict(title="Escalón del Banco", showgrid=True, gridcolor="#f1f5f9"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=340,
        margin=dict(l=110, r=24, t=64, b=52),
        showlegend=False,
    )
    return fig


def grafica_comparativa_mitigacion_hibrida(comp_hib: dict):
    """
    Gráfica comparativa de 2 paneles para los 3 escenarios de mitigación (A: Solo AHF, B: Híbrido, C: Pasivo):
      - Izquierda: Inversión (CAPEX) vs. Valor Actual Neto (VAN)
      - Derecha: Payback (meses) y TDD Residual (%) vs. cumplimiento IEEE 519-2022
    """
    m_raw = comp_hib["moneda"]
    m = f"{m_raw} " if len(str(m_raw)) > 1 else m_raw
    escs = comp_hib["escenarios"]
    nombres = [e["Escenario"].replace(" (Recomendado)", "<br>(Recomendado)") for e in escs]
    capex = [e["CAPEX Total"] for e in escs]
    vans = [e["VAN"] for e in escs]
    pbs = [e["Payback (meses)"] or 0.0 for e in escs]
    tdds = [e["TDD Residual (%)"] for e in escs]
    cumplen = [e["cumple_bool"] for e in escs]

    def _fmt_m(v: float) -> str:
        if abs(v) >= 1_000_000:
            return f"{m}{v/1_000_000:.2f}M"
        return f"{m}{v:,.0f}"

    fig = make_subplots(
        rows=1, cols=2,
        horizontal_spacing=0.12,
        subplot_titles=(
            f"<b>Inversión (CAPEX) vs. VAN ({m_raw})</b>",
            "<b>Payback (meses) y TDD Residual (%)</b>",
        ),
        specs=[[{"secondary_y": False}, {"secondary_y": True}]],
    )

    fig.add_trace(go.Bar(
        name=f"CAPEX Total ({m_raw})",
        x=nombres, y=capex,
        marker=dict(color="#0b2239", line=dict(color="#1e293b", width=0.8)),
        text=[f"<b>{_fmt_m(v)}</b>" for v in capex],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=9.5, color="#0b2239"),
    ), row=1, col=1)

    fig.add_trace(go.Bar(
        name=f"VAN Proyectado ({m_raw})",
        x=nombres, y=vans,
        marker=dict(color="#10b981", line=dict(color="#047857", width=0.8)),
        text=[f"<b>{_fmt_m(v)}</b>" for v in vans],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=9.5, color="#047857"),
    ), row=1, col=1)

    pb_cols = ["#0284c7", "#059669", "#f59e0b"]
    fig.add_trace(go.Bar(
        name="Payback (meses)",
        x=nombres, y=pbs,
        marker=dict(color=pb_cols, line=dict(color="rgba(11,34,57,0.25)", width=0.8)),
        text=[f"<b>{v:.1f} m</b>" for v in pbs],
        textposition="outside", cliponaxis=False,
        textfont=dict(size=10, color="#0b2239"),
    ), row=1, col=2, secondary_y=False)

    tdd_cols = ["#10b981" if ok else "#ef4444" for ok in cumplen]
    fig.add_trace(go.Scatter(
        name="TDD Residual (%)",
        x=nombres, y=tdds,
        mode="lines+markers+text",
        line=dict(color="#ef4444", width=2.4, dash="dot"),
        marker=dict(size=12, color=tdd_cols, line=dict(color="#0b2239", width=1.4)),
        text=[f"<b>{v:.1f}%</b>" for v in tdds],
        textposition="top center",
        textfont=dict(size=10.5, color="#991b1b"),
    ), row=1, col=2, secondary_y=True)

    max_l = max([1000.0] + capex + vans)
    max_pb = max([12.0] + pbs)
    max_tdd = max([12.0] + tdds)

    fig.update_yaxes(title_text=f"Monto ({m_raw})", range=[0, max_l * 1.28], gridcolor="#e2e8f0", row=1, col=1)
    fig.update_yaxes(title_text="Payback (meses)", range=[0, max_pb * 1.32], gridcolor="#e2e8f0", row=1, col=2, secondary_y=False)
    fig.update_yaxes(title_text="TDD Residual (%)", range=[0, max_tdd * 1.35], showgrid=False, row=1, col=2, secondary_y=True)
    fig.update_annotations(font=dict(size=12.5, color="#0b2239"))
    fig.update_layout(
        title=dict(
            text="<b>Comparativa Económica y Normativa: Solo AHF vs. Estrategia Híbrida vs. Pasivo</b>",
            x=0.5, xanchor="center", font=dict(size=14, color="#0b2239"),
        ),
        barmode="group",
        bargap=0.25,
        barcornerradius=6,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#f8fafc",
        height=375,
        margin=dict(l=58, r=52, t=72, b=72),
        legend=dict(orientation="h", yanchor="top", y=-0.20, xanchor="center", x=0.5, font=dict(size=10.5)),
    )
    return fig
