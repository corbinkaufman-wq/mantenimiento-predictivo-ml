"""Convierte los resultados guardados del proyecto en datos para el visor de presentación.

No entrena ni modifica nada: solo lee datos/, resultados_ml/ y evaluacion_ml/
y escribe presentacion/datos_presentacion.js (lo carga el archivo HTML).
Uso, desde la carpeta actual/:  .venv/bin/python presentacion/exportar_presentacion.py
"""
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / 'datos_presentacion.js'
PUNTOS = 420  # muestras por caso en el visor (submuestreo uniforme múltiplo de 6 h)


def jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding='utf-8').splitlines() if l.strip()]


def jload(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


cfg = jload(ROOT / 'datos/configuracion.json')
modos = jload(ROOT / 'datos/catalogo_modos.json')
repuestos = jload(ROOT / 'datos/catalogo_repuestos.json')
sensores = jload(ROOT / 'datos/diccionario_sensores.json')
plan = jload(ROOT / 'resultados_ml/plan_previo.json')
politica = jload(ROOT / 'resultados_ml/seleccion_validacion.json')['politica_congelada']
resumen = jload(ROOT / 'evaluacion_ml/resumen.json')
metricas = jload(ROOT / 'resultados_ml/metricas_prueba.json')
episodios_ml = jload(ROOT / 'resultados_ml/episodios_prueba.json')
eventos = {e['episodio']: e for e in jl(ROOT / 'datos/eventos.jsonl')}
revisiones = jl(ROOT / 'resultados_ml/revisiones_supervisor.jsonl')
alertas = jl(ROOT / 'resultados_ml/alertas_prueba.jsonl')
interv = {p: jl(ROOT / f'evaluacion_ml/{p}_intervenciones.jsonl') for p in ('AS_IS', 'TO_BE')}
movs = {p: jl(ROOT / f'evaluacion_ml/{p}_movimientos.jsonl') for p in ('AS_IS', 'TO_BE')}
pred = np.load(ROOT / 'resultados_ml/predicciones_prueba.npz')
pares = plan['pares']
inicio_prueba = cfg['cortes_h'][1]

_raw = {}


def raw(rep):
    if rep not in _raw:
        with np.load(ROOT / f'datos/brutos/replica_{rep:02d}.npz') as f:
            x = {k: f[k] for k in f.files}
        with np.load(ROOT / f'datos/brutos/etiquetas_{rep:02d}.npz') as f:
            y = {k: f[k] for k in f.files}
        _raw[rep] = (x, y)
    return _raw[rep]


def r4(a):
    out = []
    for v in np.asarray(a, dtype=float):
        if not np.isfinite(v):
            out.append(None)
        else:
            out.append(float(f'{v:.4g}'))
    return out


def trabajo(p, rep, it):
    """Trabajo de mantenimiento en formato del visor, con pedido/llegada desde movimientos."""
    ped = next((m for m in movs[p] if m['replica'] == rep and m['tipo'] == 'PEDIDO' and m.get('trabajo') == it['trabajo']), None)
    ale = next((m for m in movs[p] if m['replica'] == rep and m['tipo'] == 'ALERTA' and m.get('trabajo') == it['trabajo']), None)
    ev = eventos.get(it['episodio'], {})
    rev = None
    if ale:
        # El movimiento ALERTA se registra al cerrar la revisión; la alerta del modelo es r['hora'].
        rev = next((r for r in revisiones if r['replica'] == rep and r['revision_supervisor_h'] == ale['hora']
                    and r['equipo'] == it['equipo']), None)
        assert rev is not None, it['trabajo']
    return dict(
        trabajo=it['trabajo'], episodio=it['episodio'], equipo=it['equipo'], modo=it['modo'], grupo=it['grupo'],
        material=it['material'], inicio_episodio_h=ev.get('inicio_h'), limite_h=it['limite_h'],
        alerta_h=rev['hora'] if rev else None,
        revision_h=rev['revision_supervisor_h'] if rev else None,
        decision=rev['decision'] if rev else None, criterio=rev['criterio'] if rev else None,
        solicitud_h=it['solicitud_h'],
        pedido_h=ped['pedido_h'] if ped else None, llegada_h=ped['llegada_h'] if ped else None,
        lead_h=ped['lead_time_h'] if ped else None,
        recepcion_h=it['recepcion_asignacion_h'], inicio_mant_h=it['inicio_mantenimiento_h'], fin_h=it['fin_h'],
        reinicio_h=ev.get('reinicio_h', 0), parada_inicio_h=it['parada_inicio_h'], parada_fin_h=it['parada_fin_h'],
        espera_material_h=it['espera_por_material_h'], prep_en_parada_h=it['preparacion_dentro_parada_h'],
        material_antes_limite=it['material_antes_limite'],
        dificil=ev.get('deteccion_dificil'), senal_visible_h=ev.get('senal_visible_desde_h'),
        paran_planta=it['grupo'] in cfg['grupos_paran_planta'])


# ---------------------------------------------------------------------------
# To-Be tras la reparación: los datos brutos reutilizan la trayectoria sin reparar
# (contrafactual). Para mostrar el equipo reparado se resta, con el mismo ruido, la
# contribución del modo de falla intervenido desde fin_h hasta su límite, siguiendo
# las mismas ecuaciones de motor_senales.simular. Luego se vuelve a ejecutar el
# modelo A guardado sobre la señal corregida (inferencia real, no inventada).
# ---------------------------------------------------------------------------
import sys
sys.path.insert(0, str(ROOT))
import joblib
from motor_senales import crear_features

modelo = joblib.load(ROOT / 'resultados_ml/modelo_A.joblib')
modeloB = joblib.load(ROOT / 'resultados_ml/modelo_B.joblib')
predB = np.load(ROOT / 'resultados_ml/predicciones_B_prueba.npz')
umbralB = float(modeloB['politica']['umbral'])
metB = jload(ROOT / 'resultados_ml/metricas_B_prueba.json')
epB = jload(ROOT / 'resultados_ml/episodios_B_prueba.json')
EQB = list(modeloB['columnas_equipo'])


def puntaje_B(x):
    """Puntaje del detector B guardado (Isolation Forest) y equipo atribuido, para todas las filas."""
    X, nombres = crear_features(x, 'B', coef, cfg['ventanas_h'])
    assert nombres == modeloB['features']
    z = (X - modeloB['media']) / modeloB['desv']
    sc = -modeloB['modelo'].score_samples(z)
    m = np.column_stack([np.abs(z[:, modeloB['columnas_equipo'][e]]).mean(axis=1) for e in EQB])
    return sc, np.array(EQB, dtype=object)[m.argmax(axis=1)]
coef = jload(ROOT / 'datos/ajuste_ambiental_train.json')
_tobe = {}


def corregir_to_be(rep):
    """Devuelve (x_corregido, sensores_cambiados, predicciones{hora:(p_estado,p_diag,t)})."""
    if rep in _tobe:
        return _tobe[rep]
    x0, y = raw(rep)
    x = {k: v.astype(np.float64).copy() for k, v in x0.items()}
    n = len(x['T_amb_C'])
    t = np.arange(n) * 6.0
    carga = x['factor_carga']
    filas = np.zeros(n, bool)
    filasB = np.zeros(n, bool)
    for it in interv['TO_BE']:
        if it['replica'] != rep or it['grupo'] != 'B' or it['episodio'] is None or it['fin_h'] >= it['limite_h']:
            continue
        ev = eventos[it['episodio']]
        a, b = it['fin_h'] // 6 + 1, it['limite_h'] // 6
        sev = np.zeros(n)
        sev[a:b] = y['B_severidad'][a:b]
        m = next(mm for mm in modos if mm['equipo'] == ev['equipo'] and mm['id'] == ev['modo'])
        for nombre, delta in m['efectos'].items():
            x[nombre] -= delta * sev
        if 'AI1405' in ev['equipo']:
            gc = [k for k in x if k.startswith('AI1405_') and k.endswith('_mol_pct')]
            tot = sum(x[k] for k in gc)
            for k in gc:
                x[k] = 100 * x[k] / tot
        filasB[a:min(n, b + 432 // 6 + 1)] = True
    for it in interv['TO_BE']:
        if it['replica'] != rep or it['grupo'] != 'A' or it['fin_h'] >= it['limite_h']:
            continue
        ev = eventos[it['episodio']]
        a, b = it['fin_h'] // 6 + 1, it['limite_h'] // 6
        sl = slice(a, b)
        sev = np.zeros(n)
        sev[sl] = y['A_severidad'][sl]          # solo un episodio A activo a la vez
        m = next(mm for mm in modos if mm['equipo'] == ev['equipo'] and mm['id'] == ev['modo'])
        kt_p0, km_p0 = x['KT1410_potencia_MW'].copy(), x['KM1410_potencia_MW'].copy()
        for nombre, delta in m['efectos'].items():
            if nombre == 'E1405_dP_tubos_bar':
                x[nombre] -= delta * sev * carga ** 2
            else:
                x[nombre] -= delta * sev
        mid = m['id']
        if mid == 'FOULING_COMPRESOR_AXIAL':
            x['KT1410_potencia_MW'] += 4.8 * sev
            x['KM1410_potencia_MW'] -= 4.2 * sev
        if mid == 'DEGRADACION_RODAMIENTO_MOTOR':
            x['KM1410_potencia_MW'] -= .8 * sev
        if mid in ('FOULING_COMPRESOR_AXIAL', 'COQUIZACION_BOQUILLA_COMBUSTOR'):
            f = sev if mid == 'FOULING_COMPRESOR_AXIAL' else 0
            c = sev if mid == 'COQUIZACION_BOQUILLA_COMBUSTOR' else 0
            # combustible = base + 18400*(P/80.5*(1+.045f+.015c) - 1)
            x['KT1410_combustible_kgh'] += 18400 / 80.5 * (x['KT1410_potencia_MW'] - kt_p0 * (1 + .045 * f + .015 * c))
        if mid == 'ENSUCIAMIENTO_ALETAS_FINFAN':
            for nombre, alpha in [('E1410_T_salida_MR_C', 4.6), ('E1411_T_salida_MR_C', 4.8), ('E1420_T_salida_MR_C', 5.1)]:
                x[nombre] -= alpha * sev
            x['K1420_T_descarga_C'] -= 4.6 * sev
            x['K1430_T_descarga_C'] -= 4.8 * sev
        if mid == 'CONGELAMIENTO_TRAZAS_CO2_MCHE':
            x['MR_flujo_kgh'] /= (1 + .025 * sev)
            x['GNL_P_salida_Bara'] = x['GN_P_entrada_Bara'] - x['E1405_dP_tubos_bar']
        if mid in ('CONGELAMIENTO_TRAZAS_CO2_MCHE',) or 'E1405_T_salida_GNL_C' in m['efectos']:
            T = x['E1405_T_salida_GNL_C']
            mc = sev if mid == 'CONGELAMIENTO_TRAZAS_CO2_MCHE' else 0
            nueva = np.abs(np.diff(T, prepend=T[0])) / 6 + .25
            x['E1405_tasa_termica_Ch'] = np.where(sev > 0, nueva + 0, x['E1405_tasa_termica_Ch'] - 1.8 * mc)
        if mid == 'STICTION_VALVULA_CRIOGENICA':
            x['FV1405_apertura_pct'] -= 3.2 * np.sin(.7 * t) * sev
        if 'E1424_T_salida_MR_C' in m['efectos']:
            x['V1403_fraccion_vapor'] -= .002 * m['efectos']['E1424_T_salida_MR_C'] * sev
        if mid in ('DESBALANCEO_ROTOR_COMPRESOR', 'DESGASTE_COJINETE_EMPUJE', 'CONGELAMIENTO_TRAZAS_CO2_MCHE') or \
                mid in ('FOULING_COMPRESOR_AXIAL', 'DEGRADACION_RODAMIENTO_MOTOR', 'ENSUCIAMIENTO_ALETAS_FINFAN'):
            pen_old = x['EnPI_kWh_tGNL'] / ((kt_p0 + km_p0 + 1.8 / (x['FinFan_factor_UA'] + (m['efectos'].get('FinFan_factor_UA', 0) * sev)))
                                            * 1000 / (x0['GN_flujo_kgh'] / 1000))
            pen = pen_old - (.02 * sev if mid in ('DESBALANCEO_ROTOR_COMPRESOR', 'DESGASTE_COJINETE_EMPUJE', 'CONGELAMIENTO_TRAZAS_CO2_MCHE') else 0)
            x['EnPI_kWh_tGNL'] = (x['KT1410_potencia_MW'] + x['KM1410_potencia_MW'] + 1.8 / x['FinFan_factor_UA']) * 1000 / (x['GN_flujo_kgh'] / 1000) * pen
        filas[a:min(n, b + 432 // 6 + 1)] = True
    cambiados = [k for k in x if not np.allclose(x[k], x0[k], atol=0, rtol=1e-7)]
    preds = {}
    if filas.any():
        X, nombres = crear_features(x, 'A', coef, cfg['ventanas_h'])
        assert nombres == modelo['features']
        ii = np.where(filas)[0]
        pe = modelo['estado'].predict_proba(X[ii])
        pdg = modelo['diagnostico'].predict_proba(X[ii])
        te = modelo['tiempo'].predict(X[ii])
        for k, i in enumerate(ii):
            preds[int(i * 6)] = (pe[k], pdg[k], float(te[k]))
    predsB = {}
    if filasB.any():
        sc, eq = puntaje_B(x)
        for i in np.where(filasB)[0]:
            predsB[int(i * 6)] = (float(sc[i]), eq[i])
    _tobe[rep] = (x, cambiados, preds, predsB)
    print(f'  réplica {rep}: To-Be corregido en {len(cambiados)} variables, {len(preds)} predicciones A y {len(predsB)} B nuevas', flush=True)
    return _tobe[rep]


def caso(cid, tipo, titulo, rep, h0, h1, foco, nota, episodio=None, calibracion=None):
    x, y = raw(rep)
    h0 = max(int(h0) // 6 * 6, inicio_prueba + 432)
    h1 = min(int(h1) // 6 * 6, cfg['horas'] - 6)
    paso = max(6, int(np.ceil((h1 - h0) / PUNTOS / 6)) * 6)
    horas = np.arange(h0, h1 + 1, paso)
    if calibracion:  # en el caso de calibración se conserva la resolución de 6 h alrededor del sesgo
        extra = np.arange(calibracion['aviso_h'] - 48, calibracion['correccion_operario_h'] + 49, 6)
        horas = np.unique(np.r_[horas, extra])
    if episodio:  # lecturas cada 6 h alrededor de los hitos del episodio, para poder hacer zoom
        hitos = []
        for p in ('AS_IS', 'TO_BE'):
            it = next(i for i in interv[p] if i['episodio'] == episodio)
            hitos += [it['solicitud_h'], it['recepcion_asignacion_h'], it['inicio_mantenimiento_h'], it['fin_h'],
                      it['parada_inicio_h'], it['limite_h']]
        hitos += [r['hora'] for r in revisiones if r['replica'] == rep and
                  any(i['episodio'] == episodio and i['solicitud_h'] == r['revision_supervisor_h'] for i in interv['TO_BE'])]
        extra = np.concatenate([np.arange((hh - 240) // 6 * 6, hh + 241, 6) for hh in hitos])
        horas = np.unique(np.r_[horas, extra[(extra >= h0) & (extra <= h1)]])
    idx = horas // 6
    sel = (pred['replica'] == rep)
    ph = pred['hora'][sel]
    pos = np.searchsorted(ph, horas)
    pos = np.clip(pos, 0, len(ph) - 1)
    ok = ph[pos] == horas
    pe = pred['prob_estado'][sel][pos]
    pdg = pred['prob_diagnostico'][sel][pos]
    te = pred['tiempo_estimado_h'][sel][pos]
    top = pdg.argmax(axis=1)
    ml = dict(
        normal=[r4([v])[0] if o else None for v, o in zip(pe[:, 0], ok)],
        incipiente=[r4([v])[0] if o else None for v, o in zip(pe[:, 1], ok)],
        avanzado=[r4([v])[0] if o else None for v, o in zip(pe[:, 2], ok)],
        diag=[int(t) if o else None for t, o in zip(top, ok)],
        diag_p=[r4([v])[0] if o else None for v, o in zip(pdg.max(axis=1), ok)],
        tiempo_h=[r4([v])[0] if o else None for v, o in zip(te, ok)],
    )
    selb = predB['replica'] == rep
    pbh = predB['hora'][selb]
    posb = np.clip(np.searchsorted(pbh, horas), 0, len(pbh) - 1)
    okb = pbh[posb] == horas
    mlB = dict(indice=[r4([v / umbralB])[0] if o else None for v, o in zip(predB['puntaje'][selb][posb], okb)],
               equipo=[str(e) if o else None for e, o in zip(predB['equipo_atribuido'][selb][posb], okb)])
    xc, cambiados, preds, predsB = corregir_to_be(rep)
    tobe_mlB = None
    if any(int(hh) in predsB for hh in horas):
        g = [predsB.get(int(hh)) for hh in horas]
        tobe_mlB = dict(indice=[r4([q[0] / umbralB])[0] if q else None for q in g],
                        equipo=[str(q[1]) if q else None for q in g])
    tobe_sens = {}
    for k in cambiados:
        v = np.where(np.abs(xc[k][idx] - x[k][idx]) > 0, xc[k][idx], np.nan)
        if np.isfinite(v).any():
            tobe_sens[k] = r4(v)
    tobe_ml = None
    if any(int(hh) in preds for hh in horas):
        g = [preds.get(int(hh)) for hh in horas]
        tobe_ml = dict(
            normal=[r4([q[0][0]])[0] if q else None for q in g],
            incipiente=[r4([q[0][1]])[0] if q else None for q in g],
            avanzado=[r4([q[0][2]])[0] if q else None for q in g],
            diag=[int(np.argmax(q[1])) if q else None for q in g],
            diag_p=[r4([np.max(q[1])])[0] if q else None for q in g],
            tiempo_h=[r4([q[2]])[0] if q else None for q in g])
    trabajos = {}
    for p in ('AS_IS', 'TO_BE'):
        ts = []
        for it in interv[p]:
            if it['replica'] != rep:
                continue
            ev = eventos.get(it['episodio'], {})
            a = min(ev.get('inicio_h', it['solicitud_h']), it['solicitud_h'])
            if it['fin_h'] >= h0 and a <= h1:
                ts.append(trabajo(p, rep, it))
        trabajos[p] = ts
    return dict(
        id=cid, tipo=tipo, titulo=titulo, replica=rep, foco=foco, nota=nota, episodio=episodio,
        horas=horas.tolist(), sensores={k: r4(x[k][idx]) for k in sensores},
        severidad_A=r4(y['A_severidad'][idx]), severidad_B=r4(y['B_severidad'][idx]),
        ml=ml, tobe_sensores=tobe_sens, tobe_ml=tobe_ml, mlB=mlB, tobe_mlB=tobe_mlB,
        trabajos=trabajos, calibracion=calibracion,
        inspecciones=[i for i in jload(ROOT / f'datos/inspecciones/replica_{rep:02d}.json')
                      if i['particion'] == 'prueba' and h0 <= i['aviso_h'] <= h1],
    )


casos = []
# 1) Todos los episodios A de prueba (los 14 con repuesto y los 10 sin repuesto)
prueba_A = [e for e in eventos.values() if e['grupo'] == 'A' and e['particion'] == 'prueba']
prueba_A.sort(key=lambda e: (e['material'] is None, e['replica'], e['inicio_h']))
for e in prueba_A:
    tb = next(i for i in interv['TO_BE'] if i['episodio'] == e['episodio'])
    ai = next(i for i in interv['AS_IS'] if i['episodio'] == e['episodio'])
    if e['material']:
        tipo = 'oportuno' if tb['material_antes_limite'] else 'tardio'
    else:
        tipo = 'sin_repuesto'
    margen = max(240, int(0.08 * e['duracion_h']))
    h0 = e['inicio_h'] - margen
    h1 = max(ai['fin_h'], tb['fin_h']) + max(120, int(0.03 * e['duracion_h']))
    nom = {'oportuno': 'Detección oportuna', 'tardio': 'Detección tardía', 'sin_repuesto': 'Sin repuesto'}[tipo]
    casos.append(caso(e['episodio'], tipo, f"{nom} · {e['equipo']} · {e['modo'].replace('_', ' ').lower()}",
                      e['replica'], h0, h1, e['equipo'],
                      'Episodio real del bloque de prueba; alertas y probabilidades son salidas guardadas del modelo A.',
                      episodio=e['episodio']))

# 1b) Todos los episodios B de prueba (detector de deriva B; el equipo B no detiene la planta)
prueba_B = sorted([e for e in eventos.values() if e['grupo'] == 'B' and e['particion'] == 'prueba'],
                  key=lambda e: (e['replica'], e['inicio_h']))
for e in prueba_B:
    tb = next(i for i in interv['TO_BE'] if i['episodio'] == e['episodio'])
    ai = next(i for i in interv['AS_IS'] if i['episodio'] == e['episodio'])
    margen = max(240, int(0.08 * e['duracion_h']))
    casos.append(caso(e['episodio'], 'grupo_B', f"Grupo B · {e['equipo']} · {e['modo'].replace('_', ' ').lower()}",
                      e['replica'], e['inicio_h'] - margen, max(ai['fin_h'], tb['fin_h']) + max(120, int(0.03 * e['duracion_h'])),
                      e['equipo'],
                      'Equipo no crítico: el detector de deriva B avisa; si falla, solo ese equipo queda fuera de servicio, la planta sigue.',
                      episodio=e['episodio']))

# 2) Calibración: sesgo en el sensor de vibración de KM-1410 (réplica 2, bloque de prueba)
ins = next(i for i in jload(ROOT / 'datos/inspecciones/replica_02.json')
           if i['particion'] == 'prueba' and i['dictamen'] == 'RECALIBRAR')
casos.append(caso('CAL_R02', 'calibracion', 'Descalibración · sensor de vibración KM-1410', 2,
                  ins['aviso_h'] - 480, ins['correccion_operario_h'] + 360, 'KM-1410',
                  'Sesgo instrumental de 24 h. Control programado de calidad de medición, separado del ML.',
                  calibracion=ins))

# 3) Operación normal: tramo sin episodio A activo en la réplica 3
x3, y3 = raw(3)
h = np.arange(len(y3['A_estado'])) * 6
libre = (h > inicio_prueba + 1200) & (y3['A_estado'] == 0) & (y3['A_modo_real_indice'] < 0) & (y3['B_modo_real_indice'] < 0)
ini = None
run = 0
for i, v in enumerate(libre):
    run = run + 1 if v else 0
    if run * 6 >= 1500:
        ini = (i - run + 1) * 6
        break
casos.append(caso('NORMAL_R03', 'normal', 'Operación normal · fluctuaciones sin falla', 3, ini, ini + 1440, 'KM-1410',
                  'Tramo sin episodio activo: el ruido de sensores no debe disparar alertas.'))

# Resumen global (desde los archivos guardados, no calculado por el visor)
con_pieza = [i for i in interv['TO_BE'] if i['grupo'] == 'A' and i['material'] and eventos[i['episodio']]['particion'] == 'prueba']
a_tiempo = sum(1 for i in con_pieza if i['material_antes_limite'])
global_ = dict(
    a_tiempo=a_tiempo, con_pieza=len(con_pieza),
    detectados=episodios_ml['detectados'], episodios=episodios_ml['episodios'],
    falsas=episodios_ml['alertas_sin_coincidencia'], macro_f1=metricas['macro_f1_estado'],
    mae_tiempo_h=metricas['regresion']['mae_h'],
    parada_as_is=resumen['politicas']['AS_IS']['parada_planta_prueba_h'],
    parada_to_be=resumen['politicas']['TO_BE']['parada_planta_prueba_h'],
    horas_ahorradas=resumen['horas_ahorradas'], reduccion_pct=resumen['reduccion_pct'],
    espera_cohorte=dict(AS_IS=resumen['politicas']['AS_IS']['espera_material_cohorte_h'],
                        TO_BE=resumen['politicas']['TO_BE']['espera_material_cohorte_h']),
    prep_cohorte=dict(AS_IS=resumen['politicas']['AS_IS']['preparacion_dentro_parada_cohorte_h'],
                      TO_BE=resumen['politicas']['TO_BE']['preparacion_dentro_parada_cohorte_h']),
    anticipacion_mediana_h=episodios_ml['anticipacion_mediana_h'],
    B=dict(cuantil=modeloB['politica']['cuantil'], persistencia=modeloB['politica']['persistencia'],
           detectados=epB['detectados'], episodios=epB['episodios'], falsas=epB['alertas_sin_coincidencia'],
           anticipacion_mediana_h=epB['anticipacion_mediana_h'], pr_auc=metB['pr_auc_anomalia'],
           recall_incipiente=metB['recall_incipiente'], falsa_en_sano=metB['tasa_falsa_en_sano'],
           atribucion=metB['acierto_atribucion_equipo'],
           fuera_as_is=resumen['conjunto_B']['horas_equipo_fuera_AS_IS'], fuera_to_be=resumen['conjunto_B']['horas_equipo_fuera_TO_BE'],
           reduccion_pct=resumen['conjunto_B']['reduccion_pct'],
           a_tiempo=resumen['politicas']['TO_BE']['B']['materiales_B_antes_limite'],
           con_pieza=resumen['politicas']['TO_BE']['B']['episodios_B_con_pieza'],
           espera=dict(AS_IS=resumen['politicas']['AS_IS']['B']['espera_material_B_cohorte_h'],
                       TO_BE=resumen['politicas']['TO_BE']['B']['espera_material_B_cohorte_h'])),
)

datos = dict(
    generado_desde='Proceso ML/actual (resultados guardados)', inicio=cfg['inicio'],
    politica=politica, pares=pares, modos=modos, repuestos=repuestos, sensores=sensores,
    global_=global_, casos=casos,
)
OUT.write_text('window.DATOS=' + json.dumps(datos, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + ';\n',
               encoding='utf-8')
print(f'{len(casos)} casos -> {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)')
print({t: sum(1 for c in casos if c['tipo'] == t) for t in ('oportuno', 'tardio', 'sin_repuesto', 'grupo_B', 'calibracion', 'normal')})
print('a tiempo', a_tiempo, '/', len(con_pieza))
