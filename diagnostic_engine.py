import numpy as np
import pandas as pd
import json

LIMITES_TERMICOS = {
    "Clase A (105 °C)": 105.0,
    "Clase B (130 °C)": 130.0,
    "Clase F (155 °C)": 155.0,
    "Clase H (180 °C)": 180.0,
    "Clase C / 220 (220 °C)": 220.0,
    "Electrónica / IGBT (85 °C)": 85.0,
    "Mecánico / Rodamientos (95 °C)": 95.0,
}

VIDA_BASE_ANIOS = 20.0
def calcular_vida_remanente_realista(tipo: str, t_hotspot: float, t_max_aisl: float, horas_ano: float, health_index: float = 100.0):
    """Calcula vida útil remanente realista combinando desgaste actual (HI) y envejecimiento térmico (Arrhenius)."""
    if "Variador" in tipo:
        vida_diseno = 12.0
    elif "Bomba" in tipo:
        vida_diseno = 15.0
    else:
        vida_diseno = 20.0

    # Temperatura nominal típica de operación en punto caliente (~62% del límite destructivo: ej. ~96 °C en Clase F)
    t_nom_operacion = t_max_aisl * 0.62

    # Factor térmico de Arrhenius relativo al régimen nominal de diseño
    delta_t = t_hotspot - t_nom_operacion
    factor_termico = 2.0 ** (delta_t / 10.0)

    # Acotar factor térmico entre 0.55x (operación muy fría) y 16.0x (sobretemperatura severa)
    factor_termico = min(max(factor_termico, 0.55), 16.0)

    # Factor de régimen horario (base 4500 h/año = operación industrial estándar)
    factor_horario = min(max(horas_ano / 4500.0, 0.5), 1.95)

    factor_envejecimiento = factor_termico * factor_horario

    # La vida disponible parte del estado de salud actual del equipo (HI)
    vida_disponible_base = vida_diseno * max(health_index / 100.0, 0.05)

    vida_remanente = vida_disponible_base / factor_envejecimiento
    vida_remanente = round(min(max(vida_remanente, 0.2), 25.0), 1)
    return vida_remanente, round(factor_envejecimiento, 2), round(t_nom_operacion, 1)
def calcular_desequilibrio(x1, x2, x3):
    vals = [x1, x2, x3]
    prom = np.mean(vals)
    if prom == 0:
        return 0.0
    max_dev = max(abs(v - prom) for v in vals)
    return (max_dev / prom) * 100.0

def evaluar_desequilibrio_red(tipo: str, deseq_v: float, deseq_i: float):
    pen = 0.0
    hallazgos = []
    acciones = []

    if tipo == "Variador de Frecuencia (VFD)":
        limite_v = 2.0
        critico_v = 3.0
        norma = "IEC 61800 / IEEE 519"
        if deseq_v > critico_v:
            pen += 30
            hallazgos.append(f"CRÍTICO ALIMENTACIÓN ({norma}): Desequilibrio de tensión del {deseq_v:.2f}% (>3.0%). Sobrecarga en diodos rectificadores y aumento del rizado DC.")
            acciones.append("Revisar tensiones fase-fase en acometida, fusibles de entrada y desbalance de cargas en CCM.")
        elif deseq_v > limite_v:
            pen += 15
            hallazgos.append(f"ALERTA ALIMENTACIÓN ({norma}): Desequilibrio de tensión del {deseq_v:.2f}% (aceptable ≤2.0%).")
            acciones.append("Verificar apriete de bornes de potencia en entrada del VFD y equilibrio de fases.")

    elif tipo in ["Motor de Inducción Trifásico", "Compresor Industrial"]:
        limite_v = 1.0
        critico_v = 5.0
        norma = "NEMA MG-1 / IEC 60034"
        if deseq_v > critico_v:
            pen += 35
            hallazgos.append(f"CRÍTICO ({norma}): Desequilibrio de tensión del {deseq_v:.2f}% (>5.0%). Sobrecalentamiento severo por secuencia negativa.")
            acciones.append("Detener equipo y corregir desequilibrio en línea de alimentación.")
        elif deseq_v > 2.0:
            derating = max(75.0, 100.0 - (deseq_v ** 2) * 1.1)
            pen += 20
            hallazgos.append(f"ALERTA ({norma}): Desequilibrio de tensión del {deseq_v:.2f}% (óptimo ≤1.0%). Aplicar derating al ~{derating:.0f}%.")
            acciones.append("Balancear cargas monofásicas en el transformador y revisar contactos.")
        elif deseq_v > limite_v:
            pen += 8
            hallazgos.append(f"PRECAUCIÓN ({norma}): Desequilibrio de tensión del {deseq_v:.2f}% (óptimo ≤1.0%).")
            acciones.append("Monitorear temperatura y verificar apriete en caja de bornes.")

    elif tipo == "Transformador Seco Trifásico":
        limite_v = 2.0
        critico_v = 5.0
        norma = "IEEE C57.96 / IEC 60076"
        if deseq_v > critico_v:
            pen += 30
            hallazgos.append(f"CRÍTICO ({norma}): Desequilibrio de tensión del {deseq_v:.2f}% (>5.0%). Calentamiento asimétrico.")
            acciones.append("Revisar red de media tensión, cambiador de tomas y carga por fase.")
        elif deseq_v > limite_v:
            pen += 12
            hallazgos.append(f"ALERTA ({norma}): Desequilibrio de tensión del {deseq_v:.2f}% (aceptable ≤2.0%).")
            acciones.append("Redistribuir cargas monofásicas entre fases.")
    else:
        limite_v = 2.0

    if deseq_i > 10.0:
        pen += 20
        hallazgos.append(f"ALERTA DE CORRIENTE: Desequilibrio entre fases del {deseq_i:.2f}% (>10%).")
        acciones.append("Medir resistencia óhmica entre fases y prueba de aislamiento (Megger).")
    elif deseq_i > 5.0:
        pen += 8
        hallazgos.append(f"PRECAUCIÓN DE CORRIENTE: Desequilibrio de corriente del {deseq_i:.2f}% (>5%).")

    return pen, limite_v, hallazgos, acciones

def evaluar_megger_y_termografia(tipo: str, v_nom: float, clase_aisl: str, med: dict):
    """Evalúa ensayos fuera de línea IEEE 43 (IR, PI, DAR) y termografía NETA MTS."""
    pen = 0.0
    hallazgos = []
    acciones = []
    pi_calc = 0.0
    requiere_secado = False

    ir_1 = med.get("ir_1min_mohm", 0.0)
    ir_10 = med.get("ir_10min_mohm", 0.0)
    dar = med.get("dar_ratio", 0.0)

    # 1. Evaluación IEEE 43 (Resistencia de Aislamiento y PI)
    if ir_1 > 0:
        # Mínimo recomendado IEEE 43: kV + 1 MOhm (mínimo 5 MOhm en baja tensión industrial)
        min_ir_mohm = max((v_nom / 1000.0) + 1.0, 5.0)
        if ir_1 < min_ir_mohm:
            pen += 45
            requiere_secado = True
            hallazgos.append(f"CRÍTICO AISLAMIENTO (IEEE 43): Resistencia R_1min = {ir_1:.1f} MΩ (mínimo admisible {min_ir_mohm:.1f} MΩ). NO ENERGIZAR.")
            acciones.append("Realizar limpieza dieléctrica, secado en horno y re-barnizado antes de poner en servicio.")
        elif ir_1 < min_ir_mohm * 5:
            pen += 15
            hallazgos.append(f"PRECAUCIÓN AISLAMIENTO (IEEE 43): R_1min baja ({ir_1:.1f} MΩ). Posible contaminación superficial o humedad.")
            acciones.append("Programar limpieza de devanados y verificar resistencias calefactoras anticondensación.")

    if ir_1 > 0 and ir_10 > 0:
        pi_calc = ir_10 / ir_1
        min_pi = 1.5 if "Clase A" in clase_aisl else 2.0
        if pi_calc < 1.0:
            pen += 40
            requiere_secado = True
            hallazgos.append(f"CRÍTICO ÍNDICE DE POLARIZACIÓN (PI = {pi_calc:.2f} < 1.0): Aislamiento severamente degradado o húmedo.")
            acciones.append("Retirar de servicio para rehabilitación de aislamiento o rebobinado.")
        elif pi_calc < min_pi:
            pen += 20
            requiere_secado = True
            hallazgos.append(f"ALERTA ÍNDICE DE POLARIZACIÓN (PI = {pi_calc:.2f}, mínimo IEEE 43 ≥ {min_pi}): Contaminación o envejecimiento dieléctrico.")
            acciones.append("Ejecutar lavado con solvente dieléctrico y ciclo de secado controlado.")

    if dar > 0 and dar < 1.25:
        pen += 12
        hallazgos.append(f"PRECAUCIÓN DAR ({dar:.2f} < 1.25): Presencia de humedad superficial en bobinados.")

    # 2. Evaluación Termográfica NETA MTS (Puntos calientes en bornes / conexiones)
    t_borne = med.get("temp_borne_max", 0.0)
    dt_fases = med.get("delta_t_fases", 0.0)
    t_amb = med.get("temp_amb", 25.0)

    if t_borne > 0:
        elevacion_borne = t_borne - t_amb
        if t_borne > 90.0 or elevacion_borne > 50.0:
            pen += 30
            hallazgos.append(f"CRÍTICO TERMOGRÁFICO (NETA MTS): Borne/conexión a {t_borne:.1f} °C (ΔT={elevacion_borne:.1f} °C sobre ambiente). Riesgo de arco o fusión de aislante.")
            acciones.append("Intervención inmediata: desenergizar, limpiar terminales, rehacer ponchado y aplicar torque calibrado.")
        elif t_borne > 70.0:
            pen += 15
            hallazgos.append(f"ALERTA TERMOGRÁFICA: Punto caliente en conexión ({t_borne:.1f} °C). Probable falso contacto.")
            acciones.append("Reapretar conexiones de fuerza en próxima parada programada.")

    if dt_fases > 15.0:
        pen += 25
        hallazgos.append(f"CRÍTICO ΔT ENTRE FASES ({dt_fases:.1f} °C > 15 °C - NETA MTS): Deficiencia grave de contacto en una fase.")
        acciones.append("Inspeccionar contacto/fusible/borne de la fase más caliente de inmediato.")
    elif dt_fases > 4.0:
        pen += 12
        hallazgos.append(f"ALERTA ΔT ENTRE FASES ({dt_fases:.1f} °C): Deficiencia probable en conexión de fase.")

    return pen, pi_calc, requiere_secado, hallazgos, acciones

def diagnosticar_causa_raiz(tipo: str, carga_pct: float, deseq_v: float, deseq_i: float,
                            t_equipo: float, t_max: float, vib: float,
                            presion_med: float, param_nom: float, rizado_dc: float, pi_calc: float) -> str:
    """Matriz de Diagnóstico Cruzado coherente con todos los umbrales de alerta y precaución."""
    causas_detectadas = []

    # 1. Degradación dieléctrica (Megger)
    if pi_calc > 0 and pi_calc < 1.5:
        causas_detectadas.append("Degradación dieléctrica o humedad en aislamiento (Índice de Polarización bajo)")

    # 2. Fallos específicos por tecnología de equipo
    if tipo == "Bomba Centrífuga" and param_nom > 0 and presion_med > 0:
        caida_p = ((param_nom - presion_med) / param_nom) * 100.0
        if caida_p > 15.0 and vib > 3.5:
            causas_detectadas.append("Cavitación hidráulica o desgaste severo de impulsor/anillos (caída de presión + vibración)")
        elif caida_p > 10.0:
            causas_detectadas.append("Pérdida de rendimiento hidráulico (obstrucción en succión o desgaste interno)")

    if tipo == "Variador de Frecuencia (VFD)":
        if rizado_dc > 4.0 and deseq_v > 2.0:
            causas_detectadas.append("Estrés en puente rectificador y Bus DC inducido por desequilibrio de tensión en acometida")
        elif rizado_dc > 4.0:
            causas_detectadas.append("Envejecimiento de condensadores electrolíticos del Bus DC (rizado elevado)")

    # 3. Sobrecarga mecánica o de proceso
    if carga_pct > 105.0 and t_equipo > t_max * 0.55:
        causas_detectadas.append(f"Sobrecarga mecánica/eléctrica sostenida ({carga_pct:.1f}% de carga) con elevación térmica asociada")
    elif carga_pct > 100.0:
        causas_detectadas.append(f"Exceso de demanda mecánica o de proceso ({carga_pct:.1f}% sobre corriente nominal)")

    # 4. Calidad de suministro vs. asimetría interna
    limite_v_ref = 1.0 if tipo in ["Motor de Inducción Trifásico", "Compresor Industrial"] else 2.0
    if deseq_v > limite_v_ref and deseq_i > 5.0:
        causas_detectadas.append(f"Desequilibrio de tensión en red ({deseq_v:.2f}%) amplificado en corrientes de fase ({deseq_i:.2f}%)")
    elif deseq_v > limite_v_ref:
        causas_detectadas.append(f"Perturbación en calidad de suministro eléctrico (desequilibrio de fases del {deseq_v:.2f}%)")
    elif deseq_i > 5.0:
        causas_detectadas.append(f"Asimetría interna de impedancias o contacto deteriorado (desequilibrio de corriente {deseq_i:.2f}% con red equilibrada)")

    # 5. Condición mecánica (Vibraciones ISO 20816)
    if vib > 4.5:
        causas_detectadas.append(f"Fallo mecánico activo ({vib:.2f} mm/s): desalineación eje-acople, desequilibrio o deterioro de rodamientos")
    elif vib > 2.8:
        causas_detectadas.append(f"Desgaste mecánico incipiente o desalineación leve ({vib:.2f} mm/s RMS)")

    # 6. Refrigeración deficiente
    if t_equipo > t_max * 0.85 and carga_pct <= 100.0 and deseq_v <= limite_v_ref:
        causas_detectadas.append("Deficiencia en disipación térmica / ventilación (temperatura elevada sin sobrecarga)")

    if not causas_detectadas:
        return "Operación equilibrada dentro de parámetros nominales (sin patrón de fallo activo)."

    return " + ".join(causas_detectadas) + "."

def evaluar_equipo(equipo: dict, med: dict) -> dict:
    tipo = equipo["tipo"]
    criticidad = equipo.get("criticidad", "B - Esencial")
    v_nom = equipo["tension_nom"]
    i_nom = equipo["corriente_nom"]
    p_nom = equipo["potencia_nom"]
    clase_aisl = equipo["clase_aislamiento"]
    t_max_aisl = LIMITES_TERMICOS.get(clase_aisl, 155.0)
    param_nom = equipo.get("param_proceso_nom", 0.0)
    horas_ano = equipo["horas_anuales"]
    costo_repo = equipo["costo_reposicion"]
    eficiencia_clase = equipo["eficiencia_clase"]

    hallazgos = []
    acciones_puntuales = []
    penalizaciones = 0.0
    danio_estructural_critico = False

    deseq_v = 0.0
    deseq_i = 0.0
    limite_deseq_v = 2.0
    carga_pct = 0.0

    # 1. EVALUACIÓN ESPECÍFICA POR TIPO DE ACTIVO
    if tipo == "Motor de Inducción Trifásico":
        i_prom = np.mean([med["i_l1"], med["i_l2"], med["i_l3"]])
        deseq_v = calcular_desequilibrio(med["v_l1"], med["v_l2"], med["v_l3"])
        deseq_i = calcular_desequilibrio(med["i_l1"], med["i_l2"], med["i_l3"])
        carga_pct = (i_prom / i_nom) * 100.0 if i_nom > 0 else 0
        pen_d, limite_deseq_v, h_d, a_d = evaluar_desequilibrio_red(tipo, deseq_v, deseq_i)
        penalizaciones += pen_d; hallazgos.extend(h_d); acciones_puntuales.extend(a_d)

    elif tipo == "Motor de Inducción Monofásico":
        i_prom = med["i_l1"]
        carga_pct = (i_prom / i_nom) * 100.0 if i_nom > 0 else 0
        limite_deseq_v = 0.0
        c_nom = med.get("capacitancia_nom", 0)
        c_med = med.get("capacitancia_medida", 0)
        if c_nom > 0:
            desv_cap = ((c_med - c_nom) / c_nom) * 100.0
            if abs(desv_cap) > 15.0:
                penalizaciones += 25
                hallazgos.append(f"CRÍTICO: Capacitancia ({c_med:.1f} µF) desviada {desv_cap:.1f}% respecto a placa ({c_nom:.1f} µF).")
                acciones_puntuales.append("Sustituir condensador de inmediato para evitar quemado de devanado auxiliar.")
            elif abs(desv_cap) > 7.0:
                penalizaciones += 10
                hallazgos.append(f"PRECAUCIÓN: Degradación incipiente en condensador ({desv_cap:.1f}%).")
                acciones_puntuales.append("Programar reemplazo preventivo de condensador.")

    elif tipo == "Transformador Seco Trifásico":
        i_prom = np.mean([med["i_l1"], med["i_l2"], med["i_l3"]])
        deseq_v = calcular_desequilibrio(med["v_l1"], med["v_l2"], med["v_l3"])
        deseq_i = calcular_desequilibrio(med["i_l1"], med["i_l2"], med["i_l3"])
        carga_pct = (i_prom / i_nom) * 100.0 if i_nom > 0 else 0
        pen_d, limite_deseq_v, h_d, a_d = evaluar_desequilibrio_red(tipo, deseq_v, deseq_i)
        penalizaciones += pen_d; hallazgos.extend(h_d); acciones_puntuales.extend(a_d)

        thd_i = med.get("thd_i", 0.0)
        if thd_i > 20.0:
            penalizaciones += 25
            hallazgos.append(f"CRÍTICO: Distorsión armónica THD_I = {thd_i:.1f}%. Pérdidas adicionales elevadas por Foucault.")
            acciones_puntuales.append("Instalar filtros de armónicos o aplicar derrateo (Factor K).")
        elif thd_i > 10.0:
            penalizaciones += 10
            hallazgos.append(f"PRECAUCIÓN: THD_I moderado ({thd_i:.1f}%).")
        i_neutro = med.get("i_neutro", 0.0)
        thd_v = med.get("thd_v", 0.0)
        ttr_desv = med.get("ttr_desv_pct", 0.0)

        if i_nom > 0 and i_neutro > i_nom * 0.5:
            penalizaciones += 25
            hallazgos.append(f"CRÍTICO NEUTRO: Corriente de neutro elevada ({i_neutro:.1f} A, >50% de fase) por armónicos triplen o fuerte desbalance monofásico.")
            acciones_puntuales.append("Verificar sección y temperatura del barraje de neutro e instalar filtros de secuencia cero.")
        elif i_nom > 0 and i_neutro > i_nom * 0.25:
            penalizaciones += 10
            hallazgos.append(f"PRECAUCIÓN NEUTRO: Corriente en neutro ({i_neutro:.1f} A) por encima del 25% nominal.")

        lim_v_oficial = 8.0 if v_nom <= 1000.0 else 5.0
        lim_v_alerta = 5.0 if v_nom <= 1000.0 else 4.0
        if thd_v > lim_v_oficial:
            penalizaciones += 22
            hallazgos.append(f"CRÍTICO CALIDAD TENSIÓN (IEEE 519-2022): THD_V = {thd_v:.1f}% (límite ≤ {lim_v_oficial:.1f}%). Alto riesgo de sobrecalentamiento en núcleo y devanados.")
            acciones_puntuales.append("Mitigar armónicos en origen (reactancias AC / Filtro Activo APF) y aplicar derrateo IEEE C57.110.")
        elif thd_v > lim_v_alerta:
            penalizaciones += 10
            hallazgos.append(f"ALERTA PREVENTIVA TENSIÓN (IEEE 519-2022): THD_V = {thd_v:.1f}% (cumple oficial ≤ {lim_v_oficial:.1f}%, pero supera banda preventiva ≤ {lim_v_alerta:.1f}% para equipos sensibles).")

        if ttr_desv > 0.5:
            penalizaciones += 35
            danio_estructural_critico = True
            hallazgos.append(f"CRÍTICO TTR (IEEE C57.12.91): Desviación de relación de transformación del {ttr_desv:.2f}% (>0.5%). Posible espira en cortocircuito o tap mal conectado.")
            acciones_puntuales.append("Desenergizar, verificar puenteo de taps en AT y realizar prueba de resistencia óhmica de devanados.")

    elif tipo == "Bomba Centrífuga":
        i_prom = med["i_l1"]
        carga_pct = (i_prom / i_nom) * 100.0 if i_nom > 0 else 0
        limite_deseq_v = 0.0
        presion_med = med.get("presion_medida", 0.0)
        caudal_med = med.get("caudal_medido", 0.0)
        if param_nom > 0 and presion_med > 0:
            caida_presion_pct = ((param_nom - presion_med) / param_nom) * 100.0
            if caida_presion_pct > 20.0:
                penalizaciones += 30
                danio_estructural_critico = True
                hallazgos.append(f"CRÍTICO HIDRÁULICO: Pérdida de presión del {caida_presion_pct:.1f}% ({presion_med:.2f} vs {param_nom:.2f} bar).")
                acciones_puntuales.append("Inspeccionar impulsor, anillos de desgaste y NPSH disponible.")
            elif caida_presion_pct > 10.0:
                penalizaciones += 15
                hallazgos.append(f"ALERTA HIDRÁULICA: Caída de presión del {caida_presion_pct:.1f}%.")
                acciones_puntuales.append("Verificar obstrucción en filtro de succión o aire atrapado.")
        if caudal_med > 0 and param_nom > 0 and presion_med > param_nom * 1.15:
            penalizaciones += 15
            hallazgos.append("Operación cerca de válvula cerrada (alta presión / bajo caudal): riesgo para sello mecánico.")

    elif tipo == "Compresor Industrial":
        i_prom = np.mean([med["i_l1"], med["i_l2"], med["i_l3"]])
        deseq_v = calcular_desequilibrio(med["v_l1"], med["v_l2"], med["v_l3"])
        deseq_i = calcular_desequilibrio(med["i_l1"], med["i_l2"], med["i_l3"])
        carga_pct = (i_prom / i_nom) * 100.0 if i_nom > 0 else 0
        presion_med = med.get("presion_medida", 0.0)
        pen_d, limite_deseq_v, h_d, a_d = evaluar_desequilibrio_red(tipo, deseq_v, deseq_i)
        penalizaciones += pen_d; hallazgos.extend(h_d); acciones_puntuales.extend(a_d)

        if param_nom > 0 and presion_med > 0:
            desv_p = ((param_nom - presion_med) / param_nom) * 100.0
            if desv_p > 15.0:
                penalizaciones += 25
                hallazgos.append(f"ALERTA NEUMÁTICA: Presión de descarga ({presion_med:.1f} bar) un {desv_p:.1f}% bajo consigna.")
                acciones_puntuales.append("Revisar filtro de aire, separador aire/aceite y válvula de admisión.")
        if med["temp_equipo"] > 105.0:
            penalizaciones += 35
            danio_estructural_critico = True
            hallazgos.append(f"CRÍTICO TÉRMICO EN COMPRESIÓN: Descarga a {med['temp_equipo']:.1f} °C (>105 °C).")
            acciones_puntuales.append("Limpiar post-enfriador, revisar válvula termostática y aceite.")

    elif tipo == "Variador de Frecuencia (VFD)":
        i_prom = np.mean([med["i_l1"], med["i_l2"], med["i_l3"]])
        deseq_v = calcular_desequilibrio(med["v_l1"], med["v_l2"], med["v_l3"])
        deseq_i = calcular_desequilibrio(med["i_l1"], med["i_l2"], med["i_l3"])
        carga_pct = (i_prom / i_nom) * 100.0 if i_nom > 0 else 0
        pen_d, limite_deseq_v, h_d, a_d = evaluar_desequilibrio_red(tipo, deseq_v, deseq_i)
        penalizaciones += pen_d; hallazgos.extend(h_d); acciones_puntuales.extend(a_d)

        v_bus = med.get("v_bus_dc", 0.0)
        rizado_dc = med.get("rizado_dc_pct", 0.0)
        thd_i = med.get("thd_i", 0.0)
        v_bus_teorico = v_nom * 1.4142

        if rizado_dc > 8.0:
            penalizaciones += 35
            danio_estructural_critico = True
            hallazgos.append(f"CRÍTICO BUS DC: Rizado del {rizado_dc:.1f}% (>8%). Envejecimiento severo de condensadores DC.")
            acciones_puntuales.append("Sustituir banco de condensadores del bus DC o reemplazar variador.")
        elif rizado_dc > 4.0:
            penalizaciones += 15
            hallazgos.append(f"PRECAUCIÓN BUS DC: Rizado elevado ({rizado_dc:.1f}%, límite ≤4.0%).")
            acciones_puntuales.append("Inspeccionar ventilación interna y medir ESR de condensadores.")
        if v_bus > 0 and v_bus_teorico > 0:
            desv_bus = abs(v_bus - v_bus_teorico) / v_bus_teorico * 100.0
            if desv_bus > 12.0:
                penalizaciones += 20
                hallazgos.append(f"Tensión de Bus DC ({v_bus:.0f} V) desviada respecto a nominal esperado (~{v_bus_teorico:.0f} V).")
        if thd_i > 35.0:
            penalizaciones += 12
            hallazgos.append(f"Distorsión armónica THD_I = {thd_i:.1f}%. Recomienda reactancia de línea AC.")

    # 2. ENSAYOS MEGGER (IEEE 43) Y TERMOGRAFÍA (NETA MTS)
    pen_mt, pi_calc, requiere_secado, h_mt, a_mt = evaluar_megger_y_termografia(tipo, v_nom, clase_aisl, med)
    penalizaciones += pen_mt
    hallazgos.extend(h_mt)
    acciones_puntuales.extend(a_mt)

    # 3. EVALUACIÓN TRANSVERSAL: SOBRECARGA, TÉRMICA (ARRHENIUS) Y VIBRACIONES
    sf = max(float(equipo.get("factor_servicio") or 1.0), 1.0)
    limite_sobrecarga_pct = sf * 100.0

    if carga_pct > limite_sobrecarga_pct:
        penalizaciones += 30
        hallazgos.append(f"SOBRECARGA SEVERA: Operando al {carga_pct:.1f}%, superando el Factor de Servicio de placa (SF={sf:.2f} → máx. {limite_sobrecarga_pct:.0f}%).")
        acciones_puntuales.append("Reducir carga de proceso inmediatamente para evitar disparo térmico o daño al devanado.")
    elif carga_pct > 100.0 and sf > 1.0:
        penalizaciones += 5
        hallazgos.append(f"Operando en zona de Factor de Servicio ({carga_pct:.1f}% ≤ {limite_sobrecarga_pct:.0f}% permitido por SF={sf:.2f}). Vigilar temperatura ambiente y tensión.")
    elif carga_pct > 100.0:
        penalizaciones += 15
        hallazgos.append(f"Sobrecarga ligera: Operando al {carga_pct:.1f}% de corriente nominal (SF=1.0).")

    offset_hotspot = 10.0 if "Transformador" in tipo else (5.0 if tipo in ["Variador de Frecuencia (VFD)", "Bomba Centrífuga", "Compresor Industrial"] else 15.0)
    t_hotspot = med["temp_equipo"] + offset_hotspot

    if t_hotspot > t_max_aisl + 15:
        penalizaciones += 40
        danio_estructural_critico = True
        hallazgos.append(f"CRÍTICO TÉRMICO: Temperatura interna estimada ({t_hotspot:.1f} °C) supera ampliamente el límite ({t_max_aisl} °C).")
        acciones_puntuales.append("Revisar ventilación forzada, filtros de gabinete o intercambiadores.")
    elif t_hotspot > t_max_aisl:
        penalizaciones += 20
        hallazgos.append(f"ALERTA TÉRMICA: Temperatura ({t_hotspot:.1f} °C) por encima del límite nominal ({t_max_aisl} °C).")
        acciones_puntuales.append("Limpiar disipadores/aletas y mejorar flujo de aire.")

    vib = med.get("vibracion_rms", 0.0)
    if tipo in ["Motor de Inducción Trifásico", "Motor de Inducción Monofásico", "Bomba Centrífuga", "Compresor Industrial"] and vib > 0:
        if vib > 7.1:
            penalizaciones += 35
            danio_estructural_critico = True
            hallazgos.append(f"CRÍTICO MECÁNICO: Vibración de {vib:.2f} mm/s RMS (Zona D ISO 20816).")
            acciones_puntuales.append("Parada urgente: inspeccionar rodamientos, desalineación o cavitación.")
        elif vib > 4.5:
            penalizaciones += 20
            hallazgos.append(f"ALERTA MECÁNICA: Vibración elevada de {vib:.2f} mm/s RMS (Zona C ISO 20816).")
            acciones_puntuales.append("Programar alineación láser, balanceo y cambio de rodamientos.")
        elif vib > 2.8:
            penalizaciones += 8
            hallazgos.append(f"PRECAUCIÓN MECÁNICA: Vibración de {vib:.2f} mm/s RMS.")

    # 4. DIAGNÓSTICO DE CAUSA RAÍZ CRUZADA
    causa_raiz = diagnosticar_causa_raiz(
        tipo, carga_pct, deseq_v, deseq_i, med["temp_equipo"], t_max_aisl,
        vib, med.get("presion_medida", 0.0), param_nom, med.get("rizado_dc_pct", 0.0), pi_calc
    )

    # 5. ÍNDICE DE SALUD Y DICTAMEN PONDERADO POR CRITICIDAD ABC
    health_index = max(0.0, min(100.0, 100.0 - penalizaciones))

    vida_restante_anios, factor_envejecimiento, t_nom_operacion = calcular_vida_remanente_realista(
        tipo=tipo,
        t_hotspot=t_hotspot,
        t_max_aisl=t_max_aisl,
        horas_ano=horas_ano,
        health_index=health_index
    )

    if health_index >= 80:
        estado = "ÓPTIMO / NORMAL"
    elif health_index >= 55:
        estado = "PRECAUCIÓN (MANTENIMIENTO PREVENTIVO)"
    elif health_index >= 30:
        estado = "RIESGO ALTO (INTERVENCIÓN REQUERIDA)"
    else:
        estado = "CRÍTICO (PARADA / REEMPLAZO)"

    costo_reparacion_est = costo_repo * 0.45
    es_baja_eficiencia = eficiencia_clase in ["IE1 (Estándar)", "IE2 (Alta)", "Antiguo / Sin clase"]
    uso_intensivo = horas_ano >= 4000 and carga_pct >= 65.0
    es_critico_a = criticidad.startswith("A")

    if requiere_secado:
        accion_principal = "MANTENIMIENTO DIELÉCTRICO (LIMPIEZA, SECADO Y BARNIZADO)"
        justificacion_decision = (
            f"Los ensayos de resistencia de aislamiento / índice de polarización (PI = {pi_calc:.2f}) indican humedad o contaminación severa. "
            f"No energizar hasta ejecutar protocolo de limpieza dieléctrica y secado en horno."
        )
    elif health_index >= 80:
        accion_principal = "MANTENER EN OPERACIÓN NORMAL"
        justificacion_decision = (
            "El equipo opera dentro de los límites eléctricos, térmicos, mecánicos y dieléctricos establecidos. "
            "Continuar con el plan preventivo rutinario."
        )
    elif health_index >= 55 and not danio_estructural_critico:
        prefijo_urg = "URGENTE (ACTIVO CRITICIDAD A): " if es_critico_a else ""
        accion_principal = f"{prefijo_urg}REPARACIÓN MENOR / MANTENIMIENTO EN SITIO"
        justificacion_decision = (
            f"Causa raíz probable: {causa_raiz} Las desviaciones son corregibles mediante mantenimiento puntual en campo "
            f"sin requerir sustitución completa del activo."
        )
    else:
        if tipo == "Variador de Frecuencia (VFD)" and (danio_estructural_critico or p_nom <= 22):
            accion_principal = "SUSTITUCIÓN DEL VARIADOR (VFD)"
            justificacion_decision = (
                f"Daño crítico en etapa de potencia/Bus DC o porte baja/media potencia ({p_nom} {equipo['unidad_potencia']}). "
                f"La reparación electrónica supera el 60% del costo nuevo (${costo_repo:,.0f}). Se recomienda reemplazo directo."
            )
        elif danio_estructural_critico and (es_baja_eficiencia or uso_intensivo or p_nom <= 30):
            accion_principal = "SUSTITUCIÓN POR EQUIPO NUEVO (ALTA EFICIENCIA)"
            justificacion_decision = (
                f"Degradación severa ({causa_raiz}). Dado su régimen ({horas_ano:.0f} h/año al {carga_pct:.0f}% de carga), "
                f"criticidad ({criticidad}) y clase {eficiencia_clase}, sustituir por equipo de alta eficiencia ofrece mejor ROI "
                f"frente a invertir ~${costo_reparacion_est:,.0f} en reparación mayor."
            )
        elif p_nom > 30 and not danio_estructural_critico:
            accion_principal = "OVERHAUL / REPARACIÓN MAYOR EN TALLER"
            justificacion_decision = (
                f"Por el porte del activo ({p_nom} {equipo['unidad_potencia']}) y costo de reposición (${costo_repo:,.0f}), "
                f"resulta rentable una reconstrucción mayor en taller certificado (costo estimado ~${costo_reparacion_est:,.0f})."
            )
        else:
            accion_principal = "SUSTITUCIÓN PROGRAMADA DEL ACTIVO"
            justificacion_decision = (
                f"El índice de salud ({health_index:.0f}%) y vida útil remanente ({vida_restante_anios:.1f} años) "
                f"representan alto riesgo operacional para un activo de nivel '{criticidad}'. Planificar reemplazo."
            )

    if not hallazgos:
        hallazgos.append("Todos los parámetros medidos se encuentran dentro de los rangos nominales y normativos.")
    if not acciones_puntuales:
        acciones_puntuales.append("Mantener inspecciones periódicas según cronograma establecido.")

    return {
        "health_index": round(health_index, 1),
        "estado": estado,
        "causa_raiz": causa_raiz,
        "carga_pct": round(carga_pct, 1),
        "deseq_v": round(deseq_v, 2),
        "limite_deseq_v": limite_deseq_v,
        "deseq_i": round(deseq_i, 2),
        "t_hotspot": round(t_hotspot, 1),
        "t_max_aisl": t_max_aisl,
        "pi_calc": round(pi_calc, 2),
        "factor_envejecimiento": round(factor_envejecimiento, 2),
        "vida_restante_anios": round(vida_restante_anios, 1),
        "accion_recomendada": accion_principal,
        "justificacion_decision": justificacion_decision,
        "hallazgos": hallazgos,
        "acciones_puntuales": acciones_puntuales,
        "detalles_json": json.dumps({
            "carga_pct": round(carga_pct, 1),
            "deseq_v": round(deseq_v, 2),
            "limite_deseq_v": limite_deseq_v,
            "deseq_i": round(deseq_i, 2),
            "t_hotspot": round(t_hotspot, 1),
            "pi_calc": round(pi_calc, 2),
            "causa_raiz": causa_raiz,
            "factor_envejecimiento": round(factor_envejecimiento, 2),
            "hallazgos": hallazgos,
            "acciones_puntuales": acciones_puntuales,
            "justificacion": justificacion_decision
        }, ensure_ascii=False)
    }

def procesar_perfil_analizador(equipo: dict, df_raw: pd.DataFrame) -> dict:
    """Procesa un registro temporal importado desde un analizador de redes (CSV/Excel)."""
    cols = {c.lower().strip(): c for c in df_raw.columns}
    
    def _col_o_def(posibles, default_val):
        for p in posibles:
            if p in cols:
                return pd.to_numeric(df_raw[cols[p]], errors="coerce").dropna()
        return pd.Series([default_val])

    v_nom = float(equipo["tension_nom"])
    i_nom = float(equipo["corriente_nom"])

    s_vl1 = _col_o_def(["v_l1", "vl1", "v1", "u12", "tension_l1"], v_nom)
    s_vl2 = _col_o_def(["v_l2", "vl2", "v2", "u23", "tension_l2"], v_nom)
    s_vl3 = _col_o_def(["v_l3", "vl3", "v3", "u31", "tension_l3"], v_nom)

    s_il1 = _col_o_def(["i_l1", "il1", "i1", "corriente_l1"], i_nom * 0.8)
    s_il2 = _col_o_def(["i_l2", "il2", "i2", "corriente_l2"], i_nom * 0.8)
    s_il3 = _col_o_def(["i_l3", "il3", "i3", "corriente_l3"], i_nom * 0.8)

    s_fp = _col_o_def(["fp", "pf", "cos_phi", "factor_potencia"], 0.88)
    s_thd = _col_o_def(["thd_i", "thdi", "thd", "armonicos"], 4.0)
    s_temp = _col_o_def(["temp_equipo", "temperatura", "temp"], 65.0)
    s_vib = _col_o_def(["vibracion_rms", "vibracion", "vib"], 1.8)

    # Condiciones severas (percentil 95) para diagnosticar el régimen real de estrés
    med_resumen = {
        "v_l1": float(np.percentile(s_vl1, 95)),
        "v_l2": float(np.percentile(s_vl2, 5)),  # Peor desequilibrio registrado
        "v_l3": float(np.mean(s_vl3)),
        "i_l1": float(np.percentile(s_il1, 95)),
        "i_l2": float(np.percentile(s_il2, 95)),
        "i_l3": float(np.percentile(s_il3, 95)),
        "fp": float(np.mean(s_fp)),
        "temp_amb": 28.0,
        "temp_equipo": float(np.percentile(s_temp, 95)),
        "vibracion_rms": float(np.percentile(s_vib, 95)),
        "thd_i": float(np.percentile(s_thd, 95)),
    }

    res_diag = evaluar_equipo(equipo, med_resumen)
    res_diag["muestras_analizadas"] = len(df_raw)
    res_diag["i_max_pico"] = round(float(max(s_il1.max(), s_il2.max(), s_il3.max())), 2)
    res_diag["i_promedio"] = round(float(np.mean([s_il1.mean(), s_il2.mean(), s_il3.mean()])), 2)
    res_diag["med_resumen"] = med_resumen
    return res_diag