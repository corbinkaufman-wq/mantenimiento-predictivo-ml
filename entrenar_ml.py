"""Primer benchmark supervisado A. Selección solo en validación; prueba una vez."""
import hashlib,json,time
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
import joblib,sklearn
from sklearn.ensemble import ExtraTreesClassifier,ExtraTreesRegressor
from sklearn.metrics import (classification_report,confusion_matrix,average_precision_score,
                            f1_score,recall_score,mean_absolute_error,mean_squared_error)
from cargar_datos import cargar
from especificacion import ROOT

OUT=ROOT/'resultados_ml';OUT.mkdir(exist_ok=True)
def save(name,x):
    (OUT/name).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def jsonl(name,rows):
    with (OUT/name).open('w',encoding='utf-8') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n')

def emitir_alertas(replica,hora,p_estado,p_par,pairs,threshold,persistencia,cooldown=336):
    """6 h entre lecturas. Una alerta por ciclo; rearme tras 72 h predichas normales."""
    alerts=[];prev_rep=None;prev_hour=None;candidate=None;streak=0;emitidas=set();normal=0
    for i,(rep,h) in enumerate(zip(replica,hora)):
        rep,h=int(rep),int(h)
        if rep!=prev_rep:
            candidate=None;streak=0;emitidas=set();normal=0
        elif prev_hour is None or h!=prev_hour+6:candidate=None;streak=0;normal=0
        if p_estado[i,0]>=.9:normal+=1
        else:normal=0
        if normal>=12:emitidas.clear()
        j=int(np.argmax(p_par[i]));pair=pairs[j]
        valid=pair is not None and float(p_estado[i,1]+p_estado[i,2])>=threshold and float(p_par[i,j])>=.5
        key=(rep,)+tuple(pair) if valid else None
        if key is not None and key==candidate:streak+=1
        else:candidate=key;streak=1 if key else 0
        if key and streak>=persistencia and key not in emitidas:
            alerts.append(dict(replica=rep,hora=h,equipo=pair[0],modo=pair[1]));emitidas.add(key)
        prev_rep,prev_hour=rep,h
    return alerts

def evaluar_episodios(alertas,eventos,horas_expuestas):
    matched={};false=[];duplicates=0
    for a in alertas:
        hit=next((e for e in eventos if e['replica']==a['replica'] and e['equipo']==a['equipo'] and e['modo']==a['modo'] and e['inicio_h']<=a['hora']<e['limite_intervencion_h']),None)
        if hit:
            if hit['episodio'] in matched:duplicates+=1
            else:matched[hit['episodio']]=a['hora']
        else:false.append(a)
    detalles=[];lead=[]
    for e in eventos:
        h=matched.get(e['episodio']);ant=e['limite_intervencion_h']-h if h is not None else None
        if ant is not None:lead.append(ant)
        detalles.append(dict(episodio=e['episodio'],replica=e['replica'],equipo=e['equipo'],modo=e['modo'],
            inicio_h=e['inicio_h'],limite_h=e['limite_intervencion_h'],primera_alerta_h=h,anticipacion_h=ant))
    return dict(episodios=len(eventos),detectados=len(matched),recall_episodio=len(matched)/len(eventos),
        alertas=len(alertas),alertas_sin_coincidencia=len(false),duplicadas=duplicates,
        falsas_por_1000h=1000*len(false)/horas_expuestas,
        anticipacion_mediana_h=float(np.median(lead)) if lead else None,
        anticipacion_min_h=min(lead) if lead else None,anticipacion_max_h=max(lead) if lead else None,
        detalles=detalles,falsas=false)

def metricas(a,p_estado,p_par,p_rul,pares,esquema):
    pred=p_estado.argmax(axis=1);y=a['y_estado']
    # PR-AUC aquí es average precision one-vs-rest, explicitado en el informe.
    ap={str(c):float(average_precision_score(y==c,p_estado[:,c])) for c in range(3)}
    idx=p_par.argmax(axis=1)
    pm=np.array([0 if pares[i] is None else esquema['clases_modo'][pares[i][1]] for i in idx])
    pe=np.array([0 if pares[i] is None else esquema['clases_equipo'][pares[i][0]] for i in idx])
    mask=a['mascara_regresion'];err=p_rul[mask]-a['y_tiempo'][mask]
    return dict(filas=len(y),macro_f1_estado=float(f1_score(y,pred,average='macro')),
        recall_incipiente=float(recall_score(y,pred,labels=[1],average=None)[0]),
        average_precision_por_clase=ap,average_precision_macro=float(np.mean(list(ap.values()))),
        matriz_confusion=confusion_matrix(y,pred,labels=[0,1,2]).tolist(),
        clasificacion_estado=classification_report(y,pred,labels=[0,1,2],output_dict=True,zero_division=0),
        macro_f1_modo=float(f1_score(a['y_modo'],pm,average='macro')),
        macro_f1_equipo=float(f1_score(a['y_equipo'],pe,average='macro')),
        clasificacion_modo=classification_report(a['y_modo'],pm,output_dict=True,zero_division=0),
        regresion=dict(filas=int(mask.sum()),mae_h=float(np.mean(abs(err))),rmse_h=float(np.sqrt(np.mean(err**2))),
            penalizacion_asimetrica_h=float(np.mean(np.where(err>0,2*abs(err),abs(err)))),
            porcentaje_sobreestima=float(100*np.mean(err>0)),
            alcance='Solo filas con episodio activo, incluidas etapas tempranas; no evaluada como pronóstico en estado sano.'))

def main():
    inicio=time.time();train,s=cargar('A','train');valid,_=cargar('A','validacion')
    eventos=[json.loads(l) for l in (ROOT/'datos'/'eventos.jsonl').read_text().splitlines()]
    invm={v:k for k,v in s['clases_modo'].items()};inve={v:k for k,v in s['clases_equipo'].items()}
    pairids=sorted({(int(e),int(m)) for e,m in zip(train['y_equipo'],train['y_modo'])})
    assert pairids[0]==(0,0)
    pairs=[None if e==0 else (inve[e],invm[m]) for e,m in pairids]
    enc={p:i for i,p in enumerate(pairids)}
    ypair=np.array([enc[(int(e),int(m))] for e,m in zip(train['y_equipo'],train['y_modo'])])
    params=dict(n_estimators=160,min_samples_leaf=3,max_features=.7,max_depth=24,n_jobs=4,random_state=20261203)
    plan=dict(modelo='ExtraTrees',grupo='A',parametros=params,
        seleccion_modelos='Una arquitectura con hiperparámetros fijados antes de evaluar; no se hizo búsqueda con prueba.',
        umbrales_candidatos=[.35,.5,.65,.8],persistencias_h=[3,6,12],nota_persistencia='valores en muestras de 6 h, no horas; nombre heredado v2',confianza_diagnostico_min=.5,cooldown_h=None,paso_h=6,rearme_normal_h=72,
        seleccion_alertas='Maximizar recall_episodio - 0.05*falsas/episodios en validación; desempatar por anticipación mediana y menor cantidad de alertas.',
        ajuste_regresion='Solo train con mascara_regresion; objetivo tiempo a intervención, no tiempo a fallo físico.',
        fecha_utc=datetime.now(timezone.utc).isoformat(),version_sklearn=sklearn.__version__,pares=pairs)
    save('plan_previo.json',plan)
    print('Entrenando estado operacional...',flush=True)
    state=ExtraTreesClassifier(**params,class_weight='balanced');state.fit(train['X'],train['y_estado'])
    print('Entrenando diagnóstico conjunto equipo/modo...',flush=True)
    diag=ExtraTreesClassifier(**params,class_weight='balanced');diag.fit(train['X'],ypair)
    print('Entrenando tiempo a intervención...',flush=True)
    mask=train['mascara_regresion'];reg=ExtraTreesRegressor(**params);reg.fit(train['X'][mask],train['y_tiempo'][mask])
    assert np.array_equal(state.classes_,[0,1,2]) and np.array_equal(diag.classes_,np.arange(len(pairs)))
    vp=state.predict_proba(valid['X']);vd=diag.predict_proba(valid['X']);vr=reg.predict(valid['X'])
    ve=[e for e in eventos if e['grupo']=='A' and e['particion']=='validacion']
    candidatos=[]
    for threshold in plan['umbrales_candidatos']:
        for persistence in plan['persistencias_h']:
            alerts=emitir_alertas(valid['replica'],valid['hora'],vp,vd,pairs,threshold,persistence)
            m=evaluar_episodios(alerts,ve,len(valid['hora'])*6)
            score=m['recall_episodio']-.05*m['alertas_sin_coincidencia']/m['episodios']
            candidatos.append(dict(umbral=threshold,persistencia_h=persistence,score=score,**{k:v for k,v in m.items() if k not in ('detalles','falsas')}))
    best=max(candidatos,key=lambda c:(c['score'],c['anticipacion_mediana_h'] or 0,-c['alertas']))
    policy=dict(umbral=best['umbral'],persistencia_h=best['persistencia_h'],confianza_diagnostico=.5,cooldown_h=None,paso_h=6,rearme_normal_h=72)
    save('seleccion_validacion.json',dict(candidatos=candidatos,politica_congelada=policy))
    # Guardar modelo y decisiones ANTES de abrir prueba.
    joblib.dump(dict(estado=state,diagnostico=diag,tiempo=reg,pares=pairs,features=s['features'],politica=policy),OUT/'modelo_A.joblib',compress=3)
    save('metricas_validacion.json',metricas(valid,vp,vd,vr,pairs,s))
    va=emitir_alertas(valid['replica'],valid['hora'],vp,vd,pairs,policy['umbral'],policy['persistencia_h'])
    jsonl('alertas_validacion.jsonl',va)
    save('episodios_validacion.json',evaluar_episodios(va,ve,len(valid['hora'])*6))
    print('Política congelada. Evaluando prueba una vez...',flush=True)
    test,_=cargar('A','prueba')
    tp=state.predict_proba(test['X']);td=diag.predict_proba(test['X']);tr=reg.predict(test['X'])
    metrics=metricas(test,tp,td,tr,pairs,s);save('metricas_prueba.json',metrics)
    ta=emitir_alertas(test['replica'],test['hora'],tp,td,pairs,policy['umbral'],policy['persistencia_h'])
    te=[e for e in eventos if e['grupo']=='A' and e['particion']=='prueba']
    ep=evaluar_episodios(ta,te,len(test['hora'])*6);save('episodios_prueba.json',ep);jsonl('alertas_prueba.jsonl',ta)
    np.savez_compressed(OUT/'predicciones_prueba.npz',replica=test['replica'],hora=test['hora'],
        prob_estado=tp,prob_diagnostico=td,tiempo_estimado_h=tr)
    # Referencia ingenua: siempre normal / regresión mediana de train activo.
    mediana=float(np.median(train['y_tiempo'][mask]));tm=test['mascara_regresion']
    save('referencia_ingenua.json',dict(macro_f1_estado=float(f1_score(test['y_estado'],np.zeros_like(test['y_estado']),average='macro')),
        recall_incipiente=0,mediana_train_h=mediana,mae_tiempo_h=float(np.mean(abs(test['y_tiempo'][tm]-mediana)))))
    hashes={}
    for p in [Path(__file__),ROOT/'datos'/'esquema_ml.json',*sorted((ROOT/'datos'/'ml').glob('A_*.npz'))]:hashes[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
    save('procedencia_entrenamiento.json',dict(hashes=hashes,segundos=time.time()-inicio,sklearn=sklearn.__version__,numpy=np.__version__))
    print(json.dumps(dict(prueba=metrics,episodios={k:v for k,v in ep.items() if k not in ('detalles','falsas')},politica=policy),ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()
