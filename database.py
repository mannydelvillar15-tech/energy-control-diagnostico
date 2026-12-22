import os
import sqlite3
import pandas as pd
from datetime import datetime
import unicodedata

DB_NAME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "historial_equipos.db")
EMPRESA_DEFAULT = "Planta Principal (General)"


def _asegurar_columnas(cursor, tabla: str, columnas_requeridas: dict):
    cursor.execute(f"PRAGMA table_info({tabla})")
    existentes = {fila[1] for fila in cursor.fetchall()}
    for col, tipo_sql in columnas_requeridas.items():
        if col not in existentes:
            cursor.execute(f"ALTER TABLE {tabla} ADD COLUMN {col} {tipo_sql}")


def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS empresas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL,
            sector TEXT DEFAULT 'Industrial',
            ubicacion TEXT DEFAULT '',
            contacto TEXT DEFAULT '',
            activa INTEGER DEFAULT 1,
            fecha_registro TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS equipos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tag TEXT UNIQUE NOT NULL,
            nombre TEXT NOT NULL,
            tipo TEXT NOT NULL,
            empresa TEXT DEFAULT 'Planta Principal (General)',
            criticidad TEXT DEFAULT 'B - Esencial',
            potencia_nom REAL,
            unidad_potencia TEXT,
            tension_nom REAL,
            corriente_nom REAL,
            frecuencia REAL,
            clase_aislamiento TEXT,
            eficiencia_clase TEXT,
            param_proceso_nom REAL,
            unidad_proceso TEXT,
            horas_anuales REAL,
            costo_reposicion REAL,
            fecha_registro TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS inspecciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            equipo_tag TEXT NOT NULL,
            fecha TEXT NOT NULL,
            v_l1 REAL, v_l2 REAL, v_l3 REAL,
            i_l1 REAL, i_l2 REAL, i_l3 REAL,
            fp REAL,
            temp_amb REAL,
            temp_equipo REAL,
            temp_borne_max REAL,
            delta_t_fases REAL,
            vibracion_rms REAL,
            thd_i REAL,
            capacitancia_medida REAL,
            capacitancia_nom REAL,
            presion_medida REAL,
            caudal_medido REAL,
            v_bus_dc REAL,
            rizado_dc_pct REAL,
            ir_1min_mohm REAL,
            ir_10min_mohm REAL,
            dar_ratio REAL,
            health_index REAL,
            vida_restante_anios REAL,
            estado TEXT,
            causa_raiz TEXT,
            accion_recomendada TEXT,
            detalles_json TEXT,
            FOREIGN KEY (equipo_tag) REFERENCES equipos (tag)
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS estudios_calidad_energia (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha_estudio TEXT NOT NULL,
            cliente TEXT NOT NULL,
            punto_medicion TEXT NOT NULL,
            analizador TEXT DEFAULT '',
            v_nom REAL DEFAULT 480.0,
            freq_nom REAL DEFAULT 60.0,
            dias_medidos REAL DEFAULT 7.0,
            muestras INTEGER DEFAULT 0,
            pqi REAL DEFAULT 0.0,
            estado_global TEXT DEFAULT '',
            kwh_red REAL DEFAULT 0.0,
            kwh_generador REAL DEFAULT 0.0,
            horas_generador REAL DEFAULT 0.0,
            transiciones_ats INTEGER DEFAULT 0,
            p_max_kw REAL DEFAULT 0.0,
            fp_prom REAL DEFAULT 0.0,
            cos_phi_prom REAL DEFAULT 0.0,
            thd_v_p95 REAL DEFAULT 0.0,
            thd_i_p95 REAL DEFAULT 0.0,
            deseq_v_p95 REAL DEFAULT 0.0,
            deseq_i_p95 REAL DEFAULT 0.0,
            factor_k_p95 REAL DEFAULT 1.0,
            kvar_recomendados INTEGER DEFAULT 0,
            resumen_json TEXT DEFAULT '{}'
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS repuestos_criticos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            equipo_tag TEXT NOT NULL,
            nombre_repuesto TEXT NOT NULL,
            codigo_fabricante TEXT,
            stock_actual INTEGER DEFAULT 0,
            stock_minimo INTEGER DEFAULT 1,
            lead_time_dias INTEGER DEFAULT 15,
            costo_unitario REAL DEFAULT 0.0,
            FOREIGN KEY (equipo_tag) REFERENCES equipos (tag)
        )
    """)

    # Migración automática de columnas nuevas
    _asegurar_columnas(c, "equipos", {
        "empresa": f"TEXT DEFAULT '{EMPRESA_DEFAULT}'",
        "criticidad": "TEXT DEFAULT 'B - Esencial'",
        "param_proceso_nom": "REAL DEFAULT 0.0",
        "unidad_proceso": "TEXT DEFAULT ''",
        "fabricante": "TEXT DEFAULT ''",
        "modelo_cat": "TEXT DEFAULT ''",
        "num_serie": "TEXT DEFAULT ''",
        "frame_carcasa": "TEXT DEFAULT ''",
        "cerramiento_ip": "TEXT DEFAULT ''",
        "rpm_nominal": "REAL DEFAULT 0.0",
        "factor_servicio": "REAL DEFAULT 1.0",
        "eficiencia_pct": "REAL DEFAULT 0.0",
        "fp_nominal": "REAL DEFAULT 0.85",
        "rodamiento_de": "TEXT DEFAULT ''",
        "rodamiento_nde": "TEXT DEFAULT ''",
        "tipo_lubricante": "TEXT DEFAULT ''",
        "apto_vfd": "TEXT DEFAULT 'No especificado'",
        "proteccion_termica": "TEXT DEFAULT 'Ninguna'",
        "observaciones_placa": "TEXT DEFAULT ''",
        "tension_primaria": "REAL DEFAULT 0.0",
        "corriente_primaria": "REAL DEFAULT 0.0"
    })
    _asegurar_columnas(c, "inspecciones", {
        "presion_medida": "REAL DEFAULT 0.0",
        "caudal_medido": "REAL DEFAULT 0.0",
        "v_bus_dc": "REAL DEFAULT 0.0",
        "rizado_dc_pct": "REAL DEFAULT 0.0",
        "temp_borne_max": "REAL DEFAULT 0.0",
        "delta_t_fases": "REAL DEFAULT 0.0",
        "ir_1min_mohm": "REAL DEFAULT 0.0",
        "ir_10min_mohm": "REAL DEFAULT 0.0",
        "dar_ratio": "REAL DEFAULT 0.0",
        "causa_raiz": "TEXT DEFAULT 'Operación normal'"
    })

    # Asegurar que los equipos previos tengan empresa asignada y que exista al menos la empresa base
    c.execute("UPDATE equipos SET empresa = ? WHERE empresa IS NULL OR TRIM(empresa) = ''", (EMPRESA_DEFAULT,))
    c.execute("SELECT COUNT(*) FROM empresas")
    if c.fetchone()[0] == 0:
        c.execute(
            "INSERT OR IGNORE INTO empresas (nombre, sector, ubicacion, contacto, activa, fecha_registro) VALUES (?, ?, ?, ?, 1, ?)",
            (EMPRESA_DEFAULT, "Industrial", "Planta Base", "", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
    # Sincronizar cualquier empresa ya referenciada en equipos o estudios
    c.execute("SELECT DISTINCT empresa FROM equipos WHERE empresa IS NOT NULL AND TRIM(empresa) != ''")
    for (emp_nom,) in c.fetchall():
        c.execute(
            "INSERT OR IGNORE INTO empresas (nombre, sector, activa, fecha_registro) VALUES (?, 'Industrial', 1, ?)",
            (emp_nom, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
    c.execute("SELECT DISTINCT cliente FROM estudios_calidad_energia WHERE cliente IS NOT NULL AND TRIM(cliente) != ''")
    for (cli_nom,) in c.fetchall():
        c.execute(
            "INSERT OR IGNORE INTO empresas (nombre, sector, activa, fecha_registro) VALUES (?, 'Industrial', 1, ?)",
            (cli_nom, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )

    # Tablas de autenticación, usuarios y auditoría de accesos (sin departamentos)
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            name TEXT NOT NULL,
            role TEXT DEFAULT 'usuario',
            fecha_registro TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS login_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            name TEXT NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS app_config (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    c.execute("SELECT COUNT(*) FROM users WHERE LOWER(username) = 'admin'")
    if c.fetchone()[0] == 0:
        c.execute(
            "INSERT INTO users (username, password, name, role, fecha_registro) VALUES (?, ?, ?, ?, ?)",
            ("admin", "1234", "Administrador Principal", "superadmin", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )

    c.execute("INSERT OR IGNORE INTO app_config (key, value) VALUES ('exigir_codigo_inv', '0')")
    c.execute("INSERT OR IGNORE INTO app_config (key, value) VALUES ('codigo_invitacion', 'EC2026')")

    conn.commit()
    conn.close()


# --- GESTIÓN DE EMPRESAS / CLIENTES (AISLAMIENTO VISUAL MULTI-EMPRESA) ---
def obtener_empresas(solo_activas: bool = True):
    conn = sqlite3.connect(DB_NAME)
    if solo_activas:
        df = pd.read_sql_query("SELECT * FROM empresas WHERE activa = 1 ORDER BY nombre ASC", conn)
    else:
        df = pd.read_sql_query("SELECT * FROM empresas ORDER BY activa DESC, nombre ASC", conn)
    conn.close()
    return df


def guardar_empresa(nombre: str, sector: str = "Industrial", ubicacion: str = "", contacto: str = ""):
    nom = (nombre or "").strip()
    if not nom:
        return False, "El nombre de la empresa es obligatorio."
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    try:
        c.execute("""
            INSERT INTO empresas (nombre, sector, ubicacion, contacto, activa, fecha_registro)
            VALUES (?, ?, ?, ?, 1, ?)
        """, (nom, (sector or "Industrial").strip(), (ubicacion or "").strip(), (contacto or "").strip(), datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        return True, f"Empresa '{nom}' registrada correctamente."
    except sqlite3.IntegrityError:
        # Si existía archivada, reactivarla
        c.execute("SELECT activa FROM empresas WHERE nombre = ?", (nom,))
        row = c.fetchone()
        if row and int(row[0]) == 0:
            c.execute("UPDATE empresas SET activa = 1 WHERE nombre = ?", (nom,))
            conn.commit()
            return True, f"Empresa '{nom}' reactivada correctamente."
        return False, f"La empresa '{nom}' ya existe."
    finally:
        conn.close()


def actualizar_empresa(empresa_id: int, nombre_nuevo: str, sector: str = "Industrial", ubicacion: str = "", contacto: str = "", activa: int = 1):
    nom = (nombre_nuevo or "").strip()
    if not nom:
        return False, "El nombre de la empresa no puede quedar vacío."
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    try:
        c.execute("SELECT nombre FROM empresas WHERE id = ?", (int(empresa_id),))
        row = c.fetchone()
        if not row:
            return False, "Empresa no encontrada."
        nombre_anterior = row[0]

        c.execute("""
            UPDATE empresas SET nombre = ?, sector = ?, ubicacion = ?, contacto = ?, activa = ?
            WHERE id = ?
        """, (nom, (sector or "Industrial").strip(), (ubicacion or "").strip(), (contacto or "").strip(), int(activa), int(empresa_id)))

        if nombre_anterior != nom:
            c.execute("UPDATE equipos SET empresa = ? WHERE empresa = ?", (nom, nombre_anterior))
            c.execute("UPDATE estudios_calidad_energia SET cliente = ? WHERE cliente = ?", (nom, nombre_anterior))
        conn.commit()
        return True, f"Empresa '{nom}' actualizada correctamente."
    except sqlite3.IntegrityError:
        return False, f"Ya existe otra empresa con el nombre '{nom}'."
    except Exception as e:
        return False, f"Error al actualizar empresa: {e}"
    finally:
        conn.close()


def cambiar_estado_empresa(empresa_id: int, activa: int):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    try:
        if int(activa) == 0:
            c.execute("SELECT COUNT(*) FROM empresas WHERE activa = 1")
            if c.fetchone()[0] <= 1:
                return False, "Debe permanecer al menos una empresa activa en el portal."
        c.execute("UPDATE empresas SET activa = ? WHERE id = ?", (int(activa), int(empresa_id)))
        conn.commit()
        return True, "Estado de la empresa actualizado."
    finally:
        conn.close()


# --- GESTIÓN DE EQUIPOS ---
def guardar_equipo(datos: dict):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    empresa_nom = (datos.get("empresa") or EMPRESA_DEFAULT).strip() or EMPRESA_DEFAULT
    try:
        c.execute(
            "INSERT OR IGNORE INTO empresas (nombre, sector, activa, fecha_registro) VALUES (?, 'Industrial', 1, ?)",
            (empresa_nom, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
        c.execute("""
            INSERT INTO equipos (
                tag, nombre, tipo, empresa, criticidad, fabricante, modelo_cat, num_serie,
                frame_carcasa, cerramiento_ip, potencia_nom, unidad_potencia,
                tension_primaria, corriente_primaria,
                tension_nom, corriente_nom, frecuencia, rpm_nominal,
                factor_servicio, clase_aislamiento, eficiencia_clase,
                eficiencia_pct, fp_nominal, rodamiento_de, rodamiento_nde,
                tipo_lubricante, apto_vfd, proteccion_termica,
                param_proceso_nom, unidad_proceso, horas_anuales,
                costo_reposicion, observaciones_placa, fecha_registro
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datos["tag"].upper().strip(), datos["nombre"], datos["tipo"], empresa_nom,
            datos.get("criticidad", "B - Esencial"),
            datos.get("fabricante", ""), datos.get("modelo_cat", ""), datos.get("num_serie", ""),
            datos.get("frame_carcasa", ""), datos.get("cerramiento_ip", ""),
            datos["potencia_nom"], datos["unidad_potencia"],
            datos.get("tension_primaria", 0.0), datos.get("corriente_primaria", 0.0),
            datos["tension_nom"], datos["corriente_nom"], datos["frecuencia"],
            datos.get("rpm_nominal", 0.0), datos.get("factor_servicio", 1.0),
            datos["clase_aislamiento"], datos["eficiencia_clase"],
            datos.get("eficiencia_pct", 0.0), datos.get("fp_nominal", 0.85),
            datos.get("rodamiento_de", ""), datos.get("rodamiento_nde", ""),
            datos.get("tipo_lubricante", ""), datos.get("apto_vfd", "No especificado"),
            datos.get("proteccion_termica", "Ninguna"),
            datos.get("param_proceso_nom", 0.0), datos.get("unidad_proceso", ""),
            datos["horas_anuales"], datos["costo_reposicion"],
            datos.get("observaciones_placa", ""),
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))
        conn.commit()
        return True, f"Equipo {datos['tag'].upper()} registrado correctamente en '{empresa_nom}'."
    except sqlite3.IntegrityError:
        return False, f"El TAG '{datos['tag'].upper()}' ya existe en la base de datos (usa un prefijo de cliente si otro cliente tiene el mismo código)."
    finally:
        conn.close()


def actualizar_equipo(tag_original: str, datos: dict):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    empresa_nom = (datos.get("empresa") or EMPRESA_DEFAULT).strip() or EMPRESA_DEFAULT
    try:
        c.execute(
            "INSERT OR IGNORE INTO empresas (nombre, sector, activa, fecha_registro) VALUES (?, 'Industrial', 1, ?)",
            (empresa_nom, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
        c.execute("UPDATE empresas SET activa = 1 WHERE nombre = ?", (empresa_nom,))
        c.execute("""
            UPDATE equipos SET
                nombre = ?, tipo = ?, empresa = ?, criticidad = ?,
                fabricante = ?, modelo_cat = ?, num_serie = ?,
                frame_carcasa = ?, cerramiento_ip = ?,
                potencia_nom = ?, unidad_potencia = ?,
                tension_primaria = ?, corriente_primaria = ?,
                tension_nom = ?, corriente_nom = ?, frecuencia = ?,
                rpm_nominal = ?, factor_servicio = ?,
                clase_aislamiento = ?, eficiencia_clase = ?,
                eficiencia_pct = ?, fp_nominal = ?,
                rodamiento_de = ?, rodamiento_nde = ?,
                tipo_lubricante = ?, apto_vfd = ?, proteccion_termica = ?,
                param_proceso_nom = ?, unidad_proceso = ?,
                horas_anuales = ?, costo_reposicion = ?, observaciones_placa = ?
            WHERE tag = ?
        """, (
            datos["nombre"], datos["tipo"], empresa_nom, datos.get("criticidad", "B - Esencial"),
            datos.get("fabricante", ""), datos.get("modelo_cat", ""), datos.get("num_serie", ""),
            datos.get("frame_carcasa", ""), datos.get("cerramiento_ip", ""),
            datos["potencia_nom"], datos["unidad_potencia"],
            datos.get("tension_primaria", 0.0), datos.get("corriente_primaria", 0.0),
            datos["tension_nom"], datos["corriente_nom"], datos["frecuencia"],
            datos.get("rpm_nominal", 0.0), datos.get("factor_servicio", 1.0),
            datos["clase_aislamiento"], datos["eficiencia_clase"],
            datos.get("eficiencia_pct", 0.0), datos.get("fp_nominal", 0.85),
            datos.get("rodamiento_de", ""), datos.get("rodamiento_nde", ""),
            datos.get("tipo_lubricante", ""), datos.get("apto_vfd", "No especificado"),
            datos.get("proteccion_termica", "Ninguna"),
            datos.get("param_proceso_nom", 0.0), datos.get("unidad_proceso", ""),
            datos["horas_anuales"], datos["costo_reposicion"],
            datos.get("observaciones_placa", ""), tag_original
        ))
        conn.commit()
        return True, f"Equipo {tag_original} actualizado correctamente."
    except Exception as e:
        return False, f"Error al actualizar el equipo: {e}"
    finally:
        conn.close()


def eliminar_equipo(tag: str):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    try:
        c.execute("DELETE FROM inspecciones WHERE equipo_tag = ?", (tag,))
        c.execute("DELETE FROM repuestos_criticos WHERE equipo_tag = ?", (tag,))
        c.execute("DELETE FROM equipos WHERE tag = ?", (tag,))
        conn.commit()
        return True, f"Equipo {tag}, su historial y repuestos asociados han sido eliminados."
    except Exception as e:
        return False, f"Error al eliminar el equipo: {e}"
    finally:
        conn.close()


def obtener_equipos(empresa: str = None):
    conn = sqlite3.connect(DB_NAME)
    if empresa and empresa != "Todas":
        df = pd.read_sql_query("SELECT * FROM equipos WHERE empresa = ? ORDER BY tag ASC", conn, params=(empresa,))
    else:
        df = pd.read_sql_query("SELECT * FROM equipos ORDER BY tag ASC", conn)
    conn.close()
    return df


def guardar_inspeccion(datos_insp: dict):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("""
        INSERT INTO inspecciones (
            equipo_tag, fecha, v_l1, v_l2, v_l3, i_l1, i_l2, i_l3,
            fp, temp_amb, temp_equipo, temp_borne_max, delta_t_fases,
            vibracion_rms, thd_i, capacitancia_medida, capacitancia_nom,
            presion_medida, caudal_medido, v_bus_dc, rizado_dc_pct,
            ir_1min_mohm, ir_10min_mohm, dar_ratio, health_index,
            vida_restante_anios, estado, causa_raiz, accion_recomendada, detalles_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        datos_insp["equipo_tag"],
        datos_insp["fecha"],
        datos_insp.get("v_l1", 0), datos_insp.get("v_l2", 0), datos_insp.get("v_l3", 0),
        datos_insp.get("i_l1", 0), datos_insp.get("i_l2", 0), datos_insp.get("i_l3", 0),
        datos_insp.get("fp", 0.85),
        datos_insp.get("temp_amb", 25.0),
        datos_insp.get("temp_equipo", 50.0),
        datos_insp.get("temp_borne_max", 0.0),
        datos_insp.get("delta_t_fases", 0.0),
        datos_insp.get("vibracion_rms", 0.0),
        datos_insp.get("thd_i", 0.0),
        datos_insp.get("capacitancia_medida", 0.0),
        datos_insp.get("capacitancia_nom", 0.0),
        datos_insp.get("presion_medida", 0.0),
        datos_insp.get("caudal_medido", 0.0),
        datos_insp.get("v_bus_dc", 0.0),
        datos_insp.get("rizado_dc_pct", 0.0),
        datos_insp.get("ir_1min_mohm", 0.0),
        datos_insp.get("ir_10min_mohm", 0.0),
        datos_insp.get("dar_ratio", 0.0),
        datos_insp["health_index"],
        datos_insp["vida_restante_anios"],
        datos_insp["estado"],
        datos_insp.get("causa_raiz", ""),
        datos_insp["accion_recomendada"],
        datos_insp["detalles_json"]
    ))
    conn.commit()
    conn.close()


def obtener_historial_equipo(tag: str):
    conn = sqlite3.connect(DB_NAME)
    df = pd.read_sql_query(
        "SELECT * FROM inspecciones WHERE equipo_tag = ? ORDER BY fecha ASC",
        conn, params=(tag,)
    )
    conn.close()
    return df


# --- GESTIÓN DE REPUESTOS CRÍTICOS ---
def agregar_repuesto(datos_rep: dict):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("""
        INSERT INTO repuestos_criticos (
            equipo_tag, nombre_repuesto, codigo_fabricante,
            stock_actual, stock_minimo, lead_time_dias, costo_unitario
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        datos_rep["equipo_tag"], datos_rep["nombre_repuesto"],
        datos_rep["codigo_fabricante"], datos_rep["stock_actual"],
        datos_rep["stock_minimo"], datos_rep["lead_time_dias"],
        datos_rep["costo_unitario"]
    ))
    conn.commit()
    conn.close()


def obtener_repuestos_equipo(tag: str):
    conn = sqlite3.connect(DB_NAME)
    df = pd.read_sql_query(
        "SELECT * FROM repuestos_criticos WHERE equipo_tag = ? ORDER BY id ASC",
        conn, params=(tag,)
    )
    conn.close()
    return df


def actualizar_stock_repuesto(rep_id: int, nuevo_stock: int):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("UPDATE repuestos_criticos SET stock_actual = ? WHERE id = ?", (nuevo_stock, rep_id))
    conn.commit()
    conn.close()


def eliminar_repuesto(rep_id: int):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM repuestos_criticos WHERE id = ?", (rep_id,))
    conn.commit()
    conn.close()


# --- GESTIÓN DE ESTUDIOS DE CALIDAD DE ENERGÍA (7 DÍAS — PANEL MAIN / ATS) ---
def guardar_estudio_calidad(datos_pq: dict):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    cliente_nom = (datos_pq.get("cliente") or EMPRESA_DEFAULT).strip() or EMPRESA_DEFAULT
    c.execute(
        "INSERT OR IGNORE INTO empresas (nombre, sector, activa, fecha_registro) VALUES (?, 'Industrial', 1, ?)",
        (cliente_nom, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    )
    c.execute("""
        INSERT INTO estudios_calidad_energia (
            fecha_estudio, cliente, punto_medicion, analizador,
            v_nom, freq_nom, dias_medidos, muestras, pqi, estado_global,
            kwh_red, kwh_generador, horas_generador, transiciones_ats,
            p_max_kw, fp_prom, cos_phi_prom, thd_v_p95, thd_i_p95,
            deseq_v_p95, deseq_i_p95, factor_k_p95, kvar_recomendados, resumen_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        datos_pq.get("fecha_estudio") or datetime.now().strftime("%Y-%m-%d %H:%M"),
        cliente_nom,
        datos_pq.get("punto_medicion", "Panel Principal (Main) — Aguas abajo ATS"),
        datos_pq.get("analizador", "Circutor MYeBOX / Fluke 1736"),
        float(datos_pq.get("v_nom", 480.0)),
        float(datos_pq.get("freq_nom", 60.0)),
        float(datos_pq.get("dias_medidos", 7.0)),
        int(datos_pq.get("muestras", 0)),
        float(datos_pq.get("pqi", 0.0)),
        datos_pq.get("estado_global", ""),
        float(datos_pq.get("kwh_red", 0.0)),
        float(datos_pq.get("kwh_generador", 0.0)),
        float(datos_pq.get("horas_generador", 0.0)),
        int(datos_pq.get("transiciones_ats", 0)),
        float(datos_pq.get("p_max_kw", 0.0)),
        float(datos_pq.get("fp_prom", 0.0)),
        float(datos_pq.get("cos_phi_prom", 0.0)),
        float(datos_pq.get("thd_v_p95", 0.0)),
        float(datos_pq.get("thd_i_p95", 0.0)),
        float(datos_pq.get("deseq_v_p95", 0.0)),
        float(datos_pq.get("deseq_i_p95", 0.0)),
        float(datos_pq.get("factor_k_p95", 1.0)),
        int(datos_pq.get("kvar_recomendados", 0)),
        datos_pq.get("resumen_json", "{}"),
    ))
    conn.commit()
    estudio_id = c.lastrowid
    conn.close()
    return estudio_id


def obtener_estudios_calidad(cliente: str = None):
    conn = sqlite3.connect(DB_NAME)
    if cliente and cliente != "Todas":
        df = pd.read_sql_query("SELECT * FROM estudios_calidad_energia WHERE cliente = ? ORDER BY id DESC", conn, params=(cliente,))
    else:
        df = pd.read_sql_query("SELECT * FROM estudios_calidad_energia ORDER BY id DESC", conn)
    conn.close()
    return df


def eliminar_estudio_calidad(estudio_id: int):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM estudios_calidad_energia WHERE id = ?", (int(estudio_id),))
    conn.commit()
    conn.close()
def reasignar_equipos_a_empresa(tags: list, empresa_destino: str):
    """Asocia uno o varios activos existentes a una empresa destino (creándola si no existe)."""
    nom_dest = (empresa_destino or "").strip()
    if not nom_dest:
        return False, "Indica el nombre de la empresa destino."
    tags_limpios = [str(t).strip() for t in (tags or []) if str(t).strip()]
    if not tags_limpios:
        return False, "Selecciona al menos un activo para asociar."

    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    try:
        c.execute(
            "INSERT OR IGNORE INTO empresas (nombre, sector, activa, fecha_registro) VALUES (?, 'Industrial', 1, ?)",
            (nom_dest, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
        c.execute("UPDATE empresas SET activa = 1 WHERE nombre = ?", (nom_dest,))
        placeholders = ",".join("?" for _ in tags_limpios)
        c.execute(
            f"UPDATE equipos SET empresa = ? WHERE tag IN ({placeholders})",
            [nom_dest] + tags_limpios
        )
        afectados = c.rowcount
        conn.commit()
        return True, f"{afectados} activo(s) asociados correctamente a '{nom_dest}'."
    except Exception as e:
        return False, f"Error al reasignar activos: {e}"
    finally:
        conn.close()


# ==============================================================================
# AUTENTICACIÓN, USUARIOS, CONTRASEÑAS E HISTORIAL DE ACCESOS (SIN DEPARTAMENTOS)
# ==============================================================================

def get_app_config(key: str, default: str = "") -> str:
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT value FROM app_config WHERE key = ?", (str(key),))
    row = c.fetchone()
    conn.close()
    return str(row[0]) if row and row[0] is not None else default


def set_app_config(key: str, value: str) -> None:
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        "INSERT INTO app_config (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (str(key), str(value))
    )
    conn.commit()
    conn.close()


def generar_usuario_desde_nombre(nombre_str: str) -> str:
    """Genera usuario automático: primera letra del primer nombre + '.' + primer apellido (sin tildes)."""
    limpio = " ".join((nombre_str or "").strip().split())
    partes = limpio.split(" ")
    if len(partes) < 2 or not partes[0] or not partes[1]:
        return ""
    base = f"{partes[0][0].upper()}.{partes[1].capitalize()}"
    sin_tildes = "".join(
        ch for ch in unicodedata.normalize("NFD", base)
        if unicodedata.category(ch) != "Mn"
    )
    return "".join(ch for ch in sin_tildes if ch.isalnum() or ch == ".")


def authenticate_user(username: str, password: str):
    """Valida credenciales (usuario insensible a mayúsculas, contraseña exacta)."""
    u_clean = (username or "").strip()
    p_clean = (password or "").strip()
    if not u_clean or not p_clean:
        return None
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        "SELECT id, username, password, name, role, fecha_registro FROM users WHERE LOWER(username) = LOWER(?) LIMIT 1",
        (u_clean,)
    )
    row = c.fetchone()
    conn.close()
    if not row:
        return None
    if row[2] != p_clean:
        return None
    role_val = (row[4] or "usuario").strip().lower()
    if row[1].strip().lower() == "admin":
        role_val = "superadmin"
    return {
        "id": int(row[0]),
        "username": row[1],
        "name": row[3],
        "role": role_val,
        "fecha_registro": row[5] or "",
    }


def register_user(username: str, password: str, name: str, role: str = "usuario", exigir_pin_4_digitos: bool = True):
    """Registra una nueva cuenta de usuario sin departamentos."""
    u_clean = (username or "").strip()
    p_clean = (password or "").strip()
    n_clean = " ".join((name or "").strip().split())
    r_clean = role if role in ("usuario", "admin_interno") else "usuario"

    if len(n_clean.split(" ")) < 2:
        return False, "Ingresa al menos tu primer nombre y tu primer apellido."
    if not u_clean:
        return False, "No se pudo generar un nombre de usuario válido."
    if exigir_pin_4_digitos:
        if len(p_clean) != 4 or not p_clean.isdigit():
            return False, "La contraseña debe contener exactamente 4 dígitos numéricos."
    elif len(p_clean) < 4:
        return False, "La contraseña debe tener al menos 4 caracteres."

    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT 1 FROM users WHERE LOWER(username) = LOWER(?) LIMIT 1", (u_clean,))
    if c.fetchone():
        conn.close()
        return False, f"El usuario '{u_clean}' ya está registrado. Si olvidaste tu clave, solicita al administrador restablecerla."
    try:
        c.execute(
            "INSERT INTO users (username, password, name, role, fecha_registro) VALUES (?, ?, ?, ?, ?)",
            (u_clean, p_clean, n_clean, r_clean, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
        conn.commit()
        return True, f"Usuario '{u_clean}' registrado correctamente."
    except sqlite3.IntegrityError:
        return False, f"El usuario '{u_clean}' ya existe."
    finally:
        conn.close()


def get_all_users(include_password: bool = False):
    """Lista todos los usuarios registrados (Principal primero, luego Admin Interno y Usuarios)."""
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    if include_password:
        c.execute("""
            SELECT id, username, password, name, role, fecha_registro
            FROM users
            ORDER BY
                CASE WHEN LOWER(username) = 'admin' THEN 0
                     WHEN role = 'admin_interno' THEN 1
                     ELSE 2 END,
                LOWER(username) ASC
        """)
    else:
        c.execute("""
            SELECT id, username, name, role, fecha_registro
            FROM users
            ORDER BY
                CASE WHEN LOWER(username) = 'admin' THEN 0
                     WHEN role = 'admin_interno' THEN 1
                     ELSE 2 END,
                LOWER(username) ASC
        """)
    rows = c.fetchall()
    conn.close()
    usuarios = []
    for r in rows:
        if include_password:
            role_v = "superadmin" if r[1].strip().lower() == "admin" else (r[4] or "usuario")
            usuarios.append({
                "id": int(r[0]),
                "username": r[1],
                "password": r[2],
                "name": r[3],
                "role": role_v,
                "fecha_registro": r[5] or "",
            })
        else:
            role_v = "superadmin" if r[1].strip().lower() == "admin" else (r[3] or "usuario")
            usuarios.append({
                "id": int(r[0]),
                "username": r[1],
                "name": r[2],
                "role": role_v,
                "fecha_registro": r[4] or "",
            })
    return usuarios


def reset_user_password(username: str, new_password: str):
    """Permite al Administrador Principal editar/restablecer la contraseña de un usuario o Admin Interno."""
    u_clean = (username or "").strip()
    if u_clean.lower() == "admin":
        return False, "Usa la opción de actualización de @admin para la cuenta principal."
    p_clean = (new_password or "").strip()
    if len(p_clean) < 4:
        return False, "La nueva contraseña/PIN debe tener al menos 4 caracteres."
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("UPDATE users SET password = ? WHERE LOWER(username) = LOWER(?)", (p_clean, u_clean))
    upd = c.rowcount or 0
    conn.commit()
    conn.close()
    if upd == 0:
        return False, "Usuario no encontrado."
    return True, f"Contraseña de '{u_clean}' actualizada correctamente."


def update_superadmin_password(new_password: str, current_password: str = None):
    """Permite al Administrador Principal (@admin) actualizar su propia contraseña."""
    p_new = (new_password or "").strip()
    if len(p_new) < 4:
        return False, "La nueva contraseña debe tener al menos 4 caracteres."
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT password FROM users WHERE LOWER(username) = 'admin' LIMIT 1")
    row = c.fetchone()
    if not row:
        conn.close()
        return False, "Cuenta de Administrador Principal no encontrada."
    if current_password is not None and row[0] != current_password:
        conn.close()
        return False, "La contraseña actual ingresada es incorrecta."
    c.execute("UPDATE users SET password = ? WHERE LOWER(username) = 'admin'", (p_new,))
    conn.commit()
    conn.close()
    return True, "Contraseña del Administrador Principal (@admin) actualizada correctamente."


def update_user_role(username: str, new_role: str):
    """Promueve o cambia el rol de un usuario entre 'usuario' y 'admin_interno'."""
    u_clean = (username or "").strip()
    if u_clean.lower() == "admin":
        return False, "No se puede modificar el rol del Administrador Principal."
    if new_role not in ("usuario", "admin_interno"):
        return False, "Rol inválido."
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("UPDATE users SET role = ? WHERE LOWER(username) = LOWER(?)", (new_role, u_clean))
    upd = c.rowcount or 0
    conn.commit()
    conn.close()
    if upd == 0:
        return False, "Usuario no encontrado."
    lbl = "Administrador Interno" if new_role == "admin_interno" else "Usuario Estándar"
    return True, f"Rol de '{u_clean}' actualizado a {lbl}."


def delete_user(username: str, requester_role: str = "superadmin"):
    """Elimina un usuario (protege a @admin y, para admin_interno, solo permite borrar usuarios estándar)."""
    u_clean = (username or "").strip()
    if u_clean.lower() == "admin":
        return False, "No se puede eliminar la cuenta del Administrador Principal."
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT role FROM users WHERE LOWER(username) = LOWER(?) LIMIT 1", (u_clean,))
    row = c.fetchone()
    if not row:
        conn.close()
        return False, "Usuario no encontrado."
    if requester_role != "superadmin" and (row[0] or "usuario") != "usuario":
        conn.close()
        return False, "Solo el Administrador Principal puede eliminar Administradores Internos."
    c.execute("DELETE FROM users WHERE LOWER(username) = LOWER(?)", (u_clean,))
    conn.commit()
    conn.close()
    return True, f"Usuario '{u_clean}' eliminado correctamente."


def log_login(user: dict) -> None:
    """Registra cada inicio de sesión en el historial de auditoría (sin departamentos)."""
    if not user:
        return
    now = datetime.now()
    hora_str = now.strftime("%I:%M %p").lstrip("0")
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        "INSERT INTO login_history (username, name, date, time) VALUES (?, ?, ?, ?)",
        (user.get("username", ""), user.get("name", ""), now.strftime("%d/%m/%Y"), hora_str)
    )
    conn.commit()
    conn.close()


def get_login_history(limit: int = 100, username_filter: str = None):
    """Retorna el historial de accesos más reciente primero (id, username, name, date, time)."""
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    if username_filter and username_filter != "Todos":
        c.execute(
            "SELECT id, username, name, date, time FROM login_history WHERE LOWER(username) = LOWER(?) ORDER BY id DESC LIMIT ?",
            (username_filter.strip(), int(limit))
        )
    else:
        c.execute(
            "SELECT id, username, name, date, time FROM login_history ORDER BY id DESC LIMIT ?",
            (int(limit),)
        )
    rows = c.fetchall()
    conn.close()
    return [
        {"id": int(r[0]), "username": r[1], "name": r[2], "date": r[3], "time": r[4]}
        for r in rows
    ]


def contar_login_history() -> int:
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM login_history")
    cnt = int(c.fetchone()[0])
    conn.close()
    return cnt


def limpiar_historial_accesos(conservar_ultimos: int = 0) -> int:
    """Elimina registros del historial de accesos (0 = borrar todos)."""
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM login_history")
    antes = int(c.fetchone()[0])
    if conservar_ultimos <= 0:
        c.execute("DELETE FROM login_history")
    else:
        c.execute(
            "DELETE FROM login_history WHERE id NOT IN (SELECT id FROM login_history ORDER BY id DESC LIMIT ?)",
            (int(conservar_ultimos),)
        )
    conn.commit()
    c.execute("SELECT COUNT(*) FROM login_history")
    despues = int(c.fetchone()[0])
    conn.close()
    return max(0, antes - despues)
