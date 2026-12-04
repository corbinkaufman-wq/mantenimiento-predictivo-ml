"""Compra anticipada y mantenimiento al recibir el material. Sin acortar lead times."""
import json,heapq,hashlib,random
from collections import defaultdict
from pathlib import Path
from especificacion import ROOT,MODOS,MATERIALES,CONFIG

def union(intervalos,lo=0,hi=float('inf')):
    total=0;prev=lo
    for a,b in sorted((max(lo,a),min(hi,b)) for a,b in intervalos):
        if b>a:total+=max(0,b-max(a,prev));prev=max(prev,b)
    return total

class Replay:
    def __init__(self,eventos,alertas,rep,horizonte,lead_fijo=None,stock_inicial=0):
        self.ev=eventos;self.rep=rep;self.horizonte=horizonte;self.q=[];self.seq=0;self.t=0
        self.mod={(m['equipo'],m['id']):m for m in MODOS};self.lead_fijo=lead_fijo
        self.free={k:stock_inicial for k,v in MATERIALES.items() if v['usado_en_modos']};self.initial=dict(self.free)
        self.res=defaultdict(int);self.recv=defaultdict(int);self.use=defaultdict(int);self.count=defaultdict(int)
        self.jobs={};self.active={};self.link={};self.mov=[];self.orders=[];self.results=[];self.stockhours=0
        for a in alertas:
            if set(a)!={'replica','hora','equipo','modo'}:raise ValueError('Contrato de alerta incorrecto')
            if (a['equipo'],a['modo']) not in self.mod:raise ValueError('Equipo/modo desconocido')
            self.push(a['hora'],1,'alerta',a)
        for e in eventos:self.push(e['limite_intervencion_h'],3,'limite',e)
    def push(self,t,prior,tipo,d):
        self.seq+=1;heapq.heappush(self.q,(t,prior,self.seq,tipo,d))
    def log(self,tipo,**kw):self.mov.append(dict(replica=self.rep,hora=self.t,tipo=tipo,**kw))
    def lead(self,mat):
        num=self.count[mat];self.count[mat]+=1
        if self.lead_fijo is not None:return self.lead_fijo
        seed=int.from_bytes(hashlib.sha256(f'{CONFIG["semilla"]}:{self.rep}:{mat}:{num}'.encode()).digest()[:8],'big')
        lo,hi=next(iter(MATERIALES[mat]['opciones'].values()))
        return random.Random(seed).randint(lo,hi)
    def asignar(self,j):
        mat=j['material']
        if mat and self.free[mat]<=0:return
        if mat:self.free[mat]-=1;self.res[mat]+=1
        j['ready']=self.t;j['estado']='reservado'
        self.log('RESERVA',trabajo=j['id'],material=mat)
        self.push(self.t+j['prep'],2,'inicio',j['id'])
    def crear(self,equipo,modo,alerta,e=None):
        key=(equipo,modo)
        old=self.active.get(key)
        if old and self.jobs[old]['estado']!='finalizado':
            anterior=self.jobs[old]
            if e is not None and anterior['evento'] is None:
                anterior['evento']=e;self.link[e['episodio']]=old
            if e is None or anterior['evento'] is e:
                self.log('ALERTA_DUPLICADA_SUPRIMIDA',trabajo=old);return anterior
        # Asociación únicamente para resolver la evolución física del escenario y evaluar.
        # No interviene en fecha de pedido, lead time ni condición para iniciar el trabajo.
        if e is None:
            e=next((x for x in self.ev if x['equipo']==equipo and x['modo']==modo and x['inicio_h']<=self.t<x['limite_intervencion_h'] and x['episodio'] not in self.link),None)
            # Las series guardadas siguen la trayectoria sin reparar (contrafactual). Una alerta sobre un
            # episodio ya intervenido no corresponde a una degradación física real: se registra y no compra.
            rep=next((x for x in self.ev if x['equipo']==equipo and x['modo']==modo and x['inicio_h']<=self.t<x['limite_intervencion_h']
                      and x['episodio'] in self.link and self.jobs[self.link[x['episodio']]]['estado']=='finalizado'),None)
            if e is None and rep is not None and alerta:
                self.log('ALERTA_POST_REPARACION_IGNORADA',equipo=equipo,modo=modo,episodio=rep['episodio']);return None
        m=self.mod[key];jid=f'J{len(self.jobs):04d}'
        j=dict(id=jid,equipo=equipo,modo=modo,material=m['material'],solicitud=self.t,alerta=alerta,
            evento=e,prep=e['preparacion_h'] if e else 8,repair=e['reparacion_h'] if e else sum(m['reparacion_h'])//2,
            restart=e['reinicio_h'] if e else 4,estado='espera',ready=None,grupo=m['grupo'])
        self.jobs[jid]=j;self.active[key]=jid
        if e:self.link[e['episodio']]=jid
        self.log('ALERTA' if alerta else 'SOLICITUD_REACTIVA',trabajo=jid,equipo=equipo,modo=modo)
        mat=j['material'];self.asignar(j)
        if mat and j['ready'] is None:
            lt=self.lead(mat);order=dict(material=mat,pedido_h=self.t,llegada_h=self.t+lt,lead_time_h=lt,cantidad=1)
            self.orders.append(order);self.log('PEDIDO',trabajo=jid,**order);self.push(order['llegada_h'],0,'recepcion',order)
        return j
    def run(self):
        while self.q:
            t,_,_,kind,d=heapq.heappop(self.q)
            self.stockhours+=max(0,min(t,self.horizonte)-min(self.t,self.horizonte))*sum(self.free[k]+self.res[k] for k in self.free)
            self.t=t
            if kind=='alerta':self.crear(d['equipo'],d['modo'],True)
            elif kind=='limite':
                jid=self.link.get(d['episodio'])
                if jid is None:self.crear(d['equipo'],d['modo'],False,d)
                elif self.jobs[jid]['estado']=='finalizado':self.log('LIMITE_EVITADO_POR_INTERVENCION',episodio=d['episodio'])
                else:self.log('LIMITE_ALCANZADO_CON_TRABAJO_PENDIENTE',episodio=d['episodio'])
            elif kind=='recepcion':
                mat=d['material'];self.free[mat]+=1;self.recv[mat]+=1;self.log('RECEPCION',**d)
                for j in self.jobs.values():
                    if j['material']==mat and j['estado']=='espera':self.asignar(j)
            elif kind=='inicio':
                j=self.jobs[d];mat=j['material'];e=j['evento']
                if mat:self.res[mat]-=1;self.use[mat]+=1
                j['estado']='mantenimiento';j['inicio']=self.t;j['fin']=self.t+j['repair']+j['restart']
                self.log('INICIO_MANTENIMIENTO',trabajo=d,material=mat,fin_h=j['fin'])
                self.push(j['fin'],0,'fin',d)
            elif kind=='fin':
                j=self.jobs[d];j['estado']='finalizado';e=j['evento']
                deadline=e['limite_intervencion_h'] if e else None
                stop=min(j['inicio'],deadline) if e else j['inicio']
                self.results.append(dict(replica=self.rep,trabajo=d,episodio=e['episodio'] if e else None,
                    equipo=j['equipo'],modo=j['modo'],grupo=j['grupo'],material=j['material'],
                    solicitud_h=j['solicitud'],recepcion_asignacion_h=j['ready'],
                    inicio_mantenimiento_h=j['inicio'],fin_h=j['fin'],limite_h=deadline,
                    parada_inicio_h=stop,parada_fin_h=j['fin'],
                    espera_por_material_h=max(0,j['ready']-deadline) if e else 0,
                    preparacion_dentro_parada_h=max(0,j['inicio']-max(stop,j['ready'])),
                    material_antes_limite=(j['ready']<deadline) if e and j['material'] else None,
                    trabajo_completo_antes_limite=(j['fin']<deadline) if e else None,
                    margen_tras_intervencion_h=deadline-j['fin'] if e else None,
                    alerta=j['alerta'],intervencion_sin_evento=e is None))
                self.log('FIN_MANTENIMIENTO_Y_REINICIO',trabajo=d)
            for k in self.free:
                assert self.free[k]>=0 and self.res[k]>=0
                assert self.initial[k]+self.recv[k]-self.use[k]==self.free[k]+self.res[k]
        assert len({r['episodio'] for r in self.results if r['episodio']})==len(self.ev)
        return self.results

def main():
    cfg=json.loads((ROOT/'datos'/'configuracion.json').read_text());lo=cfg['cortes_h'][1];hi=cfg['horas']
    ev=[json.loads(x) for x in (ROOT/'datos'/'eventos.jsonl').read_text().splitlines()]
    alerts=[json.loads(x) for x in (ROOT/'resultados_ml'/'alertas_prueba.jsonl').read_text().splitlines()]
    # Conjunto B: alertas del detector de deriva (Isolation Forest), si ya se entrenó.
    fb=ROOT/'resultados_ml'/'alertas_B_prueba.jsonl'
    alertas_B=[json.loads(x) for x in fb.read_text().splitlines()] if fb.exists() else []
    alerts=sorted(alerts+alertas_B,key=lambda a:(a['replica'],a['hora']))
    assert all(lo<=a['hora']<hi for a in alerts)
    inspecciones=[r for p in (ROOT/'datos'/'inspecciones').glob('*.json') for r in json.loads(p.read_text())]
    revisiones=[];aceptadas=[]
    for alerta in alerts:
        calibracion=next((r for r in inspecciones if r['replica']==alerta['replica']
            and r['sensor'].startswith(alerta['equipo'].replace('-',''))
            and r['correccion_operario_h'] is not None
            and r['aviso_h']<=alerta['hora']<r['correccion_operario_h']
            and abs(r['lectura']-r['patron_portatil'])>r['tolerancia']),None)
        revisiones.append(dict(**alerta,revision_supervisor_h=alerta['hora']+6,
            decision='RECALIBRAR_SIN_PEDIDO' if calibracion else 'ESCALAR_MANTENIMIENTO',
            criterio='Discrepancia con patrón en incidencia abierta' if calibracion else 'Alerta persistente sin evidencia de descalibración'))
        if calibracion is None:aceptadas.append(dict(alerta,hora=alerta['hora']+6))
    (ROOT/'resultados_ml'/'revisiones_supervisor.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in revisiones))
    alerts=aceptadas
    out=ROOT/'evaluacion_ml';out.mkdir(exist_ok=True);summary={};allresults={}
    for policy in ['AS_IS','TO_BE']:
        rows=[];logs=[];orders=[];stockhours=0
        for rep in range(cfg['replicas']):
            model=Replay([e for e in ev if e['replica']==rep],[] if policy=='AS_IS' else [a for a in alerts if a['replica']==rep],rep,hi)
            rows+=model.run();logs+=model.mov;orders+=model.orders;stockhours+=model.stockhours
        allresults[policy]=rows
        for file,rr in [('intervenciones',rows),('movimientos',logs)]:
            (out/f'{policy}_{file}.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rr))
        cohort=[r for r in rows if r['grupo']=='A' and r['limite_h'] is not None and lo<=r['limite_h']<hi]
        pieces=[r for r in cohort if r['material']]
        total=sum(union([(r['parada_inicio_h'],r['parada_fin_h']) for r in rows if r['replica']==rep and r['grupo']=='A'],lo,hi) for rep in range(cfg['replicas']))
        summary[policy]=dict(parada_planta_prueba_h=total,episodios_A_prueba=len(cohort),episodios_con_pieza=len(pieces),
            materiales_antes_limite=sum(r['material_antes_limite'] for r in pieces),
            intervenciones_completas_antes_limite=sum(r['trabajo_completo_antes_limite'] for r in cohort),
            espera_material_cohorte_h=sum(r['espera_por_material_h'] for r in cohort),
            preparacion_dentro_parada_cohorte_h=sum(r['preparacion_dentro_parada_h'] for r in cohort),
            intervenciones_sin_evento=sum(r['intervencion_sin_evento'] for r in rows),
            pedidos_total=len(orders),inventario_unidad_hora=stockhours,
            margen_min_tras_intervencion_h=min(r['margen_tras_intervencion_h'] for r in cohort))
        # Conjunto B: no detiene la planta; se mide la indisponibilidad del propio equipo.
        cb=[r for r in rows if r['grupo']=='B' and r['limite_h'] is not None and lo<=r['limite_h']<hi]
        pb=[r for r in cb if r['material']]
        fuera=sum(union([(r['parada_inicio_h'],r['parada_fin_h']) for r in rows if r['replica']==rep and r['grupo']=='B' and r['equipo']==eq],lo,hi)
                  for rep in range(cfg['replicas']) for eq in {r['equipo'] for r in rows if r['grupo']=='B'})
        summary[policy]['B']=dict(equipo_B_fuera_de_servicio_prueba_h=fuera,episodios_B_prueba=len(cb),episodios_B_con_pieza=len(pb),
            materiales_B_antes_limite=sum(r['material_antes_limite'] for r in pb),
            espera_material_B_cohorte_h=sum(r['espera_por_material_h'] for r in cb),
            intervenciones_B_sin_evento=sum(1 for r in rows if r['grupo']=='B' and r['intervencion_sin_evento'] and lo<=r['solicitud_h']<hi),
            alertas_post_reparacion_ignoradas=sum(1 for m in logs if m['tipo']=='ALERTA_POST_REPARACION_IGNORADA'))
    old=summary['AS_IS']['parada_planta_prueba_h'];new=summary['TO_BE']['parada_planta_prueba_h']
    ob=summary['AS_IS']['B']['equipo_B_fuera_de_servicio_prueba_h'];nb=summary['TO_BE']['B']['equipo_B_fuera_de_servicio_prueba_h']
    result=dict(politicas=summary,horas_ahorradas=old-new,reduccion_pct=100*(old-new)/old,
        conjunto_B=dict(horas_equipo_fuera_AS_IS=ob,horas_equipo_fuera_TO_BE=nb,horas_ahorradas=ob-nb,reduccion_pct=100*(ob-nb)/ob if ob else None,
            nota='Equipos B no detienen la planta: horas de indisponibilidad del propio equipo, unidas por equipo y réplica.'),
        stock_inicial_ambos=0,lead_times_modificados=False,intervencion_al_recibir=True,
        escenario='Demostración sintética con degradación ampliada deliberadamente; no validación del horizonte original.')
    (out/'resumen.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
