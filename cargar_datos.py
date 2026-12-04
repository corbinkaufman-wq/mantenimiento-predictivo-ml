"""API mínima para entrenar después. Solo NumPy; no ajusta ningún modelo."""
import json
from pathlib import Path
import numpy as np
from especificacion import ROOT

def cargar(grupo='A',particion='train',escalar=False,datos=ROOT/'datos'):
    if grupo not in ('A','B') or particion not in ('train','validacion','prueba'):
        raise ValueError('Grupo A/B; partición train/validacion/prueba.')
    datos=Path(datos)
    with np.load(datos/'ml'/f'{grupo}_{particion}.npz',allow_pickle=False) as f:
        a={k:f[k].copy() for k in f.files}
    esquema=json.loads((datos/'esquema_ml.json').read_text())[grupo]
    assert a['X'].shape[1]==len(esquema['features'])
    if escalar:
        with np.load(datos/'ml'/f'{grupo}_escalado_train.npz',allow_pickle=False) as f:
            a['X']=((a['X']-f['media'])/f['desv']).astype(np.float32)
    assert np.isfinite(a['X']).all()
    return a,esquema

def ventanas_secuenciales(datos,longitud=24):
    """Índices de ventanas para LSTM/TCN, sin cruzar réplicas ni huecos."""
    if longitud<1:raise ValueError('Longitud positiva.')
    r,h=datos['replica'],datos['hora']
    for fin in range(longitud-1,len(h)):
        inicio=fin-longitud+1
        if r[inicio]==r[fin] and h[fin]-h[inicio]==6*(longitud-1):
            yield slice(inicio,fin+1),fin

if __name__=='__main__':
    for g in 'AB':
        for s in ('train','validacion','prueba'):
            a,_=cargar(g,s)
            print(g,s,a['X'].shape,'clases',np.bincount(a['y_estado'],minlength=3).tolist())
    print('Carga comprobada. No se ha entrenado ningún modelo.')
