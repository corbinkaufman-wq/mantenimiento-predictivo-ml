"""Escenario diseñado para abastecimiento anticipado; conserva los proveedores."""
import json,math,hashlib
from pathlib import Path
import numpy as np
from especificacion import ROOT,CONFIG,MODOS,MATERIALES,SENSORES
from motor_senales import simular,crear_features

def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False))
def agenda_larga():
    cfg=dict(CONFIG);layouts=[];maximos=[0,0,0]
    for rep in range(cfg['replicas']):
        rng=np.random.default_rng(cfg['semilla']+rep);local=[]
        for grupo in 'AB':
            indices=[i for i,m in enumerate(MODOS) if m['grupo']==grupo]
            orden=indices+[indices[rep%len(indices)]];orden=orden[rep%len(orden):]+orden[:rep%len(orden)]
            pos=0
            for bloque,cant in enumerate([9,2,2] if grupo=='A' else [4,1,1]):
                cursor=480
                for j in range(cant):
                    idx=orden[pos];pos+=1;m=MODOS[idx];mat=m['material']
                    lt=max(next(iter(MATERIALES[mat]['opciones'].values()))) if mat else 0
                    # La duración depende del plazo documental, lo que se declara como diseño pedagógico.
                    minimo=max(960,3*(lt+cfg['margen_h']+16+max(m['reparacion_h'])+8))
                    dur=int(math.ceil(minimo*rng.uniform(1,1.15)/6)*6)
                    cursor+=int(math.ceil(max(240,dur*.1)/6)*6)
                    e=dict(episodio=f'R{rep:02d}_{grupo}_{pos:02d}',replica=rep,grupo=grupo,
                        bloque=bloque,particion=['train','validacion','prueba'][bloque],indice_modo=idx,
                        equipo=m['equipo'],modo=m['id'],inicio_h=cursor,limite_intervencion_h=cursor+dur,
                        duracion_h=dur,material=mat,cantidad=1 if mat else 0,lead_max_diseno_h=lt,
                        preparacion_h=int(rng.integers(4,17)),reparacion_h=int(rng.integers(m['reparacion_h'][0],m['reparacion_h'][1]+1)),
                        reinicio_h=int(rng.integers(2,9)),requiere_parada_planta=grupo=='A')
                    local.append(e);cursor+=dur+480
                maximos[bloque]=max(maximos[bloque],cursor+480)
        layouts.append(local)
    longitudes=[int(math.ceil(x/6)*6) for x in maximos];cortes=np.cumsum(longitudes).tolist()
    for lista in layouts:
        for e in lista:
            offset=0 if e['bloque']==0 else cortes[e['bloque']-1]
            e['inicio_h']+=offset;e['limite_intervencion_h']+=offset
    # Selección previa al entrenamiento: al menos 10% de episodios A con pieza por partición.
    for bloque in range(3):
        candidatos=[e for lista in layouts for e in lista if e['grupo']=='A' and e['material'] and e['bloque']==bloque]
        rng_late=np.random.default_rng(cfg['semilla']+700+ bloque)
        elegidos=set(rng_late.choice(len(candidatos),math.ceil(.1*len(candidatos)),replace=False).tolist())
        for i,e in enumerate(candidatos):
            e['deteccion_dificil']=i in elegidos
            lead_min=min(next(iter(MATERIALES[e['material']]['opciones'].values())))
            e['senal_visible_desde_h']=e['limite_intervencion_h']-int(lead_min*.20)//6*6 if i in elegidos else e['inicio_h']
    cfg.update(horas=cortes[-1],muestras=cortes[-1]//6,cortes_h=cortes[:2],agendas=layouts,
        episodios_por_replica={'A':13,'B':6},submuestreo_train=4,
        nota='Ya no son episodios por año. Horizontes multianuales hipotéticos diseñados con lead máximo; no evidencia industrial.')
    return cfg

def main():
    out=ROOT/'datos';(out/'brutos').mkdir(exist_ok=True,parents=True);(out/'ml').mkdir(exist_ok=True)
    cfg=agenda_larga();save(out/'configuracion.json',{k:v for k,v in cfg.items() if k!='agendas'})
    save(out/'catalogo_modos.json',MODOS);save(out/'catalogo_repuestos.json',MATERIALES);save(out/'diccionario_sensores.json',SENSORES)
    events=[e for es in cfg['agendas'] for e in es]
    (out/'eventos.jsonl').write_text(''.join(json.dumps(e,ensure_ascii=False)+'\n' for e in events))
    therm=['KT1410_EGT_C','E1410_T_salida_MR_C','E1411_T_salida_MR_C','E1420_T_salida_MR_C']
    z=[];targets={k:[] for k in therm}
    for rep in range(cfg['replicas']):
        x,y,e,checks=simular(rep,cfg)
        np.savez_compressed(out/'brutos'/f'replica_{rep:02d}.npz',**{k:v.astype(np.float32) for k,v in x.items()})
        yy={g+'_'+k:v for g in 'AB' for k,v in y[g].items()}
        np.savez_compressed(out/'brutos'/f'etiquetas_{rep:02d}.npz',**yy)
        h=np.arange(cfg['muestras'])*6;mask=(h<cfg['cortes_h'][0])&(y['A']['estado']==0)&(h%24==0)
        z.append(np.column_stack([np.ones(mask.sum()),x['T_amb_C'][mask],x['factor_carga'][mask]]))
        for k in therm:targets[k].append(x[k][mask])
        print(f'Sensores {rep+1}/{cfg["replicas"]}: {cfg["muestras"]} lecturas, {cfg["horas"]} horas de horizonte',flush=True)
    coef={k:np.linalg.lstsq(np.concatenate(z),np.concatenate(targets[k]),rcond=None)[0].tolist() for k in therm}
    save(out/'ajuste_ambiental_train.json',coef);schema={};summary={}
    for g in 'AB':
        modes={m:i+1 for i,m in enumerate(sorted({m['id'] for m in MODOS if m['grupo']==g}))}
        equipos={m:i+1 for i,m in enumerate(sorted({m['equipo'] for m in MODOS if m['grupo']==g}))}
        buckets={s:[] for s in ['train','validacion','prueba']}
        for rep in range(cfg['replicas']):
            with np.load(out/'brutos'/f'replica_{rep:02d}.npz') as f:x={k:f[k] for k in f.files}
            with np.load(out/'brutos'/f'etiquetas_{rep:02d}.npz') as f:y={k[len(g)+1:]:f[k] for k in f.files if k.startswith(g+'_')}
            X,names=crear_features(x,g,coef,cfg['ventanas_h'])
            for split,lo,hi in zip(buckets,[0]+cfg['cortes_h'],cfg['cortes_h']+[cfg['horas']]):
                start=lo//6+71;stop=hi//6;stride=4 if split=='train' else 1
                idx=np.arange(start,stop,stride);mi=y['modo_indice'][idx]
                buckets[split].append(dict(X=X[idx],y_estado=y['estado'][idx],
                    y_modo=np.array([modes[MODOS[i]['id']] if i>=0 else 0 for i in mi],dtype=np.int16),
                    y_equipo=np.array([equipos[MODOS[i]['equipo']] if i>=0 else 0 for i in mi],dtype=np.int16),
                    y_tiempo=y['tiempo'][idx],mascara_regresion=y['regresion_valida'][idx],
                    replica=np.full(len(idx),rep,dtype=np.int16),hora=(idx*6).astype(np.int32),episodio=y['episodio'][idx]))
        schema[g]=dict(features=names,clases_modo={'NORMAL':0,**modes},clases_equipo={'NONE':0,**equipos})
        for split,bs in buckets.items():
            a={k:np.concatenate([b[k] for b in bs]) for k in bs[0]}
            assert np.isfinite(a['X']).all();assert set(np.unique(a['y_modo']))==set(range(len(modes)+1))
            np.savez_compressed(out/'ml'/f'{g}_{split}.npz',**a)
            if split=='train':
                mean=a['X'].mean(axis=0,dtype=np.float64);sd=a['X'].std(axis=0,dtype=np.float64);sd[sd<1e-8]=1
                np.savez(out/'ml'/f'{g}_escalado_train.npz',media=mean,desv=sd)
            summary[g+'_'+split]=dict(filas=len(a['X']),features=len(names),episodios=len(set(a['episodio'])-{''}))
    save(out/'esquema_ml.json',schema)
    save(out/'verificacion.json',dict(resumen=summary,horas_horizonte=cfg['horas'],paso_h=6,
        episodios=len(events),equipos=len({m['equipo'] for m in MODOS}),modos=len({m['id'] for m in MODOS}),
        duracion_min_h=min(e['duracion_h'] for e in events),duracion_max_h=max(e['duracion_h'] for e in events),
        limites_comprobados=checks,advertencia='Escenario deliberadamente favorable en horizonte; no se garantiza desempeño ML por construcción.'))
    save(out/'procedencia.json',{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob('*.py')})
    print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
