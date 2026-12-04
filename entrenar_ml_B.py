"""Detector de deriva ligero para el Conjunto B (no críticos), según PROCESO_ML_referencia.pdf §6.4:
Isolation Forest entrenado exclusivamente con estado_operacional == 0. Selección en validación;
modelo y política congelados ANTES de abrir prueba. No modifica nada del modelo A.

Atribución: el Isolation Forest no diagnostica. La alerta se asigna al equipo B cuyo grupo de
sensores tiene la mayor desviación media |z| respecto al estado normal de entrenamiento; cada
equipo B tiene un único modo en el catálogo, por lo que equipo -> modo es directo.
"""
import json,hashlib,time
from datetime import datetime,timezone
import numpy as np
import joblib,sklearn
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score,f1_score,recall_score,precision_score
from cargar_datos import cargar
from especificacion import ROOT,MODOS
from entrenar_ml import evaluar_episodios

OUT=ROOT/'resultados_ml'
def save(name,x):(OUT/name).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def jsonl(name,rows):(OUT/name).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')

EQUIPOS_B={'V-1410':['V1410_'],'V-1412':['V1412_'],'V-1403':['V1403_'],'F-1410A/B':['F1410_'],'AI-1405':['AI1405_']}
MODO_B={m['equipo']:m['id'] for m in MODOS if m['grupo']=='B'}
CONTEXTO=('T_amb_C','factor_carga')

def columnas(features):
    return {eq:[i for i,f in enumerate(features) if any(f.startswith(p) for p in pre)] for eq,pre in EQUIPOS_B.items()}

def atribuir(z,cols):
    eqs=list(cols);m=np.column_stack([np.abs(z[:,cols[e]]).mean(axis=1) for e in eqs])
    return np.array(eqs,dtype=object)[m.argmax(axis=1)],m.max(axis=1)

def emitir_alertas_B(replica,hora,score,equipo,umbral,persistencia):
    """Una alerta por ciclo y equipo; rearme tras 12 lecturas (72 h) bajo el umbral. Paso 6 h."""
    alerts=[];prev_rep=None;prev_h=None;cand=None;streak=0;emitidas=set();normal=0
    for i,(rep,h) in enumerate(zip(replica,hora)):
        rep,h=int(rep),int(h)
        if rep!=prev_rep:cand=None;streak=0;emitidas=set();normal=0
        elif h!=prev_h+6:cand=None;streak=0;normal=0
        anom=score[i]>=umbral
        normal=0 if anom else normal+1
        if normal>=12:emitidas.clear()
        key=(rep,equipo[i]) if anom else None
        if key is not None and key==cand:streak+=1
        else:cand=key;streak=1 if key else 0
        if key and streak>=persistencia and key not in emitidas:
            alerts.append(dict(replica=rep,hora=h,equipo=equipo[i],modo=MODO_B[equipo[i]]));emitidas.add(key)
        prev_rep,prev_h=rep,h
    return alerts

def main():
    t0=time.time()
    train,esq=cargar('B','train');valid,_=cargar('B','validacion')
    feats=esq['features'];cols=columnas(feats)
    sano=train['y_estado']==0
    # Escalado ajustado solo con filas sanas de entrenamiento (sin fuga de datos).
    mu=train['X'][sano].mean(axis=0);sd=train['X'][sano].std(axis=0);sd[sd<1e-9]=1
    zf=lambda X:(X-mu)/sd
    params=dict(n_estimators=300,max_samples=512,contamination='auto',random_state=20261205,n_jobs=4)
    plan=dict(modelo='IsolationForest',grupo='B',parametros=params,entrenamiento='solo estado_operacional == 0 del bloque train',
        fuente='PROCESO_ML_referencia.pdf, requisitos técnicos §4: detección de deriva ligera para el Conjunto B',
        cuantiles_umbral=[.99,.995,.999,.9995],persistencias=[3,6,12],nota_persistencia='muestras de 6 h',
        seleccion='Maximizar recall_episodio - 0.05*falsas/episodios en validación; desempate por anticipación mediana',
        atribucion='equipo con mayor |z| medio en sus sensores; modo único por equipo B',
        fecha_utc=datetime.now(timezone.utc).isoformat(),version_sklearn=sklearn.__version__)
    save('plan_previo_B.json',plan)
    print('Entrenando Isolation Forest B con',int(sano.sum()),'filas sanas...',flush=True)
    iso=IsolationForest(**params).fit(zf(train['X'][sano]))
    s_train=-iso.score_samples(zf(train['X'][sano]))
    eventos=[json.loads(l) for l in (ROOT/'datos'/'eventos.jsonl').read_text().splitlines()]
    def correr(a,umbral,pers):
        z=zf(a['X']);sc=-iso.score_samples(z);eq,_=atribuir(z,cols)
        return sc,eq,emitir_alertas_B(a['replica'],a['hora'],sc,eq,umbral,pers)
    ve=[e for e in eventos if e['grupo']=='B' and e['particion']=='validacion']
    zv=zf(valid['X']);sv=-iso.score_samples(zv);eqv,_=atribuir(zv,cols)
    cands=[]
    for q in plan['cuantiles_umbral']:
        u=float(np.quantile(s_train,q))
        for p in plan['persistencias']:
            al=emitir_alertas_B(valid['replica'],valid['hora'],sv,eqv,u,p)
            m=evaluar_episodios(al,ve,len(valid['hora'])*6)
            sc=m['recall_episodio']-.05*m['alertas_sin_coincidencia']/m['episodios']
            cands.append(dict(cuantil=q,umbral=u,persistencia=p,score=sc,**{k:v for k,v in m.items() if k not in ('detalles','falsas')}))
    best=max(cands,key=lambda c:(c['score'],c['anticipacion_mediana_h'] or 0,-c['alertas']))
    pol=dict(umbral=best['umbral'],cuantil=best['cuantil'],persistencia=best['persistencia'],paso_h=6,rearme_normal_h=72)
    save('seleccion_validacion_B.json',dict(candidatos=cands,politica_congelada=pol))
    joblib.dump(dict(modelo=iso,media=mu,desv=sd,features=feats,columnas_equipo=cols,modo_equipo=MODO_B,politica=pol),OUT/'modelo_B.joblib',compress=3)
    va=emitir_alertas_B(valid['replica'],valid['hora'],sv,eqv,pol['umbral'],pol['persistencia'])
    jsonl('alertas_B_validacion.jsonl',va);save('episodios_B_validacion.json',evaluar_episodios(va,ve,len(valid['hora'])*6))
    print('Política B congelada:',pol,'· evaluando prueba una vez...',flush=True)
    test,_=cargar('B','prueba');zt=zf(test['X']);st=-iso.score_samples(zt);eqt,_=atribuir(zt,cols)
    ta=emitir_alertas_B(test['replica'],test['hora'],st,eqt,pol['umbral'],pol['persistencia'])
    te=[e for e in eventos if e['grupo']=='B' and e['particion']=='prueba']
    ep=evaluar_episodios(ta,te,len(test['hora'])*6);save('episodios_B_prueba.json',ep);jsonl('alertas_B_prueba.jsonl',ta)
    y=test['y_estado']>0;pred=st>=pol['umbral']
    inv={v:k for k,v in esq['clases_equipo'].items()}
    real=np.array([inv[int(v)] for v in test['y_equipo']],dtype=object)
    mask=pred&(test['y_equipo']>0)
    met=dict(filas=int(len(y)),pr_auc_anomalia=float(average_precision_score(y,st)),
        precision_anomalia=float(precision_score(y,pred,zero_division=0)),recall_anomalia=float(recall_score(y,pred,zero_division=0)),
        f1_anomalia=float(f1_score(y,pred,zero_division=0)),
        recall_incipiente=float(pred[test['y_estado']==1].mean()),recall_avanzado=float(pred[test['y_estado']==2].mean()),
        tasa_falsa_en_sano=float(pred[test['y_estado']==0].mean()),
        acierto_atribucion_equipo=float((eqt[mask]==real[mask]).mean()) if mask.any() else None,
        alcance='Detector binario normal/anómalo (no clasifica estado ni estima tiempo). Etiquetas solo para evaluar.')
    save('metricas_B_prueba.json',met)
    np.savez_compressed(OUT/'predicciones_B_prueba.npz',replica=test['replica'],hora=test['hora'],puntaje=st,
        equipo_atribuido=np.array(eqt,dtype='<U16'),umbral=np.array(pol['umbral']))
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in ['entrenar_ml_B.py','datos/esquema_ml.json','datos/ml/B_train.npz','datos/ml/B_validacion.npz','datos/ml/B_prueba.npz']}
    save('procedencia_entrenamiento_B.json',dict(hashes=hashes,segundos=time.time()-t0,sklearn=sklearn.__version__,numpy=np.__version__))
    print(json.dumps(dict(prueba=met,episodios={k:v for k,v in ep.items() if k not in ('detalles','falsas')},politica=pol),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
