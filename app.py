import base64
import os
import importlib
import streamlit as st
import numpy as np
import pandas as pd
from datetime import datetime
import html
import re


def _md_to_html(txt: str) -> str:
    """Convierte negritas Markdown (**texto**) y saltos de línea a HTML limpio para tarjetas."""
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", str(txt or ""))
    return s.replace("  \n", "<br>").replace("\n", "<br>")


def _render_section_header(icon: str, title: str, subtitle: str = "") -> None:
    """Encabezado limpio y consistente para cada subsección del portal."""
    sub_html = f'<div class="ec-sec-sub">{subtitle}</div>' if subtitle else ""
    st.markdown(
        f'<div class="ec-sec-hdr">'
        f'<div class="ec-sec-title">{icon} {title}</div>'
        f'{sub_html}'
        f'</div>',
        unsafe_allow_html=True,
    )


def _render_kpi_grid(cards: list[tuple], min_width: int = 185) -> None:
    """
    Renderiza tarjetas KPI responsivas en cuadrícula HTML sin recortar números ni etiquetas con '...'.
    Cada tupla: (titulo, valor, subtitulo, color_acento, tono_badge)
    donde tono_badge puede ser 'ok', 'warn', 'crit' o 'info'.
    """
    badge_styles = {
        "ok":   ("#ecfdf5", "#047857"),
        "warn": ("#fffbeb", "#b45309"),
        "crit": ("#fef2f2", "#b91c1c"),
        "info": ("#f0f9ff", "#0369a1"),
    }
    html_items = []
    for item in cards:
        lbl, val, sub, acc = item[0], item[1], item[2], item[3]
        tono = item[4] if len(item) > 4 else "info"
        b_bg, b_fg = badge_styles.get(tono, badge_styles["info"])
        sub_html = (
            f'<div style="display:inline-block; background:{b_bg}; color:{b_fg}; '
            f'border-radius:8px; padding:3px 8px; font-size:0.74rem; font-weight:600; '
            f'line-height:1.3; margin-top:6px; white-space:normal; word-break:break-word;">{sub}</div>'
            if sub else ""
        )
        html_items.append(
            f'<div style="background:#ffffff; border:1px solid #e2e8f0; border-top:3px solid {acc}; '
            f'border-radius:12px; padding:12px 14px; box-shadow:0 2px 8px rgba(15,23,42,0.04); '
            f'display:flex; flex-direction:column; justify-content:space-between; min-width:0;">'
            f'<div style="color:#475569; font-size:0.78rem; font-weight:700; line-height:1.25; '
            f'white-space:normal; word-break:break-word;">{lbl}</div>'
            f'<div style="color:#0f172a; font-size:1.26rem; font-weight:800; line-height:1.2; '
            f'margin-top:5px; white-space:normal; word-break:break-word;">{val}</div>'
            f'<div>{sub_html}</div>'
            f'</div>'
        )
    st.markdown(
        f'<div style="display:grid; grid-template-columns:repeat(auto-fit, minmax({min_width}px, 1fr)); '
        f'gap:11px; margin:6px 0 14px 0;">{"".join(html_items)}</div>',
        unsafe_allow_html=True,
    )


def _limpiar_datos_post_pq(limpiar_uploader: bool = True) -> None:
    """Limpia los datos cargados de Verificación Post-Implementación."""
    for _k in (
        "pq_df_post_raw",
        "pq_post_archivo_nombre",
        "pq_last_post_sig",
        "pq_post_source_mode",
        "pq_post_uploader_had_file",
    ):
        st.session_state.pop(_k, None)
    if limpiar_uploader:
        st.session_state["pq_uploader_post_rev"] = int(st.session_state.get("pq_uploader_post_rev", 0)) + 1


def _limpiar_datos_pq(incluir_post: bool = True, limpiar_uploader: bool = True) -> None:
    """Limpia el estudio de Calidad de Energía cargado y reinicia sus estados derivados."""
    for _k in (
        "pq_df_raw",
        "pq_archivo_nombre",
        "pq_last_upload_sig",
        "pq_source_mode",
        "pq_uploader_had_file",
        "sim_defaults_sig",
        "sim_force_reset_rec",
        "fin_init_sig",
        "fin_sync_from_sim",
        "fin_apply_escenario",
        "sim_apply_escenario",
        "fin_force_preset",
    ):
        st.session_state.pop(_k, None)
    if limpiar_uploader:
        st.session_state["pq_uploader_rev"] = int(st.session_state.get("pq_uploader_rev", 0)) + 1
    if incluir_post:
        _limpiar_datos_post_pq(limpiar_uploader=limpiar_uploader)


def _limpiar_eval_activo() -> None:
    """Limpia el último resultado de Evaluación de Activos en pantalla."""
    for _k in ("ultimo_resultado", "ultimo_equipo_eval", "ultimas_mediciones_eval", "ultimo_es_rapido"):
        st.session_state.pop(_k, None)
    st.session_state["eval_uploader_rev"] = int(st.session_state.get("eval_uploader_rev", 0)) + 1


def _get_user_role(user: dict | None) -> str:
    """Retorna el rol normalizado: 'superadmin', 'admin_interno' o 'usuario'."""
    if not user:
        return "usuario"
    if (user.get("username") or "").strip().lower() == "admin":
        return "superadmin"
    r = (user.get("role") or "usuario").strip().lower()
    return r if r in ("superadmin", "admin_interno", "usuario") else "usuario"


def _render_tabla_accesos(logs_list: list[dict], max_height: int = 340) -> None:
    """Renderiza el historial de accesos con estilo corporativo azul marino (sin departamentos)."""
    cols = ["id", "username", "name", "date", "time"]
    th_html = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    rows_html = []
    for item in logs_list:
        tds = "".join(f"<td>{html.escape(str(item.get(c, '')))}</td>" for c in cols)
        rows_html.append(f"<tr>{tds}</tr>")
    tbl = (
        f'<div class="ec-audit-wrap" style="max-height:{max_height}px;">'
        f'<table class="ec-audit-table">'
        f'<thead><tr>{th_html}</tr></thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        f'</table></div>'
    )
    st.markdown(tbl, unsafe_allow_html=True)


def _limpiar_sesion_usuario() -> None:
    """Cierra la sesión y limpia los estados sensibles / archivos cargados en pantalla."""
    for _k in (
        "authenticated",
        "current_user",
        "show_users_passwords",
        "edit_user_pwd_target",
        "edit_admin_pwd_open",
        "confirm_del_user",
        "admin_usr_msg",
        "admin_usr_err",
        "seccion_activa",
    ):
        st.session_state.pop(_k, None)
    for _k in list(st.session_state.keys()):
        if _k.startswith(("inp_rst_pwd_", "chk_show_rst_pwd_", "inp_adm_pwd_", "chk_show_adm_pwd")):
            st.session_state.pop(_k, None)
    _limpiar_eval_activo()
    _limpiar_datos_pq(incluir_post=True, limpiar_uploader=True)


def _buscar_ruta_logo() -> str | None:
    """Localiza el logo oficial de Energy & Control junto a app.py o en el directorio actual."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    nombres = (
        "logo_energy_control.png",
        "logo_energy_control.jpeg",
        "logo_energy_control.jpg",
        "logo_energy_control.webp",
    )
    for carpeta in (base_dir, os.getcwd()):
        for nom in nombres:
            cand = os.path.join(carpeta, nom)
            if os.path.isfile(cand):
                return cand
    return None


def _logo_to_data_uri(ruta_logo_img: str | None) -> str | None:
    """Convierte el archivo de logo a Data URI base64 para incrustarlo con estilo limpio."""
    if not ruta_logo_img or not os.path.isfile(ruta_logo_img):
        return None
    try:
        ext = os.path.splitext(ruta_logo_img)[1].lower().lstrip(".")
        mime = "image/png" if ext == "png" else ("image/webp" if ext == "webp" else "image/jpeg")
        with open(ruta_logo_img, "rb") as f_img:
            b64 = base64.b64encode(f_img.read()).decode("ascii")
        return f"data:{mime};base64,{b64}"
    except Exception:
        return None


def _render_auth_screen(ruta_logo_img: str | None) -> None:
    """Pantalla previa de Inicio de Sesión y Creación de Cuenta (solo logo a la izquierda, sin departamentos)."""
    st.markdown("""
        <style>
        section[data-testid="stSidebar"] { display: none !important; }
        [data-testid="collapsedControl"] { display: none !important; }
        .stApp, [data-testid="stAppViewContainer"] {
            background-color: #ffffff !important;
        }
        .block-container {
            padding-top: 3.6rem !important;
            padding-bottom: 2.6rem !important;
            max-width: 1080px !important;
        }
        .ec-auth-logo-wrap {
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 16px 12px;
        }
        .ec-auth-logo-wrap img {
            max-width: 440px;
            width: 100%;
            height: auto;
            display: block;
        }
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background-color: #ffffff !important;
            border: 1px solid #e2e8f0 !important;
            border-radius: 14px !important;
            box-shadow: 0 8px 26px rgba(11, 34, 57, 0.08) !important;
        }
        button[kind="primary"],
        button[kind="primaryFormSubmit"],
        button[data-testid="stBaseButton-primary"],
        button[data-testid="stBaseButton-primaryFormSubmit"] {
            background: linear-gradient(135deg, #0b2239 0%, #0284c7 100%) !important;
            border: none !important;
            color: #ffffff !important;
            border-radius: 10px !important;
            font-weight: 700 !important;
            box-shadow: 0 3px 10px rgba(2, 132, 199, 0.24) !important;
        }
        button[kind="primary"]:hover,
        button[kind="primaryFormSubmit"]:hover,
        button[data-testid="stBaseButton-primary"]:hover,
        button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
            filter: brightness(1.07);
            box-shadow: 0 5px 14px rgba(2, 132, 199, 0.32) !important;
        }
        </style>
    """, unsafe_allow_html=True)

    logo_uri = _logo_to_data_uri(ruta_logo_img)
    col_izq, col_der = st.columns([1.05, 1.0], gap="large", vertical_alignment="center")

    with col_izq:
        if logo_uri:
            st.markdown(
                f'<div class="ec-auth-logo-wrap">'
                f'<img src="{logo_uri}" alt="Energy & Control" />'
                f'</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="ec-auth-logo-wrap" style="flex-direction:column; text-align:center;">'
                '<div style="font-size:2.4rem; font-weight:900; color:#0b2239;">⚡ Energy &amp; Control</div>'
                '<div style="font-size:0.95rem; font-weight:700; color:#0284c7; margin-top:4px;">INGENIERÍA • AUTOMATIZACIÓN • DIAGNÓSTICO</div>'
                '</div>',
                unsafe_allow_html=True,
            )

    with col_der:
        with st.container(border=True):
            tab_login, tab_reg = st.tabs(["🔐 Iniciar Sesión", "📝 Crear Cuenta"])

            with tab_login:
                st.subheader("Bienvenido de nuevo")
                st.caption("Ingresa tu usuario y contraseña para acceder.")
                logout_msg = st.session_state.pop("auth_logout_msg", None)
                if logout_msg:
                    st.info(logout_msg)

                with st.form("form_login_ec"):
                    u_login = st.text_input("Usuario", placeholder="Ej. J.Perez")
                    p_login = st.text_input("Contraseña", type="password", placeholder="••••")
                    submitted = st.form_submit_button("Iniciar Sesión", type="primary", use_container_width=True)
                    if submitted:
                        if not (u_login or "").strip() or not (p_login or "").strip():
                            st.error("Ingresa usuario y contraseña.")
                        else:
                            user_match = db.authenticate_user(u_login, p_login)
                            if user_match:
                                db.log_login(user_match)
                                st.session_state["current_user"] = user_match
                                st.session_state["authenticated"] = True
                                st.session_state["seccion_activa"] = "⚡ Calidad de Energía (Main / ATS)"
                                st.rerun()
                            else:
                                st.error("Usuario o contraseña incorrectos.")

            with tab_reg:
                st.subheader("Crear una cuenta")
                st.caption("Tu usuario se genera automáticamente con la inicial de tu nombre y tu primer apellido.")

                if st.session_state.pop("limpiar_reg_ec", False):
                    st.session_state["reg_ec_nombre"] = ""
                    st.session_state["reg_ec_user"] = ""
                    st.session_state["reg_ec_pin"] = ""
                    st.session_state["reg_ec_cod"] = ""

                reg_ok_msg = st.session_state.pop("reg_ec_ok_msg", None)
                if reg_ok_msg:
                    st.success(reg_ok_msg)

                r_nombre = st.text_input(
                    "Nombre Completo *",
                    placeholder="Ej. Juan Pérez",
                    key="reg_ec_nombre",
                )
                usuario_generado = db.generar_usuario_desde_nombre(r_nombre)
                st.session_state["reg_ec_user"] = usuario_generado

                st.text_input(
                    "Usuario (Automático)",
                    disabled=True,
                    placeholder="Se generará como N.Apellido (ej. J.Perez)",
                    key="reg_ec_user",
                )
                r_pin = st.text_input(
                    "Contraseña (4 dígitos) *",
                    type="password",
                    max_chars=4,
                    placeholder="••••",
                    key="reg_ec_pin",
                )
                st.caption("• Exactamente 4 dígitos numéricos (ej. 4829).")

                exigir_cod = (db.get_app_config("exigir_codigo_inv", "0") == "1")
                r_cod_inv = ""
                if exigir_cod:
                    r_cod_inv = st.text_input(
                        "🔑 Código de Invitación *",
                        type="password",
                        placeholder="Solicítalo al Administrador",
                        key="reg_ec_cod",
                    )

                if st.button("Registrar Cuenta", type="primary", use_container_width=True, key="btn_reg_ec"):
                    if exigir_cod:
                        cod_ok = db.get_app_config("codigo_invitacion", "EC2026").strip()
                        if (r_cod_inv or "").strip() != cod_ok:
                            st.error("❌ Código de invitación incorrecto. Solicítalo al Administrador.")
                            st.stop()
                    ok_r, msg_r = db.register_user(usuario_generado, r_pin, r_nombre, role="usuario", exigir_pin_4_digitos=True)
                    if ok_r:
                        st.session_state["limpiar_reg_ec"] = True
                        st.session_state["reg_ec_ok_msg"] = f"✅ ¡Cuenta '{usuario_generado}' creada correctamente! Ya puedes pasar a Iniciar Sesión."
                        st.rerun()
                    else:
                        st.error(f"⚠️ {msg_r}")


import database as db
import diagnostic_engine as de
import pq_analyzer as pq
import charts
import exporter

importlib.reload(db)
importlib.reload(de)
importlib.reload(pq)
importlib.reload(charts)
importlib.reload(exporter)

st.set_page_config(
    page_title="Energy & Control | Diagnóstico Predictivo y Calidad de Energía",
    page_icon="⚡",
    layout="wide"
)

db.init_db()

# --- ESTILOS VISUALES CORPORATIVOS (JERARQUÍA CLARA Y ESPACIADO EQUILIBRADO) ---
st.markdown("""
    <style>
    .stApp, [data-testid="stAppViewContainer"] {
        background-color: #f4f7fb;
    }
    .block-container {
        padding-top: 1.05rem;
        padding-bottom: 2rem;
        max-width: 1480px;
    }

    /* Cabecera ejecutiva compacta y contextual */
    .hero-banner {
        background:
            linear-gradient(90deg, rgba(255,255,255,0.04) 1px, transparent 1px),
            linear-gradient(rgba(255,255,255,0.04) 1px, transparent 1px),
            linear-gradient(135deg, #0b2239 0%, #143a56 58%, #0f5f68 100%);
        background-size: 22px 22px, 22px 22px, 100% 100%;
        padding: 0.95rem 1.4rem;
        border-radius: 13px;
        color: white;
        margin-bottom: 0.85rem;
        box-shadow: 0 5px 16px rgba(11, 34, 57, 0.14);
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        flex-wrap: wrap;
    }
    .hero-banner h1 {
        color: #ffffff;
        margin: 0.15rem 0 0.15rem 0;
        font-size: 1.38rem;
        font-weight: 800;
        line-height: 1.2;
    }
    .hero-banner p {
        color: #d6eaf8;
        margin: 0;
        font-size: 0.85rem;
    }
    .hero-badge {
        display: inline-block;
        background-color: rgba(255, 255, 255, 0.14);
        border: 1px solid rgba(255, 255, 255, 0.22);
        padding: 0.24rem 0.78rem;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 700;
        letter-spacing: 0.4px;
        color: #f8fafc;
        white-space: nowrap;
    }

    /* Encabezados de sección consistentes */
    .ec-sec-hdr {
        border-left: 4px solid #0284c7;
        padding: 2px 0 2px 12px;
        margin: 4px 0 12px 0;
    }
    .ec-sec-title {
        font-size: 1.08rem;
        font-weight: 800;
        color: #0b2239;
        line-height: 1.25;
    }
    .ec-sec-sub {
        font-size: 0.84rem;
        color: #475569;
        margin-top: 2px;
    }

    /* Cinta de estado del estudio cargado */
    .ec-status-ribbon {
        background: #ffffff;
        border: 1px solid #cbd5e1;
        border-left: 5px solid #10b981;
        border-radius: 11px;
        padding: 10px 15px;
        margin-bottom: 10px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 8px 14px;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
    }
    .ec-pill {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        padding: 3px 9px;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 700;
        white-space: nowrap;
    }

    /* Contenedores con borde elevados como tarjetas blancas */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #ffffff;
        border: 1px solid #e2e8f0 !important;
        border-radius: 13px !important;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.035);
    }

    /* Pestañas principales limpias y cómodas */
    .stTabs [data-baseweb="tab-list"] {
        gap: 6px;
        background-color: #ffffff;
        padding: 6px 8px;
        border-radius: 12px;
        border: 1px solid #e2e8f0;
        margin-bottom: 0.8rem;
    }
    .stTabs [data-baseweb="tab"] {
        height: 38px;
        padding: 0 14px;
        border-radius: 8px;
        font-weight: 700;
        font-size: 0.86rem;
        color: #334155;
    }
    .stTabs [aria-selected="true"] {
        background-color: #e0f2fe !important;
        color: #0b2239 !important;
    }

    /* Radio horizontal estilo selector segmentado (siempre en una sola línea) */
    div[role="radiogroup"][aria-orientation="horizontal"] {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 6px 12px !important;
        display: flex !important;
        flex-wrap: nowrap !important;
        align-items: center !important;
        gap: 14px !important;
        width: fit-content !important;
        max-width: 100% !important;
        overflow-x: auto !important;
        scrollbar-width: thin;
    }
    div[role="radiogroup"][aria-orientation="horizontal"] > label {
        margin-right: 0 !important;
        margin-bottom: 0 !important;
        padding: 2px 4px !important;
        flex-shrink: 0 !important;
        white-space: nowrap !important;
        align-items: center !important;
    }
    div[role="radiogroup"][aria-orientation="horizontal"] > label p {
        font-size: 0.86rem !important;
        font-weight: 600 !important;
        white-space: nowrap !important;
        margin: 0 !important;
    }

    /* Tarjetas KPI nativas */
    div[data-testid="stMetric"] {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        padding: 0.85rem 1.0rem;
        border-radius: 12px;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.035);
    }

    /* Barra lateral limpia */
    section[data-testid="stSidebar"] {
        background-color: #ffffff !important;
        border-right: 1px solid #e2e8f0 !important;
    }
    section[data-testid="stSidebar"] .block-container {
        padding-top: 0.85rem;
        padding-bottom: 1.5rem;
    }
    section[data-testid="stSidebar"] div.stButton > button {
        justify-content: flex-start !important;
        text-align: left !important;
        border-radius: 10px !important;
        padding: 0.52rem 0.85rem !important;
        font-weight: 600 !important;
        font-size: 0.88rem !important;
        border: 1px solid #e2e8f0 !important;
        transition: all 0.15s ease-in-out !important;
    }
    section[data-testid="stSidebar"] div.stButton > button[kind="primary"] {
        background: linear-gradient(90deg, #0b2239 0%, #0284c7 100%) !important;
        color: #ffffff !important;
        border: none !important;
        box-shadow: 0 3px 10px rgba(2, 132, 199, 0.25) !important;
    }
    section[data-testid="stSidebar"] div.stButton > button[kind="secondary"] {
        background-color: #ffffff !important;
        color: #0f294a !important;
    }
    section[data-testid="stSidebar"] div.stButton > button[kind="secondary"]:hover {
        background-color: #f0f9ff !important;
        border-color: #0284c7 !important;
        color: #0369a1 !important;
    }

    /* Botones primarios corporativos Energy & Control (azul marino -> cian) */
    button[kind="primary"],
    button[kind="primaryFormSubmit"],
    button[data-testid="stBaseButton-primary"],
    button[data-testid="stBaseButton-primaryFormSubmit"] {
        background: linear-gradient(135deg, #0b2239 0%, #0284c7 100%) !important;
        border: none !important;
        color: #ffffff !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
        box-shadow: 0 3px 10px rgba(2, 132, 199, 0.22) !important;
    }
    button[kind="primary"]:hover,
    button[kind="primaryFormSubmit"]:hover,
    button[data-testid="stBaseButton-primary"]:hover,
    button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
        filter: brightness(1.07);
        box-shadow: 0 5px 14px rgba(2, 132, 199, 0.30) !important;
    }

    /* Tarjeta superior de marca con logo en barra lateral */
    .ec-sb-brand {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-top: 3px solid #0284c7;
        border-radius: 12px;
        padding: 10px 12px 9px 12px;
        margin-bottom: 12px;
        text-align: center;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
    }
    .ec-sb-brand img {
        max-height: 112px;
        max-width: 100%;
        width: auto;
        height: auto;
        display: block;
        margin: 0 auto;
    }

    /* Tarjeta de usuario en barra lateral (sin departamento) */
    .ec-sb-user {
        background: #f8fafc;
        border: 1px solid #cbd5e1;
        border-left: 3px solid #0284c7;
        border-radius: 10px;
        padding: 9px 11px;
        margin: 8px 0 8px 0;
    }
    .ec-sb-user-name {
        font-size: 0.85rem;
        font-weight: 800;
        color: #0f172a;
        line-height: 1.25;
    }
    .ec-sb-user-meta {
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 6px;
        margin-top: 5px;
    }
    .ec-sb-handle {
        background: #ffffff;
        color: #0f294a;
        border: 1px solid #cbd5e1;
        padding: 1px 6px;
        border-radius: 6px;
        font-size: 0.72rem;
        font-weight: 700;
        font-family: 'Consolas', monospace;
    }
    section[data-testid="stSidebar"] .st-key-btn_sb_logout button {
        border-color: #fecaca !important;
        color: #b91c1c !important;
        background-color: #fff5f5 !important;
    }
    section[data-testid="stSidebar"] .st-key-btn_sb_logout button:hover {
        background-color: #fee2e2 !important;
        border-color: #ef4444 !important;
        color: #991b1b !important;
    }

    /* Tabla corporativa de Historial de Accesos (estilo azul marino) */
    .ec-audit-wrap {
        width: 100%;
        overflow-x: auto;
        overflow-y: auto;
        background: #ffffff;
        border: 1px solid #cbd5e1;
        border-radius: 12px;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
    }
    .ec-audit-table {
        width: 100%;
        border-collapse: separate;
        border-spacing: 0;
        font-size: 13px;
        color: #1e293b;
    }
    .ec-audit-table thead th {
        position: sticky;
        top: 0;
        z-index: 2;
        background: linear-gradient(180deg, #0b2239 0%, #163b69 100%);
        color: #ffffff;
        font-weight: 700;
        font-size: 12.5px;
        text-align: left;
        padding: 11px 14px;
        border-bottom: 2px solid #0284c7;
        border-right: 1px solid rgba(255, 255, 255, 0.12);
        white-space: nowrap;
    }
    .ec-audit-table thead th:last-child { border-right: none; }
    .ec-audit-table tbody td {
        padding: 10px 14px;
        border-bottom: 1px solid #e2e8f0;
        border-right: 1px solid #f1f5f9;
        white-space: nowrap;
    }
    .ec-audit-table tbody td:last-child { border-right: none; }
    .ec-audit-table tbody tr:last-child td { border-bottom: none; }
    .ec-audit-table tbody tr:nth-child(even) td { background-color: #f8fafc; }
    .ec-audit-table tbody tr:hover td { background-color: #f0f9ff; }
    </style>
""", unsafe_allow_html=True)

# --- DETECTAR ARCHIVO DE LOGO ---
ruta_logo = _buscar_ruta_logo()

# --- CONTROL DE SESIÓN (VENTANA PREVIA DE LOGIN Y REGISTRO) ---
if "authenticated" not in st.session_state:
    st.session_state["authenticated"] = False
if "current_user" not in st.session_state:
    st.session_state["current_user"] = None

if not st.session_state.get("authenticated") or not st.session_state.get("current_user"):
    _render_auth_screen(ruta_logo)
    st.stop()

usuario_actual = st.session_state["current_user"]
rol_actual = _get_user_role(usuario_actual)
es_admin_panel = rol_actual in ("superadmin", "admin_interno")
es_superadmin = (rol_actual == "superadmin")

# --- ESTADO DE NAVEGACIÓN LATERAL ---
MENU_GRUPOS = [
    ("⚡ Auditoría Eléctrica", [
        "⚡ Calidad de Energía (Main / ATS)",
    ]),
    ("🔍 Diagnóstico de Activos", [
        "🔍 Evaluación de Activos",
        "📈 Proyección y Escenarios",
        "📄 Ficha Técnica del Equipo",
    ]),
    ("📊 Gestión e Historial", [
        "🗂️ Historial y Reportes",
        "📦 Criticidad y Repuestos",
        "⚙️ Gestión de Activos",
    ] + (["🛡️ Usuarios y Accesos"] if es_admin_panel else [])),
]
TODAS_SECCIONES = [s for _, items in MENU_GRUPOS for s in items]

if "seccion_activa" not in st.session_state or st.session_state["seccion_activa"] not in TODAS_SECCIONES:
    st.session_state["seccion_activa"] = "⚡ Calidad de Energía (Main / ATS)"

df_empresas_act = db.obtener_empresas(solo_activas=True)
lista_empresas_act = df_empresas_act["nombre"].tolist() if not df_empresas_act.empty else [db.EMPRESA_DEFAULT]

if "empresa_activa" not in st.session_state or st.session_state["empresa_activa"] not in lista_empresas_act:
    st.session_state["empresa_activa"] = lista_empresas_act[0]

equipo_seleccionado = None

# --- BARRA LATERAL IZQUIERDA (LOGO + EMPRESA ACTIVA + MENÚ + ACTIVO) ---
with st.sidebar:
    logo_sb_uri = _logo_to_data_uri(ruta_logo)
    if logo_sb_uri:
        st.markdown(
            f'<div class="ec-sb-brand">'
            f'<img src="{logo_sb_uri}" alt="Energy & Control" />'
            f'</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown("## ⚡ Energy & Control")

    st.markdown(
        '<div style="font-size:0.72rem; font-weight:800; color:#64748b; text-transform:uppercase; '
        'letter-spacing:0.8px; margin:4px 0 4px 2px;">🏢 Empresa / Cliente Activo</div>',
        unsafe_allow_html=True,
    )
    emp_previa = st.session_state["empresa_activa"]
    empresa_activa = st.selectbox(
        "Cliente activo",
        lista_empresas_act,
        index=lista_empresas_act.index(emp_previa),
        label_visibility="collapsed",
        key="sb_empresa_activa",
    )
    if empresa_activa != emp_previa:
        st.session_state["empresa_activa"] = empresa_activa
        st.session_state["pq_cliente"] = empresa_activa
        _limpiar_eval_activo()
        _limpiar_datos_pq(incluir_post=True, limpiar_uploader=True)
        st.rerun()

    with st.popover("➕ Nueva Empresa / Archivar", use_container_width=True):
        tab_emp_new, tab_emp_arch = st.tabs(["➕ Crear Cliente", "🗂️ Archivar / Activar"])
        with tab_emp_new:
            ne_nom = st.text_input("Nombre de la Empresa *", placeholder="Ej. Laboratorios del Sur S.A.", key="pop_ne_nom")
            ne_sec = st.text_input("Sector", value="Industrial", placeholder="Ej. Farmacéutica / Alimentos", key="pop_ne_sec")
            ne_ubi = st.text_input("Ubicación (opcional)", placeholder="Ej. Santo Domingo / Sevilla", key="pop_ne_ubi")
            ne_con = st.text_input("Contacto (opcional)", placeholder="Ej. Ing. Juan Pérez", key="pop_ne_con")
            if st.button("Crear y Seleccionar", type="primary", use_container_width=True, key="btn_pop_create_emp"):
                ok_e, msg_e = db.guardar_empresa(ne_nom, ne_sec, ne_ubi, ne_con)
                if ok_e:
                    st.session_state["empresa_activa"] = ne_nom.strip()
                    st.session_state["pq_cliente"] = ne_nom.strip()
                    _limpiar_eval_activo()
                    _limpiar_datos_pq(incluir_post=True, limpiar_uploader=True)
                    st.toast(msg_e, icon="🏢")
                    st.rerun()
                else:
                    st.error(msg_e)
        with tab_emp_arch:
            st.caption("Archiva clientes terminados para mantener limpio el selector (sus datos no se borran).")
            df_emp_all = db.obtener_empresas(solo_activas=False)
            for _, erow in df_emp_all.iterrows():
                c_e1, c_e2 = st.columns([2.2, 1.0], vertical_alignment="center")
                est_ic = "🟢" if int(erow["activa"]) == 1 else "📦"
                c_e1.caption(f"{est_ic} **{erow['nombre']}**")
                if int(erow["activa"]) == 1:
                    if c_e2.button("Archivar", key=f"arch_emp_{erow['id']}", use_container_width=True):
                        ok_a, msg_a = db.cambiar_estado_empresa(int(erow["id"]), 0)
                        if ok_a:
                            if st.session_state.get("empresa_activa") == erow["nombre"]:
                                st.session_state.pop("empresa_activa", None)
                            st.rerun()
                        else:
                            st.warning(msg_a)
                else:
                    if c_e2.button("Activar", key=f"act_emp_{erow['id']}", use_container_width=True):
                        db.cambiar_estado_empresa(int(erow["id"]), 1)
                        st.rerun()

    st.markdown(
        '<div style="font-size:0.72rem; font-weight:800; color:#64748b; text-transform:uppercase; '
        'letter-spacing:0.8px; margin:10px 0 6px 2px;">Navegación del Portal</div>',
        unsafe_allow_html=True,
    )

    for grp_idx, (grp_titulo, grp_items) in enumerate(MENU_GRUPOS):
        with st.expander(grp_titulo, expanded=True):
            for sec_lbl in grp_items:
                es_act = (st.session_state["seccion_activa"] == sec_lbl)
                if st.button(
                    sec_lbl,
                    type="primary" if es_act else "secondary",
                    use_container_width=True,
                    key=f"nav_btn_{grp_idx}_{sec_lbl}",
                ):
                    st.session_state["seccion_activa"] = sec_lbl
                    st.rerun()

    seccion_activa = st.session_state["seccion_activa"]
    misma_seccion_pq = (st.session_state.get("pq_last_section") == "⚡ Calidad de Energía (Main / ATS)")
    st.session_state["pq_last_section"] = seccion_activa
    if seccion_activa != "⚡ Calidad de Energía (Main / ATS)":
        st.session_state["pq_uploader_had_file"] = False
        st.session_state["pq_post_uploader_had_file"] = False
    es_modulo_activo = seccion_activa not in ("⚡ Calidad de Energía (Main / ATS)", "🛡️ Usuarios y Accesos")

    df_equipos = db.obtener_equipos(empresa=empresa_activa)

    if es_modulo_activo:
        st.divider()
        with st.expander(f"🏭 Activo Seleccionado ({len(df_equipos)})", expanded=True):
            if not df_equipos.empty:
                opciones = df_equipos.apply(lambda r: f"{r['tag']} - {r['nombre']} ({r['tipo']})", axis=1).tolist()
                seleccion = st.selectbox("Equipo activo a evaluar:", opciones, key=f"sb_sel_equipo_{empresa_activa}")
                tag_sel = seleccion.split(" - ")[0]
                equipo_seleccionado = df_equipos[df_equipos["tag"] == tag_sel].iloc[0].to_dict()

                info_extra = ""
                if equipo_seleccionado.get("param_proceso_nom", 0) > 0:
                    info_extra = f"- **Proceso:** {equipo_seleccionado['param_proceso_nom']} {equipo_seleccionado['unidad_proceso']}\n"

                st.info(
                    f"**Placa ({equipo_seleccionado['tag']}):**\n"
                    f"- **Criticidad:** {equipo_seleccionado.get('criticidad', 'B - Esencial')}\n"
                    f"- **Potencia:** {equipo_seleccionado['potencia_nom']} {equipo_seleccionado['unidad_potencia']}\n"
                    f"- **V / I:** {equipo_seleccionado['tension_nom']} V / {equipo_seleccionado['corriente_nom']} A\n"
                    f"{info_extra}"
                    f"- **Aislamiento:** {equipo_seleccionado['clase_aislamiento']}\n"
                    f"- **Régimen:** {equipo_seleccionado['horas_anuales']:.0f} h/año"
                )
            else:
                st.caption(f"Sin activos registrados en **{empresa_activa}**. Usa **⚡ Evaluación Rápida** o agrégalos en *Gestión de Activos*.")
    else:
        if not df_equipos.empty:
            equipo_seleccionado = df_equipos.iloc[0].to_dict()

    st.divider()
    rol_badge_sb = (
        "👑 Principal" if rol_actual == "superadmin"
        else ("👔 Admin Int." if rol_actual == "admin_interno" else "👤 Usuario")
    )
    st.markdown(
        f'<div class="ec-sb-user">'
        f'<div class="ec-sb-user-name">{html.escape(usuario_actual.get("name", ""))}</div>'
        f'<div class="ec-sb-user-meta">'
        f'<span class="ec-sb-handle">@{html.escape(usuario_actual.get("username", ""))}</span>'
        f'<span style="font-size:0.74rem; font-weight:700; color:#475569;">{rol_badge_sb}</span>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )
    if st.button("🚪 Cerrar Sesión", use_container_width=True, key="btn_sb_logout"):
        _limpiar_sesion_usuario()
        st.session_state["auth_logout_msg"] = "Sesión cerrada correctamente."
        st.rerun()

    with st.expander("📚 Normativas Integradas", expanded=False):
        st.markdown(
            "- **IEEE 519-2022 / EN 50160** (Armónicos y Calidad)\n"
            "- **IEEE C57.110** (Factor K Transformadores)\n"
            "- **NEMA MG-1 / IEC 60034** (Motores y Desequilibrios)\n"
            "- **IEEE C57.96 / IEC 60076** (Transformadores)\n"
            "- **IEEE 43** (Megger IR / PI / DAR)\n"
            "- **NETA MTS** (Termografía Infrarroja)\n"
            "- **ISO 9906 / ISO 20816** (Bombas y Vibración)\n"
            "- **IEC 61800** (Variadores VFD)"
        )

# --- CABECERA CONTEXTUAL COMPACTA (SIN MEZCLAR KPIS DE FLOTA EN CALIDAD DE ENERGÍA) ---
if seccion_activa == "⚡ Calidad de Energía (Main / ATS)":
    hdr_title = "Auditoría de Calidad de Energía — Panel Principal (Main / ATS)"
    hdr_sub = "Diagnóstico 7 Días (Fluke 1736/1738 • Circutor MYeBOX) • Simulación Post-Mejoras • Verificación Real • ROI y CO₂"
elif seccion_activa == "🛡️ Usuarios y Accesos":
    hdr_title = "Administración de Usuarios, Contraseñas y Accesos"
    hdr_sub = "Control de cuentas registradas, visualización y edición de contraseñas y auditoría de ingresos"
else:
    hdr_title = "Diagnóstico Predictivo y Gestión de Activos Industriales"
    hdr_sub = f"Sección activa: {seccion_activa} • Evaluación Multivariable • Proyección de Vida Útil y Criticidad"

st.markdown(f"""
    <div class="hero-banner">
        <div>
            <h1>{hdr_title}</h1>
            <p>{hdr_sub}</p>
        </div>
        <div class="hero-badge">🏢 CLIENTE: {empresa_activa.upper()}</div>
    </div>
""", unsafe_allow_html=True)

_pending_toast = st.session_state.pop("pq_feedback_toast", None)
if _pending_toast:
    st.toast(_pending_toast[0], icon=_pending_toast[1])

# Mostrar las 4 tarjetas de Flota SOLO en módulos de Activos/Gestión (para mantener Calidad de Energía despejada)
if es_modulo_activo:
    total_activos = len(df_equipos)
    criticos_a = int(df_equipos["criticidad"].fillna("").str.startswith("A").sum()) if not df_equipos.empty else 0
    costo_total_flota = float(df_equipos["costo_reposicion"].fillna(0).sum()) if not df_equipos.empty else 0.0
    n_estudios_pq = len(db.obtener_estudios_calidad(cliente=empresa_activa))

    alertas_rep = 0
    if not df_equipos.empty:
        for t_eq in df_equipos["tag"]:
            df_r = db.obtener_repuestos_equipo(t_eq)
            if not df_r.empty:
                alertas_rep += int((df_r["stock_actual"] < df_r["stock_minimo"]).sum())

    top_kpis = [
        ("🏭 Activos del Cliente", f"{total_activos} equipos", f"{criticos_a} de Criticidad A", "#0b2239", "info"),
        ("⚡ Estudios Calidad Energía", f"{n_estudios_pq} guardado(s)", "Panel Main / ATS (7 días)", "#0284c7", "info"),
        ("📦 Repuestos Críticos", f"{alertas_rep} bajo mínimo", "Recomendar compra" if alertas_rep > 0 else "Stock OK", "#dc2626" if alertas_rep > 0 else "#059669", "crit" if alertas_rep > 0 else "ok"),
        ("💰 Valor Reposición Flota", f"${costo_total_flota:,.0f}", f"Registrados en {empresa_activa[:22]}", "#116466", "info"),
    ]
    _render_kpi_grid(top_kpis, min_width=195)

# ==============================================================================
# PESTAÑA 1: EVALUACIÓN Y DIAGNÓSTICO (RÁPIDA SIN GUARDAR + ACTIVO REGISTRADO + ANALIZADOR)
# ==============================================================================
if seccion_activa == "🔍 Evaluación de Activos":
    default_modo_idx = 0 if equipo_seleccionado is None else 1
    modo_eval = st.radio(
        "Modo de evaluación:",
        [
            "⚡ Evaluación Rápida (Sin Guardar — Visita en Campo)",
            "📋 Inspección de Activo Registrado (Con Historial)",
            "📂 Importar Analizador de Redes (CSV / Excel)",
        ],
        index=default_modo_idx,
        horizontal=True,
        key="eval_modo_radio",
    )

    if modo_eval.startswith("⚡"):
        st.subheader(f"⚡ Evaluación Rápida en Campo (Sin Guardar en BD) — Cliente: {empresa_activa}")
        st.caption(
            "Evalúa cualquier motor, transformador, variador, bomba o compresor al instante sin registrarlo previamente. "
            "Al finalizar podrás descargar el **Informe Técnico PDF / Excel** o guardarlo en el cliente con 1 clic."
        )

        qr_tipo = st.selectbox(
            "Tipo de Equipo a Evaluar *",
            [
                "Motor de Inducción Trifásico",
                "Motor de Inducción Monofásico",
                "Transformador Seco Trifásico",
                "Bomba Centrífuga",
                "Compresor Industrial",
                "Variador de Frecuencia (VFD)",
            ],
            key="qr_tipo_eq",
        )

        QR_DEFAULTS = {
            "Motor de Inducción Trifásico":  {"tag": "MOT-CAMPO-01", "pot": 25.0, "u": 0, "v": 460.0, "i": 34.0, "temp": 72.0, "aisl": ["Clase F (155 °C)", "Clase H (180 °C)", "Clase B (130 °C)", "Clase A (105 °C)"]},
            "Motor de Inducción Monofásico": {"tag": "MOT-1F-01",    "pot": 2.0,  "u": 1, "v": 230.0, "i": 11.0, "temp": 68.0, "aisl": ["Clase F (155 °C)", "Clase B (130 °C)", "Clase A (105 °C)"]},
            "Transformador Seco Trifásico":  {"tag": "TRF-CAMPO-01", "pot": 250.0,"u": 2, "v": 480.0, "i": 300.0,"temp": 85.0, "aisl": ["Clase H (180 °C)", "Clase F (155 °C)", "Clase C / 220 (220 °C)"]},
            "Bomba Centrífuga":              {"tag": "PMP-CAMPO-01", "pot": 15.0, "u": 0, "v": 460.0, "i": 22.0, "temp": 60.0, "aisl": ["Mecánico / Rodamientos (95 °C)", "Clase F (155 °C)", "Clase B (130 °C)"]},
            "Compresor Industrial":          {"tag": "CMP-CAMPO-01", "pot": 37.0, "u": 0, "v": 460.0, "i": 58.0, "temp": 84.0, "aisl": ["Mecánico / Rodamientos (95 °C)", "Clase F (155 °C)", "Clase B (130 °C)"]},
            "Variador de Frecuencia (VFD)":  {"tag": "VFD-CAMPO-01", "pot": 15.0, "u": 0, "v": 460.0, "i": 24.0, "temp": 56.0, "aisl": ["Electrónica / IGBT (85 °C)", "Clase B (130 °C)"]},
        }
        qdef = QR_DEFAULTS[qr_tipo]

        with st.form("form_eval_rapida"):
            st.markdown("##### 1. Datos Mínimos de Placa (Temporal)")
            p1, p2, p3, p4 = st.columns([1.0, 1.5, 0.9, 0.7])
            qr_tag = p1.text_input("TAG / Referencia", value=qdef["tag"])
            qr_nombre = p2.text_input("Descripción / Ubicación", value=f"{qr_tipo} — Inspección en Sitio")
            qr_pot = p3.number_input("Potencia Nom.", min_value=0.1, value=qdef["pot"], step=1.0)
            qr_upot = p4.selectbox("Unidad", ["kW", "HP", "kVA"], index=qdef["u"])

            p5, p6, p7, p8 = st.columns([1.0, 1.0, 1.3, 1.0])
            qr_vnom = p5.number_input("Tensión Nom. (V)", min_value=12.0, value=qdef["v"], step=10.0)
            qr_inom = p6.number_input("Corriente Nom. (A)", min_value=0.1, value=qdef["i"], step=0.5)
            qr_aisl = p7.selectbox("Límite Térmico / Aislamiento", qdef["aisl"])
            qr_horas = p8.number_input("Régimen (h/año)", min_value=100.0, max_value=8760.0, value=4500.0, step=250.0)

            qr_pproc = 0.0
            if qr_tipo in ["Bomba Centrífuga", "Compresor Industrial"]:
                qr_pproc = st.number_input("Presión Nominal de Diseño (bar)", min_value=0.1, value=5.0 if "Bomba" in qr_tipo else 8.0, step=0.5)

            st.markdown("##### 2. Mediciones Realizadas en Campo")
            mc1, mc2, mc3 = st.columns(3)
            qr_vl1 = qr_vl2 = qr_vl3 = qr_vnom
            qr_il1 = qr_il2 = qr_il3 = round(qr_inom * 0.85, 1)
            qr_vib = qr_thdi = qr_cnom = qr_cmed = qr_pmed = qr_qmed = qr_vdc = qr_riz = qr_in = qr_thdv = qr_ttr = 0.0

            with mc1:
                st.markdown("**Eléctricas**")
                if qr_tipo in ["Motor de Inducción Monofásico", "Bomba Centrífuga"]:
                    qr_vl1 = st.number_input("Tensión medida (V)", min_value=0.0, value=qr_vnom, step=1.0)
                    qr_il1 = st.number_input("Corriente medida (A)", min_value=0.0, value=round(qr_inom * 0.85, 1), step=0.1)
                else:
                    qr_vl1 = st.number_input("Tensión L1-L2 (V)", min_value=0.0, value=qr_vnom, step=1.0)
                    qr_vl2 = st.number_input("Tensión L2-L3 (V)", min_value=0.0, value=qr_vnom, step=1.0)
                    qr_vl3 = st.number_input("Tensión L3-L1 (V)", min_value=0.0, value=qr_vnom, step=1.0)
                    qr_il1 = st.number_input("Corriente L1 (A)", min_value=0.0, value=round(qr_inom * 0.85, 1), step=0.1)
                    qr_il2 = st.number_input("Corriente L2 (A)", min_value=0.0, value=round(qr_inom * 0.85, 1), step=0.1)
                    qr_il3 = st.number_input("Corriente L3 (A)", min_value=0.0, value=round(qr_inom * 0.85, 1), step=0.1)

            with mc2:
                st.markdown("**Térmica y FP**")
                qr_tamb = st.number_input("Temp. Ambiente (°C)", min_value=-10.0, max_value=65.0, value=28.0, step=0.5)
                qr_teq = st.number_input("Temp. Equipo / Carcasa / IGBT (°C)", min_value=0.0, max_value=220.0, value=qdef["temp"], step=1.0)
                qr_fp = st.number_input("Factor de Potencia (cos φ)", min_value=0.1, max_value=1.0, value=0.88, step=0.01)
                if qr_tipo in ["Transformador Seco Trifásico", "Variador de Frecuencia (VFD)"]:
                    qr_thdi = st.number_input("THD Corriente (%)", min_value=0.0, max_value=100.0, value=12.0 if "Variador" in qr_tipo else 5.0, step=0.5)

            with mc3:
                st.markdown("**Parámetros Específicos**")
                if qr_tipo in ["Motor de Inducción Trifásico", "Motor de Inducción Monofásico", "Bomba Centrífuga", "Compresor Industrial"]:
                    qr_vib = st.number_input("Vibración Global RMS (mm/s)", min_value=0.0, max_value=30.0, value=2.1, step=0.1)
                if qr_tipo == "Motor de Inducción Monofásico":
                    qr_cnom = st.number_input("Capacitancia Placa (µF)", min_value=0.0, value=40.0, step=1.0)
                    qr_cmed = st.number_input("Capacitancia Medida (µF)", min_value=0.0, value=38.0, step=0.5)
                if qr_tipo == "Bomba Centrífuga":
                    qr_pmed = st.number_input("Presión Medida (bar)", min_value=0.0, value=4.5, step=0.1)
                    qr_qmed = st.number_input("Caudal Medido (m³/h)", min_value=0.0, value=25.0, step=1.0)
                if qr_tipo == "Compresor Industrial":
                    qr_pmed = st.number_input("Presión Descarga (bar)", min_value=0.0, value=7.5, step=0.1)
                if qr_tipo == "Variador de Frecuencia (VFD)":
                    qr_vdc = st.number_input("Tensión Bus DC (V)", min_value=0.0, value=round(qr_vnom * 1.41, 0), step=1.0)
                    qr_riz = st.number_input("Rizado Bus DC (%)", min_value=0.0, max_value=30.0, value=2.5, step=0.2)
                if qr_tipo == "Transformador Seco Trifásico":
                    qr_in = st.number_input("Corriente Neutro I_N (A)", min_value=0.0, value=0.0, step=1.0)
                    qr_thdv = st.number_input("THD Tensión (%)", min_value=0.0, max_value=50.0, value=2.5, step=0.2)
                    qr_ttr = st.number_input("Desviación TTR (%)", min_value=0.0, max_value=20.0, value=0.0, step=0.05)

            qr_tborne = qr_dtf = qr_ir1 = qr_ir10 = qr_dar = 0.0
            with st.expander("🔬 Ensayos Opcionales: Termografía en Bornes (NETA MTS) y Megger (IEEE 43)"):
                qex1, qex2 = st.columns(2)
                with qex1:
                    qr_tborne = st.number_input("Temp. Máx. en Bornes / Acople (°C) [0 = No medido]", min_value=0.0, max_value=250.0, value=0.0, step=1.0)
                    qr_dtf = st.number_input("ΔT Máx. entre Fases (°C) [0 = No medido]", min_value=0.0, max_value=100.0, value=0.0, step=0.5)
                with qex2:
                    if qr_tipo in ["Motor de Inducción Trifásico", "Motor de Inducción Monofásico", "Transformador Seco Trifásico"]:
                        qr_ir1 = st.number_input("Megger R_1min (MΩ) [0 = No medido]", min_value=0.0, max_value=50000.0, value=0.0, step=10.0)
                        qr_ir10 = st.number_input("Megger R_10min (MΩ) [PI]", min_value=0.0, max_value=50000.0, value=0.0, step=10.0)
                        qr_dar = st.number_input("DAR (60s/30s) [0 = No medido]", min_value=0.0, max_value=10.0, value=0.0, step=0.05)
                    elif qr_tipo == "Variador de Frecuencia (VFD)":
                        st.warning("⚠️ No aplicar Megger directamente al VFD (desconectar cables de motor).")
                    else:
                        st.info("ℹ️ En bombas/compresores enfócate en vibración, temperatura y presión de proceso.")

            btn_eval_rapida = st.form_submit_button("⚡ Ejecutar Diagnóstico Rápido (Sin Guardar)", type="primary", use_container_width=True)

        if btn_eval_rapida:
            eq_temp = {
                "tag": (qr_tag or "ACT-CAMPO-01").upper().strip(),
                "nombre": (qr_nombre or qr_tipo).strip(),
                "tipo": qr_tipo,
                "empresa": empresa_activa,
                "criticidad": "A - Crítico (Detiene producción / Seguridad)",
                "potencia_nom": qr_pot,
                "unidad_potencia": qr_upot,
                "tension_nom": qr_vnom,
                "corriente_nom": qr_inom,
                "frecuencia": 60.0,
                "factor_servicio": 1.15 if "Motor" in qr_tipo else 1.0,
                "clase_aislamiento": qr_aisl,
                "eficiencia_clase": "IE3 (Premium)",
                "param_proceso_nom": qr_pproc,
                "unidad_proceso": "bar" if qr_pproc > 0 else "",
                "horas_anuales": qr_horas,
                "costo_reposicion": 2500.0,
            }
            med_temp = {
                "v_l1": qr_vl1, "v_l2": qr_vl2, "v_l3": qr_vl3,
                "i_l1": qr_il1, "i_l2": qr_il2, "i_l3": qr_il3,
                "fp": qr_fp, "temp_amb": qr_tamb, "temp_equipo": qr_teq,
                "temp_borne_max": qr_tborne, "delta_t_fases": qr_dtf,
                "vibracion_rms": qr_vib, "thd_i": qr_thdi,
                "capacitancia_nom": qr_cnom, "capacitancia_medida": qr_cmed,
                "presion_medida": qr_pmed, "caudal_medido": qr_qmed,
                "v_bus_dc": qr_vdc, "rizado_dc_pct": qr_riz,
                "i_neutro": qr_in, "thd_v": qr_thdv, "ttr_desv_pct": qr_ttr,
                "ir_1min_mohm": qr_ir1, "ir_10min_mohm": qr_ir10, "dar_ratio": qr_dar,
            }
            res_rap = de.evaluar_equipo(eq_temp, med_temp)
            st.session_state["ultimo_resultado"] = res_rap
            st.session_state["ultimo_equipo_eval"] = eq_temp
            st.session_state["ultimas_mediciones_eval"] = med_temp
            st.session_state["ultimo_es_rapido"] = True

    elif modo_eval.startswith("📋"):
        if equipo_seleccionado is None:
            st.info(f"👈 No hay activos registrados en **{empresa_activa}**. Usa **⚡ Evaluación Rápida (Sin Guardar)** arriba o registra equipos en *⚙️ Gestión de Activos*.")
        else:
            tipo_eq = equipo_seleccionado["tipo"]
            st.subheader(f"Parámetros de Trabajo: {equipo_seleccionado['tag']} — {tipo_eq}")

            lado_medicion_trf = "Secundario (BT)"
            if tipo_eq == "Transformador Seco Trifásico" and float(equipo_seleccionado.get("corriente_primaria") or 0) > 0:
                lado_medicion_trf = st.radio(
                    "Devanado donde se realizaron las mediciones:",
                    ["Secundario (BT)", "Primario (AT)"],
                    horizontal=True
                )

            with st.form("form_mediciones"):
                col1, col2, col3 = st.columns(3)
                if tipo_eq == "Transformador Seco Trifásico" and lado_medicion_trf == "Primario (AT)":
                    v_def = float(equipo_seleccionado.get("tension_primaria") or equipo_seleccionado["tension_nom"])
                    i_def = float(equipo_seleccionado.get("corriente_primaria") or equipo_seleccionado["corriente_nom"])
                else:
                    v_def = float(equipo_seleccionado["tension_nom"])
                    i_def = float(equipo_seleccionado["corriente_nom"])
                p_proc_def = float(equipo_seleccionado.get("param_proceso_nom", 0.0))

                v_l1 = v_l2 = v_l3 = v_def
                i_l1 = i_l2 = i_l3 = i_def * 0.85
                vibracion_rms = 0.0
                thd_i = 0.0
                cap_nom = cap_med = 0.0
                presion_med = caudal_med = 0.0
                v_bus_dc = rizado_dc_pct = 0.0
                i_neutro = thd_v = ttr_desv_pct = 0.0

                with col1:
                    st.markdown("**1. Variables Eléctricas**")
                    if tipo_eq in ["Motor de Inducción Monofásico", "Bomba Centrífuga"]:
                        v_l1 = st.number_input("Tensión medida (V)", min_value=0.0, value=v_def, step=1.0)
                        i_l1 = st.number_input("Corriente medida (A)", min_value=0.0, value=i_def * 0.85, step=0.1)
                    else:
                        v_l1 = st.number_input("Tensión L1-L2 (V)", min_value=0.0, value=v_def, step=1.0)
                        v_l2 = st.number_input("Tensión L2-L3 (V)", min_value=0.0, value=v_def, step=1.0)
                        v_l3 = st.number_input("Tensión L3-L1 (V)", min_value=0.0, value=v_def, step=1.0)
                        i_l1 = st.number_input("Corriente Fase L1 (A)", min_value=0.0, value=i_def * 0.85, step=0.1)
                        i_l2 = st.number_input("Corriente Fase L2 (A)", min_value=0.0, value=i_def * 0.85, step=0.1)
                        i_l3 = st.number_input("Corriente Fase L3 (A)", min_value=0.0, value=i_def * 0.85, step=0.1)

                with col2:
                    st.markdown("**2. Térmica y Calidad de Energía**")
                    temp_amb = st.number_input("Temperatura Ambiente (°C)", min_value=-10.0, max_value=65.0, value=28.0, step=0.5)

                    label_temp = "Temperatura Carcasa / Núcleo (°C)"
                    val_temp_def = 68.0
                    if tipo_eq == "Variador de Frecuencia (VFD)":
                        label_temp = "Temperatura Disipador IGBT (°C)"
                        val_temp_def = 55.0
                    elif tipo_eq == "Compresor Industrial":
                        label_temp = "Temperatura Descarga Aire/Aceite (°C)"
                        val_temp_def = 82.0
                    elif tipo_eq == "Bomba Centrífuga":
                        label_temp = "Temperatura Caja Rodamientos / Carcasa (°C)"
                        val_temp_def = 58.0

                    temp_equipo = st.number_input(label_temp, min_value=0.0, max_value=220.0, value=val_temp_def, step=1.0)
                    fp = st.number_input("Factor de Potencia (cos φ)", min_value=0.1, max_value=1.0, value=0.88, step=0.01)

                    if tipo_eq in ["Transformador Seco Trifásico", "Variador de Frecuencia (VFD)"]:
                        thd_i = st.number_input("Distorsión Armónica Corriente THD_I (%)", min_value=0.0, max_value=100.0, value=12.0 if "Variador" in tipo_eq else 4.0, step=0.5)

                with col3:
                    st.markdown("**3. Parámetros Específicos del Activo**")
                    if tipo_eq in ["Motor de Inducción Trifásico", "Motor de Inducción Monofásico", "Bomba Centrífuga", "Compresor Industrial"]:
                        vibracion_rms = st.number_input("Vibración Global RMS (mm/s)", min_value=0.0, max_value=30.0, value=2.0, step=0.1)

                    if tipo_eq == "Motor de Inducción Monofásico":
                        cap_nom = st.number_input("Capacitancia Nominal Placa (µF)", min_value=0.0, value=40.0, step=1.0)
                        cap_med = st.number_input("Capacitancia Medida (µF)", min_value=0.0, value=38.0, step=0.5)

                    if tipo_eq == "Bomba Centrífuga":
                        presion_med = st.number_input("Presión Diferencial / Descarga Medida (bar)", min_value=0.0, value=p_proc_def if p_proc_def > 0 else 4.5, step=0.1)
                        caudal_med = st.number_input("Caudal Medido (m³/h) [Opcional]", min_value=0.0, value=25.0, step=1.0)

                    if tipo_eq == "Compresor Industrial":
                        presion_med = st.number_input("Presión de Descarga Medida (bar)", min_value=0.0, value=p_proc_def if p_proc_def > 0 else 7.5, step=0.1)

                    if tipo_eq == "Variador de Frecuencia (VFD)":
                        v_bus_dc = st.number_input("Tensión Medida en Bus DC (V)", min_value=0.0, value=round(v_def * 1.41, 0), step=1.0)
                        rizado_dc_pct = st.number_input("Rizado de Tensión Bus DC (%)", min_value=0.0, max_value=30.0, value=2.5, step=0.2)

                    if tipo_eq == "Transformador Seco Trifásico":
                        i_neutro = st.number_input("Corriente en Conductor Neutro I_N (A)", min_value=0.0, value=0.0, step=1.0)
                        thd_v = st.number_input("Distorsión Armónica Tensión THD_V (%)", min_value=0.0, max_value=50.0, value=2.5, step=0.2)
                        ttr_desv_pct = st.number_input("Desviación Relación Transformación TTR (%) [0 = No medido]", min_value=0.0, max_value=20.0, value=0.0, step=0.05)

                temp_borne_max = 0.0
                delta_t_fases = 0.0
                ir_1min = 0.0
                ir_10min = 0.0
                dar_ratio = 0.0

                titulo_avanzado = "🔬 Ensayos Avanzados Opcionales según Tecnología del Activo"
                with st.expander(titulo_avanzado):
                    ex1, ex2 = st.columns(2)

                    if tipo_eq in ["Motor de Inducción Trifásico", "Motor de Inducción Monofásico", "Transformador Seco Trifásico"]:
                        with ex1:
                            st.markdown("**Termografía en Bornes / Conexiones (NETA MTS)**")
                            temp_borne_max = st.number_input("Temp. Máxima en Bornes / Contactos (°C) [0 = No medido]", min_value=0.0, max_value=250.0, value=0.0, step=1.0)
                            if tipo_eq != "Motor de Inducción Monofásico":
                                delta_t_fases = st.number_input("Diferencia Térmica Máxima entre Fases ΔT (°C) [0 = No medido]", min_value=0.0, max_value=100.0, value=0.0, step=0.5)
                        with ex2:
                            st.markdown("**Pruebas Off-Line de Aislamiento — Megger (IEEE 43)**")
                            ir_1min = st.number_input("Resistencia Aislamiento R_1min (MΩ) [0 = No medido]", min_value=0.0, max_value=50000.0, value=0.0, step=10.0)
                            ir_10min = st.number_input("Resistencia Aislamiento R_10min (MΩ) [Índice Polarización PI]", min_value=0.0, max_value=50000.0, value=0.0, step=10.0)
                            dar_ratio = st.number_input("Relación Absorción Dieléctrica DAR (60s/30s) [0 = No medido]", min_value=0.0, max_value=10.0, value=0.0, step=0.05)

                    elif tipo_eq == "Variador de Frecuencia (VFD)":
                        with ex1:
                            st.markdown("**Termografía en Bornes de Potencia y Gabinete (NETA MTS)**")
                            temp_borne_max = st.number_input("Temp. Máxima en Bornes L1/L2/L3 o U/V/W (°C) [0 = No medido]", min_value=0.0, max_value=250.0, value=0.0, step=1.0)
                            delta_t_fases = st.number_input("Diferencia Térmica Máxima entre Fases ΔT (°C) [0 = No medido]", min_value=0.0, max_value=100.0, value=0.0, step=0.5)
                        with ex2:
                            st.markdown("**Seguridad Dieléctrica y Electrónica de Potencia**")
                            st.warning("⚠️ **PROHIBIDO APLICAR MEGGER AL VFD:** Desconecta los cables del motor antes de medir aislamiento para no destruir los IGBT y el puente rectificador.")

                    else:
                        with ex1:
                            st.markdown("**Termografía Mecánica (Acoplamiento / Rodamientos)**")
                            temp_borne_max = st.number_input("Temp. Máxima Punto Caliente Acople / Sello (°C) [0 = No medido]", min_value=0.0, max_value=250.0, value=0.0, step=1.0)
                        with ex2:
                            st.markdown("**Ensayos Tribología / Lubricación**")
                            st.info("ℹ️ En equipos puramente mecánicos/hidráulicos no aplica Megger. Evalúa vibración global, temperatura de rodamientos y presión de proceso en las secciones superiores.")

                guardar_en_bd = st.checkbox("Guardar esta evaluación en el historial del equipo", value=True)
                btn_analizar = st.form_submit_button("Ejecutar Diagnóstico Completo", type="primary", use_container_width=True)

            if btn_analizar:
                mediciones = {
                    "v_l1": v_l1, "v_l2": v_l2, "v_l3": v_l3,
                    "i_l1": i_l1, "i_l2": i_l2, "i_l3": i_l3,
                    "fp": fp, "temp_amb": temp_amb, "temp_equipo": temp_equipo,
                    "temp_borne_max": temp_borne_max, "delta_t_fases": delta_t_fases,
                    "vibracion_rms": vibracion_rms, "thd_i": thd_i,
                    "capacitancia_nom": cap_nom, "capacitancia_medida": cap_med,
                    "presion_medida": presion_med, "caudal_medido": caudal_med,
                    "v_bus_dc": v_bus_dc, "rizado_dc_pct": rizado_dc_pct,
                    "i_neutro": i_neutro, "thd_v": thd_v, "ttr_desv_pct": ttr_desv_pct,
                    "ir_1min_mohm": ir_1min, "ir_10min_mohm": ir_10min, "dar_ratio": dar_ratio
                }

                resultado = de.evaluar_equipo(equipo_seleccionado, mediciones)
                st.session_state["ultimo_resultado"] = resultado
                st.session_state["ultimo_equipo_eval"] = equipo_seleccionado
                st.session_state["ultimas_mediciones_eval"] = mediciones
                st.session_state["ultimo_es_rapido"] = False

                if guardar_en_bd:
                    registro_bd = {
                        **mediciones,
                        "equipo_tag": equipo_seleccionado["tag"],
                        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "health_index": resultado["health_index"],
                        "vida_restante_anios": resultado["vida_restante_anios"],
                        "estado": resultado["estado"],
                        "causa_raiz": resultado["causa_raiz"],
                        "accion_recomendada": resultado["accion_recomendada"],
                        "detalles_json": resultado["detalles_json"]
                    }
                    db.guardar_inspeccion(registro_bd)
                    st.toast("Inspección guardada en el historial SQLite.", icon="✅")

    else:
        # MODO IMPORTACIÓN DE ANALIZADOR DE REDES PARA EQUIPO INDIVIDUAL
        if equipo_seleccionado is None:
            st.info(f"👈 Registra o selecciona un equipo de **{empresa_activa}** en el panel izquierdo para importar su perfil.")
        else:
            st.subheader(f"Carga Masiva desde Analizador de Redes: {equipo_seleccionado['tag']}")
            st.info("Sube un archivo `.csv` o `.xlsx` exportado por tu analizador (columnas aceptadas: `v_l1, v_l2, v_l3, i_l1, i_l2, i_l3, fp, thd_i, temp_equipo, vibracion_rms`).")
            archivo_subido = st.file_uploader(
                "Seleccionar archivo de mediciones",
                type=["csv", "xlsx"],
                key=f"eval_uploader_{st.session_state.get('eval_uploader_rev', 0)}",
            )
            if archivo_subido is not None:
                try:
                    if archivo_subido.name.endswith(".csv"):
                        df_analizador = pd.read_csv(archivo_subido, sep=None, engine="python")
                    else:
                        df_analizador = pd.read_excel(archivo_subido)

                    st.write(f"Vista previa ({len(df_analizador)} registros detectados):", df_analizador.head(5))
                    if st.button("Procesar Perfil Completo y Diagnosticar", type="primary"):
                        res_perfil = de.procesar_perfil_analizador(equipo_seleccionado, df_analizador)
                        st.session_state["ultimo_resultado"] = res_perfil
                        st.session_state["ultimo_equipo_eval"] = equipo_seleccionado
                        st.session_state["ultimas_mediciones_eval"] = res_perfil.get("med_resumen", {})
                        st.session_state["ultimo_es_rapido"] = False
                        st.success(f"Análisis completado sobre {res_perfil['muestras_analizadas']} muestras | Corriente promedio: {res_perfil['i_promedio']} A | Pico máx: {res_perfil['i_max_pico']} A")
                except Exception as e:
                    st.error(f"No se pudo procesar el archivo: {e}")

    # --- MOSTRAR RESULTADOS DEL DIAGNÓSTICO (RÁPIDO O REGISTRADO) + DESCARGA DIRECTA ---
    if "ultimo_resultado" in st.session_state:
        res = st.session_state["ultimo_resultado"]
        eq_eval = st.session_state.get("ultimo_equipo_eval") or equipo_seleccionado
        med_eval = st.session_state.get("ultimas_mediciones_eval") or {}
        es_rapido_cur = bool(st.session_state.get("ultimo_es_rapido", False))

        if eq_eval is not None:
            st.divider()
            badge_modo = "⚡ MODO RÁPIDO (SIN GUARDAR)" if es_rapido_cur else "🗂️ ACTIVO REGISTRADO"
            ev_b1, ev_b2 = st.columns([4.8, 1.2], vertical_alignment="center")
            ev_b1.caption(f"{badge_modo} • **{eq_eval['tag']} — {eq_eval['nombre']}** ({eq_eval['tipo']})")
            if ev_b2.button("🧹 Limpiar resultado", use_container_width=True, key="btn_eval_clear_res"):
                _limpiar_eval_activo()
                st.session_state["pq_feedback_toast"] = ("Resultado de evaluación limpiado.", "🧹")
                st.rerun()

            c_gauge, c_kpis = st.columns([1, 2.2])
            with c_gauge:
                st.plotly_chart(charts.grafica_gauge_salud(res["health_index"]), use_container_width=True)

            with c_kpis:
                st.markdown(f"### Estado Actual: `{res['estado']}`")
                limite_v_ref = res.get("limite_deseq_v", 2.0)
                eval_cards = [
                    (
                        "Nivel de Carga",
                        f"{res['carga_pct']}%",
                        "Límite: ≤ 100%",
                        "#dc2626" if res["carga_pct"] > 100 else "#0284c7",
                        "crit" if res["carga_pct"] > 100 else "ok",
                    ),
                    (
                        "Temp. Crítica Est.",
                        f"{res['t_hotspot']} °C",
                        f"Límite: {res['t_max_aisl']} °C",
                        "#dc2626" if res["t_hotspot"] > res["t_max_aisl"] else "#059669",
                        "crit" if res["t_hotspot"] > res["t_max_aisl"] else "ok",
                    ),
                ]
                if limite_v_ref > 0:
                    eval_cards.append((
                        "Desequilibrio V",
                        f"{res['deseq_v']}%",
                        f"Límite: ≤ {limite_v_ref}%",
                        "#dc2626" if res["deseq_v"] > limite_v_ref else "#059669",
                        "crit" if res["deseq_v"] > limite_v_ref else "ok",
                    ))
                    eval_cards.append((
                        "Desequilibrio I",
                        f"{res['deseq_i']}%",
                        "Límite: ≤ 5.0%",
                        "#d97706" if res["deseq_i"] > 5.0 else "#059669",
                        "warn" if res["deseq_i"] > 5.0 else "ok",
                    ))
                else:
                    eval_cards.append(("Desequilibrio V", "N/A", "Monofásico", "#64748b", "info"))
                    eval_cards.append(("Desequilibrio I", "N/A", "Monofásico", "#64748b", "info"))

                eval_cards.append((
                    "Vida Remanente",
                    f"{res['vida_restante_anios']} años",
                    f"Envejec. {res['factor_envejecimiento']}x",
                    "#dc2626" if res["vida_restante_anios"] < 5 else "#0b2239",
                    "crit" if res["vida_restante_anios"] < 5 else "info",
                ))
                _render_kpi_grid(eval_cards, min_width=145)

                st.warning(f"🧠 **Causa Raíz Probable:** {res.get('causa_raiz', 'Operación normal')}")
                st.success(f"📌 **Dictamen Recomendado:** {res['accion_recomendada']}")
                st.write(res["justificacion_decision"])

            if not es_rapido_cur:
                df_rep_alerta = db.obtener_repuestos_equipo(eq_eval["tag"])
                if res["health_index"] < 75 and not df_rep_alerta.empty:
                    sin_stock = df_rep_alerta[df_rep_alerta["stock_actual"] < df_rep_alerta["stock_minimo"]]
                    if not sin_stock.empty:
                        lista_rep = ", ".join(f"{r['nombre_repuesto']} (entrega: {r['lead_time_dias']} días)" for _, r in sin_stock.iterrows())
                        st.error(f"🚨 **ALERTA DE SUMINISTRO:** El equipo presenta degradación (HI {res['health_index']}%) y faltan repuestos críticos recomendados: **{lista_rep}**.")

            col_h, col_a = st.columns(2)
            with col_h:
                st.markdown("#### 📋 Lo que está ocurriendo (Hallazgos Técnicos)")
                for h in res["hallazgos"]:
                    st.write(f"- {h}")
            with col_a:
                st.markdown("#### 🛠️ Acciones Técnicas Sugeridas")
                for a in res["acciones_puntuales"]:
                    st.write(f"- {a}")

            st.divider()
            slug_act = "".join(c if c.isalnum() else "_" for c in eq_eval["tag"]).strip("_") or "Activo"
            pdf_act_bytes = exporter.generar_pdf_diagnostico_activo(
                eq_eval, med_eval, res,
                cliente_nombre=empresa_activa,
                ingeniero=st.session_state.get("pq_auditor", "Ing. Manuelín R. Del Villar"),
                modo_rapido=es_rapido_cur,
            )
            xlsx_act_bytes = exporter.generar_excel_diagnostico_puntual(eq_eval, med_eval, res, cliente_nombre=empresa_activa)

            if es_rapido_cur:
                db1, db2, db3 = st.columns(3)
                db1.download_button(
                    "📄 Descargar Informe PDF del Activo (.pdf)",
                    data=pdf_act_bytes,
                    file_name=f"Diagnostico_{slug_act}.pdf",
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True,
                    key="dl_act_rap_pdf",
                )
                db2.download_button(
                    "📊 Descargar Informe Excel (.xlsx)",
                    data=xlsx_act_bytes,
                    file_name=f"Diagnostico_{slug_act}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    key="dl_act_rap_xlsx",
                )
                if db3.button(f"💾 Guardar en '{empresa_activa[:18]}'", use_container_width=True, key="btn_promote_rapido"):
                    ok_p, msg_p = db.guardar_equipo({**eq_eval, "empresa": empresa_activa})
                    if ok_p or "ya existe" in msg_p.lower():
                        db.guardar_inspeccion({
                            **med_eval,
                            "equipo_tag": eq_eval["tag"],
                            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
                            "health_index": res["health_index"],
                            "vida_restante_anios": res["vida_restante_anios"],
                            "estado": res["estado"],
                            "causa_raiz": res["causa_raiz"],
                            "accion_recomendada": res["accion_recomendada"],
                            "detalles_json": res["detalles_json"],
                        })
                        st.session_state["ultimo_es_rapido"] = False
                        st.success(f"✅ Equipo e inspección guardados en '{empresa_activa}'.")
                        st.rerun()
                    else:
                        st.error(msg_p)
            else:
                db1, db2 = st.columns(2)
                db1.download_button(
                    "📄 Descargar Informe PDF de esta Evaluación (.pdf)",
                    data=pdf_act_bytes,
                    file_name=f"Diagnostico_{slug_act}.pdf",
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True,
                    key="dl_act_reg_pdf",
                )
                db2.download_button(
                    "📊 Descargar Evaluación Puntual Excel (.xlsx)",
                    data=xlsx_act_bytes,
                    file_name=f"Diagnostico_{slug_act}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    key="dl_act_reg_xlsx",
                )

# ==============================================================================
# SECCIÓN: ⚡ AUDITORÍA DE CALIDAD DE ENERGÍA (7 DÍAS — PANEL MAIN / ATS)
# ==============================================================================
elif seccion_activa == "⚡ Calidad de Energía (Main / ATS)":
    tiene_datos_pq = ("pq_df_raw" in st.session_state and not st.session_state["pq_df_raw"].empty)

    # Inicializar valores de configuración si aún no están en sesión
    if "pq_cliente" not in st.session_state:
        st.session_state["pq_cliente"] = empresa_activa

    def _render_panel_carga_y_config(expanded_panel: bool):
        with st.expander(
            "📂 Cargar / Cambiar Registro del Analizador y ⚙️ Configurar Parámetros del Estudio"
            if tiene_datos_pq else
            "📂 Paso 1: Cargar Registro del Analizador (Fluke 1736/1738 • Circutor MYeBOX) y Parámetros del Estudio",
            expanded=expanded_panel,
        ):
            cfg_t1, cfg_t2 = st.tabs(["📂 Archivo del Analizador (7 Días)", "⚙️ Normativas, Trazabilidad y Logo PDF"])
            with cfg_t1:
                col_up, col_demo = st.columns([1.65, 1.35], vertical_alignment="center")
                with col_up:
                    archivo_pq_in = st.file_uploader(
                        "Subir registro del analizador (.csv o .xlsx — Fluke 1736/1738 / Circutor MYeBOX / Estándar)",
                        type=["csv", "xlsx"],
                        key=f"pq_uploader_{int(st.session_state.get('pq_uploader_rev', 0))}",
                    )
                with col_demo:
                    st.write("")
                    cd_b1, cd_b2 = st.columns([1.55, 1.0])
                    if cd_b1.button("🧪 Caso Realista (7d)", type="primary", use_container_width=True, key="btn_pq_demo", help="Carga una simulación realista de 7 días aguas abajo del ATS"):
                        v_use = float(st.session_state.get("pq_v_nom", 480.0))
                        f_use = float(st.session_state.get("pq_freq_nom", 60.0))
                        df_demo_raw = pq.generar_csv_muestra_7dias(formato="estandar", v_nom=v_use, freq_nom=f_use)
                        _limpiar_datos_pq(incluir_post=True, limpiar_uploader=True)
                        st.session_state["pq_df_raw"] = df_demo_raw
                        st.session_state["pq_archivo_nombre"] = "muestra_estudio_7dias_main_ats.csv (Simulación realista 7 días)"
                        st.session_state["pq_source_mode"] = "demo"
                        st.session_state["pq_feedback_toast"] = ("Estudio realista de 7 días cargado correctamente.", "⚡")
                        st.rerun()
                    if cd_b2.button("🧹 Limpiar", use_container_width=True, disabled=(not tiene_datos_pq), key="btn_pq_clear_panel", help="Elimina los datos cargados (archivo y verificación posterior)"):
                        _limpiar_datos_pq(incluir_post=True, limpiar_uploader=True)
                        st.session_state["pq_feedback_toast"] = ("Datos del estudio limpiados correctamente.", "🧹")
                        st.rerun()

                    with st.popover("📥 Descargar CSV de muestra (7 días)", use_container_width=True):
                        st.caption("Descarga un archivo de prueba de 7 días (1,008 muestras @ 10 min):")
                        v_dl = float(st.session_state.get("pq_v_nom", 480.0))
                        f_dl = float(st.session_state.get("pq_freq_nom", 60.0))
                        for fmt_k, fmt_lbl, fname in [
                            ("estandar", "📄 Formato Estándar Energy & Control (.csv)", "muestra_estudio_7dias_main_ats.csv"),
                            ("circutor", "🔵 Formato Circutor MYeBOX (.csv ;)", "muestra_circutor_myebox_7dias.csv"),
                            ("fluke", "🟡 Formato Fluke 1736 / 1738 (.csv)", "muestra_fluke_1736_7dias.csv"),
                        ]:
                            df_tmp_dl = pq.generar_csv_muestra_7dias(formato=fmt_k, v_nom=v_dl, freq_nom=f_dl)
                            st.download_button(
                                fmt_lbl,
                                data=pq.exportar_csv_bytes(df_tmp_dl, formato=fmt_k),
                                file_name=fname,
                                mime="text/csv",
                                use_container_width=True,
                                key=f"dl_pq_sample_{fmt_k}",
                            )

                if archivo_pq_in is not None:
                    sig_up = f"{archivo_pq_in.name}_{archivo_pq_in.size}"
                    st.session_state["pq_uploader_had_file"] = True
                    if st.session_state.get("pq_last_upload_sig") != sig_up:
                        try:
                            if archivo_pq_in.name.lower().endswith(".csv"):
                                df_leido = pd.read_csv(archivo_pq_in, sep=None, engine="python")
                            else:
                                df_leido = pd.read_excel(archivo_pq_in)
                            _limpiar_datos_post_pq(limpiar_uploader=True)
                            st.session_state.pop("sim_defaults_sig", None)
                            st.session_state.pop("fin_init_sig", None)
                            st.session_state["pq_df_raw"] = df_leido
                            st.session_state["pq_archivo_nombre"] = archivo_pq_in.name
                            st.session_state["pq_last_upload_sig"] = sig_up
                            st.session_state["pq_source_mode"] = "upload"
                            st.session_state["pq_uploader_had_file"] = True
                            st.session_state["pq_feedback_toast"] = (f"Archivo '{archivo_pq_in.name}' cargado correctamente.", "📂")
                            st.rerun()
                        except Exception as e:
                            st.error(f"No se pudo leer el archivo del analizador: {e}")
                elif (
                    st.session_state.get("pq_source_mode") == "upload"
                    and st.session_state.get("pq_uploader_had_file", False)
                    and misma_seccion_pq
                ):
                    # El usuario cerró el archivo con la 'X' dentro de st.file_uploader
                    _limpiar_datos_pq(incluir_post=True, limpiar_uploader=False)
                    st.session_state["pq_feedback_toast"] = ("Archivo cerrado y datos limpiados.", "🧹")
                    st.rerun()

            with cfg_t2:
                pq_c1, pq_c2, pq_c3 = st.columns([1.3, 1.4, 1.2])
                pq_cliente_v = pq_c1.text_input("Cliente / Industria", key="pq_cliente")
                pq_punto_v = pq_c2.text_input("Punto de Medición", value="Panel Principal (Main) — Aguas abajo ATS", key="pq_punto")
                pq_analizador_v = pq_c3.selectbox(
                    "Equipo Analizador",
                    ["Fluke 1736 / 1738", "Circutor MYeBOX 150 / 1500", "Janitza UMG 604 / 96-PQ-L", "Otro / Genérico CSV"],
                    key="pq_analizador",
                )

                pq_p1, pq_p2, pq_p3, pq_p4, pq_p5 = st.columns([0.9, 0.85, 1.55, 1.0, 0.9])
                pq_v_nom_v = pq_p1.selectbox("Tensión Nom. (V)", [480.0, 400.0, 440.0, 220.0, 208.0, 13800.0], index=0, key="pq_v_nom")
                pq_freq_nom_v = pq_p2.selectbox("Frecuencia (Hz)", [60.0, 50.0], index=0, key="pq_freq_nom")
                pq_isc_cat_v = pq_p3.selectbox("Relación Isc/IL (IEEE 519-2022)", list(pq.IEEE519_LIMITES_I.keys()), index=1, key="pq_isc_cat")
                pq_p_cont_v = pq_p4.number_input("Pot. Contratada (kW)", min_value=0.0, value=250.0, step=10.0, key="pq_p_cont")
                pq_fp_obj_v = pq_p5.number_input("FP Objetivo", min_value=0.85, max_value=0.99, value=0.95, step=0.01, key="pq_fp_obj")

                st.markdown("**🧲 Datos del Transformador y Banco de Capacitores (Cálculo de Resonancia h_r e Isc/IL)**")
                tr1, tr2, tr3, tr4 = st.columns([1.15, 1.0, 1.15, 0.95])
                pq_trafo_kva_v = tr1.number_input("Trafo S_n (kVA) [0 = Auto]", min_value=0.0, max_value=20000.0, value=0.0, step=50.0, key="pq_trafo_kva", help="Si es 0, estima el calibre comercial según kVA máx. medidos.")
                pq_trafo_ucc_v = tr2.number_input("Impedancia u_cc (%)", min_value=2.0, max_value=15.0, value=5.5, step=0.5, key="pq_trafo_ucc")
                pq_banco_eval_v = tr3.number_input("Banco Q_c a evaluar (kVAR) [0 = Auto]", min_value=0.0, max_value=5000.0, value=0.0, step=25.0, key="pq_banco_eval", help="Si es 0, evalúa automáticamente el banco sugerido para el FP objetivo.")
                pq_esc_banco_v = tr4.number_input("Escalones del Banco", min_value=1, max_value=12, value=4, step=1, key="pq_esc_banco")

                st.markdown("**🔖 Trazabilidad Metrológica, Perfil Económico (RD) y Firma del Informe PDF**")
                tm1, tm2, tm3, tm4 = st.columns([1.2, 1.1, 1.0, 1.0])
                pq_auditor_v = tm1.text_input("Ingeniero Auditor", value="Ing. Manuelín R. Del Villar", key="pq_auditor")
                pq_registro_v = tm2.text_input("Registro / Colegiado", value="Ing. Eléctrico • Energy & Control", key="pq_registro")
                pq_serie_v = tm3.text_input("N.º Serie Analizador", value="FLUKE-1738-08491", key="pq_serie")
                pq_calibracion_v = tm4.text_input("Calibración Vigente", value="2026-06-15 (Vigente)", key="pq_calibracion")

                tl1, tl2, tl3 = st.columns([1.25, 0.85, 1.15])
                pq_perfil_econ_v = tl1.selectbox("Perfil Tarifario / País", list(pq.PRESETS_ECONOMICOS.keys()), index=0, key="pq_perfil_econ")
                _p_cfg_cur = pq.PRESETS_ECONOMICOS[pq_perfil_econ_v]
                pq_moneda_base_v = _p_cfg_cur["moneda"]
                pq_tarifa_v = tl2.number_input(
                    f"Tarifa Ref. ({pq_moneda_base_v}/kWh)",
                    min_value=0.01, max_value=50.0,
                    value=float(_p_cfg_cur["tarifa_llano"]),
                    step=0.25 if pq_moneda_base_v == "RD$" else 0.01,
                    key=f"pq_tarifa_{pq_moneda_base_v}",
                )
                pq_logo_up_v = tl3.file_uploader("Logo Cliente PDF (PNG/JPG)", type=["png", "jpg", "jpeg"], key="pq_logo_cli")
                pq_logo_b = pq_logo_up_v.getvalue() if pq_logo_up_v is not None else None

        return (
            pq_cliente_v, pq_punto_v, pq_analizador_v, pq_v_nom_v, pq_freq_nom_v,
            pq_isc_cat_v, pq_p_cont_v, pq_fp_obj_v, pq_auditor_v, pq_registro_v,
            pq_serie_v, pq_calibracion_v, pq_tarifa_v, pq_logo_b,
            pq_trafo_kva_v, pq_trafo_ucc_v, pq_banco_eval_v, pq_esc_banco_v,
            pq_perfil_econ_v, pq_moneda_base_v
        )

    (
        pq_cliente, pq_punto, pq_analizador, pq_v_nom, pq_freq_nom,
        pq_isc_cat, pq_p_cont, pq_fp_obj, pq_auditor, pq_registro,
        pq_serie, pq_calibracion, pq_tarifa, pq_logo_bytes,
        pq_trafo_kva, pq_trafo_ucc, pq_banco_eval, pq_esc_banco,
        pq_perfil_econ, pq_moneda_base
    ) = _render_panel_carga_y_config(expanded_panel=(not tiene_datos_pq))

    # Procesar y mostrar el flujo completo de 6 etapas si hay dataset cargado
    if "pq_df_raw" in st.session_state and not st.session_state["pq_df_raw"].empty:
        df_pq_norm, meta_import = pq.detectar_y_normalizar_dataframe(
            st.session_state["pq_df_raw"],
            v_nom=float(pq_v_nom),
            freq_nom=float(pq_freq_nom),
            deteccion_gen_auto=True,
        )
        res_pq = pq.ejecutar_auditoria_calidad_energia(
            df_pq_norm,
            v_nom=float(pq_v_nom),
            freq_nom=float(pq_freq_nom),
            isc_il_cat=pq_isc_cat,
            potencia_contratada_kw=float(pq_p_cont),
            fp_objetivo=float(pq_fp_obj),
            tarifa_kwh=float(pq_tarifa),
            moneda=pq_moneda_base,
            trafo_kva=float(pq_trafo_kva),
            trafo_ucc_pct=float(pq_trafo_ucc),
            banco_kvar_eval=float(pq_banco_eval),
            num_escalones_banco=int(pq_esc_banco),
            tiene_armonicos_pares=meta_import.get("tiene_armonicos_pares"),
        )
        meta_estudio_cur = {
            "cliente": pq_cliente.strip() or "Planta Industrial",
            "punto_medicion": pq_punto.strip() or "Panel Principal (Main) — Aguas abajo ATS",
            "analizador": pq_analizador,
            "ingeniero_auditor": pq_auditor.strip() or "Ing. Del Villar",
            "registro_auditor": pq_registro.strip() or "Energy & Control",
            "serie_analizador": pq_serie.strip() or "No especificado",
            "fecha_calibracion": pq_calibracion.strip() or "No especificada",
            "logo_cliente_bytes": pq_logo_bytes,
        }
        expl = res_pq["explicaciones"]
        df_cumpl = res_pq["df_cumplimiento"]
        n_fuera = int(df_cumpl["Estado"].str.contains("Fuera").sum())
        n_prec = int(df_cumpl["Estado"].str.contains("Precaución").sum())
        n_ok = int(df_cumpl["Estado"].str.contains("En rango").sum())

        # Cinta compacta de estado del estudio activo + botón directo para limpiar datos
        rib_c1, rib_c2 = st.columns([5.1, 1.15], vertical_alignment="center")
        with rib_c1:
            st.markdown(
                f'<div class="ec-status-ribbon" style="margin-bottom:0;">'
                f'<div style="font-size:0.85rem; color:#0f172a;">'
                f'<b>📄 Estudio activo:</b> <code>{st.session_state.get("pq_archivo_nombre", "")}</code> &nbsp;•&nbsp; '
                f'<b>{len(df_pq_norm):,}</b> muestras ({res_pq["res_global"]["horas"]:.1f} h / {res_pq["res_global"]["horas"]/24.0:.1f} días @ {res_pq["paso_min"]} min) &nbsp;•&nbsp; '
                f'<span style="color:#475569;">{meta_import["origen_detectado"]}</span>'
                f'</div>'
                f'<div style="display:flex; gap:6px; flex-wrap:wrap;">'
                f'<span class="ec-pill" style="background:#fef2f2; color:#b91c1c; border:1px solid #fecaca;">🔴 {n_fuera} Fuera</span>'
                f'<span class="ec-pill" style="background:#fffbeb; color:#b45309; border:1px solid #fde68a;">🟡 {n_prec} Precaución</span>'
                f'<span class="ec-pill" style="background:#ecfdf5; color:#047857; border:1px solid #a7f3d0;">🟢 {n_ok} En rango</span>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with rib_c2:
            if st.button(
                "🧹 Limpiar datos",
                type="secondary",
                use_container_width=True,
                key="btn_pq_clear_ribbon",
                help="Cierra y elimina el estudio cargado (incluida la verificación post-mejoras si existe)",
            ):
                _limpiar_datos_pq(incluir_post=True, limpiar_uploader=True)
                st.session_state["pq_feedback_toast"] = ("Datos del estudio limpiados correctamente.", "🧹")
                st.rerun()

        # 6 PESTAÑAS LIMPIAS Y SECUENCIALES (FLUJO EJECUTIVO DE CONSULTORÍA)
        sub_pq1, sub_pq2, sub_pq_sim, sub_pq_verif, sub_pq_fin, sub_pq5 = st.tabs([
            "📊 1. Resumen",
            "🔬 2. Análisis Técnico",
            "🔮 3. Simulación",
            "✅ 4. Verificación Real",
            "💰 5. ROI y CO₂",
            "📄 6. Informes e Historial",
        ])

        # ======================================================================
        # TAB 1: RESUMEN EJECUTIVO Y COMPARATIVA RED VS. GENERADOR
        # ======================================================================
        with sub_pq1:
            rg = res_pq["res_global"]
            rr = res_pq["res_red"]
            rgen = res_pq["res_gen"]

            pq1_cards = [
                (
                    "⚡ Energía Total (7 días)",
                    f"{rg['kwh']:,.0f} kWh",
                    f"Red: {rr['kwh']:,.0f} | Gen: {rgen['kwh']:,.0f} kWh",
                    "#0284c7",
                    "info",
                ),
                (
                    "📈 Demanda Máxima",
                    f"{rg['p_max']:.1f} kW",
                    f"Pico: {res_pq['ts_pico_kw']}",
                    "#dc2626" if (pq_p_cont > 0 and rg["p_max"] > pq_p_cont) else "#0b2239",
                    "crit" if (pq_p_cont > 0 and rg["p_max"] > pq_p_cont) else "ok",
                ),
                (
                    "🔋 FP Real / cos(φ)",
                    f"{rg['fp_prom']:.2f} / {rg['cos_phi_prom']:.2f}",
                    f"Mínimo FP: {rg['fp_min']:.2f} (Lím. ≥ 0.90)",
                    "#dc2626" if rg["fp_prom"] < 0.90 else "#059669",
                    "crit" if rg["fp_prom"] < 0.90 else "ok",
                ),
                (
                    "🌊 THD_V / TDD_I (P95)",
                    f"{rg['thd_v_p95']:.1f}% / {rg.get('tdd_p95', rg['thd_i_p95']):.1f}%",
                    f"THD_I={rg['thd_i_p95']:.1f}% | K={rg['factor_k_p95']:.2f} | Lím V≤{res_pq['limites_tension_ieee']['thd_v_lim']:.0f}% (Al. {res_pq['limites_tension_ieee']['thd_v_warn']:.0f}%)",
                    "#dc2626" if (rg["thd_v_p95"] > res_pq["limites_tension_ieee"]["thd_v_lim"] or rg.get("tdd_p95", 0) > res_pq["limites_ieee"]["tdd"]) else ("#d97706" if rg["thd_v_p95"] > res_pq["limites_tension_ieee"]["thd_v_warn"] else "#059669"),
                    "crit" if (rg["thd_v_p95"] > res_pq["limites_tension_ieee"]["thd_v_lim"] or rg.get("tdd_p95", 0) > res_pq["limites_ieee"]["tdd"]) else ("warn" if rg["thd_v_p95"] > res_pq["limites_tension_ieee"]["thd_v_warn"] else "ok"),
                ),
                (
                    "⚖️ Deseq. V / Neutro",
                    f"{rg['deseq_v_p95']:.2f}% / {rg['i_n_p95']:.0f} A",
                    f"ATS: {res_pq['transiciones_gen']} transf. ({rgen['horas']:.1f} h)",
                    "#dc2626" if rg["deseq_v_p95"] > 2.0 else "#059669",
                    "crit" if rg["deseq_v_p95"] > 2.0 else "ok",
                ),
            ]
            _render_kpi_grid(pq1_cards, min_width=185)

            g_col1, g_col2 = st.columns([1.0, 1.6], gap="medium")
            with g_col1:
                with st.container(border=True):
                    st.plotly_chart(charts.grafica_gauge_pqi(res_pq["pqi"]), use_container_width=True)
                    dict_col = "#059669" if res_pq["pqi"] >= 80 else ("#d97706" if res_pq["pqi"] >= 60 else "#dc2626")
                    dict_bg = "#ecfdf5" if res_pq["pqi"] >= 80 else ("#fffbeb" if res_pq["pqi"] >= 60 else "#fef2f2")
                    st.markdown(
                        f'<div style="background:{dict_bg}; border-left:4px solid {dict_col}; border-radius:8px; '
                        f'padding:9px 12px; font-size:0.86rem; color:#0f172a;">'
                        f'<b>Dictamen General:</b> {res_pq["estado_global"]}</div>',
                        unsafe_allow_html=True,
                    )
            with g_col2:
                with st.container(border=True):
                    st.plotly_chart(charts.grafica_comparativa_red_vs_gen(rr, rgen), use_container_width=True)

            vista_res = st.radio(
                "Vista inferior de Resumen",
                ["📋 Tabla Red vs. Generador", f"🚨 Hallazgos Prioritarios ({len(res_pq['diagnosticos'])})"],
                horizontal=True,
                label_visibility="collapsed",
                key="pq_vista_resumen",
            )
            if vista_res.startswith("📋"):
                with st.container(border=True):
                    df_comp_ui = pd.DataFrame([
                        {"Indicador": "Horas de Operación", "Global (7 días)": f"{rg['horas']:.1f} h", "Distribuidora (Red)": f"{rr['horas']:.1f} h", "Generador (ATS)": f"{rgen['horas']:.1f} h ({res_pq['transiciones_gen']} eventos)"},
                        {"Indicador": "Energía Activa (kWh)", "Global (7 días)": f"{rg['kwh']:,.1f}", "Distribuidora (Red)": f"{rr['kwh']:,.1f}", "Generador (ATS)": f"{rgen['kwh']:,.1f}"},
                        {"Indicador": "Demanda Prom. / Máx. (kW)", "Global (7 días)": f"{rg['p_prom']:.1f} / {rg['p_max']:.1f}", "Distribuidora (Red)": f"{rr['p_prom']:.1f} / {rr['p_max']:.1f}", "Generador (ATS)": f"{rgen['p_prom']:.1f} / {rgen['p_max']:.1f}" if rgen["muestras"] else "Sin operación"},
                        {"Indicador": "Voltaje Prom. (Mín – Máx V)", "Global (7 días)": f"{rg['v_prom']} ({rg['v_min']} – {rg['v_max']})", "Distribuidora (Red)": f"{rr['v_prom']} ({rr['v_min']} – {rr['v_max']})", "Generador (ATS)": f"{rgen['v_prom']} ({rgen['v_min']} – {rgen['v_max']})" if rgen["muestras"] else "-"},
                        {"Indicador": "Frecuencia Mín – Máx (Hz)", "Global (7 días)": f"{rg['freq_min']} – {rg['freq_max']}", "Distribuidora (Red)": f"{rr['freq_min']} – {rr['freq_max']}", "Generador (ATS)": f"{rgen['freq_min']} – {rgen['freq_max']}" if rgen["muestras"] else "-"},
                        {"Indicador": "Desequilibrio Voltaje P95 (%)", "Global (7 días)": f"{rg['deseq_v_p95']}%", "Distribuidora (Red)": f"{rr['deseq_v_p95']}%", "Generador (ATS)": f"{rgen['deseq_v_p95']}%" if rgen["muestras"] else "-"},
                        {"Indicador": "THD Voltaje P95 / Máx (%)", "Global (7 días)": f"{rg['thd_v_p95']}% / {rg['thd_v_max']}%", "Distribuidora (Red)": f"{rr['thd_v_p95']}% / {rr['thd_v_max']}%", "Generador (ATS)": f"{rgen['thd_v_p95']}% / {rgen['thd_v_max']}%" if rgen["muestras"] else "-"},
                        {"Indicador": "THD Corriente P95 / Máx (%)", "Global (7 días)": f"{rg['thd_i_p95']}% / {rg['thd_i_max']}%", "Distribuidora (Red)": f"{rr['thd_i_p95']}% / {rr['thd_i_max']}%", "Generador (ATS)": f"{rgen['thd_i_p95']}% / {rgen['thd_i_max']}%" if rgen["muestras"] else "-"},
                        {"Indicador": "Factor K P95 (Transformador)", "Global (7 días)": f"{rg['factor_k_p95']}", "Distribuidora (Red)": f"{rr['factor_k_p95']}", "Generador (ATS)": f"{rgen['factor_k_p95']}" if rgen["muestras"] else "-"},
                        {"Indicador": "Perturbaciones (Sags / Swells / Cortes)", "Global (7 días)": f"{rg['sags']} / {rg['swells']} / {rg['cortes']}", "Distribuidora (Red)": f"{rr['sags']} / {rr['swells']} / {rr['cortes']}", "Generador (ATS)": f"{rgen['sags']} / {rgen['swells']} / {rgen['cortes']}" if rgen["muestras"] else "-"},
                    ])
                    st.dataframe(df_comp_ui, use_container_width=True, hide_index=True)
            else:
                sev_est_res = {
                    "CRÍTICO": ("#fef2f2", "#ef4444", "🔴 CRÍTICO"),
                    "ALERTA": ("#fffbeb", "#f59e0b", "🟠 ALERTA"),
                    "PRECAUCIÓN": ("#f0f9ff", "#0284c7", "🔵 PRECAUCIÓN"),
                    "ÓPTIMO": ("#ecfdf5", "#10b981", "🟢 ÓPTIMO"),
                }
                d_cols = st.columns(2, gap="medium")
                for idx_d, d_item in enumerate(res_pq["diagnosticos"]):
                    bg_c, bd_c, lbl_s = sev_est_res.get(d_item["severidad"], ("#f8fafc", "#64748b", d_item["severidad"]))
                    with d_cols[idx_d % 2]:
                        st.markdown(
                            f'<div style="background:{bg_c}; border:1px solid #e2e8f0; border-left:5px solid {bd_c}; '
                            f'border-radius:10px; padding:12px 15px; margin-bottom:10px;">'
                            f'<div style="font-weight:800; color:#0b2239; font-size:0.93rem; margin-bottom:4px;">{lbl_s} — {d_item["categoria"]}</div>'
                            f'<div style="color:#0f172a; font-size:0.84rem; margin-bottom:4px;"><b>Hallazgo:</b> {d_item["hallazgo"]}</div>'
                            f'<div style="color:#0b2239; font-size:0.84rem;"><b>Acción:</b> {d_item["solucion"]}</div>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )

        # ======================================================================
        # TAB 2: ANÁLISIS TÉCNICO PROFUNDO (3 SUBVISTAS LIMPIAS SIN SCROLL INFINITO)
        # ======================================================================
        with sub_pq2:
            sub_tec = st.radio(
                "Módulo de Análisis Técnico",
                [
                    "🌊 Armónicos y Ondas (Fourier)",
                    "⚡ Voltaje, Desbalance e ITIC",
                    "📈 Potencia, Demanda y Mapa 7×24",
                ],
                horizontal=True,
                label_visibility="collapsed",
                key="pq_sub_tecnico",
            )

            if sub_tec.startswith("🌊"):
                _render_section_header(
                    "🌊",
                    "Análisis Armónico (IEEE 519) y Oscilografía Reconstruida",
                    "Inspección de formas de onda distorsionadas, espectros de corriente/tensión (H3–H25) y diagnóstico por secuencia.",
                )
                if meta_import.get("armonicos_estimados"):
                    st.info("ℹ️ El archivo solo incluía THD global (sin columnas individuales H3–H25); el espectro individual se ha estimado con un perfil industrial de 6 pulsos.")

                opciones_inst = [
                    f"🔥 Pico de Mayor Distorsión Armónica ({res_pq['ts_pico_thd']})",
                    f"📈 Pico de Demanda Máxima ({res_pq['ts_pico_kw']})",
                ]
                idx_gen_pico = None
                df_gen_only = df_pq_norm[df_pq_norm["fuente"] == "Generador"]
                if not df_gen_only.empty:
                    idx_gen_pico = int(df_gen_only["thd_v"].idxmax())
                    ts_gen_p = df_pq_norm.loc[idx_gen_pico, "timestamp"].strftime("%d/%m/%Y %H:%M")
                    opciones_inst.append(f"🟡 Peor Distorsión en Modo Generador ({ts_gen_p})")

                with st.container(border=True):
                    sel_inst = st.selectbox("Instante a reconstruir en la Oscilografía (Síntesis de Fourier):", opciones_inst, key="pq_inst_onda")
                    if sel_inst.startswith("🔥"):
                        fila_onda = df_pq_norm.loc[res_pq["idx_pico_thd"]]
                    elif sel_inst.startswith("📈"):
                        fila_onda = df_pq_norm.loc[res_pq["idx_pico_kw"]]
                    else:
                        fila_onda = df_pq_norm.loc[idx_gen_pico]

                    ondas = pq.reconstruir_formas_de_onda(fila_onda, v_nom=float(pq_v_nom), freq_nom=float(pq_freq_nom))
                    st.plotly_chart(
                        charts.grafica_ondas_fourier(ondas, f"{fila_onda['timestamp'].strftime('%d/%m/%Y %H:%M')} • {fila_onda['fuente']}"),
                        use_container_width=True,
                    )
                    eo = expl["ondas"]
                    st.markdown(
                        f'<div style="background:#f8fafc; border-left:4px solid #0284c7; border-radius:8px; padding:11px 14px; font-size:0.86rem;">'
                        f'<div style="font-weight:800; color:#0b2239; margin-bottom:4px;">🧠 {eo["titulo"]} — {eo["estado"]}</div>'
                        f'<div style="color:#1e293b; margin-bottom:4px;">{_md_to_html(eo["que_pasa"])}</div>'
                        f'<div style="color:#0b2239;"><b>🛠️ Mitigación:</b> {_md_to_html(eo["solucion"])}</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

                ec1, ec2 = st.columns(2, gap="medium")
                with ec1:
                    with st.container(border=True):
                        st.plotly_chart(charts.grafica_espectro_armonicos(res_pq["df_espectro"], "corriente"), use_container_width=True)
                with ec2:
                    with st.container(border=True):
                        st.plotly_chart(charts.grafica_espectro_armonicos(res_pq["df_espectro"], "voltaje"), use_container_width=True)

                st.caption("Diagnóstico por familia armónica — incluye **Alarma de Asimetría por Armónicos Pares (H2, H4, H6)** (🔴 Fuera de límite / Crítico • 🟡 Precaución / Asimetría • 🟢 En rango):")
                fams_list = expl["armonicos_familias"]
                for row_start in range(0, len(fams_list), 2):
                    fam_row_cols = st.columns(2, gap="medium")
                    for c_idx, fam in enumerate(fams_list[row_start:row_start + 2]):
                        col_bd = "#ef4444" if ("Fuera" in fam["estado"] or "Crítica" in fam["estado"]) else ("#f59e0b" if ("Precaución" in fam["estado"] or "Asimetría" in fam["estado"]) else ("#64748b" if "No incluidos" in fam["estado"] else "#10b981"))
                        bg_fm = "#fef2f2" if ("Fuera" in fam["estado"] or "Crítica" in fam["estado"]) else ("#fffbeb" if ("Precaución" in fam["estado"] or "Asimetría" in fam["estado"]) else ("#f8fafc" if "No incluidos" in fam["estado"] else "#ecfdf5"))
                        with fam_row_cols[c_idx]:
                            st.markdown(
                                f'<div style="background:{bg_fm}; border:1px solid #e2e8f0; border-top:4px solid {col_bd}; '
                                f'border-radius:10px; padding:12px 14px; margin-bottom:10px;">'
                                f'<div style="font-weight:800; color:#0b2239; font-size:0.89rem; margin-bottom:5px;">{fam["estado"]} — {fam["familia"]}</div>'
                                f'<div style="font-size:0.80rem; color:#0f172a; margin-bottom:6px;"><b>Medido:</b> {fam["medido"]}<br><b>Límite:</b> {fam["limite"]}</div>'
                                f'<div style="font-size:0.81rem; color:#334155; margin-bottom:6px;">{_md_to_html(fam["que_pasa"])}</div>'
                                f'<div style="font-size:0.81rem; color:#0b2239;"><b>🛠️ Solución:</b> {_md_to_html(fam["solucion"])}</div>'
                                f'</div>',
                                unsafe_allow_html=True,
                            )

                ares = res_pq["analisis_resonancia"]
                with st.container(border=True):
                    st.markdown("**🧲 Cálculo de Orden de Resonancia Paralela con Capacitores ($h_r = \sqrt{S_{cc}/Q_c}$)**")
                    if ares["isc_il_sugerida"] != pq_isc_cat:
                        st.info(
                            f"💡 **Sugerencia automática IEEE 519-2022:** con el transformador de **{ares['trafo_kva_usado']:.0f} kVA** (u_cc={ares['trafo_ucc_pct']:.1f}%) "
                            f"y demanda máxima **I_L = {res_pq['i_l_demanda']:.0f} A**, la relación calculada es **I_sc/I_L ≈ {ares['isc_il_calc']:.1f}** → "
                            f"categoría sugerida **`{ares['isc_il_sugerida']}`** (actualmente seleccionada: `{pq_isc_cat}`). Puedes ajustarla en ⚙️ Configuración."
                        )
                    res_kpis = [
                        ("⚡ Cortocircuito (S_cc / I_sc)", f"{ares['scc_kva']:,.0f} kVA", f"I_sc ≈ {ares['isc_a']:,.0f} A (Trafo {ares['trafo_kva_usado']:.0f} kVA{' est.' if ares['trafo_estimado'] else ''}, u_cc={ares['trafo_ucc_pct']}%)", "#0b2239", "info"),
                        ("📐 Relación I_sc / I_L", f"{ares['isc_il_calc']:.1f}", f"Sugerido: {ares['isc_il_sugerida'].split('(')[0].strip()}", "#0284c7", "info"),
                        ("🎯 Riesgo Banco Estándar", f"{ares['n_criticos']} crítico(s) / {ares['n_precaucion']} prec.", f"Banco evaluado: {ares['banco_kvar_usado']:.0f} kVAR ({ares['num_escalones']} pasos)", "#dc2626" if ares["n_criticos"] > 0 else ("#d97706" if ares["n_precaucion"] > 0 else "#059669"), "crit" if ares["n_criticos"] > 0 else ("warn" if ares["n_precaucion"] > 0 else "ok")),
                        ("🛡️ Reactor Detuned Sugerido", f"p = {ares['p_detuned_sug']:.0f}%", f"h_r = {ares['h_detuned_sug']:.2f} ({ares['f_detuned_sug']:.0f} Hz seguro)", "#059669", "ok"),
                    ]
                    _render_kpi_grid(res_kpis, min_width=185)

                    rc1, rc2 = st.columns([1.25, 1.0], gap="medium")
                    with rc1:
                        st.plotly_chart(charts.grafica_resonancia_escalones(ares, freq_nom=float(pq_freq_nom)), use_container_width=True)
                    with rc2:
                        st.dataframe(
                            ares["df_escalones"].drop(columns=["paso_num"], errors="ignore"),
                            use_container_width=True,
                            hide_index=True,
                        )
                        st.markdown(
                            f'<div style="background:#f0f9ff; border-left:4px solid #0284c7; border-radius:8px; padding:10px 12px; font-size:0.82rem; color:#0b2239;">'
                            f'<b>🛠️ Recomendación:</b> {ares["solucion_texto"]}</div>',
                            unsafe_allow_html=True,
                        )

                with st.expander("📊 Ver Tabla Detallada de Armónicos Individuales (H2–H25) vs. Límites IEEE 519-2022 (% I_L y % I₁)", expanded=False):
                    df_esp_clean = res_pq["df_espectro"][[
                        "Orden", "Secuencia", "I_P95_TDD (%)", "I_P95_Total (%)", "Limite_IEEE519_I (%)", "Estado_I",
                        "V_P95_Total (%)", "V_P95_Gen (%)", "Limite_IEEE519_V (%)", "Estado_V", "Origen Típico"
                    ]].rename(columns={
                        "I_P95_TDD (%)": "I P95 (% I_L — TDD)",
                        "I_P95_Total (%)": "I P95 (% I₁)",
                        "Limite_IEEE519_I (%)": "Lím. I (% I_L)",
                        "Estado_I": "Estado I",
                        "V_P95_Total (%)": "V P95 (%)",
                        "V_P95_Gen (%)": "V Gen (%)",
                        "Limite_IEEE519_V (%)": "Lím. V (%)",
                        "Estado_V": "Estado V",
                    })
                    st.dataframe(df_esp_clean, use_container_width=True, hide_index=True)

            elif sub_tec.startswith("⚡"):
                _render_section_header(
                    "⚡",
                    "Perfil de Tensiones, Desequilibrios (NEMA MG-1) y Curva ITIC / CBEMA",
                    "Evolución trifásica de 7 días, corriente de neutro y tolerancia de equipos sensibles ante perturbaciones.",
                )
                with st.container(border=True):
                    st.plotly_chart(charts.grafica_voltajes_corrientes_desbalance(df_pq_norm, v_nom=float(pq_v_nom)), use_container_width=True)

                df_ev = res_pq["df_eventos"]
                n_itic_disp = int(df_ev["Zona ITIC"].str.contains("Disparo|Prohibida").sum()) if (not df_ev.empty and "Zona ITIC" in df_ev.columns) else 0
                evd = expl["voltaje_desbalance"]

                vit1, vit2 = st.columns([1.35, 1.0], gap="medium")
                with vit1:
                    with st.container(border=True):
                        st.plotly_chart(charts.grafica_curva_itic(df_ev), use_container_width=True)
                with vit2:
                    st.markdown(
                        f'<div style="background:#ffffff; border:1px solid #cbd5e1; border-left:5px solid #0b2239; '
                        f'border-radius:10px; padding:13px 15px; margin-bottom:12px;">'
                        f'<div style="font-weight:800; color:#0b2239; font-size:0.93rem; margin-bottom:5px;">'
                        f'🧠 Diagnóstico de Tensión, Desbalance y Neutro</div>'
                        f'<div style="color:#1e293b; font-size:0.84rem; margin-bottom:6px;">{_md_to_html(evd["que_pasa"])}</div>'
                        f'<div style="color:#475569; font-size:0.80rem; margin-bottom:6px;">'
                        f'<b>Límites:</b> Tensión ±5%/±10% • Deseq. V ≤ 2.0% (NEMA) • Desbal. I ≤ 10% • I_N ≤ 30% fase.</div>'
                        f'<div style="color:#0b2239; font-size:0.84rem;"><b>🛠️ Acciones:</b><br>{_md_to_html(evd["solucion"])}</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                    st.markdown(
                        f'<div style="background:#fffbeb; border:1px solid #fcd34d; border-left:5px solid #f59e0b; '
                        f'border-radius:10px; padding:12px 15px;">'
                        f'<div style="font-weight:800; color:#92400e; font-size:0.90rem; margin-bottom:4px;">'
                        f'🎯 Lectura ITIC — {n_itic_disp} evento(s) fuera de zona segura</div>'
                        f'<div style="color:#334155; font-size:0.82rem; line-height:1.45;">'
                        f'• <b>🟢 Tolerable:</b> VFDs y PLCs operan sin interrupción.<br>'
                        f'• <b>🟠 Zona Disparo (Abajo):</b> huecos que disparan variadores por subtensión (UV/LU).<br>'
                        f'• <b>🔴 Zona Prohibida (Arriba):</b> sobretensiones con riesgo de daño a fuentes y condensadores.</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

                with st.container(border=True):
                    st.markdown("**🚨 Registro Cronológico de Eventos, Perturbaciones y Transferencias ATS**")
                    if df_ev.empty:
                        st.success("✅ No se detectaron huecos (sags), sobretensiones (swells) ni cortes en los 7 días analizados.")
                    else:
                        st.dataframe(df_ev, use_container_width=True, hide_index=True)

            else:
                _render_section_header(
                    "📈",
                    "Potencias (P, Q, D, S), Factor de Potencia y Mapa de Calor 7×24",
                    "Composición de la demanda aparente, regla anti-resonancia y cuantificación de carga fantasma fuera de turno.",
                )
                pdet = res_pq["potencias_detalle"]
                epf = expl["potencias_fp"]
                pq4_cards = [
                    (
                        "⚡ Potencia Activa (P)",
                        f"{pdet['p_prom']:.1f} kW prom.",
                        f"Pico: {pdet['p_pico']:.1f} kW | Factor Carga: {pdet['factor_carga_pct']:.0f}%",
                        "#0284c7",
                        "info",
                    ),
                    (
                        "🧲 Reactiva (Q) / Distorsión (D)",
                        f"{pdet['q_prom']:.1f} kVAR",
                        f"Distorsión Armónica D: {pdet['d_prom']:.1f} kVAD",
                        "#d97706" if pdet["d_prom"] > 10 else "#0b2239",
                        "warn" if pdet["d_prom"] > 10 else "info",
                    ),
                    (
                        "🔋 Compensación Sugerida",
                        f"{res_pq['kvar_comercial']} kVAR" if res_pq["kvar_comercial"] > 0 else "No requiere",
                        f"Libera ~{pdet['kva_liberados']:.1f} kVA (hacia FP {pq_fp_obj:.2f})",
                        "#059669" if res_pq["kvar_comercial"] == 0 else "#0284c7",
                        "ok" if res_pq["kvar_comercial"] == 0 else "info",
                    ),
                    (
                        "💰 Ahorro Anual Estimado",
                        f"{pq_moneda_base} {res_pq['ahorro_anual_est']:,.0f} / año",
                        "Corrección FP + reducción de pérdidas",
                        "#059669",
                        "ok",
                    ),
                ]
                _render_kpi_grid(pq4_cards, min_width=195)

                pc1, pc2 = st.columns([1.2, 1.0], gap="medium")
                with pc1:
                    with st.container(border=True):
                        st.plotly_chart(charts.grafica_composicion_potencias(pdet), use_container_width=True)
                with pc2:
                    st.markdown(
                        f'<div style="background:#ffffff; border:1px solid #cbd5e1; border-left:5px solid #0284c7; '
                        f'border-radius:10px; padding:14px 16px;">'
                        f'<div style="font-weight:800; color:#0b2239; font-size:0.95rem; margin-bottom:6px;">'
                        f'🧠 Potencias (P, Q, D, S) y cos(φ) vs. FP Real</div>'
                        f'<div style="color:#1e293b; font-size:0.85rem; margin-bottom:7px;">{_md_to_html(epf["que_pasa"])}</div>'
                        f'<div style="color:#475569; font-size:0.82rem; margin-bottom:7px;"><b>📏 Límites:</b><br>{_md_to_html(epf["rangos"])}</div>'
                        f'<div style="color:#0b2239; font-size:0.85rem;"><b>🛠️ Solución:</b> {_md_to_html(epf["solucion"])}</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

                with st.container(border=True):
                    st.plotly_chart(charts.grafica_perfil_potencia_fp(df_pq_norm, potencia_contratada_kw=float(pq_p_cont)), use_container_width=True)

                # Bloque Mapa de Calor 7x24 y Carga Fantasma
                mc = res_pq["mapa_calor"]
                with st.container(border=True):
                    st.markdown("**🔥 Mapa de Calor Semanal 7×24 y Carga Fantasma (Standby)**")
                    fantasma_cards = [
                        (
                            "🌙 Consumo Fuera de Turno",
                            f"{mc['pct_no_prod']:.1f}% del total",
                            f"{mc['kwh_no_prod_sem']:,.0f} kWh/sem (noches y domingo)",
                            "#dc2626" if mc["pct_no_prod"] > 35 else ("#d97706" if mc["pct_no_prod"] >= 25 else "#059669"),
                            "crit" if mc["pct_no_prod"] > 35 else ("warn" if mc["pct_no_prod"] >= 25 else "ok"),
                        ),
                        (
                            "🔌 Potencia Base Standby",
                            f"{mc['p_base_kw']:.1f} kW",
                            f"No prod.: {mc['p_prom_no_prod_kw']:.1f} kW vs. Prod.: {mc['p_prom_prod_kw']:.1f} kW",
                            "#0b2239",
                            "info",
                        ),
                        (
                            "⏰ Pico vs. Valle",
                            f"{mc['hora_pico']:02d}:00h | {mc['hora_valle']:02d}:00h",
                            "Ventana ideal para cargas pesadas / PM",
                            "#0284c7",
                            "info",
                        ),
                        (
                            "💸 Costo Anual Standby",
                            f"{pq_moneda_base} {mc['costo_no_prod_anual']:,.0f} / año",
                            f"~{mc['kwh_no_prod_anual']:,.0f} kWh/año fuera de turno",
                            "#d97706",
                            "warn",
                        ),
                    ]
                    _render_kpi_grid(fantasma_cards, min_width=185)

                    var_heat = st.radio(
                        "Variable del Mapa de Calor 7×24:",
                        ["⚡ Potencia Activa (kW)", "🌊 Distorsión THD_I (%)", "🔋 Factor de Potencia (FP)"],
                        horizontal=True,
                        label_visibility="collapsed",
                        key="pq_var_heat",
                    )
                    if var_heat.startswith("⚡"):
                        st.plotly_chart(charts.grafica_mapa_calor_7x24(mc["piv_kw"], "Mapa de Calor 7×24 — Potencia Activa Promedio (kW)", "kW", "YlOrRd", False), use_container_width=True)
                    elif var_heat.startswith("🌊"):
                        st.plotly_chart(charts.grafica_mapa_calor_7x24(mc["piv_thdi"], "Mapa de Calor 7×24 — Distorsión Armónica Corriente THD_I (%)", "%", "OrRd", False), use_container_width=True)
                    else:
                        st.plotly_chart(charts.grafica_mapa_calor_7x24(mc["piv_fp"], "Mapa de Calor 7×24 — Factor de Potencia Real (FP)", "FP", "RdYlGn", False), use_container_width=True)

                    st.markdown(
                        f'<div style="background:#f8fafc; border-left:4px solid #f59e0b; border-radius:8px; padding:10px 14px; font-size:0.84rem; color:#334155;">'
                        f'<b>🧠 {mc["estado_fantasma"]}:</b> consumo base mínimo de <b>{mc["p_base_kw"]:.1f} kW</b> en madrugada y domingos '
                        f'(<b>{mc["pct_no_prod"]:.1f}%</b> de la energía semanal). Revisar compresores en vacío con fugas de aire, HVAC sin horario e iluminación sin sensores.</div>',
                        unsafe_allow_html=True,
                    )

        # ======================================================================
        # TAB 3: 🔮 SIMULACIÓN POST-MEJORAS (ANTES VS. DESPUÉS — DEDICADA Y LIMPIA)
        # ======================================================================
        with sub_pq_sim:
            _render_section_header(
                "🔮",
                "Simulación del Sistema Eléctrico Post-Mejoras (Antes vs. Después)",
                "Activa o ajusta el paquete de mejoras propuesto para proyectar el nuevo estado eléctrico sobre los mismos 7 días medidos.",
            )

            sim_sig = f"{st.session_state.get('pq_archivo_nombre', '')}_{len(df_pq_norm)}_{pq_v_nom}_{pq_freq_nom}_{pq_isc_cat}"
            sug_cfg = pq.sugerir_config_mejoras_desde_auditoria(res_pq)

            def _cargar_defaults_sim():
                st.session_state["sim_aplicar_banco"] = sug_cfg["aplicar_banco"]
                st.session_state["sim_kvar_banco"] = max(25, int(sug_cfg["kvar_banco"]))
                st.session_state["sim_es_detuned"] = sug_cfg["es_detuned"]
                st.session_state["sim_aplicar_apf"] = sug_cfg["aplicar_apf"]
                st.session_state["sim_amp_apf"] = max(25, int(sug_cfg["amp_apf"]))
                st.session_state["sim_aplicar_react"] = sug_cfg["aplicar_reactancias_vfd"]
                st.session_state["sim_aplicar_bal"] = sug_cfg["aplicar_balanceo"]
                st.session_state["sim_pct_bal"] = int(sug_cfg["pct_mejora_balanceo"])
                st.session_state["sim_aplicar_zigzag"] = sug_cfg["aplicar_zigzag_neutro"]
                st.session_state["sim_aplicar_pico"] = sug_cfg["aplicar_recorte_pico"]
                st.session_state["sim_pct_pico"] = int(sug_cfg["pct_recorte_pico"])
                st.session_state["sim_aplicar_fant"] = sug_cfg["aplicar_red_fantasma"]
                st.session_state["sim_pct_fant"] = int(sug_cfg["pct_red_fantasma"])
                st.session_state["sim_aplicar_avr"] = sug_cfg["aplicar_avr_gen"]
                st.session_state["sim_aplicar_ups"] = sug_cfg["aplicar_ups_ridethrough"]
                st.session_state["sim_defaults_sig"] = sim_sig

            if st.session_state.get("sim_defaults_sig") != sim_sig or st.session_state.pop("sim_force_reset_rec", False):
                _cargar_defaults_sim()

            sim_esc_pend = st.session_state.pop("sim_apply_escenario", None)
            if sim_esc_pend is not None:
                st.session_state["sim_aplicar_apf"] = bool(sim_esc_pend.get("aplicar_apf", False))
                if "amp_apf" in sim_esc_pend:
                    st.session_state["sim_amp_apf"] = max(25, int(sim_esc_pend["amp_apf"]))
                st.session_state["sim_aplicar_react"] = bool(sim_esc_pend.get("aplicar_react", False))

            with st.expander("🛠️ Configurar Paquete de Mejoras a Simular (Pre-cargado desde el Diagnóstico)", expanded=True):
                sb_top1, sb_top2 = st.columns([2.4, 1.0], vertical_alignment="center")
                sb_top1.caption("Enciende o apaga medidas individualmente para mostrarle al cliente el efecto de cada fase del proyecto.")
                if sb_top2.button("🎯 Restaurar Recomendadas", use_container_width=True, key="btn_sim_reset_rec"):
                    st.session_state["sim_force_reset_rec"] = True
                    st.rerun()

                sc1, sc2, sc3 = st.columns(3, gap="medium")
                with sc1:
                    with st.container(border=True):
                        st.markdown("**🔋 1. Compensación Reactiva (FP)**")
                        s_banco_on = st.checkbox("Instalar Banco de Capacitores", key="sim_aplicar_banco")
                        s_kvar = st.number_input(
                            "Capacidad Banco (kVAR)", min_value=25, max_value=2000, step=25,
                            disabled=not s_banco_on, key="sim_kvar_banco",
                        )
                        s_detuned = st.checkbox(
                            "Con Reactores de Rechazo (Detuned p=7%)",
                            disabled=not s_banco_on, key="sim_es_detuned",
                            help="Desmárcalo para simular el riesgo de resonancia armónica con un banco convencional.",
                        )
                        s_avr_on = st.checkbox("Calibrar AVR / Gobernador Gen.", key="sim_aplicar_avr")

                with sc2:
                    with st.container(border=True):
                        st.markdown("**🌊 2. Mitigación de Armónicos**")
                        s_apf_on = st.checkbox("Instalar Filtro Activo (APF)", key="sim_aplicar_apf")
                        s_apf_a = st.number_input(
                            "Capacidad APF (A RMS)", min_value=25, max_value=1500, step=25,
                            disabled=not s_apf_on, key="sim_amp_apf",
                        )
                        s_react_on = st.checkbox("Reactancias AC 3–5% en VFDs", key="sim_aplicar_react")
                        s_zigzag_on = st.checkbox("Filtro Zigzag Secuencia Cero", key="sim_aplicar_zigzag")

                with sc3:
                    with st.container(border=True):
                        st.markdown("**⚖️ 3. Balanceo, Demanda y Control**")
                        s_bal_on = st.checkbox("Balanceo de Cargas entre Fases", key="sim_aplicar_bal")
                        s_pct_bal = st.slider(
                            "Reducción del desbalance (%)", 20, 85, step=5,
                            disabled=not s_bal_on, key="sim_pct_bal",
                        )
                        s_pico_on = st.checkbox("Recorte de Picos de Demanda", key="sim_aplicar_pico")
                        s_pct_pico = st.slider(
                            "Recorte Pico (%)", 2, 20, step=1,
                            disabled=not s_pico_on, key="sim_pct_pico",
                        )
                        s_fant_on = st.checkbox("Reducir Carga Fantasma", key="sim_aplicar_fant")
                        s_pct_fant = st.slider(
                            "Reducción fuera de turno (%)", 5, 45, step=5,
                            disabled=not s_fant_on, key="sim_pct_fant",
                        )
                        s_ups_on = st.checkbox("UPS Control + Ride-Through VFDs", key="sim_aplicar_ups")

            cfg_mejoras_cur = {
                "aplicar_banco": s_banco_on,
                "kvar_banco": float(s_kvar),
                "es_detuned": s_detuned,
                "aplicar_apf": s_apf_on,
                "amp_apf": float(s_apf_a),
                "aplicar_reactancias_vfd": s_react_on,
                "aplicar_balanceo": s_bal_on,
                "pct_mejora_balanceo": float(s_pct_bal),
                "aplicar_zigzag_neutro": s_zigzag_on,
                "aplicar_recorte_pico": s_pico_on,
                "pct_recorte_pico": float(s_pct_pico),
                "aplicar_red_fantasma": s_fant_on,
                "pct_red_fantasma": float(s_pct_fant),
                "aplicar_avr_gen": s_avr_on,
                "aplicar_ups_ridethrough": s_ups_on,
            }

            sim_res = pq.simular_escenario_post_mejoras(
                df_pq_norm,
                res_pq,
                cfg_mejoras_cur,
                v_nom=float(pq_v_nom),
                freq_nom=float(pq_freq_nom),
                isc_il_cat=pq_isc_cat,
                potencia_contratada_kw=float(pq_p_cont),
                fp_objetivo=float(pq_fp_obj),
                tarifa_kwh=float(pq_tarifa),
                moneda=pq_moneda_base,
                trafo_kva=float(pq_trafo_kva),
                trafo_ucc_pct=float(pq_trafo_ucc),
                banco_kvar_eval=float(pq_banco_eval),
                num_escalones_banco=int(pq_esc_banco),
            )
            res_sim = sim_res["res_sim"]
            rg_sim = res_sim["res_global"]
            ok_a_s, _, fuera_a_s, tot_c_s = sim_res["cumplimiento_antes"]
            ok_d_s, _, fuera_d_s, _ = sim_res["cumplimiento_sim"]

            for adv_s in sim_res["advertencias_sim"]:
                st.error(adv_s)

            sim_kpi_cards = [
                (
                    "🏆 Índice PQI (Antes → Después)",
                    f"{res_pq['pqi']:.0f}% → {res_sim['pqi']:.0f}%",
                    f"Mejora: {sim_res['delta_pqi']:+.1f} pts ({res_sim['estado_global'].split('—')[0].strip()})",
                    "#059669" if res_sim["pqi"] >= 80 else ("#d97706" if sim_res["delta_pqi"] > 0 else "#dc2626"),
                    "ok" if res_sim["pqi"] >= 80 else "warn",
                ),
                (
                    "📏 Parámetros en Norma",
                    f"{ok_a_s}/{tot_c_s} → {ok_d_s}/{tot_c_s}",
                    f"Fuera de rango: {fuera_a_s} → {fuera_d_s}",
                    "#059669" if fuera_d_s == 0 else "#0284c7",
                    "ok" if fuera_d_s == 0 else "info",
                ),
                (
                    "🔋 FP Real (Antes → Después)",
                    f"{res_pq['res_global']['fp_prom']:.2f} → {rg_sim['fp_prom']:.2f}",
                    f"cos(φ): {res_pq['res_global']['cos_phi_prom']:.2f} → {rg_sim['cos_phi_prom']:.2f}",
                    "#059669" if rg_sim["fp_prom"] >= 0.92 else "#d97706",
                    "ok" if rg_sim["fp_prom"] >= 0.92 else "warn",
                ),
                (
                    "🌊 THD_I / THD_V (P95)",
                    f"{rg_sim['thd_i_p95']:.1f}% / {rg_sim['thd_v_p95']:.1f}%",
                    f"Antes: {res_pq['res_global']['thd_i_p95']:.1f}% / {res_pq['res_global']['thd_v_p95']:.1f}% | K={rg_sim['factor_k_p95']:.2f}",
                    "#059669" if rg_sim["thd_v_p95"] <= 5.0 else "#dc2626",
                    "ok" if rg_sim["thd_v_p95"] <= 5.0 else "crit",
                ),
                (
                    "⚡ Capacidad Liberada",
                    f"{sim_res['kva_liberados_sim']:.1f} kVA",
                    f"Pico: −{sim_res['kw_recortados_sim']:.1f} kW | Ahorro 7d: {sim_res['kwh_ahorrados_7d']:,.0f} kWh",
                    "#0284c7",
                    "info",
                ),
            ]
            _render_kpi_grid(sim_kpi_cards, min_width=185)

            vista_sim = st.radio(
                "Vista de Simulación",
                [
                    "📊 Comparativa Global",
                    "🌊 Ondas y Espectros",
                    "📈 Tendencia 7 Días (kVA / FP)",
                    "📋 Tabla Antes vs. Después",
                ],
                horizontal=True,
                label_visibility="collapsed",
                key="pq_vista_sim",
            )

            if vista_sim.startswith("📊"):
                with st.container(border=True):
                    st.plotly_chart(
                        charts.grafica_comparativa_antes_despues(res_pq, res_sim),
                        use_container_width=True,
                        key="plt_sim_comp_main",
                    )
            elif vista_sim.startswith("🌊"):
                st_g1, st_g2 = st.columns([1.05, 1.0], gap="medium")
                with st_g1:
                    with st.container(border=True):
                        st.plotly_chart(
                            charts.grafica_ondas_antes_despues(
                                sim_res["ondas_antes"], sim_res["ondas_sim"], titulo_instante=res_pq["ts_pico_thd"]
                            ),
                            use_container_width=True,
                            key="plt_sim_ondas",
                        )
                with st_g2:
                    with st.container(border=True):
                        st.plotly_chart(
                            charts.grafica_espectro_antes_despues(
                                res_pq["df_espectro"], res_sim["df_espectro"], tipo="corriente"
                            ),
                            use_container_width=True,
                            key="plt_sim_esp_i",
                        )
                        st.plotly_chart(
                            charts.grafica_espectro_antes_despues(
                                res_pq["df_espectro"], res_sim["df_espectro"], tipo="tension"
                            ),
                            use_container_width=True,
                            key="plt_sim_esp_v",
                        )
            elif vista_sim.startswith("📈"):
                with st.container(border=True):
                    st.plotly_chart(
                        charts.grafica_potencia_fp_antes_despues(
                            df_pq_norm, sim_res["df_sim"], potencia_contratada_kw=float(pq_p_cont)
                        ),
                        use_container_width=True,
                        key="plt_sim_pot_fp",
                    )
            else:
                with st.container(border=True):
                    st.dataframe(sim_res["df_comparativa"], use_container_width=True, hide_index=True)

            with st.expander("ℹ️ Supuestos de Modelado y Criterios de Ingeniería", expanded=False):
                for sup in sim_res["supuestos_modelo"]:
                    st.markdown(f"- {sup}")

        # ======================================================================
        # TAB 4: ✅ VERIFICACIÓN POST-IMPLEMENTACIÓN (PROPUESTO VS. REAL)
        # ======================================================================
        with sub_pq_verif:
            _render_section_header(
                "✅",
                "Verificación Post-Implementación (Auditoría de Cumplimiento Real)",
                "Contrasta la medición original (Antes) y la meta acordada (Simulado) contra un nuevo registro de 7 días tomado después de ejecutar las mejoras.",
            )

            st.markdown(
                f'<div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); gap:10px; margin-bottom:12px;">'
                f'<div style="background:#ffffff; border:1px solid #e2e8f0; border-left:4px solid #ef4444; border-radius:10px; padding:10px 14px;">'
                f'<div style="font-size:0.75rem; font-weight:800; color:#991b1b;">PASO 1 • LÍNEA BASE (ANTES)</div>'
                f'<div style="font-size:0.95rem; font-weight:800; color:#0f172a; margin-top:3px;">PQI {res_pq["pqi"]:.1f}% | FP {res_pq["res_global"]["fp_prom"]:.2f}</div>'
                f'</div>'
                f'<div style="background:#ffffff; border:1px solid #e2e8f0; border-left:4px solid #10b981; border-radius:10px; padding:10px 14px;">'
                f'<div style="font-size:0.75rem; font-weight:800; color:#065f46;">PASO 2 • META PROPUESTA</div>'
                f'<div style="font-size:0.95rem; font-weight:800; color:#0f172a; margin-top:3px;">PQI {res_sim["pqi"]:.1f}% | FP {rg_sim["fp_prom"]:.2f}</div>'
                f'</div>'
                f'<div style="background:#ffffff; border:1px solid #e2e8f0; border-left:4px solid #0284c7; border-radius:10px; padding:10px 14px;">'
                f'<div style="font-size:0.75rem; font-weight:800; color:#075985;">PASO 3 • MEDICIÓN REAL (POST)</div>'
                f'<div style="font-size:0.86rem; font-weight:700; color:#475569; margin-top:3px;">{"Archivo cargado" if ("pq_df_post_raw" in st.session_state and not st.session_state["pq_df_post_raw"].empty) else "Pendiente de subir registro"}</div>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            with st.container(border=True):
                v_col1, v_col2 = st.columns([1.7, 1.3], vertical_alignment="center")
                tiene_post_pq = ("pq_df_post_raw" in st.session_state and not st.session_state["pq_df_post_raw"].empty)
                with v_col1:
                    archivo_post = st.file_uploader(
                        "📂 Subir registro REAL posterior a las mejoras (.csv o .xlsx)",
                        type=["csv", "xlsx"],
                        key=f"pq_uploader_post_{int(st.session_state.get('pq_uploader_post_rev', 0))}",
                    )
                with v_col2:
                    st.write("")
                    vb1, vb2 = st.columns([1.3, 0.95])
                    if vb1.button("🧪 Probar Demo", use_container_width=True, key="btn_pq_post_demo", help="Genera una medición posterior realista con ligera variación de campo para probar el acta de cumplimiento"):
                        rng_p = np.random.default_rng(77)
                        df_demo_post = sim_res["df_sim"].copy()
                        df_demo_post["p_kw"] = (df_demo_post["p_kw"] * rng_p.uniform(0.97, 1.04, len(df_demo_post))).round(2)
                        df_demo_post["q_kvar"] = (df_demo_post["q_kvar"] * rng_p.uniform(0.95, 1.06, len(df_demo_post))).clip(lower=0.0).round(2)
                        for _h_d in pq.ORDENES_ARMONICOS_CLAVE:
                            df_demo_post[f"hi_{_h_d}"] = (df_demo_post[f"hi_{_h_d}"] * rng_p.uniform(0.94, 1.08, len(df_demo_post))).round(2)
                            df_demo_post[f"hv_{_h_d}"] = (df_demo_post[f"hv_{_h_d}"] * rng_p.uniform(0.95, 1.06, len(df_demo_post))).round(2)
                        df_demo_post["thd_i"] = np.sqrt(sum(df_demo_post[f"hi_{_h_d}"] ** 2 for _h_d in pq.ORDENES_ARMONICOS_CLAVE)).round(2)
                        df_demo_post["thd_v"] = np.sqrt(sum(df_demo_post[f"hv_{_h_d}"] ** 2 for _h_d in pq.ORDENES_ARMONICOS_CLAVE)).round(2)
                        s_fund_p = np.sqrt(df_demo_post["p_kw"] ** 2 + df_demo_post["q_kvar"] ** 2).clip(lower=0.1)
                        df_demo_post["cos_phi"] = (df_demo_post["p_kw"] / s_fund_p).clip(0.10, 0.999).round(3)
                        df_demo_post["s_kva"] = (s_fund_p * np.sqrt(1.0 + (df_demo_post["thd_i"] / 100.0) ** 2)).round(2)
                        df_demo_post["fp"] = (df_demo_post["p_kw"] / df_demo_post["s_kva"].clip(lower=0.1)).clip(0.10, 0.998).round(3)
                        df_demo_post["timestamp"] = df_demo_post["timestamp"] + pd.Timedelta(days=30)
                        _limpiar_datos_post_pq(limpiar_uploader=True)
                        st.session_state["pq_df_post_raw"] = df_demo_post
                        st.session_state["pq_post_archivo_nombre"] = "medicion_real_post_mejoras_demo_7d.csv (Demo 30 días después)"
                        st.session_state["pq_post_source_mode"] = "demo"
                        st.session_state["pq_feedback_toast"] = ("Medición posterior de demostración cargada.", "✅")
                        st.rerun()
                    if vb2.button("🧹 Limpiar", use_container_width=True, disabled=(not tiene_post_pq), key="btn_pq_post_clear", help="Quita el archivo de verificación posterior"):
                        _limpiar_datos_post_pq(limpiar_uploader=True)
                        st.session_state["pq_feedback_toast"] = ("Datos de verificación posterior limpiados.", "🧹")
                        st.rerun()

                if archivo_post is not None:
                    sig_post = f"{archivo_post.name}_{archivo_post.size}"
                    st.session_state["pq_post_uploader_had_file"] = True
                    if st.session_state.get("pq_last_post_sig") != sig_post:
                        try:
                            if archivo_post.name.lower().endswith(".csv"):
                                df_post_leido = pd.read_csv(archivo_post, sep=None, engine="python")
                            else:
                                df_post_leido = pd.read_excel(archivo_post)
                            st.session_state["pq_df_post_raw"] = df_post_leido
                            st.session_state["pq_post_archivo_nombre"] = archivo_post.name
                            st.session_state["pq_last_post_sig"] = sig_post
                            st.session_state["pq_post_source_mode"] = "upload"
                            st.session_state["pq_post_uploader_had_file"] = True
                            st.session_state["pq_feedback_toast"] = (f"Archivo posterior '{archivo_post.name}' cargado.", "📂")
                            st.rerun()
                        except Exception as e_post:
                            st.error(f"No se pudo leer el archivo posterior: {e_post}")
                elif (
                    st.session_state.get("pq_post_source_mode") == "upload"
                    and st.session_state.get("pq_post_uploader_had_file", False)
                    and misma_seccion_pq
                ):
                    _limpiar_datos_post_pq(limpiar_uploader=False)
                    st.session_state["pq_feedback_toast"] = ("Archivo de verificación cerrado y limpiado.", "🧹")
                    st.rerun()

            verif_res = None
            if "pq_df_post_raw" in st.session_state and not st.session_state["pq_df_post_raw"].empty:
                df_post_norm, meta_post = pq.detectar_y_normalizar_dataframe(
                    st.session_state["pq_df_post_raw"],
                    v_nom=float(pq_v_nom),
                    freq_nom=float(pq_freq_nom),
                    deteccion_gen_auto=True,
                )
                verif_res = pq.verificar_cumplimiento_post_implementacion(
                    res_pq,
                    sim_res,
                    df_post_norm,
                    v_nom=float(pq_v_nom),
                    freq_nom=float(pq_freq_nom),
                    isc_il_cat=pq_isc_cat,
                    potencia_contratada_kw=float(pq_p_cont),
                    fp_objetivo=float(pq_fp_obj),
                    tarifa_kwh=float(pq_tarifa),
                    moneda=pq_moneda_base,
                    trafo_kva=float(pq_trafo_kva),
                    trafo_ucc_pct=float(pq_trafo_ucc),
                    banco_kvar_eval=float(pq_banco_eval),
                    num_escalones_banco=int(pq_esc_banco),
                )

                pct_v = verif_res["pct_cumplimiento"]
                if pct_v >= 85.0:
                    st.success(f"**{verif_res['dictamen_verif']}** — Archivo: `{st.session_state.get('pq_post_archivo_nombre', '')}`")
                elif pct_v >= 65.0:
                    st.warning(f"**{verif_res['dictamen_verif']}** — Archivo: `{st.session_state.get('pq_post_archivo_nombre', '')}`")
                else:
                    st.error(f"**{verif_res['dictamen_verif']}** — Archivo: `{st.session_state.get('pq_post_archivo_nombre', '')}`")

                verif_kpis = [
                    ("🎯 Cumplimiento Técnico", f"{pct_v:.1f}%", "Validación vs. propuesta", "#059669" if pct_v >= 85 else ("#d97706" if pct_v >= 65 else "#dc2626"), "ok" if pct_v >= 85 else ("warn" if pct_v >= 65 else "crit")),
                    ("✅ KPIs Cumplidos", f"{verif_res['n_cumple']} parámetros", "Dentro de meta acordada", "#059669", "ok"),
                    ("🟡 Mejora Parcial", f"{verif_res['n_parcial']} parámetros", "Mejoró pero bajo meta", "#d97706", "warn"),
                    ("🔴 No Cumplen Meta", f"{verif_res['n_incumple']} parámetros", "Revisar comisionamiento", "#dc2626" if verif_res["n_incumple"] > 0 else "#059669", "crit" if verif_res["n_incumple"] > 0 else "ok"),
                ]
                _render_kpi_grid(verif_kpis, min_width=185)

                vg1, vg2 = st.columns([1.25, 1.0], gap="medium")
                with vg1:
                    with st.container(border=True):
                        st.plotly_chart(
                            charts.grafica_comparativa_antes_despues(res_pq, res_sim, res_post=verif_res["res_post"]),
                            use_container_width=True,
                            key="plt_verif_3way",
                        )
                with vg2:
                    with st.container(border=True):
                        st.plotly_chart(
                            charts.grafica_espectro_antes_despues(
                                res_pq["df_espectro"], res_sim["df_espectro"], tipo="corriente",
                                df_esp_post=verif_res["res_post"]["df_espectro"],
                            ),
                            use_container_width=True,
                            key="plt_verif_esp_i",
                        )

                with st.container(border=True):
                    st.markdown("**🧾 Acta Comparativa Oficial: Antes (Línea Base) vs. Propuesto (Simulado) vs. Medido Real (Post)**")
                    st.dataframe(verif_res["df_verificacion"], use_container_width=True, hide_index=True)
            else:
                st.info("👆 Sube una nueva medición real de 7 días (o pulsa **🧪 Probar Demo**) para emitir el **Acta de Cumplimiento Post-Implementación** e incluirla automáticamente en el PDF y Excel.")

        # ======================================================================
        # TAB 5: 💰 SIMULADOR FINANCIERO (REPÚBLICA DOMINICANA RD$ / US$ / € + MITIGACIÓN HÍBRIDA)
        # ======================================================================
        with sub_pq_fin:
            _render_section_header(
                "💰",
                "Evaluación Financiera y Ambiental — Adaptada a República Dominicana (SIE / SENI)",
                "Tarifas EDEs (MTD-1, MTD-2, BTD en RD$ o US$), factor de emisión SENI (0.63 kg CO₂e/kWh), comparativa de mitigación híbrida y flujo de caja.",
            )

            presets_nombres = list(pq.PRESETS_ECONOMICOS.keys())
            if st.session_state.get("pq_perfil_econ_last") != pq_perfil_econ:
                st.session_state["pq_perfil_econ_last"] = pq_perfil_econ
                if pq_perfil_econ in presets_nombres:
                    st.session_state["fin_perfil_sel"] = pq_perfil_econ
            if "fin_perfil_sel" not in st.session_state or st.session_state["fin_perfil_sel"] not in presets_nombres:
                st.session_state["fin_perfil_sel"] = pq_perfil_econ if pq_perfil_econ in presets_nombres else presets_nombres[0]

            # Selector de Perfil Económico RD / Internacional
            pr_c1, pr_c2 = st.columns([2.2, 1.0], vertical_alignment="bottom")
            fin_perfil_cur = pr_c1.selectbox(
                "🇩🇴 Perfil Tarifario y Económico (República Dominicana / Internacional)",
                presets_nombres,
                key="fin_perfil_sel",
            )
            preset_cfg = pq.PRESETS_ECONOMICOS[fin_perfil_cur]
            if pr_c2.button("⚡ Aplicar Tarifa y Costos del Perfil", type="primary", use_container_width=True, key="btn_fin_apply_preset"):
                st.session_state["fin_force_preset"] = True
                st.rerun()

            st.caption(f"ℹ️ {preset_cfg['descripcion']}")

            red_fant_sim = int(cfg_mejoras_cur["pct_red_fantasma"]) if cfg_mejoras_cur["aplicar_red_fantasma"] else 0
            rec_pico_sim = int(cfg_mejoras_cur["pct_recorte_pico"]) if cfg_mejoras_cur["aplicar_recorte_pico"] else 0

            capex_banco_preset = float(cfg_mejoras_cur["kvar_banco"] * preset_cfg["costo_unit_kvar"]) if cfg_mejoras_cur["aplicar_banco"] else 0.0
            capex_apf_preset = float(cfg_mejoras_cur["amp_apf"] * preset_cfg["costo_unit_apf_a"]) if cfg_mejoras_cur["aplicar_apf"] else 0.0
            capex_otros_preset = (
                (preset_cfg["capex_bal_base"] if cfg_mejoras_cur["aplicar_balanceo"] else 0.0)
                + (preset_cfg["capex_react_base"] if cfg_mejoras_cur["aplicar_reactancias_vfd"] else 0.0)
                + (preset_cfg["capex_zigzag_base"] if cfg_mejoras_cur["aplicar_zigzag_neutro"] else 0.0)
            )

            fin_sig_full = f"{sim_sig}_{fin_perfil_cur}"
            esc_pend = st.session_state.pop("fin_apply_escenario", None)
            if esc_pend is not None:
                st.session_state["fin_capex_banco"] = float(esc_pend["capex_banco"])
                st.session_state["fin_capex_apf"] = float(esc_pend["capex_apf"])
                st.session_state["fin_capex_otros"] = float(esc_pend["capex_otros"])
                st.session_state["fin_init_sig"] = fin_sig_full
            elif (
                st.session_state.pop("fin_force_preset", False)
                or st.session_state.pop("fin_sync_from_sim", False)
                or st.session_state.get("fin_init_sig") != fin_sig_full
            ):
                st.session_state["fin_moneda"] = preset_cfg["moneda"]
                st.session_state["fin_tasa_cambio"] = float(preset_cfg["tasa_cambio_rd_usd"])
                st.session_state["fin_cargo_kw"] = float(preset_cfg["cargo_demanda_kw_mes"])
                st.session_state["fin_co2"] = float(preset_cfg["factor_emision_co2"])
                st.session_state["fin_t_punta"] = float(preset_cfg["tarifa_punta"])
                st.session_state["fin_t_llano"] = float(preset_cfg["tarifa_llano"])
                st.session_state["fin_t_valle"] = float(preset_cfg["tarifa_valle"])
                st.session_state["fin_fp_umbral"] = float(preset_cfg["fp_umbral_pen"])
                st.session_state["fin_wacc"] = float(preset_cfg["wacc_pct"])
                st.session_state["fin_opex_pct"] = float(preset_cfg["opex_pct"])
                st.session_state["fin_capex_banco"] = capex_banco_preset
                st.session_state["fin_capex_apf"] = capex_apf_preset
                st.session_state["fin_capex_otros"] = capex_otros_preset if capex_otros_preset > 0 else float(preset_cfg["capex_bal_base"])
                st.session_state["fin_red_fant"] = red_fant_sim
                st.session_state["fin_rec_pico"] = rec_pico_sim
                st.session_state["fin_init_sig"] = fin_sig_full

            with st.expander("🧾 Parámetros Tarifarios (EDEs RD / SIE), CAPEX Local y Tasa de Descuento (WACC)", expanded=True):
                fs_top1, fs_top2 = st.columns([2.3, 1.1], vertical_alignment="center")
                fs_top1.caption("Ajusta los valores exactos de tu factura EDESUR/EDENORTE/EDEESTE o sincroniza los montos con **🔮 3. Simulación**.")
                if fs_top2.button("🔗 Sincronizar con Simulación", use_container_width=True, key="btn_fin_sync_sim"):
                    st.session_state["fin_sync_from_sim"] = True
                    st.rerun()

                fin_g1, fin_g2 = st.columns(2, gap="medium")
                with fin_g1:
                    with st.container(border=True):
                        st.markdown("**⚡ Estructura Tarifaria, Tasa RD$/US$ y Emisiones SENI**")
                        fc1, fc2, fc3, fc4 = st.columns([0.85, 0.95, 1.1, 1.0])
                        fin_moneda = fc1.selectbox("Moneda", ["RD$", "US$", "€"], key="fin_moneda")
                        fin_tasa_cambio = fc2.number_input("RD$ / US$", min_value=1.0, max_value=200.0, step=0.25, key="fin_tasa_cambio", help="Tasa de referencia BCRD para equivalencia en dólares.")
                        fin_cargo_kw = fc3.number_input(f"Demanda ({fin_moneda}/kW-mes)", min_value=0.0, step=25.0 if fin_moneda == "RD$" else 1.0, key="fin_cargo_kw")
                        fin_co2 = fc4.number_input("CO₂ (kg/kWh)", min_value=0.05, max_value=1.2, step=0.02, key="fin_co2", help="SENI RD (MEM): 0.63 kg CO₂e/kWh.")

                        step_tar = 0.25 if fin_moneda == "RD$" else 0.01
                        ft1, ft2, ft3, ft4 = st.columns([1.0, 1.0, 1.0, 0.9])
                        fin_t_punta = ft1.number_input(f"Punta ({fin_moneda}/kWh)", min_value=0.01, step=step_tar, key="fin_t_punta", help="En RD (SENI): 19:00–23:59.")
                        fin_t_llano = ft2.number_input(f"Llano ({fin_moneda}/kWh)", min_value=0.01, step=step_tar, key="fin_t_llano")
                        fin_t_valle = ft3.number_input(f"Valle ({fin_moneda}/kWh)", min_value=0.01, step=step_tar, key="fin_t_valle")
                        fin_fp_umbral = ft4.number_input("Penal. FP <", min_value=0.80, max_value=0.98, step=0.01, key="fin_fp_umbral", help="En EDEs RD el recargo por reactiva aplica con FP < 0.90.")

                        fa1, fa2 = st.columns(2)
                        fin_red_fant = fa1.slider("Reducción Carga Fantasma (%)", 0, 50, step=5, key="fin_red_fant")
                        fin_rec_pico = fa2.slider("Recorte Pico Demanda (%)", 0, 25, step=1, key="fin_rec_pico")

                with fin_g2:
                    with st.container(border=True):
                        st.markdown("**🏗️ Inversión Local (CAPEX), OPEX y Evaluación**")
                        step_capex = 25000.0 if fin_moneda == "RD$" else 500.0
                        fi1, fi2 = st.columns(2)
                        fin_capex_banco = fi1.number_input(f"CAPEX Banco ({int(cfg_mejoras_cur['kvar_banco'])} kVAR)", min_value=0.0, step=step_capex, key="fin_capex_banco")
                        fin_capex_apf = fi2.number_input(f"CAPEX Filtro APF ({int(cfg_mejoras_cur['amp_apf'])} A)", min_value=0.0, step=step_capex, key="fin_capex_apf")

                        fi3, fi4 = st.columns(2)
                        fin_capex_otros = fi3.number_input("CAPEX Balanceo / Reactancias / Otros", min_value=0.0, step=step_capex / 2.0, key="fin_capex_otros")
                        fin_opex_pct = fi4.number_input("OPEX Mant. Anual (% CAPEX)", min_value=0.0, max_value=20.0, step=0.5, key="fin_opex_pct")

                        fw1, fw2 = st.columns(2)
                        fin_wacc = fw1.number_input("Tasa Descuento WACC (%)", min_value=1.0, max_value=30.0, step=0.5, key="fin_wacc")
                        fin_horiz = fw2.selectbox("Horizonte (Años)", [3, 5, 7, 10], index=1, key="fin_horiz")

            # Ajustar costos unitarios a la moneda seleccionada por el usuario
            if fin_moneda == "RD$":
                cu_kvar_use = round(130.0 * float(fin_tasa_cambio), -2)
                cu_apf_use = round(185.0 * float(fin_tasa_cambio), -2)
                c_react_use = round(1850.0 * float(fin_tasa_cambio), -3)
                c_bal_use = round(1200.0 * float(fin_tasa_cambio), -3)
            elif fin_moneda == "US$":
                cu_kvar_use, cu_apf_use, c_react_use, c_bal_use = 130.0, 185.0, 1850.0, 1200.0
            else:
                cu_kvar_use, cu_apf_use, c_react_use, c_bal_use = 115.0, 165.0, 1800.0, 1200.0

            fin_res = pq.calcular_evaluacion_financiera_pq(df_pq_norm, res_pq, {
                "moneda_sim": fin_moneda,
                "tasa_cambio_rd_usd": fin_tasa_cambio,
                "horario_punta": preset_cfg["horario_punta"],
                "perfil_economico": fin_perfil_cur,
                "tarifa_punta": fin_t_punta,
                "tarifa_llano": fin_t_llano,
                "tarifa_valle": fin_t_valle,
                "cargo_demanda_kw_mes": fin_cargo_kw,
                "fp_umbral_pen": fin_fp_umbral,
                "factor_emision_co2": fin_co2,
                "capex_banco_detuned": fin_capex_banco,
                "capex_filtro_apf": fin_capex_apf,
                "capex_balanceo_otros": fin_capex_otros,
                "costo_unit_kvar": cu_kvar_use,
                "costo_unit_apf_a": cu_apf_use,
                "capex_reactancias_est": c_react_use,
                "capex_balanceo_est": c_bal_use,
                "opex_anual_pct": fin_opex_pct,
                "pct_reduccion_fantasma": fin_red_fant,
                "pct_recorte_pico_kw": fin_rec_pico,
                "tasa_descuento_pct": fin_wacc,
                "horizonte_anios": fin_horiz,
            })

            m_raw = fin_res["moneda"]
            m_s = f"{m_raw} " if len(str(m_raw)) > 1 else m_raw
            pb_lbl = f"{fin_res['payback_meses']:.1f} meses" if fin_res.get("payback_meses") else "No recupera"
            pb_sub = f"{fin_res['payback_anios']:.2f} años (Payback simple)" if fin_res.get("payback_anios") else "Ajustar inversión/ahorros"
            tir_lbl = f"{fin_res['tir_pct']:.1f}%" if fin_res.get("tir_pct") is not None else "N/A"
            usd_capex_note = f"≈ US$ {fin_res['capex_usd_equiv']:,.0f} @ {fin_tasa_cambio:.2f}" if m_raw == "RD$" else f"OPEX mant. anual: {m_s}{fin_res['opex_anual']:,.0f} ({fin_opex_pct:.1f}%)"
            usd_aho_note = f"≈ US$ {fin_res['ahorro_neto_usd_equiv']:,.0f}/año | Bruto: {m_s}{fin_res['ahorro_bruto_yr']:,.0f}" if m_raw == "RD$" else f"Bruto: {m_s}{fin_res['ahorro_bruto_yr']:,.0f} (−OPEX)"

            fin_kpi_cards = [
                ("🧾 Factura Anual Estimada", f"{m_s}{fin_res['factura_anual_actual']:,.0f} / año", f"Energía: {m_s}{fin_res['costo_energia_yr']:,.0f} | Reactiva: {m_s}{fin_res['costo_pen_reactiva_yr']:,.0f}", "#0b2239", "info"),
                ("🏗️ Inversión Total (CAPEX)", f"{m_s}{fin_res['capex_total']:,.0f}", usd_capex_note, "#0284c7", "info"),
                ("💵 Ahorro Neto Anual", f"{m_s}{fin_res['ahorro_neto_yr']:,.0f} / año", usd_aho_note, "#059669" if fin_res["ahorro_neto_yr"] > 0 else "#dc2626", "ok" if fin_res["ahorro_neto_yr"] > 0 else "crit"),
                ("⏱️ Periodo de Recuperación", pb_lbl, pb_sub, "#059669" if (fin_res.get("payback_meses") and fin_res["payback_meses"] <= 24) else "#d97706", "ok" if (fin_res.get("payback_meses") and fin_res["payback_meses"] <= 24) else "warn"),
                (f"📈 VAN ({fin_res['horizonte']} años @ {fin_res['wacc_pct']}%)", f"{m_s}{fin_res['van']:,.0f}", f"TIR: {tir_lbl} | ROI Acum.: {fin_res['roi_pct']:.0f}%", "#059669" if fin_res["van"] > 0 else "#dc2626", "ok" if fin_res["van"] > 0 else "crit"),
                ("🌱 Huella de Carbono (SENI)", f"-{fin_res['t_co2_ahorro_yr']:.1f} t CO₂e/año", f"Actual: {fin_res['t_co2_actual_yr']:.1f} t | Gen 7d: ~{fin_res.get('galones_diesel_7d', 0):.0f} gal ({fin_res['litros_diesel_7d']:.0f} L)", "#10b981", "ok"),
            ]
            _render_kpi_grid(fin_kpi_cards, min_width=185)

            fg1, fg2 = st.columns(2, gap="medium")
            with fg1:
                with st.container(border=True):
                    st.plotly_chart(charts.grafica_desglose_ahorros_financieros(fin_res), use_container_width=True)
            with fg2:
                with st.container(border=True):
                    st.plotly_chart(charts.grafica_flujo_caja_financiero(fin_res), use_container_width=True)

            with st.expander("📋 Ver Tabla de Flujo de Caja Proyectado Año a Año", expanded=False):
                st.dataframe(
                    fin_res["df_flujo"].drop(columns=["anio_num"], errors="ignore"),
                    use_container_width=True,
                    hide_index=True,
                )

            comp_hib = fin_res.get("comparativa_hibrida")
            if comp_hib:
                with st.container(border=True):
                    st.markdown("**⚖️ Comparativa Económica de Mitigación Armónica: Solo AHF vs. Estrategia Híbrida vs. Pasivo**")
                    ea, eb, ec_s = comp_hib["esc_a"], comp_hib["esc_b"], comp_hib["esc_c"]
                    hib_kpis = [
                        ("🔌 Calibre AHF (Completo → Híbrido)", f"{ea['AHF (A)']} A → {eb['AHF (A)']} A", f"Ahorro calibre: {max(0, ea['AHF (A)'] - eb['AHF (A)'])} A con reactancias 3–5%", "#0284c7", "info"),
                        ("💰 Ahorro CAPEX Estrategia Híbrida", f"{m_s}{comp_hib['ahorro_capex_hibrido']:,.0f}", f"{comp_hib['ahorro_capex_hibrido_pct']:.1f}% total | {comp_hib['ahorro_arm_hibrido_pct']:.1f}% en filtrado armónico", "#059669" if comp_hib["ahorro_capex_hibrido"] > 0 else "#64748b", "ok" if comp_hib["ahorro_capex_hibrido"] > 0 else "info"),
                        ("⏱️ Payback Híbrido vs. Solo AHF", f"{eb['Payback (meses)']:.1f} m" if eb.get("Payback (meses)") else "N/A", f"Solo AHF: {ea['Payback (meses)']:.1f} m | VAN Híbrido: {m_s}{eb['VAN']:,.0f}" if ea.get("Payback (meses)") else f"VAN Híbrido: {m_s}{eb['VAN']:,.0f}", "#059669", "ok"),
                        ("📏 Escenario Pasivo (Sin AHF)", f"TDD {ec_s['TDD Residual (%)']:.1f}%", ec_s["Cumple IEEE 519"], "#059669" if ec_s["cumple_bool"] else "#dc2626", "ok" if ec_s["cumple_bool"] else "crit"),
                    ]
                    _render_kpi_grid(hib_kpis, min_width=185)

                    st.plotly_chart(charts.grafica_comparativa_mitigacion_hibrida(comp_hib), use_container_width=True)
                    st.dataframe(comp_hib["df_escenarios"], use_container_width=True, hide_index=True)

                    st.markdown(
                        f'<div style="background:#ecfdf5; border-left:4px solid #059669; border-radius:8px; padding:10px 14px; font-size:0.84rem; color:#064e3b; margin:8px 0 10px 0;">'
                        f'<b>🧠 Dictamen Financiero-Técnico:</b> {_md_to_html(comp_hib["recomendacion_texto"])}</div>',
                        unsafe_allow_html=True,
                    )

                    hb1, hb2, hb3 = st.columns(3, gap="small")
                    if hb1.button(f"📥 Cargar Escenario A (Solo AHF {ea['AHF (A)']} A)", use_container_width=True, key="btn_load_esc_a"):
                        st.session_state["fin_apply_escenario"] = {"capex_banco": ea["CAPEX Banco"], "capex_apf": ea["CAPEX AHF"], "capex_otros": ea["CAPEX Otros/React."]}
                        st.session_state["sim_apply_escenario"] = {"aplicar_apf": ea["AHF (A)"] > 0, "amp_apf": max(25, int(ea["AHF (A)"])), "aplicar_react": False}
                        st.session_state["pq_feedback_toast"] = ("Escenario A (Solo AHF Completo) cargado en Simulación y ROI.", "⚡")
                        st.rerun()
                    if hb2.button(f"⭐ Cargar Escenario B (Híbrido {eb['AHF (A)']} A)", type="primary", use_container_width=True, key="btn_load_esc_b"):
                        st.session_state["fin_apply_escenario"] = {"capex_banco": eb["CAPEX Banco"], "capex_apf": eb["CAPEX AHF"], "capex_otros": eb["CAPEX Otros/React."]}
                        st.session_state["sim_apply_escenario"] = {"aplicar_apf": eb["AHF (A)"] > 0, "amp_apf": max(25, int(eb["AHF (A)"])), "aplicar_react": True}
                        st.session_state["pq_feedback_toast"] = ("Estrategia Híbrida (Reactancias + AHF Reducido) cargada en Simulación y ROI.", "⭐")
                        st.rerun()
                    if hb3.button("📥 Cargar Escenario C (Solo Pasivo)", use_container_width=True, key="btn_load_esc_c"):
                        st.session_state["fin_apply_escenario"] = {"capex_banco": ec_s["CAPEX Banco"], "capex_apf": 0.0, "capex_otros": ec_s["CAPEX Otros/React."]}
                        st.session_state["sim_apply_escenario"] = {"aplicar_apf": False, "aplicar_react": True}
                        st.session_state["pq_feedback_toast"] = ("Escenario C (Mitigación Pasiva Básica) cargado en Simulación y ROI.", "🛠️")
                        st.rerun()

        # ======================================================================
        # TAB 6: 📄 CENTRO DE ENTREGABLES (MATRIZ, SOLUCIONES, PDF/EXCEL E HISTORIAL)
        # ======================================================================
        with sub_pq5:
            _render_section_header(
                "📄",
                "Centro de Entregables, Cumplimiento Normativo e Historial",
                "Descarga el informe ejecutivo completo (PDF/Excel), revisa la matriz normativa y administra los estudios guardados del cliente.",
            )

            # Tarjeta superior de Exportación y Guardado
            with st.container(border=True):
                st.markdown("**📦 Contenido Incluido en tus Informes Exportables:**")
                inc_verif_pill = (
                    f'<span class="ec-pill" style="background:#ecfdf5; color:#047857; border:1px solid #a7f3d0;">✅ Verificación Real ({verif_res["pct_cumplimiento"]:.0f}%)</span>'
                    if verif_res is not None else
                    '<span class="ec-pill" style="background:#f1f5f9; color:#64748b; border:1px solid #cbd5e1;">⚪ Verificación Real (opcional)</span>'
                )
                st.markdown(
                    f'<div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:12px;">'
                    f'<span class="ec-pill" style="background:#ecfdf5; color:#047857; border:1px solid #a7f3d0;">✅ Auditoría 7 Días + Gráficas</span>'
                    f'<span class="ec-pill" style="background:#ecfdf5; color:#047857; border:1px solid #a7f3d0;">✅ Simulación Post-Mejoras ({res_pq["pqi"]:.0f}% → {res_sim["pqi"]:.0f}%)</span>'
                    f'<span class="ec-pill" style="background:#ecfdf5; color:#047857; border:1px solid #a7f3d0;">✅ Caso Financiero (ROI / VAN / CO₂)</span>'
                    f'{inc_verif_pill}'
                    f'</div>',
                    unsafe_allow_html=True,
                )

                ac1, ac2, ac3 = st.columns(3, gap="medium")
                with ac1:
                    if st.button("💾 Guardar Estudio en Base de Datos", type="primary", use_container_width=True, key="btn_save_pq_db"):
                        est_id = db.guardar_estudio_calidad({
                            **meta_estudio_cur,
                            "v_nom": pq_v_nom,
                            "freq_nom": pq_freq_nom,
                            "dias_medidos": round(res_pq["res_global"]["horas"] / 24.0, 2),
                            "muestras": len(df_pq_norm),
                            "pqi": res_pq["pqi"],
                            "estado_global": res_pq["estado_global"],
                            "kwh_red": res_pq["res_red"]["kwh"],
                            "kwh_generador": res_pq["res_gen"]["kwh"],
                            "horas_generador": res_pq["res_gen"]["horas"],
                            "transiciones_ats": res_pq["transiciones_gen"],
                            "p_max_kw": res_pq["res_global"]["p_max"],
                            "fp_prom": res_pq["res_global"]["fp_prom"],
                            "cos_phi_prom": res_pq["res_global"]["cos_phi_prom"],
                            "thd_v_p95": res_pq["res_global"]["thd_v_p95"],
                            "thd_i_p95": res_pq["res_global"]["thd_i_p95"],
                            "deseq_v_p95": res_pq["res_global"]["deseq_v_p95"],
                            "deseq_i_p95": res_pq["res_global"]["deseq_i_p95"],
                            "factor_k_p95": res_pq["res_global"]["factor_k_p95"],
                            "kvar_recomendados": res_pq["kvar_comercial"],
                            "resumen_json": res_pq["resumen_json"],
                        })
                        st.success(f"✅ Estudio #{est_id} guardado en el historial SQLite.")

                slug_cli = "".join(c if c.isalnum() else "_" for c in meta_estudio_cur["cliente"]).strip("_") or "Planta"
                with ac2:
                    pdf_pq_bytes = exporter.generar_pdf_calidad_energia(
                        meta_estudio_cur, res_pq, df_mediciones=df_pq_norm, fin_res=fin_res, sim_res=sim_res, verif_res=verif_res
                    )
                    st.download_button(
                        "📄 Descargar Informe Ejecutivo PDF (.pdf)",
                        data=pdf_pq_bytes,
                        file_name=f"Auditoria_Calidad_Energia_{slug_cli}.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                        key="dl_pq_pdf",
                    )
                with ac3:
                    xlsx_pq_bytes = exporter.generar_excel_calidad_energia(
                        meta_estudio_cur, res_pq, df_pq_norm, fin_res=fin_res, sim_res=sim_res, verif_res=verif_res
                    )
                    st.download_button(
                        "📊 Descargar Informe Completo Excel (.xlsx)",
                        data=xlsx_pq_bytes,
                        file_name=f"Auditoria_Calidad_Energia_{slug_cli}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                        key="dl_pq_xlsx",
                    )

            vista_ent = st.radio(
                "Contenido de Informes e Historial",
                [
                    f"📏 Matriz Normativa ({len(df_cumpl)})",
                    f"🛠️ Plan de Soluciones ({len(res_pq['diagnosticos'])})",
                    "🗂️ Historial de Estudios Guardados",
                ],
                horizontal=True,
                label_visibility="collapsed",
                key="pq_vista_entregables",
            )

            if vista_ent.startswith("📏"):
                with st.container(border=True):
                    flt_cumpl = st.radio(
                        "Filtrar parámetros:",
                        [f"Todos ({len(df_cumpl)})", f"🔴 Fuera de Rango / Precaución ({n_fuera + n_prec})", f"🟢 En Rango ({n_ok})"],
                        horizontal=True,
                        key="pq_flt_cumpl",
                    )
                    if flt_cumpl.startswith("🔴"):
                        df_cumpl_vis = df_cumpl[df_cumpl["Estado"].str.contains("Fuera|Precaución")]
                    elif flt_cumpl.startswith("🟢"):
                        df_cumpl_vis = df_cumpl[df_cumpl["Estado"].str.contains("En rango")]
                    else:
                        df_cumpl_vis = df_cumpl
                    st.dataframe(df_cumpl_vis, use_container_width=True, hide_index=True)

            elif vista_ent.startswith("🛠️"):
                sev_estilos = {
                    "CRÍTICO": ("#fef2f2", "#ef4444", "🔴 CRÍTICO"),
                    "ALERTA": ("#fffbeb", "#f59e0b", "🟠 ALERTA"),
                    "PRECAUCIÓN": ("#f0f9ff", "#0284c7", "🔵 PRECAUCIÓN"),
                    "ÓPTIMO": ("#ecfdf5", "#10b981", "🟢 ÓPTIMO"),
                }
                s_cols = st.columns(2, gap="medium")
                for idx_s, d_sol in enumerate(res_pq["diagnosticos"]):
                    bg_c, bd_c, lbl_s = sev_estilos.get(d_sol["severidad"], ("#f8fafc", "#64748b", d_sol["severidad"]))
                    with s_cols[idx_s % 2]:
                        st.markdown(
                            f'<div style="background:{bg_c}; border:1px solid #e2e8f0; border-left:5px solid {bd_c}; '
                            f'border-radius:10px; padding:13px 16px; margin-bottom:12px; box-shadow:0 2px 6px rgba(0,0,0,0.03);">'
                            f'<div style="font-weight:800; color:#0b2239; font-size:0.96rem; margin-bottom:5px;">{lbl_s} — {d_sol["categoria"]}</div>'
                            f'<div style="color:#0f172a; font-size:0.86rem; margin-bottom:4px;"><b>📊 Hallazgo:</b> {d_sol["hallazgo"]}</div>'
                            f'<div style="color:#334155; font-size:0.84rem; margin-bottom:5px;"><b>🔎 Qué ocurre:</b> {d_sol["explicacion"]}</div>'
                            f'<div style="color:#0b2239; font-size:0.86rem;"><b>🛠️ Solución:</b> {d_sol["solucion"]}</div>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )

            else:
                with st.container(border=True):
                    ver_todos_pq = st.checkbox("Mostrar estudios de todas las empresas (uso interno)", value=False, key="pq_hist_all_emp")
                    df_est_pq = db.obtener_estudios_calidad(cliente=None if ver_todos_pq else empresa_activa)
                    if df_est_pq.empty:
                        st.info(f"Aún no has guardado estudios de calidad de energía para **{empresa_activa}**. Pulsa **💾 Guardar Estudio en Base de Datos** arriba.")
                    else:
                        cols_show_pq = [
                            "id", "fecha_estudio", "cliente", "punto_medicion", "analizador",
                            "pqi", "estado_global", "kwh_red", "kwh_generador", "p_max_kw",
                            "fp_prom", "thd_v_p95", "thd_i_p95", "deseq_v_p95", "kvar_recomendados"
                        ]
                        st.dataframe(df_est_pq[cols_show_pq], use_container_width=True, hide_index=True)
                        hd1, hd2 = st.columns([1.4, 1.0], vertical_alignment="bottom")
                        del_id_pq = hd1.selectbox("Eliminar estudio guardado (ID):", df_est_pq["id"].tolist(), key="pq_del_sel")
                        if hd2.button("🗑️ Eliminar Estudio Seleccionado", use_container_width=True, key="btn_pq_del"):
                            db.eliminar_estudio_calidad(int(del_id_pq))
                            st.success(f"Estudio #{del_id_pq} eliminado.")
                            st.rerun()
    else:
        st.info("👆 Sube un archivo CSV/Excel de tu analizador **Fluke 1736/1738** o **Circutor MYeBOX**, o pulsa **🧪 Cargar Caso Realista (7 Días — Main ATS)** arriba para iniciar el diagnóstico.")
elif seccion_activa == "📈 Proyección y Escenarios":
    eq_sim = st.session_state.get("ultimo_equipo_eval") or equipo_seleccionado
    if "ultimo_resultado" not in st.session_state or eq_sim is None:
        st.info("Ejecuta primero una evaluación (Rápida o Registrada) en '🔍 Evaluación de Activos' para proyectar el comportamiento futuro.")
    else:
        res = st.session_state["ultimo_resultado"]
        st.subheader(f"Simulación de Degradación Futura: {eq_sim['tag']} — {eq_sim['nombre']}")

        delta_t = st.slider(
            "Simular variación de temperatura de trabajo (°C) — Ej. aumento de carga, verano o suciedad en disipadores:",
            min_value=-20.0, max_value=40.0, value=10.0, step=1.0
        )

        fig_proj = charts.grafica_proyeccion_vida(
            vida_restante_actual=res["vida_restante_anios"],
            t_hotspot_actual=res["t_hotspot"],
            t_max_aisl=res["t_max_aisl"],
            delta_temp_simulado=delta_t,
            tipo_equipo=eq_sim["tipo"],
            horas_ano=float(eq_sim["horas_anuales"]),
            health_index=res["health_index"]
        )
        st.plotly_chart(fig_proj, use_container_width=True)

        t_nueva = res["t_hotspot"] + delta_t
        vida_nueva, f_aa_nuevo, _ = de.calcular_vida_remanente_realista(
            tipo=eq_sim["tipo"],
            t_hotspot=t_nueva,
            t_max_aisl=res["t_max_aisl"],
            horas_ano=float(eq_sim["horas_anuales"]),
            health_index=res["health_index"]
        )

        st.warning(
            f"**Impacto del escenario simulado ({delta_t:+.0f} °C):** "
            f"La temperatura crítica pasaría de **{res['t_hotspot']} °C** a **{t_nueva:.1f} °C** "
            f"(factor de envejecimiento **{f_aa_nuevo}x**), modificando la vida útil remanente estimada "
            f"de **{res['vida_restante_anios']} años** a **{vida_nueva} años**."
        )

# ==============================================================================
# PESTAÑA: FICHA TÉCNICA COMPLETA DEL EQUIPO (ORGANIZADA EN TARJETAS)
# ==============================================================================
elif seccion_activa == "📄 Ficha Técnica del Equipo":
    if equipo_seleccionado is None:
        st.info("Selecciona un equipo en la barra lateral para consultar su ficha técnica completa.")
    else:
        eq = equipo_seleccionado
        _render_section_header(
            "📄",
            f"Hoja de Vida y Datos de Placa: {eq['tag']} — {eq['nombre']}",
            f"Empresa: {eq.get('empresa') or empresa_activa} • Clasificación: {eq['tipo']} • Registrado el: {eq.get('fecha_registro', 'N/D')}",
        )

        ficha_kpis = [
            ("🏷️ Criticidad", str(eq.get("criticidad", "B - Esencial")).split(" ")[0], str(eq.get("criticidad", "B - Esencial")), "#dc2626" if str(eq.get("criticidad", "")).startswith("A") else "#0284c7", "crit" if str(eq.get("criticidad", "")).startswith("A") else "info"),
            ("⚡ Potencia Nominal", f"{eq['potencia_nom']} {eq['unidad_potencia']}", f"{eq['tension_nom']} V | {eq['corriente_nom']} A ({eq['frecuencia']} Hz)", "#0b2239", "info"),
            ("🌡️ Aislamiento / Eficiencia", str(eq["clase_aislamiento"]), str(eq["eficiencia_clase"]), "#059669", "ok"),
            ("⏱️ Régimen y Reposición", f"{eq.get('horas_anuales', 0):.0f} h/año", f"Valor est.: ${eq.get('costo_reposicion', 0):,.0f}", "#116466", "info"),
        ]
        _render_kpi_grid(ficha_kpis, min_width=190)

        f1, f2, f3 = st.columns(3, gap="medium")
        with f1:
            with st.container(border=True):
                st.markdown("#### 🏭 1. Identificación y Fabricante")
                st.write(f"- **Empresa / Cliente:** **{eq.get('empresa') or empresa_activa}**")
                st.write(f"- **TAG / Código:** `{eq['tag']}`")
                st.write(f"- **Fabricante / Marca:** {eq.get('fabricante') or 'No especificado'}")
                st.write(f"- **Modelo / Cat. No.:** {eq.get('modelo_cat') or 'No especificado'}")
                st.write(f"- **Número de Serie:** {eq.get('num_serie') or 'No especificado'}")
                st.write(f"- **Carcasa (Frame):** {eq.get('frame_carcasa') or 'No especificado'}")
                st.write(f"- **Cerramiento / Protección:** {eq.get('cerramiento_ip') or 'No especificado'}")
                st.write(f"- **Costo Reposición Est.:** `${eq.get('costo_reposicion', 0):,.2f}`")

        with f2:
            with st.container(border=True):
                st.markdown("#### ⚡ 2. Parámetros Eléctricos y Térmicos")
                st.write(f"- **Potencia Nominal:** {eq['potencia_nom']} {eq['unidad_potencia']}")
                st.write(f"- **Tensión Nominal:** {eq['tension_nom']} V")
                st.write(f"- **Corriente Nominal:** {eq['corriente_nom']} A")
                st.write(f"- **Frecuencia:** {eq['frecuencia']} Hz")
                st.write(f"- **Clase Térmica / Aislamiento:** {eq['clase_aislamiento']}")
                st.write(f"- **Clase Eficiencia / Tec.:** {eq['eficiencia_clase']}")
                if "Motor" in eq["tipo"]:
                    st.write(f"- **Factor de Servicio (SF):** {eq.get('factor_servicio') or 1.0}")
                    st.write(f"- **Eficiencia Placa:** {eq.get('eficiencia_pct') or 'N/D'}%")
                    st.write(f"- **Factor de Potencia Nom.:** {eq.get('fp_nominal') or 0.85}")
                elif "Transformador" in eq["tipo"]:
                    st.write(f"- **Grupo de Conexión:** `{eq.get('frame_carcasa') or 'No especificado'}`")
                    st.write(f"- **Relación AT / BT:** `{eq.get('rodamiento_de') or 'No especificada'}`")
                    st.write(f"- **Impedancia Cortocircuito (%IZ):** {eq.get('eficiencia_pct') or 'N/D'}%")
                    st.write(f"- **Factor K Armónicos:** `{eq.get('rodamiento_nde') or 'K-1'}`")

        with f3:
            with st.container(border=True):
                if "Motor" in eq["tipo"]:
                    st.markdown("#### 🔧 3. Mecánica, Lubricación y Control")
                    rpm_val = float(eq.get("rpm_nominal") or 0.0)
                    freq_1x = f" (1X = {rpm_val/60.0:.2f} Hz)" if rpm_val > 0 else ""
                    st.write(f"- **Velocidad Nominal:** {rpm_val:.0f} RPM{freq_1x}" if rpm_val > 0 else "- **Velocidad Nominal:** No especificada")
                    st.write(f"- **Rodamiento Lado Acople (DE):** `{eq.get('rodamiento_de') or 'No especificado'}`")
                    st.write(f"- **Rodamiento Lado Opuesto (NDE):** `{eq.get('rodamiento_nde') or 'No especificado'}`")
                    st.write(f"- **Grasa / Lubricante:** `{eq.get('tipo_lubricante') or 'No especificado'}`")
                    st.write(f"- **Apto para Variador (VFD):** {eq.get('apto_vfd') or 'No especificado'}")
                elif "Transformador" in eq["tipo"]:
                    st.markdown("#### 🏗️ 3. Construcción, Taps y Protecciones")
                    st.write(f"- **Envolvente / Refrigeración:** `{eq.get('cerramiento_ip') or 'No especificado'}`")
                    st.write(f"- **Material de Devanados:** `{eq.get('tipo_lubricante') or 'No especificado'}`")
                    rise_val = float(eq.get("rpm_nominal") or 0.0)
                    if rise_val > 0:
                        st.write(f"- **Elevación Térmica (Rise):** `{rise_val:.0f} °C` sobre ambiente")
                    st.write(f"- **Peso / Certificación:** `{eq.get('apto_vfd') or 'No especificado'}`")
                    st.write(f"- **Protección Térmica:** {eq.get('proteccion_termica') or 'Ninguna'}")
                elif "Variador" in eq["tipo"]:
                    st.markdown("#### 🎛️ 3. Potencia y Comunicaciones")
                    st.write(f"- **Tensión Entrada:** `{eq.get('rodamiento_de') or 'No especificada'}`")
                    st.write(f"- **Frecuencia Salida:** `{eq.get('rodamiento_nde') or 'No especificada'}`")
                    st.write(f"- **Filtro EMC / Choke:** `{eq.get('frame_carcasa') or 'No especificado'}`")
                    st.write(f"- **Comunicación:** {eq.get('proteccion_termica') or 'Ninguna'}")
                else:
                    st.markdown("#### ⚙️ 3. Hidráulica / Neumática y Mecánica")
                    st.write(f"- **Caudal / Capacidad:** `{eq.get('frame_carcasa') or 'No especificado'}`")
                    st.write(f"- **Rodamientos / Sello:** `{eq.get('rodamiento_de') or 'No especificado'}`")
                    st.write(f"- **Lubricante:** `{eq.get('tipo_lubricante') or 'No especificado'}`")
                st.write(f"- **Régimen Operativo:** {eq.get('horas_anuales', 0):.0f} h/año")

        if eq.get("observaciones_placa"):
            st.info(f"📝 **Notas Técnicas / Conexiones de Placa:** {eq['observaciones_placa']}")

        df_reps_ficha = db.obtener_repuestos_equipo(eq["tag"])
        if not df_reps_ficha.empty:
            with st.container(border=True):
                st.markdown("#### 📦 Repuestos Críticos Asociados a esta Ficha")
                st.dataframe(
                    df_reps_ficha[["nombre_repuesto", "codigo_fabricante", "stock_actual", "stock_minimo", "lead_time_dias", "costo_unitario"]].rename(columns={
                        "nombre_repuesto": "Repuesto", "codigo_fabricante": "Referencia",
                        "stock_actual": "Stock Actual", "stock_minimo": "Stock Mín.",
                        "lead_time_dias": "Entrega (días)", "costo_unitario": "Costo Unit."
                    }),
                    use_container_width=True,
                    hide_index=True,
                )
elif seccion_activa == "🗂️ Historial y Reportes":
    if equipo_seleccionado is None:
        st.info("Selecciona un equipo en la barra lateral para consultar su historial.")
    else:
        tag_actual = equipo_seleccionado["tag"]
        st.subheader(f"Historial de Inspecciones y Tendencias: {tag_actual}")
        df_hist = db.obtener_historial_equipo(tag_actual)
        df_rep_hist = db.obtener_repuestos_equipo(tag_actual)

        if df_hist.empty:
            st.warning("Este equipo aún no tiene inspecciones guardadas en la base de datos.")
        else:
            st.plotly_chart(charts.grafica_historial(df_hist), use_container_width=True)

            df_vista = exporter.preparar_dataframe_exportacion(df_hist)
            st.dataframe(df_vista, use_container_width=True)

            col_exp1, col_exp2 = st.columns(2)
            with col_exp1:
                try:
                    excel_bytes = exporter.generar_excel_formateado(equipo_seleccionado, df_hist, df_rep_hist)
                    st.download_button(
                        label="📊 Descargar Informe Excel Completo (.xlsx)",
                        data=excel_bytes,
                        file_name=f"Informe_Activo_{tag_actual}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        type="primary",
                        use_container_width=True
                    )
                except ImportError:
                    st.warning("Instala 'openpyxl' (`python -m pip install openpyxl`) para habilitar la descarga en Excel.")

            with col_exp2:
                csv_bytes = exporter.generar_csv_excel_compatible(df_hist)
                st.download_button(
                    label="📥 Descargar CSV Compatible con Excel (.csv)",
                    data=csv_bytes,
                    file_name=f"Historial_{tag_actual}.csv",
                    mime="text/csv",
                    use_container_width=True
                )

# ==============================================================================
# PESTAÑA 4: CRITICIDAD Y REPUESTOS CRÍTICOS
# ==============================================================================
elif seccion_activa == "📦 Criticidad y Repuestos":
    if equipo_seleccionado is None:
        st.info("Selecciona un equipo en la barra lateral para gestionar sus repuestos críticos.")
    else:
        tag_rep = equipo_seleccionado["tag"]
        st.subheader(f"Repuestos Críticos Recomendados al Cliente: {tag_rep} ({equipo_seleccionado.get('criticidad', 'B - Esencial')})")
        st.caption("Registra los repuestos críticos (rodamientos, condensadores, sellos) que el cliente debería mantener disponibles; el portal lanzará alerta si la salud del equipo baja de 75%.")

        with st.form("form_agregar_repuesto", clear_on_submit=True):
            rc1, rc2, rc3, rc4, rc5, rc6 = st.columns([2.2, 1.5, 1, 1, 1.2, 1.2])
            with rc1:
                rep_nombre = st.text_input("Repuesto Crítico *", placeholder="Ej. Rodamiento SKF 6309-2Z / Sello Mecánico")
            with rc2:
                rep_codigo = st.text_input("Código / Referencia", placeholder="Ej. 6309-2Z/C3")
            with rc3:
                rep_stock = st.number_input("Stock Actual", min_value=0, value=1, step=1)
            with rc4:
                rep_min = st.number_input("Stock Mín.", min_value=1, value=1, step=1)
            with rc5:
                rep_lead = st.number_input("Entrega (Días)", min_value=1, value=15, step=1)
            with rc6:
                rep_costo = st.number_input("Costo ($/€)", min_value=0.0, value=85.0, step=10.0)

            if st.form_submit_button("➕ Añadir Repuesto Crítico al Activo", type="primary"):
                if not rep_nombre.strip():
                    st.error("Indica el nombre del repuesto.")
                else:
                    db.agregar_repuesto({
                        "equipo_tag": tag_rep,
                        "nombre_repuesto": rep_nombre.strip(),
                        "codigo_fabricante": rep_codigo.strip(),
                        "stock_actual": rep_stock,
                        "stock_minimo": rep_min,
                        "lead_time_dias": rep_lead,
                        "costo_unitario": rep_costo
                    })
                    st.success(f"Repuesto '{rep_nombre}' vinculado a {tag_rep}.")
                    st.rerun()

        df_reps = db.obtener_repuestos_equipo(tag_rep)
        if df_reps.empty:
            st.info("Aún no has registrado repuestos críticos para este activo (rodamientos, condensadores, sellos, ventiladores, etc.).")
        else:
            st.markdown("#### Inventario Vinculado al Equipo")
            for _, row in df_reps.iterrows():
                bajo_min = row["stock_actual"] < row["stock_minimo"]
                icono_estado = "🔴 BAJO MÍNIMO" if bajo_min else "🟢 OK"
                c_r1, c_r2, c_r3, c_r4, c_r5 = st.columns([3, 1.5, 1.5, 1.2, 0.8])
                c_r1.write(f"**{row['nombre_repuesto']}** (`{row['codigo_fabricante'] or 'S/C'}`) — {icono_estado}")
                c_r2.write(f"Entrega: **{row['lead_time_dias']} días** | ${row['costo_unitario']:,.0f}")
                nuevo_stk = c_r3.number_input(
                    "Stock", min_value=0, value=int(row["stock_actual"]), step=1,
                    key=f"stk_{row['id']}", label_visibility="collapsed"
                )
                if c_r4.button("Actualizar", key=f"upd_stk_{row['id']}"):
                    db.actualizar_stock_repuesto(int(row["id"]), int(nuevo_stk))
                    st.rerun()
                if c_r5.button("🗑️", key=f"del_rep_{row['id']}"):
                    db.eliminar_repuesto(int(row["id"]))
                    st.rerun()

# ==============================================================================
# PESTAÑA 5: GESTIÓN DE ACTIVOS (ALTA / EDITAR / ELIMINAR)
# ==============================================================================
elif seccion_activa == "⚙️ Gestión de Activos":
    df_emp_todas_gest = db.obtener_empresas(solo_activas=False)
    lista_todas_empresas = df_emp_todas_gest["nombre"].tolist() if not df_emp_todas_gest.empty else [db.EMPRESA_DEFAULT]

    sub_alta, sub_editar, sub_empresas = st.tabs([
        "➕ Registrar Nuevo Equipo",
        "✏️ Modificar / Asociar Equipo",
        "🏢 Empresas y Reasignación Masiva",
    ])

    with sub_alta:
        st.subheader("Alta de Nuevo Activo Industrial")
        tipo = st.selectbox("Tipo de Equipo *", [
            "Motor de Inducción Trifásico",
            "Motor de Inducción Monofásico",
            "Transformador Seco Trifásico",
            "Bomba Centrífuga",
            "Compresor Industrial",
            "Variador de Frecuencia (VFD)"
        ], key="alta_tipo_eq")

        EJEMPLOS_ALTA = {
            "Motor de Inducción Trifásico": {"tag": "Ej. MOT-EXT-01", "desc": "Ej. Motor Extractor Principal Nave 2", "unidad_idx": 0, "potencia": 15.0, "corriente": 28.5},
            "Motor de Inducción Monofásico": {"tag": "Ej. MOT-1F-04", "desc": "Ej. Motor Ventilador Condensador Techo", "unidad_idx": 1, "potencia": 2.0, "corriente": 11.2},
            "Transformador Seco Trifásico": {"tag": "Ej. TRF-SEC-01", "desc": "Ej. Transformador Subestación Producción 400/230V", "unidad_idx": 2, "potencia": 250.0, "corriente": 360.8},
            "Bomba Centrífuga": {"tag": "Ej. PMP-ACH-01", "desc": "Ej. Bomba Agua Helada Circuito Primario", "unidad_idx": 0, "potencia": 18.5, "corriente": 34.0},
            "Compresor Industrial": {"tag": "Ej. CMP-TOR-02", "desc": "Ej. Compresor de Tornillo Sala Neumática", "unidad_idx": 0, "potencia": 37.0, "corriente": 68.0},
            "Variador de Frecuencia (VFD)": {"tag": "Ej. VFD-BOM-03", "desc": "Ej. Variador Bomba Dosificadora Línea 1", "unidad_idx": 0, "potencia": 15.0, "corriente": 28.0}
        }
        cfg_ejemplo = EJEMPLOS_ALTA[tipo]

        with st.form("form_nuevo_equipo", clear_on_submit=True):
            st.markdown("##### 🏢 Asociación del Activo a Empresa / Cliente")
            ea1, ea2 = st.columns([1.2, 1.2])
            idx_emp_alta = lista_todas_empresas.index(empresa_activa) if empresa_activa in lista_todas_empresas else 0
            alta_empresa_sel = ea1.selectbox("Empresa / Cliente existente *", lista_todas_empresas, index=idx_emp_alta)
            alta_empresa_nueva = ea2.text_input("O escribir nueva empresa (opcional)", placeholder="Déjalo vacío para usar la seleccionada")
            st.divider()

            c1, c2 = st.columns(2)
            with c1:
                tag = st.text_input("TAG / Código de Identificación *", placeholder=cfg_ejemplo["tag"])
                nombre = st.text_input("Descripción / Ubicación *", placeholder=cfg_ejemplo["desc"])
                criticidad = st.selectbox("Criticidad Operacional (Matriz ABC)", [
                    "A - Crítico (Detiene producción / Seguridad)",
                    "B - Esencial (Afecta capacidad / Con respaldo)",
                    "C - Auxiliar (No afecta operación inmediata)"
                ])
                potencia_nom = st.number_input("Potencia Nominal *", min_value=0.1, value=cfg_ejemplo["potencia"], step=0.5)
                unidad_pot = st.selectbox("Unidad de Potencia", ["kW", "HP", "kVA"], index=cfg_ejemplo["unidad_idx"])
                tension_primaria = 0.0
                corriente_primaria = 0.0
                if tipo == "Transformador Seco Trifásico":
                    tp_col1, tp_col2 = st.columns(2)
                    with tp_col1:
                        tension_primaria = st.number_input("Tensión Primario AT (V) *", min_value=12.0, value=480.0, step=10.0)
                        corriente_primaria = st.number_input("Corriente Primario AT (A) *", min_value=0.1, value=270.63, step=0.5)
                    with tp_col2:
                        tension_nom = st.number_input("Tensión Secundario BT (V) *", min_value=12.0, value=208.0, step=10.0)
                        corriente_nom = st.number_input("Corriente Secundario BT (A) *", min_value=0.1, value=624.54, step=0.5)
                else:
                    tension_nom = st.number_input("Tensión Nominal (V) *", min_value=12.0, value=400.0, step=10.0)
                    corriente_nom = st.number_input("Corriente Nominal de Placa (A) *", min_value=0.1, value=cfg_ejemplo["corriente"], step=0.5)

            with c2:
                frecuencia = st.selectbox("Frecuencia (Hz)", [50.0, 60.0])

                if tipo == "Variador de Frecuencia (VFD)":
                    opciones_term = ["Electrónica / IGBT (85 °C)", "Clase B (130 °C)"]
                elif tipo in ["Bomba Centrífuga", "Compresor Industrial"]:
                    opciones_term = ["Mecánico / Rodamientos (95 °C)", "Clase F (155 °C)", "Clase B (130 °C)"]
                elif tipo == "Transformador Seco Trifásico":
                    opciones_term = ["Clase F (155 °C)", "Clase H (180 °C)", "Clase C / 220 (220 °C)"]
                else:
                    opciones_term = ["Clase F (155 °C)", "Clase H (180 °C)", "Clase B (130 °C)", "Clase A (105 °C)"]

                clase_aisl = st.selectbox("Límite Térmico / Clase de Aislamiento", opciones_term)

                param_proceso_nom = 0.0
                unidad_proceso = ""
                if tipo == "Bomba Centrífuga":
                    param_proceso_nom = st.number_input("Presión Nominal de Diseño (bar)", min_value=0.1, value=5.0, step=0.1)
                    unidad_proceso = "bar"
                elif tipo == "Compresor Industrial":
                    param_proceso_nom = st.number_input("Presión Nominal de Trabajo (bar)", min_value=0.5, value=8.0, step=0.5)
                    unidad_proceso = "bar"

                eficiencia = st.selectbox("Clase de Eficiencia / Tecnología", [
                    "IE3 (Premium)", "IE4 (Super Premium)", "IE2 (Alta)", "IE1 (Estándar)", "Antiguo / Sin clase"
                ])
                horas_anuales = st.number_input("Horas de Operación al Año", min_value=100.0, max_value=8760.0, value=4500.0, step=100.0)
                costo_repo = st.number_input("Costo Estimado de Reposición Nuevo ($ / €)", min_value=50.0, value=2200.0, step=100.0)

            fabricante = modelo_cat = num_serie = frame_carcasa = cerramiento_ip = ""
            rpm_nominal = 0.0
            factor_servicio = 1.0
            eficiencia_pct = 0.0
            fp_nominal = 0.85
            rodamiento_de = rodamiento_nde = tipo_lubricante = ""
            apto_vfd = "No aplica"
            proteccion_termica = "Ninguna"
            observaciones_placa = ""

            with st.expander(f"📋 Datos Extendidos de Placa ({tipo})"):
                ep1, ep2, ep3 = st.columns(3)

                if "Motor" in tipo:
                    with ep1:
                        fabricante = st.text_input("Fabricante / Marca", placeholder="Ej. BALDOR-RELIANCE / ABB")
                        modelo_cat = st.text_input("Modelo / Cat. No.", placeholder="Ej. EJMM4110T-G")
                        num_serie = st.text_input("Número de Serie", placeholder="Ej. C2209200857")
                        frame_carcasa = st.text_input("Carcasa (Frame)", placeholder="Ej. 324JM")
                        cerramiento_ip = st.text_input("Cerramiento / IP", placeholder="Ej. TEFC / IP55")
                    with ep2:
                        rpm_nominal = st.number_input("Velocidad Nominal (RPM)", min_value=0.0, max_value=10000.0, value=1775.0, step=5.0)
                        factor_servicio = st.number_input("Factor de Servicio (SF)", min_value=1.0, max_value=1.5, value=1.15, step=0.05)
                        eficiencia_pct = st.number_input("Eficiencia Nominal Placa (%)", min_value=0.0, max_value=99.9, value=94.1, step=0.1)
                        fp_nominal = st.number_input("Factor de Potencia Nominal", min_value=0.1, max_value=1.0, value=0.82, step=0.01)
                    with ep3:
                        rodamiento_de = st.text_input("Rodamiento Lado Acople (DE)", placeholder="Ej. 6312")
                        rodamiento_nde = st.text_input("Rodamiento Lado Opuesto (NDE)", placeholder="Ej. 6311")
                        tipo_lubricante = st.text_input("Grasa / Lubricante Especificado", placeholder="Ej. POLYREX EM")
                        apto_vfd = st.selectbox("Apto para Variador (Inverter Duty)", ["Sí (Inverter Ready)", "No especificado", "No (Solo arranque directo)"])
                        proteccion_termica = st.selectbox("Protección Térmica Interna", ["Termostato / Klixon", "Termistor PTC", "Sensor PT100", "Ninguna"])
                    observaciones_placa = st.text_area("Notas de Placa / Conexiones / Doble Tensión", placeholder="Ej. 230/460V 96/48A (60Hz) | Usable 50Hz 190/380V 114/57A | Code H, Des. A")

                elif "Transformador" in tipo:
                    with ep1:
                        fabricante = st.text_input("Fabricante / Marca", placeholder="Ej. JEFFERSON ELECTRIC / Schneider")
                        modelo_cat = st.text_input("Catálogo / Modelo", placeholder="Ej. 423-9294-000 (423 Series)")
                        num_serie = st.text_input("Número de Serie / Job# / Fecha", placeholder="Ej. SN: 0073 | Job# IND70040 | L2007")
                        cerramiento_ip = st.text_input("Envolvente / Clase Refrigeración", placeholder="Ej. Outdoor Type 3R / Clase AA (AN)")
                        apto_vfd = st.text_input("Peso / Certificación", placeholder="Ej. 1510 lbs (685 kg) | DOE-2016 / Seismic")
                    with ep2:
                        frame_carcasa = st.text_input("Grupo de Conexión Vectorial", placeholder="Ej. Dyn1 (480V Delta / 208Y-120V)")
                        rodamiento_de = st.text_input("Relación de Tensión (AT / BT)", placeholder="Ej. 480 V Delta / 208Y-120 V")
                        eficiencia_pct = st.number_input("Impedancia Cortocircuito %IZ (%)", min_value=1.0, max_value=15.0, value=5.1, step=0.1)
                        rpm_nominal = st.number_input("Elevación Temp. Nominal / Rise (°C)", min_value=50.0, max_value=180.0, value=150.0, step=5.0)
                    with ep3:
                        tipo_lubricante = st.selectbox("Material de Devanados (Wdg. Mtl.)", ["Aluminio (Al)", "Cobre (Cu)"])
                        rodamiento_nde = st.selectbox("Factor K / Régimen Armónicos", ["K-1 (Lineal / DOE-2016)", "K-4", "K-13", "K-20"])
                        proteccion_termica = st.selectbox("Protección Térmica Devanados", ["Termómetro / Centralita PT100", "Termistor PTC", "Ninguna (Ventilación natural)"])
                    observaciones_placa = st.text_area(
                        "Tabla de Tomas (Taps) y Posición Conectada",
                        placeholder="Ej. Taps AT (H1-H2-H3): 1=504V | 2=492V | 3=480V (Conectado) | 4=468V | 5=456V | 6=444V | 7=432V"
                    )

                elif "Variador" in tipo:
                    with ep1:
                        fabricante = st.text_input("Fabricante / Marca", placeholder="Ej. Danfoss / Siemens / ABB")
                        modelo_cat = st.text_input("Modelo / Referencia", placeholder="Ej. ACS580-01-033A-4")
                        num_serie = st.text_input("Número de Serie", placeholder="Ej. VFD-992831")
                        cerramiento_ip = st.text_input("Grado de Protección", placeholder="Ej. IP21 / IP55")
                    with ep2:
                        rodamiento_de = st.text_input("Rango Tensión Entrada", placeholder="Ej. 3~ 380-480 V ±10%")
                        rodamiento_nde = st.text_input("Frecuencia Salida", placeholder="Ej. 0 - 500 Hz")
                        eficiencia_pct = st.number_input("Eficiencia Nominal VFD (%)", min_value=80.0, max_value=99.5, value=97.5, step=0.1)
                    with ep3:
                        frame_carcasa = st.selectbox("Filtro EMC / Reactancia", ["Filtro EMC C2 + Choke DC integrado", "Solo Filtro EMC", "Sin filtro interno"])
                        proteccion_termica = st.selectbox("Comunicación / Control", ["Modbus RTU / Profinet", "Analógico / Digital", "EtherNet/IP"])
                    observaciones_placa = st.text_area("Notas de Parametrización / Aplicación", placeholder="Ej. Trabajo Pesado (HD) 15 kW")

                else:
                    with ep1:
                        fabricante = st.text_input("Fabricante / Marca", placeholder="Ej. Grundfos / Sulzer / Atlas Copco")
                        modelo_cat = st.text_input("Modelo / Referencia", placeholder="Ej. NK 65-200 / GA 37")
                        num_serie = st.text_input("Número de Serie", placeholder="Ej. PMP-55102")
                    with ep2:
                        frame_carcasa = st.text_input("Caudal / Capacidad Nominal", placeholder="Ej. 85 m³/h")
                        rpm_nominal = st.number_input("Velocidad de Giro (RPM)", min_value=0.0, max_value=10000.0, value=1750.0, step=10.0)
                        rodamiento_de = st.text_input("Rodamientos / Sello Mecánico", placeholder="Ej. SKF 6309 / Sello SiC-EPDM")
                    with ep3:
                        tipo_lubricante = st.text_input("Aceite / Grasa Recomendada", placeholder="Ej. Aceite ISO VG 46")
                        proteccion_termica = st.selectbox("Sensor / Protección", ["Presostato / Transductor", "Sensor Temperatura", "Ninguna"])
                    observaciones_placa = st.text_area("Notas Mecánicas / Curva / Acoplamiento", placeholder="Ej. Diámetro rodete 210 mm")
                
            submitted = st.form_submit_button("Guardar Equipo en Base de Datos", type="primary")
            if submitted:
                empresa_destino_alta = alta_empresa_nueva.strip() or alta_empresa_sel
                if not tag.strip() or not nombre.strip():
                    st.error("El TAG y la descripción del equipo son obligatorios.")
                else:
                    ok, msg = db.guardar_equipo({
                        "tag": tag, "nombre": nombre, "tipo": tipo,
                        "empresa": empresa_destino_alta,
                        "criticidad": criticidad,
                        "fabricante": fabricante, "modelo_cat": modelo_cat,
                        "num_serie": num_serie, "frame_carcasa": frame_carcasa,
                        "cerramiento_ip": cerramiento_ip,
                        "potencia_nom": potencia_nom, "unidad_potencia": unidad_pot,
                        "tension_primaria": tension_primaria, "corriente_primaria": corriente_primaria,
                        "tension_nom": tension_nom, "corriente_nom": corriente_nom,
                        "frecuencia": frecuencia, "rpm_nominal": rpm_nominal,
                        "factor_servicio": factor_servicio,
                        "clase_aislamiento": clase_aisl,
                        "eficiencia_clase": eficiencia, "eficiencia_pct": eficiencia_pct,
                        "fp_nominal": fp_nominal,
                        "rodamiento_de": rodamiento_de, "rodamiento_nde": rodamiento_nde,
                        "tipo_lubricante": tipo_lubricante, "apto_vfd": apto_vfd,
                        "proteccion_termica": proteccion_termica,
                        "param_proceso_nom": param_proceso_nom,
                        "unidad_proceso": unidad_proceso,
                        "horas_anuales": horas_anuales,
                        "costo_reposicion": costo_repo,
                        "observaciones_placa": observaciones_placa
                    })
                    if ok:
                        st.session_state["empresa_activa"] = empresa_destino_alta
                        st.session_state["pq_cliente"] = empresa_destino_alta
                        st.session_state["msg_alta_ok"] = msg
                        st.rerun()
                    else:
                        st.error(msg)

        if "msg_alta_ok" in st.session_state:
            st.success(st.session_state.pop("msg_alta_ok"))

    with sub_editar:
        st.subheader("Editar Datos de Placa, Asociar a Empresa o Eliminar Activo")
        df_eq_emp_act = db.obtener_equipos(empresa=empresa_activa)
        ver_todas_edit = st.checkbox(
            "Mostrar equipos de todas las empresas (útil para editar y asociar activos ya creados a su empresa)",
            value=df_eq_emp_act.empty,
            key="chk_edit_ver_todas",
        )
        df_eq_edit = db.obtener_equipos(empresa=None) if ver_todas_edit else df_eq_emp_act

        if df_eq_edit.empty:
            st.info("No hay equipos registrados para editar o eliminar.")
        else:
            if ver_todas_edit:
                opciones_edit = df_eq_edit.apply(
                    lambda r: f"{r['tag']} - {r['nombre']} ({r['tipo']})  |  🏢 {r.get('empresa') or db.EMPRESA_DEFAULT}",
                    axis=1,
                ).tolist()
            else:
                opciones_edit = df_eq_edit.apply(lambda r: f"{r['tag']} - {r['nombre']} ({r['tipo']})", axis=1).tolist()

            sel_edit = st.selectbox("Selecciona el equipo a gestionar:", opciones_edit, key="sel_equipo_editar")
            tag_edit = sel_edit.split(" - ")[0]
            eq_actual = df_eq_edit[df_eq_edit["tag"] == tag_edit].iloc[0].to_dict()

            tipos_lista = [
                "Motor de Inducción Trifásico", "Motor de Inducción Monofásico",
                "Transformador Seco Trifásico", "Bomba Centrífuga",
                "Compresor Industrial", "Variador de Frecuencia (VFD)"
            ]
            idx_tipo = tipos_lista.index(eq_actual["tipo"]) if eq_actual["tipo"] in tipos_lista else 0

            crit_lista = [
                "A - Crítico (Detiene producción / Seguridad)",
                "B - Esencial (Afecta capacidad / Con respaldo)",
                "C - Auxiliar (No afecta operación inmediata)"
            ]
            crit_val = eq_actual.get("criticidad") or crit_lista[1]
            idx_crit = crit_lista.index(crit_val) if crit_val in crit_lista else 1

            with st.form("form_editar_equipo"):
                ec1, ec2 = st.columns(2)
                with ec1:
                    st.text_input("TAG / Código (No editable)", value=eq_actual["tag"], disabled=True)
                    emp_actual_eq = eq_actual.get("empresa") or empresa_activa
                    emps_edit_opts = list(lista_todas_empresas)
                    if emp_actual_eq not in emps_edit_opts:
                        emps_edit_opts = [emp_actual_eq] + emps_edit_opts
                    edit_empresa_sel = st.selectbox("🏢 Empresa / Cliente asignado *", emps_edit_opts, index=emps_edit_opts.index(emp_actual_eq))
                    edit_empresa_nueva = st.text_input("O escribir nueva empresa (opcional)", placeholder="Si escribes aquí, se creará y asociará a este equipo")
                    edit_nombre = st.text_input("Descripción / Ubicación *", value=eq_actual["nombre"])
                    edit_tipo = st.selectbox("Tipo de Equipo", tipos_lista, index=idx_tipo)
                    edit_crit = st.selectbox("Criticidad Operacional", crit_lista, index=idx_crit)
                    edit_pot = st.number_input("Potencia Nominal", min_value=0.1, value=float(eq_actual["potencia_nom"]), step=0.5)
                    unidades_lista = ["kW", "HP", "kVA"]
                    idx_u = unidades_lista.index(eq_actual["unidad_potencia"]) if eq_actual["unidad_potencia"] in unidades_lista else 0
                    edit_unidad_pot = st.selectbox("Unidad de Potencia", unidades_lista, index=idx_u)
                    edit_tension = st.number_input("Tensión Nominal (V)", min_value=12.0, value=float(eq_actual["tension_nom"]), step=10.0)

                with ec2:
                    edit_corriente = st.number_input("Corriente Nominal (A)", min_value=0.1, value=float(eq_actual["corriente_nom"]), step=0.5)
                    freqs = [50.0, 60.0]
                    idx_f = freqs.index(float(eq_actual["frecuencia"])) if float(eq_actual["frecuencia"]) in freqs else 0
                    edit_freq = st.selectbox("Frecuencia (Hz)", freqs, index=idx_f)

                    todas_clases_term = [
                        "Clase F (155 °C)", "Clase H (180 °C)", "Clase C / 220 (220 °C)",
                        "Clase B (130 °C)", "Clase A (105 °C)",
                        "Electrónica / IGBT (85 °C)", "Mecánico / Rodamientos (95 °C)"
                    ]
                    idx_ct = todas_clases_term.index(eq_actual["clase_aislamiento"]) if eq_actual["clase_aislamiento"] in todas_clases_term else 0
                    edit_clase_aisl = st.selectbox("Límite Térmico / Clase de Aislamiento", todas_clases_term, index=idx_ct)

                    edit_param_proc = st.number_input(
                        "Presión Nominal de Proceso (bar) [Solo Bombas/Compresores]",
                        min_value=0.0, value=float(eq_actual.get("param_proceso_nom") or 0.0), step=0.5
                    )

                    efic_lista = ["IE3 (Premium)", "IE4 (Super Premium)", "IE2 (Alta)", "IE1 (Estándar)", "Antiguo / Sin clase"]
                    idx_ef = efic_lista.index(eq_actual["eficiencia_clase"]) if eq_actual["eficiencia_clase"] in efic_lista else 0
                    edit_efic = st.selectbox("Clase de Eficiencia", efic_lista, index=idx_ef)

                    edit_horas = st.number_input("Horas de Operación al Año", min_value=100.0, max_value=8760.0, value=float(eq_actual["horas_anuales"]), step=100.0)
                    edit_costo = st.number_input("Costo Estimado de Reposición ($ / €)", min_value=50.0, value=float(eq_actual["costo_reposicion"]), step=100.0)

                edit_fabricante = eq_actual.get("fabricante") or ""
                edit_modelo_cat = eq_actual.get("modelo_cat") or ""
                edit_num_serie = eq_actual.get("num_serie") or ""
                edit_frame = eq_actual.get("frame_carcasa") or ""
                edit_cerramiento = eq_actual.get("cerramiento_ip") or ""
                edit_rpm = float(eq_actual.get("rpm_nominal") or 0.0)
                edit_sf = float(eq_actual.get("factor_servicio") or 1.0)
                edit_efic_pct = float(eq_actual.get("eficiencia_pct") or 0.0)
                edit_fp_nom = float(eq_actual.get("fp_nominal") or 0.85)
                edit_rod_de = eq_actual.get("rodamiento_de") or ""
                edit_rod_nde = eq_actual.get("rodamiento_nde") or ""
                edit_lubricante = eq_actual.get("tipo_lubricante") or ""
                edit_apto_vfd = eq_actual.get("apto_vfd") or "No especificado"
                edit_prot_term = eq_actual.get("proteccion_termica") or "Ninguna"
                edit_obs_placa = eq_actual.get("observaciones_placa") or ""

                with st.expander(f"📋 Datos Extendidos de Placa ({edit_tipo})"):
                    ep1, ep2, ep3 = st.columns(3)

                    if "Motor" in edit_tipo:
                        with ep1:
                            edit_fabricante = st.text_input("Fabricante / Marca", value=edit_fabricante)
                            edit_modelo_cat = st.text_input("Modelo / Cat. No.", value=edit_modelo_cat)
                            edit_num_serie = st.text_input("Número de Serie", value=edit_num_serie)
                            edit_frame = st.text_input("Carcasa (Frame)", value=edit_frame)
                            edit_cerramiento = st.text_input("Cerramiento / IP", value=edit_cerramiento)
                        with ep2:
                            edit_rpm = st.number_input("Velocidad Nominal (RPM)", min_value=0.0, max_value=10000.0, value=edit_rpm, step=5.0)
                            edit_sf = st.number_input("Factor de Servicio (SF)", min_value=1.0, max_value=1.5, value=max(edit_sf, 1.0), step=0.05)
                            edit_efic_pct = st.number_input("Eficiencia Nominal Placa (%)", min_value=0.0, max_value=99.9, value=edit_efic_pct, step=0.1)
                            edit_fp_nom = st.number_input("Factor de Potencia Nominal", min_value=0.1, max_value=1.0, value=edit_fp_nom if 0.1 <= edit_fp_nom <= 1.0 else 0.85, step=0.01)
                        with ep3:
                            edit_rod_de = st.text_input("Rodamiento Lado Acople (DE)", value=edit_rod_de)
                            edit_rod_nde = st.text_input("Rodamiento Lado Opuesto (NDE)", value=edit_rod_nde)
                            edit_lubricante = st.text_input("Grasa / Lubricante Especificado", value=edit_lubricante)
                            ops_vfd = ["Sí (Inverter Ready)", "No especificado", "No (Solo arranque directo)"]
                            val_vfd = edit_apto_vfd if edit_apto_vfd in ops_vfd else "No especificado"
                            edit_apto_vfd = st.selectbox("Apto para Variador (Inverter Duty)", ops_vfd, index=ops_vfd.index(val_vfd))
                            ops_prot = ["Termostato / Klixon", "Termistor PTC", "Sensor PT100", "Ninguna"]
                            val_prot = edit_prot_term if edit_prot_term in ops_prot else "Ninguna"
                            edit_prot_term = st.selectbox("Protección Térmica Interna", ops_prot, index=ops_prot.index(val_prot))
                        edit_obs_placa = st.text_area("Notas de Placa / Conexiones / Doble Tensión", value=edit_obs_placa)

                    elif "Transformador" in edit_tipo:
                        with ep1:
                            edit_fabricante = st.text_input("Fabricante / Marca", value=edit_fabricante)
                            edit_modelo_cat = st.text_input("Catálogo / Modelo", value=edit_modelo_cat)
                            edit_num_serie = st.text_input("Número de Serie / Job# / Fecha", value=edit_num_serie)
                            edit_cerramiento = st.text_input("Envolvente / Clase Refrigeración", value=edit_cerramiento)
                            edit_apto_vfd = st.text_input("Peso / Certificación", value=edit_apto_vfd)
                        with ep2:
                            edit_frame = st.text_input("Grupo de Conexión Vectorial", value=edit_frame)
                            edit_rod_de = st.text_input("Relación de Tensión (AT / BT)", value=edit_rod_de)
                            edit_efic_pct = st.number_input("Impedancia Cortocircuito %IZ (%)", min_value=0.0, max_value=20.0, value=edit_efic_pct, step=0.1)
                            edit_rpm = st.number_input("Elevación Temp. Nominal / Rise (°C)", min_value=0.0, max_value=200.0, value=edit_rpm, step=5.0)
                        with ep3:
                            mats = ["Aluminio (Al)", "Cobre (Cu)"]
                            val_mat = edit_lubricante if edit_lubricante in mats else "Aluminio (Al)"
                            edit_lubricante = st.selectbox("Material de Devanados (Wdg. Mtl.)", mats, index=mats.index(val_mat))
                            fk_ops = ["K-1 (Lineal / DOE-2016)", "K-4", "K-13", "K-20"]
                            val_fk = edit_rod_nde if edit_rod_nde in fk_ops else fk_ops[0]
                            edit_rod_nde = st.selectbox("Factor K / Régimen Armónicos", fk_ops, index=fk_ops.index(val_fk))
                            pt_trf = ["Termómetro / Centralita PT100", "Termistor PTC", "Ninguna (Ventilación natural)"]
                            val_pt = edit_prot_term if edit_prot_term in pt_trf else pt_trf[0]
                            edit_prot_term = st.selectbox("Protección Térmica Devanados", pt_trf, index=pt_trf.index(val_pt))
                        edit_obs_placa = st.text_area("Tabla de Tomas (Taps) y Posición Conectada", value=edit_obs_placa)

                    else:
                        with ep1:
                            edit_fabricante = st.text_input("Fabricante / Marca", value=edit_fabricante)
                            edit_modelo_cat = st.text_input("Modelo / Referencia", value=edit_modelo_cat)
                            edit_num_serie = st.text_input("Número de Serie", value=edit_num_serie)
                            edit_cerramiento = st.text_input("Grado Protección / Cerramiento", value=edit_cerramiento)
                        with ep2:
                            edit_frame = st.text_input("Caudal / Filtro EMC", value=edit_frame)
                            edit_rod_de = st.text_input("Rodamientos / Sello / Entrada", value=edit_rod_de)
                            edit_efic_pct = st.number_input("Eficiencia (%)", min_value=0.0, max_value=99.9, value=edit_efic_pct, step=0.1)
                        with ep3:
                            edit_lubricante = st.text_input("Lubricante / Aceite", value=edit_lubricante)
                            edit_prot_term = st.text_input("Protección / Comunicación", value=edit_prot_term)
                        edit_obs_placa = st.text_area("Notas Técnicas / Aplicación", value=edit_obs_placa)

                if st.form_submit_button("💾 Guardar Cambios del Equipo", type="primary"):
                    edit_empresa_final = edit_empresa_nueva.strip() or edit_empresa_sel
                    if not edit_nombre.strip():
                        st.error("La descripción del equipo no puede quedar vacía.")
                    else:
                        u_proc = "bar" if edit_tipo in ["Bomba Centrífuga", "Compresor Industrial"] else ""
                        ok_u, msg_u = db.actualizar_equipo(tag_edit, {
                            "nombre": edit_nombre, "tipo": edit_tipo, "empresa": edit_empresa_final, "criticidad": edit_crit,
                            "potencia_nom": edit_pot, "unidad_potencia": edit_unidad_pot,
                            "tension_primaria": float(eq_actual.get("tension_primaria") or 0.0),
                            "corriente_primaria": float(eq_actual.get("corriente_primaria") or 0.0),
                            "tension_nom": edit_tension, "corriente_nom": edit_corriente,
                            "frecuencia": edit_freq, "clase_aislamiento": edit_clase_aisl,
                            "eficiencia_clase": edit_efic, "param_proceso_nom": edit_param_proc,
                            "unidad_proceso": u_proc, "horas_anuales": edit_horas,
                            "costo_reposicion": edit_costo,
                            "fabricante": edit_fabricante, "modelo_cat": edit_modelo_cat, "num_serie": edit_num_serie, "frame_carcasa": edit_frame, "cerramiento_ip": edit_cerramiento, "rpm_nominal": edit_rpm, "factor_servicio": edit_sf, "eficiencia_pct": edit_efic_pct, "fp_nominal": edit_fp_nom, "rodamiento_de": edit_rod_de, "rodamiento_nde": edit_rod_nde, "tipo_lubricante": edit_lubricante, "apto_vfd": edit_apto_vfd, "proteccion_termica": edit_prot_term, "observaciones_placa": edit_obs_placa
                        })
                        if ok_u:
                            st.session_state["msg_edit_ok"] = f"✅ {msg_u} (Empresa: {edit_empresa_final})"
                            st.rerun()
                        else:
                            st.error(msg_u)

            st.divider()
            st.markdown("### 🗑️ Zona de Eliminación de Activo")
            st.warning(f"Al eliminar **{tag_edit}**, se borrarán también todas sus inspecciones y repuestos vinculados.")
            confirmar_borrado = st.checkbox(f"Confirmo que deseo eliminar permanentemente el equipo {tag_edit}", key=f"chk_del_{tag_edit}")
            if st.button("Eliminar Equipo Permanentemente", disabled=not confirmar_borrado):
                ok_d, msg_d = db.eliminar_equipo(tag_edit)
                if ok_d:
                    st.session_state.pop("ultimo_resultado", None)
                    st.success(msg_d)
                    st.rerun()
                else:
                    st.error(msg_d)

        if "msg_edit_ok" in st.session_state:
            st.success(st.session_state.pop("msg_edit_ok"))

    with sub_empresas:
        st.subheader("🏢 Gestión de Empresas y Reasignación Masiva de Activos")
        st.caption(
            "Usa esta pestaña para **asociar en bloque** los activos que ya tienes creados a su empresa correspondiente, "
            "o para **renombrar / completar los datos** de una empresa (por ejemplo, cambiar *Planta Principal (General)* al nombre real de tu planta)."
        )

        # 1. Reasignación masiva de activos existentes
        st.markdown("#### 🔗 1. Asociar Activos Existentes a una Empresa (En Bloque)")
        df_todos_eq = db.obtener_equipos(empresa=None)
        if df_todos_eq.empty:
            st.info("Aún no existen activos registrados en la base de datos.")
        else:
            df_vista_eq_emp = df_todos_eq[["tag", "nombre", "tipo", "empresa", "criticidad"]].rename(columns={
                "tag": "TAG", "nombre": "Descripción", "tipo": "Tipo",
                "empresa": "Empresa Actual", "criticidad": "Criticidad",
            })
            st.dataframe(df_vista_eq_emp, use_container_width=True, hide_index=True)

            etiquetas_eq = {
                r["tag"]: f"{r['tag']} — {r['nombre']} (Actual: {r.get('empresa') or db.EMPRESA_DEFAULT})"
                for _, r in df_todos_eq.iterrows()
            }
            tags_todos = list(etiquetas_eq.keys())
            tags_planta_gen = df_todos_eq.loc[df_todos_eq["empresa"] == db.EMPRESA_DEFAULT, "tag"].tolist()

            sel_tags_mover = st.multiselect(
                "Selecciona los activos que deseas asociar o mover:",
                options=tags_todos,
                default=tags_planta_gen if tags_planta_gen else [],
                format_func=lambda t: etiquetas_eq[t],
                key="ms_reasignar_tags",
            )

            rm1, rm2, rm3 = st.columns([1.3, 1.3, 1.0], vertical_alignment="bottom")
            idx_dest = lista_todas_empresas.index(empresa_activa) if empresa_activa in lista_todas_empresas else 0
            emp_dest_sel = rm1.selectbox("Empresa destino existente", lista_todas_empresas, index=idx_dest, key="sel_emp_dest_bulk")
            emp_dest_nueva = rm2.text_input("O crear nueva empresa destino", placeholder="Ej. Laboratorios del Sur S.A.", key="txt_emp_dest_bulk")
            if rm3.button("🔗 Asociar Activos", type="primary", use_container_width=True, key="btn_bulk_reasignar"):
                destino_final = emp_dest_nueva.strip() or emp_dest_sel
                ok_b, msg_b = db.reasignar_equipos_a_empresa(sel_tags_mover, destino_final)
                if ok_b:
                    st.session_state["empresa_activa"] = destino_final
                    st.session_state["pq_cliente"] = destino_final
                    st.session_state["msg_bulk_ok"] = f"✅ {msg_b}"
                    st.rerun()
                else:
                    st.error(msg_b)

            if "msg_bulk_ok" in st.session_state:
                st.success(st.session_state.pop("msg_bulk_ok"))

        st.divider()

        # 2. Editar / completar datos de empresas registradas (incluyendo renombrar Planta Principal)
        st.markdown("#### ✏️ 2. Editar o Renombrar Empresa Existente")
        if not df_emp_todas_gest.empty:
            emp_id_map = {int(r["id"]): r.to_dict() for _, r in df_emp_todas_gest.iterrows()}
            sel_eid = st.selectbox(
                "Selecciona la empresa a editar:",
                list(emp_id_map.keys()),
                format_func=lambda i: f"{'🟢' if int(emp_id_map[i]['activa']) == 1 else '📦'} {emp_id_map[i]['nombre']} ({emp_id_map[i].get('sector') or 'Industrial'})",
                key="sel_edit_emp_id",
            )
            e_cur = emp_id_map[sel_eid]
            n_eq_emp = len(db.obtener_equipos(empresa=e_cur["nombre"]))
            n_pq_emp = len(db.obtener_estudios_calidad(cliente=e_cur["nombre"]))
            st.caption(f"Actualmente tiene **{n_eq_emp} activo(s)** y **{n_pq_emp} estudio(s) de calidad de energía** vinculados. Si cambias el nombre, todos se actualizarán automáticamente.")

            with st.form(f"form_edit_empresa_{sel_eid}"):
                fe1, fe2 = st.columns(2)
                ed_emp_nom = fe1.text_input("Nombre de la Empresa *", value=e_cur["nombre"])
                ed_emp_sec = fe2.text_input("Sector", value=e_cur.get("sector") or "Industrial")
                fe3, fe4 = st.columns(2)
                ed_emp_ubi = fe3.text_input("Ubicación", value=e_cur.get("ubicacion") or "")
                ed_emp_con = fe4.text_input("Contacto Principal", value=e_cur.get("contacto") or "")
                ed_emp_act = st.checkbox("Empresa Activa en selector lateral", value=bool(e_cur.get("activa", 1)))

                if st.form_submit_button("💾 Guardar Datos de la Empresa", type="primary"):
                    ok_ue, msg_ue = db.actualizar_empresa(
                        sel_eid, ed_emp_nom, ed_emp_sec, ed_emp_ubi, ed_emp_con, 1 if ed_emp_act else 0
                    )
                    if ok_ue:
                        if st.session_state.get("empresa_activa") == e_cur["nombre"] and ed_emp_act:
                            st.session_state["empresa_activa"] = ed_emp_nom.strip()
                            st.session_state["pq_cliente"] = ed_emp_nom.strip()
                        st.session_state["msg_emp_upd_ok"] = f"✅ {msg_ue}"
                        st.rerun()
                    else:
                        st.error(msg_ue)

            if "msg_emp_upd_ok" in st.session_state:
                st.success(st.session_state.pop("msg_emp_upd_ok"))

# ==============================================================================
# PESTAÑA: 🛡️ USUARIOS Y ACCESOS (REGISTROS, CONTRASEÑAS Y AUDITORÍA SIN DEPTOS.)
# ==============================================================================
elif seccion_activa == "🛡️ Usuarios y Accesos":
    if not es_admin_panel:
        st.error("🔒 Esta sección está restringida al Administrador.")
        st.stop()

    _render_section_header(
        "🛡️",
        "Usuarios Registrados, Contraseñas e Historial de Accesos",
        "Administra las cuentas autorizadas del portal (sin departamentos), edita contraseñas olvidadas y consulta la auditoría de ingresos.",
    )

    if st.session_state.pop("admin_reset_new_usr", False):
        st.session_state["adm_new_u_nom"] = ""
        st.session_state["adm_new_u_user"] = ""
        st.session_state["adm_new_u_pin"] = ""

    adm_msg = st.session_state.pop("admin_usr_msg", None)
    adm_err = st.session_state.pop("admin_usr_err", None)
    if adm_msg:
        st.success(adm_msg)
    if adm_err:
        st.error(adm_err)

    usuarios_reg = db.get_all_users(include_password=es_superadmin)
    total_logs_cnt = db.contar_login_history()
    logs_preview = db.get_login_history(limit=1)
    ultimo_acc_lbl = (
        f"{logs_preview[0]['date']} {logs_preview[0]['time']}" if logs_preview else "Sin accesos"
    )
    ultimo_acc_usr = f"@{logs_preview[0]['username']}" if logs_preview else "—"
    n_admins_int = sum(1 for u in usuarios_reg if u.get("role") == "admin_interno")

    adm_kpis = [
        ("👥 Usuarios Registrados", f"{len(usuarios_reg)}", "Cuentas activas en el portal", "#0b2239", "info"),
        ("👔 Admins Internos", f"{n_admins_int}", "Más 1 cuenta Principal (@admin)", "#0284c7", "info"),
        ("📜 Total Accesos", f"{total_logs_cnt:,}", "Ingresos registrados en auditoría", "#059669", "ok"),
        ("🕒 Último Ingreso", ultimo_acc_lbl, ultimo_acc_usr, "#116466", "info"),
    ]
    _render_kpi_grid(adm_kpis, min_width=190)

    # --- 1. USUARIOS REGISTRADOS Y EDITOR DE CONTRASEÑAS ---
    with st.expander("👥 Usuarios Registrados", expanded=True):
        if es_superadmin:
            uh1, uh2 = st.columns([2.7, 1.1], vertical_alignment="center")
            uh1.caption(
                f"📌 **Total registrados:** `{len(usuarios_reg)}` usuario(s) — Pulsa **🔑** para editar/restablecer "
                "la contraseña de cualquier usuario o marca la casilla para visualizarlas."
            )
            ver_pwds = uh2.checkbox(
                "👁️ Mostrar contraseñas",
                value=bool(st.session_state.get("show_users_passwords", False)),
                key="show_users_passwords",
            )
        else:
            ver_pwds = False
            st.caption(
                f"📌 **Total registrados:** `{len(usuarios_reg)}` usuario(s) — "
                "La visualización y edición de contraseñas corresponde al Administrador Principal (`@admin`)."
            )

        # Cabecera ligera de columnas
        if es_superadmin:
            hc = st.columns([1.05, 1.85, 1.15, 0.95, 0.44, 0.44, 0.44], vertical_alignment="center")
            hc[0].caption("**USUARIO**")
            hc[1].caption("**NOMBRE COMPLETO**")
            hc[2].caption("**CONTRASEÑA**")
            hc[3].caption("**ROL**")
            hc[4].caption("**🔑**")
            hc[5].caption("**ROL**")
            hc[6].caption("**🗑️**")
        else:
            hc = st.columns([1.15, 2.15, 1.15, 0.50], vertical_alignment="center")
            hc[0].caption("**USUARIO**")
            hc[1].caption("**NOMBRE COMPLETO**")
            hc[2].caption("**ROL**")
            hc[3].caption("**🗑️**")

        for u in usuarios_reg:
            u_name = u["username"]
            u_l = u_name.strip().lower()
            u_role = u.get("role", "usuario")
            rol_badge = (
                "👑 Principal" if u_role == "superadmin"
                else ("👔 Admin Int." if u_role == "admin_interno" else "👤 Usuario")
            )

            with st.container(border=True):
                if es_superadmin:
                    u_pwd_safe = html.escape(str(u.get("password") or ""))
                    cu1, cu2, cu_pwd, cu_rol, cu_k, cu_r, cu_d = st.columns(
                        [1.05, 1.85, 1.15, 0.95, 0.44, 0.44, 0.44],
                        vertical_alignment="center",
                    )
                    cu1.markdown(f"**`{u_name}`**")
                    cu2.write(u["name"])
                    if ver_pwds:
                        cu_pwd.markdown(
                            f'<span style="font-family:monospace; font-size:12.5px; font-weight:700; '
                            f'background:#fef3c7; color:#92400e; border:1px solid #fcd34d; '
                            f'padding:2px 8px; border-radius:6px; white-space:nowrap;">🔑 {u_pwd_safe}</span>',
                            unsafe_allow_html=True,
                        )
                    else:
                        cu_pwd.caption("🔑 ••••")
                    cu_rol.caption(rol_badge)

                    if u_role == "superadmin":
                        if cu_k.button("🔑", key="btn_ed_pwd_superadmin", help="Actualizar contraseña de @admin"):
                            st.session_state["edit_admin_pwd_open"] = not bool(st.session_state.get("edit_admin_pwd_open", False))
                            st.session_state["edit_user_pwd_target"] = None
                            st.session_state["confirm_del_user"] = None
                            st.rerun()
                        cu_r.caption("👑")
                        cu_d.caption("🔒")
                    else:
                        if cu_k.button("🔑", key=f"ed_pwd_u_{u_l}", help=f"Editar contraseña/PIN de {u_name}"):
                            cur_t = st.session_state.get("edit_user_pwd_target")
                            st.session_state["edit_user_pwd_target"] = None if cur_t == u_name else u_name
                            st.session_state.pop(f"inp_rst_pwd_new_{u_l}", None)
                            st.session_state.pop(f"inp_rst_pwd_cnf_{u_l}", None)
                            st.session_state["edit_admin_pwd_open"] = False
                            st.session_state["confirm_del_user"] = None
                            st.rerun()
                        if u_role == "usuario":
                            if cu_r.button("👔", key=f"prom_u_{u_l}", help=f"Promover a {u_name} como Administrador Interno"):
                                ok_pr, msg_pr = db.update_user_role(u_name, "admin_interno")
                                st.session_state["admin_usr_msg" if ok_pr else "admin_usr_err"] = (f"✅ {msg_pr}" if ok_pr else f"⚠️ {msg_pr}")
                                st.rerun()
                        else:
                            if cu_r.button("👤", key=f"dem_u_{u_l}", help=f"Cambiar a {u_name} a Usuario Estándar"):
                                ok_dm, msg_dm = db.update_user_role(u_name, "usuario")
                                st.session_state["admin_usr_msg" if ok_dm else "admin_usr_err"] = (f"✅ {msg_dm}" if ok_dm else f"⚠️ {msg_dm}")
                                st.rerun()
                        if cu_d.button("🗑️", key=f"del_btn_u_{u_l}", help=f"Eliminar a {u_name}"):
                            st.session_state["confirm_del_user"] = None if st.session_state.get("confirm_del_user") == u_name else u_name
                            st.session_state["edit_user_pwd_target"] = None
                            st.session_state["edit_admin_pwd_open"] = False
                            st.rerun()
                else:
                    cu1, cu2, cu_rol, cu_d = st.columns([1.15, 2.15, 1.15, 0.50], vertical_alignment="center")
                    cu1.markdown(f"**`{u_name}`**")
                    cu2.write(u["name"])
                    cu_rol.caption(rol_badge)
                    if u_role == "usuario":
                        if cu_d.button("🗑️", key=f"del_btn_u_{u_l}", help=f"Eliminar a {u_name}"):
                            st.session_state["confirm_del_user"] = None if st.session_state.get("confirm_del_user") == u_name else u_name
                            st.rerun()
                    else:
                        cu_d.caption("🔒")

                # Confirmación de eliminación de usuario
                if st.session_state.get("confirm_del_user") == u_name and u_role != "superadmin":
                    st.warning(f"⚠️ ¿Seguro que deseas eliminar la cuenta **@{u_name}** ({u['name']})?")
                    dc1, dc2 = st.columns(2)
                    if dc1.button("✅ Sí, eliminar", type="primary", use_container_width=True, key=f"yes_del_u_{u_l}"):
                        ok_dl, msg_dl = db.delete_user(u_name, requester_role=rol_actual)
                        st.session_state["confirm_del_user"] = None
                        st.session_state["admin_usr_msg" if ok_dl else "admin_usr_err"] = (f"🗑️ {msg_dl}" if ok_dl else f"⚠️ {msg_dl}")
                        st.rerun()
                    if dc2.button("✖️ Cancelar", use_container_width=True, key=f"no_del_u_{u_l}"):
                        st.session_state["confirm_del_user"] = None
                        st.rerun()

                # Panel inline de edición de contraseña para cualquier usuario distinto de @admin
                if es_superadmin and u_role != "superadmin" and st.session_state.get("edit_user_pwd_target") == u_name:
                    st.divider()
                    rp_h1, rp_h2 = st.columns([2.6, 1.0], vertical_alignment="center")
                    rp_h1.markdown(f"**🔑 Editar Contraseña / PIN de `@{u_name}` ({u['name']})**")
                    ver_rst_pwd = rp_h2.checkbox("👁️ Ver texto", value=False, key=f"chk_show_rst_pwd_{u_l}")
                    st.caption("Se actualiza la clave sin eliminar el usuario. Para cuentas estándar se recomienda un **PIN de 4 dígitos** (mínimo 4 caracteres).")
                    up1, up2 = st.columns(2)
                    pwd_new_u = up1.text_input(
                        "Nueva contraseña / PIN *",
                        type="default" if ver_rst_pwd else "password",
                        placeholder="Ej. 4829 (mín. 4 caracteres)",
                        key=f"inp_rst_pwd_new_{u_l}",
                    )
                    pwd_cnf_u = up2.text_input(
                        "Confirmar nueva *",
                        type="default" if ver_rst_pwd else "password",
                        placeholder="Repite la nueva contraseña/PIN",
                        key=f"inp_rst_pwd_cnf_{u_l}",
                    )
                    upb1, upb2 = st.columns([1.4, 0.8])
                    if upb1.button(f"💾 Guardar Contraseña de @{u_name}", type="primary", use_container_width=True, key=f"btn_sv_rst_pwd_{u_l}"):
                        if not (pwd_new_u or "").strip() or not (pwd_cnf_u or "").strip():
                            st.session_state["admin_usr_err"] = "⚠️ Completa la nueva contraseña/PIN y su confirmación."
                        elif pwd_new_u.strip() != pwd_cnf_u.strip():
                            st.session_state["admin_usr_err"] = "⚠️ La nueva contraseña y la confirmación no coinciden."
                        else:
                            ok_rp, msg_rp = db.reset_user_password(u_name, pwd_new_u)
                            if ok_rp:
                                st.session_state["edit_user_pwd_target"] = None
                                st.session_state.pop(f"inp_rst_pwd_new_{u_l}", None)
                                st.session_state.pop(f"inp_rst_pwd_cnf_{u_l}", None)
                                st.session_state.pop(f"chk_show_rst_pwd_{u_l}", None)
                                st.session_state["admin_usr_msg"] = f"✅ {msg_rp}"
                            else:
                                st.session_state["admin_usr_err"] = f"⚠️ {msg_rp}"
                        st.rerun()
                    if upb2.button("✖️ Cancelar", use_container_width=True, key=f"btn_cn_rst_pwd_{u_l}"):
                        st.session_state["edit_user_pwd_target"] = None
                        st.session_state.pop(f"inp_rst_pwd_new_{u_l}", None)
                        st.session_state.pop(f"inp_rst_pwd_cnf_{u_l}", None)
                        st.session_state.pop(f"chk_show_rst_pwd_{u_l}", None)
                        st.rerun()

                # Panel inline de edición de contraseña para @admin
                if es_superadmin and u_role == "superadmin" and st.session_state.get("edit_admin_pwd_open"):
                    st.divider()
                    ap_h1, ap_h2 = st.columns([2.6, 1.0], vertical_alignment="center")
                    ap_h1.markdown("**🔑 Actualizar Contraseña del Administrador Principal (`@admin`)**")
                    ver_adm_pwd = ap_h2.checkbox("👁️ Ver texto", value=False, key="chk_show_adm_pwd")
                    ap1, ap2, ap3 = st.columns(3)
                    pwd_cur_adm = ap1.text_input("Contraseña actual *", type="default" if ver_adm_pwd else "password", placeholder="••••", key="inp_adm_pwd_cur")
                    pwd_new_adm = ap2.text_input("Nueva contraseña *", type="default" if ver_adm_pwd else "password", placeholder="Mínimo 4 caracteres", key="inp_adm_pwd_new")
                    pwd_cnf_adm = ap3.text_input("Confirmar nueva *", type="default" if ver_adm_pwd else "password", placeholder="Repite la nueva", key="inp_adm_pwd_cnf")
                    ab1, ab2 = st.columns([1.4, 0.8])
                    if ab1.button("💾 Guardar Nueva Contraseña", type="primary", use_container_width=True, key="btn_sv_adm_pwd"):
                        if not pwd_cur_adm or not pwd_new_adm or not pwd_cnf_adm:
                            st.session_state["admin_usr_err"] = "⚠️ Completa la contraseña actual, la nueva y su confirmación."
                        elif pwd_new_adm.strip() != pwd_cnf_adm.strip():
                            st.session_state["admin_usr_err"] = "⚠️ La nueva contraseña y la confirmación no coinciden."
                        else:
                            ok_ap, msg_ap = db.update_superadmin_password(pwd_new_adm, current_password=pwd_cur_adm)
                            if ok_ap:
                                st.session_state["edit_admin_pwd_open"] = False
                                st.session_state.pop("inp_adm_pwd_cur", None)
                                st.session_state.pop("inp_adm_pwd_new", None)
                                st.session_state.pop("inp_adm_pwd_cnf", None)
                                st.session_state.pop("chk_show_adm_pwd", None)
                                st.session_state["admin_usr_msg"] = f"✅ {msg_ap}"
                            else:
                                st.session_state["admin_usr_err"] = f"⚠️ {msg_ap}"
                        st.rerun()
                    if ab2.button("✖️ Cancelar", use_container_width=True, key="btn_cn_adm_pwd"):
                        st.session_state["edit_admin_pwd_open"] = False
                        st.rerun()

        if es_superadmin:
            st.caption(
                "Nota: las contraseñas se almacenan sin cifrado en la base de datos local (`historial_equipos.db`) "
                "para poder consultarlas desde este panel. Resguarda el acceso al archivo y cambia la clave inicial de `@admin` (`1234`)."
            )

            with st.expander("➕ Crear Nuevo Usuario desde Administración", expanded=False):
                nu1, nu2, nu3, nu4 = st.columns([1.5, 1.0, 1.0, 1.0])
                nu_nom = nu1.text_input("Nombre Completo *", placeholder="Ej. Carlos López", key="adm_new_u_nom")
                nu_user_auto = db.generar_usuario_desde_nombre(nu_nom)
                st.session_state["adm_new_u_user"] = nu_user_auto
                nu2.text_input("Usuario (Automático)", disabled=True, placeholder="Ej. C.Lopez", key="adm_new_u_user")
                nu_pin = nu3.text_input("Contraseña (4 dígitos) *", type="password", max_chars=4, placeholder="••••", key="adm_new_u_pin")
                nu_rol = nu4.selectbox("Rol", ["usuario", "admin_interno"], format_func=lambda r: "👤 Usuario" if r == "usuario" else "👔 Admin Int.", key="adm_new_u_rol")
                if st.button("➕ Crear Cuenta", type="primary", use_container_width=True, key="btn_adm_create_usr"):
                    ok_nu, msg_nu = db.register_user(nu_user_auto, nu_pin, nu_nom, role=nu_rol, exigir_pin_4_digitos=True)
                    if ok_nu:
                        st.session_state["admin_reset_new_usr"] = True
                        st.session_state["admin_usr_msg"] = f"✅ {msg_nu}"
                    else:
                        st.session_state["admin_usr_err"] = f"⚠️ {msg_nu}"
                    st.rerun()

    # --- 2. HISTORIAL DE ACCESOS (AUDITORÍA — SIN DEPARTAMENTO) ---
    u_filter_opts = ["Todos"] + [u["username"] for u in usuarios_reg]
    fc1, fc2, fc3 = st.columns([1.4, 0.9, 1.1], vertical_alignment="bottom")
    flt_usr_log = fc1.selectbox("Filtrar por usuario", u_filter_opts, key="aud_flt_usr")
    lim_log = fc2.selectbox("Mostrar últimos", [50, 100, 200, 500], index=1, key="aud_lim")
    logs_rows = db.get_login_history(limit=int(lim_log), username_filter=flt_usr_log)

    if es_superadmin:
        with fc3.popover("🧹 Limpiar historial", use_container_width=True):
            st.caption("Elimina registros antiguos del historial de accesos.")
            keep_n = st.number_input("Conservar últimos (0 = borrar todo)", min_value=0, max_value=500, value=0, step=10, key="aud_keep_n")
            if st.button("Confirmar limpieza", type="primary", use_container_width=True, key="btn_aud_clear_confirm"):
                borrados = db.limpiar_historial_accesos(int(keep_n))
                st.session_state["admin_usr_msg"] = f"🧹 Se eliminaron {borrados} registro(s) del historial de accesos."
                st.rerun()
    else:
        fc3.write("")

    with st.expander(f"📜 Historial de Accesos (Auditoría — últimos {len(logs_rows)})", expanded=True):
        if not logs_rows:
            st.info("No hay registros de acceso que coincidan con el filtro.")
        else:
            _render_tabla_accesos(logs_rows, max_height=360)

    # --- 3. SEGURIDAD DE REGISTRO (OPCIONAL) ---
    if es_superadmin:
        with st.expander("🔐 Código de Invitación para 'Crear Cuenta' (Opcional)", expanded=False):
            ex_cur = (db.get_app_config("exigir_codigo_inv", "0") == "1")
            cod_cur = db.get_app_config("codigo_invitacion", "EC2026")
            sc1, sc2, sc3 = st.columns([1.4, 1.3, 0.9], vertical_alignment="bottom")
            chk_ex_cod = sc1.checkbox("Exigir código de invitación para crear nuevas cuentas", value=ex_cur, key="cfg_exigir_cod")
            inp_cod_inv = sc2.text_input("Código vigente", value=cod_cur, disabled=(not chk_ex_cod), key="cfg_cod_inv_val")
            if sc3.button("💾 Guardar", type="primary", use_container_width=True, key="btn_cfg_cod_save"):
                db.set_app_config("exigir_codigo_inv", "1" if chk_ex_cod else "0")
                if (inp_cod_inv or "").strip():
                    db.set_app_config("codigo_invitacion", inp_cod_inv.strip())
                st.session_state["admin_usr_msg"] = (
                    f"✅ Registro actualizado: código de invitación **{'activado' if chk_ex_cod else 'desactivado'}**."
                )
                st.rerun()

