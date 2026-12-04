import numpy as np
import math
from especificacion import SENSORES,MODOS

def simular(rep,cfg):
    n=cfg['muestras'];t=np.arange(n)*cfg['paso_h'];rng=np.random.default_rng(cfg['semilla']+10000+rep)
    eventos=cfg['agendas'][rep];severidades=np.zeros((len(MODOS),n));activos={g:np.full(n,-1,dtype=int) for g in 'AB'}
    tiempos={g:np.full(n,np.nan,dtype=np.float32) for g in 'AB'}
    ids={g:np.full(n,'',dtype='<U16') for g in 'AB'}
    for e in eventos:
        a=e['inicio_h']//cfg['paso_h'];b=e['limite_intervencion_h']//cfg['paso_h'];sl=slice(a,b);u=np.arange(b-a)/(b-a)
        m=MODOS[e['indice_modo']];s=u if m['perfil']=='lineal' else u*u if m['perfil']=='cuadratico' else np.expm1(2.8*u)/np.expm1(2.8)
        s=np.clip(s+rng.normal(0,.015,len(u))*u,0,1)
        severidades[e['indice_modo'],sl]=s;activos[e['grupo']][sl]=e['indice_modo']
        tiempos[e['grupo']][sl]=np.arange(e['duracion_h'],0,-cfg['paso_h']);ids[e['grupo']][sl]=e['episodio']
    verdad=severidades.copy()
    for e in eventos:
        if e.get('deteccion_dificil'):
            # Falla de baja observabilidad: el daño físico existe antes de que aparezca su firma.
            a=e['inicio_h']//6;b=e['limite_intervencion_h']//6;visible=e['senal_visible_desde_h']//6
            severidades[e['indice_modo'],a:visible]=0
            r=min(4,b-visible)
            severidades[e['indice_modo'],visible:visible+r]*=np.arange(1,r+1)/r
    x={}
    for nombre,c in SENSORES.items():
        # Ruido acotado a 3 sigmas y correlación AR(1), supuesto registrado.
        eps=np.clip(rng.normal(0,c['ruido_sd'],n),-3*c['ruido_sd'],3*c['ruido_sd'])
        z=np.empty(n);z[0]=eps[0]
        for k in range(1,n):z[k]=.65*z[k-1]+math.sqrt(1-.65**2)*eps[k]
        x[nombre]=c['nominal']+z
    ambiente=21+4.2*np.cos(2*np.pi*(t/24-35)/365)-3*np.cos(2*np.pi*((t%24)-3)/24)+rng.normal(0,.45,n)
    carga=1+.008*np.sin(2*np.pi*t/336)+rng.normal(0,.003,n)
    x['T_amb_C']=ambiente;x['factor_carga']=carga
    for i,m in enumerate(MODOS):
        for nombre,delta in m['efectos'].items():x[nombre]+=delta*severidades[i]
    def sev(id):return sum((severidades[i] for i,m in enumerate(MODOS) if m['id']==id),np.zeros(n))
    foul=sev('FOULING_COMPRESOR_AXIAL');comb=sev('COQUIZACION_BOQUILLA_COMBUSTOR')
    brg=sev('DEGRADACION_RODAMIENTO_MOTOR');ff=sev('ENSUCIAMIENTO_ALETAS_FINFAN')
    mc=sev('CONGELAMIENTO_TRAZAS_CO2_MCHE');st=sev('STICTION_VALVULA_CRIOGENICA')
    x['KT1410_EGT_C']+=.45*(ambiente-21)+20*(carga-1) # coeficientes asumidos
    x['KT1410_potencia_MW']+=(80.5-.45*(ambiente-21))*carga-80.5-4.8*foul
    x['KM1410_potencia_MW']=np.clip(x['KM1410_potencia_MW']+.42*(ambiente-21)+4.2*foul+.8*brg,8,19.6)
    x['KT1410_combustible_kgh']+=18400*(x['KT1410_potencia_MW']/80.5*(1+.045*foul+.015*comb)-1)
    for nombre,alpha in [('E1410_T_salida_MR_C',4.6),('E1411_T_salida_MR_C',4.8),('E1420_T_salida_MR_C',5.1)]:
        x[nombre]+=.55*(ambiente-21)+alpha*ff
    # Propagación térmica: ganancia unitaria asumida sobre el exceso respecto a 29 C.
    x['K1420_T_descarga_C']+=x['E1410_T_salida_MR_C']-29
    x['K1430_T_descarga_C']+=x['E1411_T_salida_MR_C']-29
    x['GN_flujo_kgh']=540690*carga;x['MR_flujo_kgh']=1534770*carga*(1+.025*mc)
    x['E1405_dP_tubos_bar']*=carga**2
    x['GNL_P_salida_Bara']=x['GN_P_entrada_Bara']-x['E1405_dP_tubos_bar']
    x['E1405_tasa_termica_Ch']=np.abs(np.diff(x['E1405_T_salida_GNL_C'],prepend=x['E1405_T_salida_GNL_C'][0]))/cfg['paso_h']+.25+1.8*mc
    x['FV1405_apertura_pct']+=3.2*np.sin(.7*t)*st
    # Desplazamiento de fase por calentamiento: coeficiente asumido 0,002/C.
    x['V1403_fraccion_vapor']+=.002*(x['E1424_T_salida_MR_C']+33.5)
    gc=[k for k in x if k.startswith('AI1405_') and k.endswith('_mol_pct')]
    total=sum(x[k] for k in gc)
    for k in gc:x[k]=100*x[k]/total
    # gamma=0,02 es supuesto; solo se usan degradaciones de compresores y MCHE.
    penalty=1+.02*(sev('DESBALANCEO_ROTOR_COMPRESOR')+sev('DESGASTE_COJINETE_EMPUJE')+mc)
    x['EnPI_kWh_tGNL']=(x['KT1410_potencia_MW']+x['KM1410_potencia_MW']+1.8/x['FinFan_factor_UA'])*1000/(x['GN_flujo_kgh']/1000)*penalty
    # Una incidencia de instrumentación en cada partición y réplica, durante un tramo sano A.
    # No agrega equipos ni sensores de planta. El patrón portátil solo se usa en inspección.
    inspecciones=[]
    for bloque,lo in enumerate([0]+cfg['cortes_h']):
        h=lo+600;idx=h//6;nombre='KM1410_vib_mm_s'
        if nombre not in x:
            nombre=next(k for k in x if k.startswith('KM1410_') and 'vib' in k)
        nominal=SENSORES[nombre]['nominal'];sd=SENSORES[nombre]['ruido_sd']
        sesgo=max(1.2,8*sd);lectura=float(x[nombre][idx]+sesgo)
        patron=float(x[nombre][idx]+rng.normal(0,sd*.15))
        tolerancia=max(.25,3*sd);calibracion=abs(lectura-patron)>tolerancia
        x[nombre][idx:idx+4]+=sesgo
        inspecciones.append(dict(replica=rep,particion=['train','validacion','prueba'][bloque],sensor=nombre,
            aviso_h=h,revision_supervisor_h=h+6,correccion_operario_h=h+24,
            lectura=lectura,patron_portatil=patron,tolerancia=tolerancia,
            dictamen='RECALIBRAR' if calibracion else 'INVESTIGAR_EQUIPO',
            origen='control de calidad de medición programado',parada_planta_h=0,
            supuesto='Comparación con patrón portátil; ajuste en línea permitido en esta simulación'))
    # Controles con discrepancia pequeña: confirma que no es descalibración.
    for e in eventos:
        if e['grupo']!='A':continue
        h=max(e['inicio_h']+int(.75*e['duracion_h'])//6*6,e.get('senal_visible_desde_h',e['inicio_h'])+24)
        nombre=next(iter(MODOS[e['indice_modo']]['efectos']))
        lectura=float(x[nombre][h//6]);sd=SENSORES[nombre]['ruido_sd']
        patron=lectura+float(rng.normal(0,sd*.15));tolerancia=max(.25,3*sd)
        inspecciones.append(dict(replica=rep,particion=e['particion'],sensor=nombre,
            aviso_h=h,revision_supervisor_h=h+6,correccion_operario_h=None,
            lectura=lectura,patron_portatil=patron,tolerancia=tolerancia,
            dictamen='RECALIBRAR' if abs(lectura-patron)>tolerancia else 'MEDICION_CONSISTENTE',
            origen='ronda simulada de verificación, independiente del emisor ML',parada_planta_h=0,
            supuesto='El patrón reproduce la magnitud observable. Medición consistente no equivale a diagnóstico confirmado.'))
    from pathlib import Path
    import json
    from especificacion import ROOT
    carpeta=ROOT/'datos'/'inspecciones';carpeta.mkdir(exist_ok=True,parents=True)
    (carpeta/f'replica_{rep:02d}.json').write_text(json.dumps(inspecciones,ensure_ascii=False,indent=2))
    verificaciones=[]
    for nombre,c in SENSORES.items():
        assert np.isfinite(x[nombre]).all(),nombre
        if c['limite'] is not None:
            ok=np.all(x[nombre]<c['limite']) if c['direccion']=='max' else np.all(x[nombre]>c['limite'])
            assert ok,('Límite documental excedido',rep,nombre)
            verificaciones.append(nombre)
    assert np.allclose(sum(x[k] for k in gc),100,atol=1e-8)
    labels={}
    for g in 'AB':
        sv=np.max(verdad[[i for i,m in enumerate(MODOS) if m['grupo']==g]],axis=0)
        estado=np.where(sv<.15,0,np.where(sv<.62,1,2)).astype(np.int8)
        labels[g]=dict(estado=estado,modo_indice=np.where(estado==0,-1,activos[g]),
            modo_real_indice=activos[g],tiempo=tiempos[g],regresion_valida=activos[g]>=0,
            episodio=ids[g],severidad=sv)
    return x,labels,eventos,verificaciones

def rolling(a,w):
    a=np.asarray(a,dtype=np.float64);cs=np.r_[0,np.cumsum(a)];cs2=np.r_[0,np.cumsum(a*a)]
    mu=(cs[w:]-cs[:-w])/w;var=np.maximum(0,(cs2[w:]-cs2[:-w])/w-mu*mu)
    weights=np.arange(w)-(w-1)/2
    slope=np.convolve(a,weights[::-1],mode='valid')/np.sum(weights**2)
    return [np.r_[np.full(w-1,np.nan),v] for v in (mu,np.sqrt(var),slope)]

def crear_features(x,grupo,coef,ventanas):
    nombres=[k for k,c in SENSORES.items() if grupo in c['grupo']]
    vals=[x[k] for k in nombres];derived={}
    if grupo=='A':
        z=np.column_stack([np.ones(len(x['T_amb_C'])),x['T_amb_C'],x['factor_carga']])
        for k,b in coef.items():derived[k+'_residuo']=x[k]-np.sum(z*np.asarray(b)[None,:],axis=1)
        derived['E1405_dP_normalizada']=x['E1405_dP_tubos_bar']/(x['GN_flujo_kgh']/540690)**2
    for k,a in derived.items():nombres.append(k);vals.append(a)
    temporales=[k for k,c in SENSORES.items() if grupo in c['grupo'] and any(s in k for s in ('vib_','fuga_DGS','temp_cojinete','temp_empuje','pinch','desv_posicionador','dP_demister','dP_filtro','deriva_calibracion'))]
    for k in temporales:
        for w in ventanas:
            for suf,v in zip(('media','desv','pendiente'),rolling(x[k],w//6)):
                nombres.append(f'{k}_{suf}_{w}h');vals.append(v/6 if suf=='pendiente' else v)
    return np.column_stack(vals).astype(np.float32),nombres
