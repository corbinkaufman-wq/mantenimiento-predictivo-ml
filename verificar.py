import unittest,json
import numpy as np
from especificacion import ROOT,MODOS,MATERIALES
from evaluar_abastecimiento import Replay
from entrenar_ml import emitir_alertas

class Verificar(unittest.TestCase):
    def event(self):return dict(episodio='E1',replica=0,equipo='KM-1410',modo='DEGRADACION_RODAMIENTO_MOTOR',grupo='A',material='KM_COJINETE',inicio_h=0,limite_intervencion_h=100,preparacion_h=4,reparacion_h=10,reinicio_h=2)
    def alert(self,h=20):return dict(replica=0,hora=h,equipo='KM-1410',modo='DEGRADACION_RODAMIENTO_MOTOR')
    def test_intervenir_antes_no_esperar_limite(self):
        s=Replay([self.event()],[self.alert()],0,200,lead_fijo=40);r=s.run()[0]
        self.assertEqual(r['recepcion_asignacion_h'],60);self.assertEqual(r['inicio_mantenimiento_h'],64)
        self.assertEqual(r['fin_h'],76);self.assertEqual(r['parada_inicio_h'],64)
        self.assertEqual(r['espera_por_material_h'],0);self.assertTrue(r['trabajo_completo_antes_limite'])
    def test_sin_alerta_espera_real(self):
        r=Replay([self.event()],[],0,200,lead_fijo=40).run()[0]
        self.assertEqual(r['parada_inicio_h'],100);self.assertEqual(r['fin_h'],156)
        self.assertEqual(r['espera_por_material_h'],40)
    def test_alerta_tardia_no_fuerza_exito(self):
        r=Replay([self.event()],[self.alert(90)],0,300,lead_fijo=100).run()[0]
        self.assertFalse(r['material_antes_limite']);self.assertEqual(r['espera_por_material_h'],90)
    def test_falso_positivo_se_contabiliza(self):
        sim=Replay([],[self.alert()],0,200,lead_fijo=40);r=sim.run()[0]
        self.assertTrue(r['intervencion_sin_evento']);self.assertEqual(len(sim.orders),1)
    def test_alerta_tras_reparacion_no_compra(self):
        # Serie contrafactual: tras reparar, una nueva alerta del mismo episodio antes del límite no genera pedido.
        sim=Replay([self.event()],[self.alert(20),self.alert(80)],0,300,lead_fijo=40);sim.run()
        self.assertEqual(len(sim.orders),1)
        self.assertTrue(any(m['tipo']=='ALERTA_POST_REPARACION_IGNORADA' for m in sim.mov))
    def test_alertas_B_solo_equipos_B(self):
        p=ROOT/'resultados_ml'/'alertas_B_prueba.jsonl'
        if not p.exists():self.skipTest('modelo B no entrenado')
        b={m['equipo'] for m in MODOS if m['grupo']=='B'}
        for a in map(json.loads,p.read_text().splitlines()):
            self.assertIn(a['equipo'],b);self.assertEqual(set(a),{'replica','hora','equipo','modo'})
    def test_proveedores_sin_cambios(self):
        import hashlib
        self.assertEqual(hashlib.sha256(json.dumps(MATERIALES,sort_keys=True).encode()).hexdigest(),'a13a1b305e93e118c6d80d9242303c76e448048ce444814d0f54140380da9595')
    def test_datos_no_leakage(self):
        cfg=json.loads((ROOT/'datos'/'configuracion.json').read_text());schema=json.loads((ROOT/'datos'/'esquema_ml.json').read_text())
        for g in 'AB':
            ids=[]
            for split,lo,hi in zip(['train','validacion','prueba'],[0]+cfg['cortes_h'],cfg['cortes_h']+[cfg['horas']]):
                with np.load(ROOT/'datos'/'ml'/f'{g}_{split}.npz') as a:
                    self.assertTrue(np.isfinite(a['X']).all())
                    self.assertTrue(np.all((a['hora']>=lo+426)&(a['hora']<hi)))
                    self.assertTrue(np.isnan(a['y_tiempo'][~a['mascara_regresion']]).all())
                    ids.append(set(a['episodio'])-{''})
            self.assertFalse(ids[0]&ids[1] or ids[0]&ids[2] or ids[1]&ids[2])
            self.assertFalse(any(any(q in f for q in ['lead','duracion','severidad','tiempo','episodio']) for f in schema[g]['features']))
    def test_dificiles_predefinidos(self):
        es=[json.loads(l) for l in (ROOT/'datos'/'eventos.jsonl').read_text().splitlines()]
        for split in ['train','validacion','prueba']:
            part=[e for e in es if e['grupo']=='A' and e['material'] and e['particion']==split]
            self.assertGreaterEqual(sum(e['deteccion_dificil'] for e in part)/len(part),.1)
            for e in part:
                if e['deteccion_dificil']:
                    minimo=min(next(iter(MATERIALES[e['material']]['opciones'].values())))
                    self.assertLess(e['limite_intervencion_h']-e['senal_visible_desde_h'],minimo)
    def test_calibracion_y_retorno(self):
        cfg=json.loads((ROOT/'datos'/'configuracion.json').read_text())
        for p in (ROOT/'datos'/'inspecciones').glob('*.json'):
            for e in json.loads(p.read_text()):
                if e['dictamen']=='MEDICION_CONSISTENTE':
                    self.assertLessEqual(abs(e['lectura']-e['patron_portatil']),e['tolerancia'])
                    continue
                self.assertEqual(e['dictamen'],'RECALIBRAR')
                self.assertGreater(abs(e['lectura']-e['patron_portatil']),e['tolerancia'])
                self.assertLess(e['revision_supervisor_h'],e['correccion_operario_h'])
                with np.load(ROOT/'datos'/'brutos'/f"etiquetas_{e['replica']:02d}.npz") as y:
                    self.assertEqual(y['A_estado'][e['aviso_h']//6],0)
                    self.assertEqual(y['A_modo_real_indice'][e['aviso_h']//6],-1)
                with np.load(ROOT/'datos'/'brutos'/f"replica_{e['replica']:02d}.npz") as a:
                    self.assertGreater(a[e['sensor']][e['aviso_h']//6]-a[e['sensor']][e['correccion_operario_h']//6],.8)
    def test_alerta_sin_repetir_por_meses(self):
        n=1000;rep=np.zeros(n,dtype=int);h=np.arange(n)*6;p=np.tile([.01,.9,.09],(n,1));d=np.tile([.01,.99],(n,1))
        pairs=[None,('KM-1410','DEGRADACION_RODAMIENTO_MOTOR')]
        alerts=emitir_alertas(rep,h,p,d,pairs,.35,3)
        self.assertEqual(len(alerts),1);self.assertEqual(alerts[0]['hora'],12)
        short=emitir_alertas(rep[:100],h[:100],p[:100],d[:100],pairs,.35,3)
        self.assertEqual(alerts,short)

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Verificar))
    (ROOT/'datos'/'pruebas.json').write_text(json.dumps(dict(pruebas=result.testsRun,fallos=len(result.failures),errores=len(result.errors),ok=result.wasSuccessful()),indent=2))
    raise SystemExit(0 if result.wasSuccessful() else 1)
