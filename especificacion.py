"""Transcripción trazable de los dos PDF. Sin equipos adicionales."""
from pathlib import Path
ROOT = Path(__file__).resolve().parent
# nombre: [nominal, desviación de ruido asumida, grupo, unidad, límite, dirección]
SENSORES = {}
def sensor(nombre, nominal, sd, grupo, unidad, limite=None, direccion='max'):
    SENSORES[nombre] = dict(nominal=nominal,ruido_sd=sd,grupo=grupo,unidad=unidad,limite=limite,direccion=direccion,
        fuente='PROCESO_ML, tablas 3.1/3.2 o secciones 1/2/4/5',supuesto='desviación de ruido')
for nombre,n,sd,u,lim,d in [
 ('KT1410_EGT_C',537,.5,'C',595,'max'),('KT1410_EGT_spread_C',14,.4,'C',55,'max'),
 ('KT1410_vib_eje_um',24,.6,'um',100,'max'),('KT1410_temp_cojinete_C',76,.4,'C',121,'max'),
 ('KM1410_vib_mms',1.8,.04,'mm/s',7.1,'max'),('KM1410_temp_cojinete_C',64,.3,'C',95,'max'),
 ('KM1410_temp_estator_C',88,.4,'C',145,'max'),('KM1410_desbal_corriente_pct',.6,.03,'%',5,'max'),
 ('K1410_fuga_DGS_Nm3h',1.8,.04,'Nm3/h',10,'max'),('K1410_vib_eje_um',22,.5,'um',95,'max'),
 ('K1410_temp_empuje_C',74,.4,'C',120,'max'),('K1410_margen_surge_pct',18.5,.1,'%',5,'min'),
 ('K1420_vib_eje_um',23,.5,'um',95,'max'),('K1420_temp_empuje_C',75,.4,'C',120,'max'),
 ('K1420_eficiencia_pol_pct',81.8,.07,'%',None,'min'),
 ('K1430_temp_empuje_C',78,.4,'C',120,'max'),('K1430_vib_eje_um',25,.5,'um',95,'max'),
 ('K1430_fuga_DGS_Nm3h',2.1,.04,'Nm3/h',11,'max'),('K1430_margen_surge_pct',17,.1,'%',5,'min'),
 ('FinFan_factor_UA',1,.002,'factor',None,'min'),('FinFan_vib_ventilador_mms',2.1,.04,'mm/s',7.1,'max'),
 ('FinFan_temp_reductor_C',62,.3,'C',95,'max'),('E1424_approach_dT_C',2.7,.04,'C',None,'max'),
 ('E1421_24_dP_total_bar',2.6,.01,'bar',None,'max'),('E1405_dP_tubos_bar',.8,.005,'bar',1.8,'max'),
 ('E1405_pinch_dTmin_C',2.8,.04,'C',None,'max'),('E1405_tasa_termica_Ch',.25,0,'C/h',15,'max'),
 ('E1405_T_salida_GNL_C',-164.7,.03,'C',None,'max'),('FV1405_desv_posicionador_pct',.3,.03,'%',5,'max'),
 ('FV1405_temp_empaquetadura_C',-15,.2,'C',-60,'min'),('FV1405_apertura_pct',64,.1,'%',None,'max'),
 ('TKLNG_estratificacion_dT_C',.35,.015,'C',2,'max'),('TKLNG_P_domo_Bara',1.09,.001,'Bara',1.29,'max'),
 ('TKLNG_tasa_BOG_pct_dia',.055,.001,'%/dia',.14,'max')]:sensor(nombre,n,sd,'A',u,lim,d)
for nombre,n,sd,u,lim in [
 ('V1410_dP_demister_bar',.04,.002,'bar',.25),('V1410_nivel_bota_pct',12,.3,'%',80),
 ('V1412_nivel_bota_pct',15,.3,'%',80),('V1412_dP_demister_bar',.045,.002,'bar',None),
 ('V1403_dP_demister_bar',.06,.002,'bar',.30),('V1403_nivel_interfase_pct',50,.3,'%',90),
 ('F1410_dP_filtro_bar',.18,.004,'bar',1.2),('F1410_arrastre_aceite_ppm',.5,.04,'ppm',None),
 ('AI1405_deriva_calibracion_pct',.35,.03,'%',6)]:sensor(nombre,n,sd,'B',u,lim)
for compuesto,valor in [('C2H4',35.37),('CH4',31.11),('N2',17.41),('C3H8',12.48),('C2H6',3.63)]:
    sensor('AI1405_'+compuesto+'_mol_pct',valor,.008,'B','% mol')
# Variables explícitas en corrientes y ecuaciones del documento.
for nombre,n,sd,grupo,u in [
 ('T_amb_C',21,0,'AB','C'),('factor_carga',1,0,'AB','factor'),('GN_flujo_kgh',540690,0,'A','kg/h'),
 ('MR_flujo_kgh',1534770,0,'A','kg/h'),('GN_P_entrada_Bara',65.2,.01,'A','Bara'),
 ('GNL_P_salida_Bara',64.4,0,'A','Bara'),('KT1410_potencia_MW',80.5,.05,'A','MW'),
 ('KM1410_potencia_MW',14.5,.04,'A','MW'),('KT1410_combustible_kgh',18400,10,'A','kg/h'),
 ('E1410_T_salida_MR_C',29,.08,'A','C'),('E1411_T_salida_MR_C',29,.08,'A','C'),
 ('E1420_T_salida_MR_C',29,.08,'A','C'),('K1410_T_descarga_C',62.6,.08,'A','C'),
 ('K1420_T_descarga_C',58,.08,'A','C'),('K1430_T_descarga_C',83.4,.08,'A','C'),
 ('K1430_P_descarga_Bara',58.5,.01,'A','Bara'),('E1424_T_salida_MR_C',-33.5,.04,'A','C'),
 ('V1403_fraccion_vapor',.42075,.0003,'AB','fraccion'),('EnPI_kWh_tGNL',179,0,'A','kWh/t')]:sensor(nombre,n,sd,grupo,u)

MODOS=[]
def modo(id,equipo,grupo,perfil,efectos,intervencion,material=None,horas=(12,24)):
    MODOS.append(dict(id=id,equipo=equipo,grupo=grupo,perfil=perfil,efectos=efectos,
       intervencion=intervencion,material=material,reparacion_h=list(horas),
       fuente='PROCESO_ML sección 5',supuesto='intervención, asignación de pieza y duración; piezas solo de LEAD_TIME'))
modo('FOULING_COMPRESOR_AXIAL','KT-1410','A','lineal',{'KT1410_EGT_C':31},'Lavado axial',horas=(12,24))
modo('COQUIZACION_BOQUILLA_COMBUSTOR','KT-1410','A','exp',{'KT1410_EGT_spread_C':28,'KT1410_EGT_C':9,'KT1410_vib_eje_um':14},'Sustituir boquillas','KT_BOQUILLAS',(48,96))
modo('DEGRADACION_RODAMIENTO_MOTOR','KM-1410','A','exp',{'KM1410_vib_mms':3.4,'KM1410_temp_cojinete_C':22.5,'KM1410_temp_estator_C':12,'KM1410_desbal_corriente_pct':1.9},'Sustituir cojinete','KM_COJINETE',(24,48))
modo('DESGASTE_SELLO_SECO_DGS','K-1410','A','exp',{'K1410_fuga_DGS_Nm3h':4.4,'K1410_temp_empuje_C':5,'K1410_vib_eje_um':4.5},'Sustituir cartucho DGS','K1_DGS',(36,72))
for tag,vib,eff,td,te in [('K1410',42,3.9,5.2,14),('K1420',44,4.2,5.8,16)]:
    efectos={tag+'_vib_eje_um':vib,tag+'_T_descarga_C':td,tag+'_temp_empuje_C':te}
    if tag=='K1420':efectos[tag+'_eficiencia_pol_pct']=-eff
    modo('DESBALANCEO_ROTOR_COMPRESOR',tag[:1]+'-'+tag[1:],'A','exp',efectos,'Cambio por rotor balanceado', 'K1_ROTOR' if tag=='K1410' else 'K2_ROTOR',(72,120))
modo('DESGASTE_COJINETE_EMPUJE','K-1430','A','exp',{'K1430_temp_empuje_C':30.5,'K1430_margen_surge_pct':-6.8,'K1430_vib_eje_um':26,'K1430_fuga_DGS_Nm3h':1.8},'Sustituir cojinete axial','K3_COJINETE',(48,96))
modo('ENSUCIAMIENTO_ALETAS_FINFAN','E-1410/11/20','A','lineal',{'FinFan_factor_UA':-.18,'FinFan_vib_ventilador_mms':3,'FinFan_temp_reductor_C':19.5},'Limpiar aletas',horas=(12,24))
modo('ARRASTRE_ACEITE_KETTLE_C3','E-1421–1424','A','lineal',{'E1424_approach_dT_C':2.8,'E1421_24_dP_total_bar':.35,'E1424_T_salida_MR_C':2.8,'E1405_pinch_dTmin_C':.7},'Limpiar E-1424 e inspeccionar',horas=(24,48))
modo('CONGELAMIENTO_TRAZAS_CO2_MCHE','E-1405','A','exp',{'E1405_dP_tubos_bar':.62,'E1405_pinch_dTmin_C':2.7,'E1405_T_salida_GNL_C':3.4,'K1430_P_descarga_Bara':.45},'Descongelamiento controlado sin reemplazo',horas=(36,72))
modo('STICTION_VALVULA_CRIOGENICA','FV-1405','A','cuadratico',{'FV1405_desv_posicionador_pct':3,'FV1405_temp_empaquetadura_C':-29},'Revisar y cambiar kit','FV_KIT',(12,24))
modo('ESTRATIFICACION_TERMICA_ROLLOVER','TK-LNG','A','lineal',{'TKLNG_estratificacion_dT_C':1.05,'TKLNG_tasa_BOG_pct_dia':.048,'TKLNG_P_domo_Bara':.095},'Mezcla controlada e inspección, sin reemplazo asumido',horas=(12,36))
modo('ENSUCIAMIENTO_DEMISTER_LP','V-1410','B','lineal',{'V1410_dP_demister_bar':.135,'V1410_nivel_bota_pct':36},'Sustituir malla demister','V1_DEMISTER',(8,16))
modo('ARRASTRE_LIQUIDO_INTERETAPA','V-1412','B','exp',{'V1412_nivel_bota_pct':40,'V1412_dP_demister_bar':.11},'Inspección y sustitución de demister','V2_DEMISTER',(8,16))
modo('DERIVA_INTERFASE_Y_DEMISTER','V-1403','B','lineal',{'V1403_dP_demister_bar':.145,'V1403_nivel_interfase_pct':27,'V1403_fraccion_vapor':.008},'Sustituir demister y ajustar interfase','V3_DEMISTER',(8,20))
modo('COLMATACION_FILTRO_COALESCEDOR','F-1410A/B','B','exp',{'F1410_dP_filtro_bar':.62,'F1410_arrastre_aceite_ppm':3.8},'Cambiar cartuchos','F_CARTUCHO',(4,8))
modo('DERIVA_CROMATOGRAFO_MR','AI-1405','B','lineal',{'AI1405_deriva_calibracion_pct':3.8,'AI1405_N2_mol_pct':-.85,'AI1405_C2H4_mol_pct':.70,'AI1405_CH4_mol_pct':.15},'Revisar módulo y calibrar; se asume sustitución','AI_MODULO',(4,12))
# Lead times de repuestos, nunca los del equipo completo. Mes = 30 días asumidos.
MATERIALES={}
def pieza(id,tag,nombre,opciones,pagina,usado=True):
    MATERIALES[id]=dict(equipo=tag,nombre=nombre,opciones=opciones,pagina_lead_time=pagina,
        usado_en_modos=usado,stock_inicial=1,stock_objetivo=1,fuente='LEAD_TIME_EQUIPOS.pdf')
def sem(a,b):return [a*168,b*168]
def mes(a,b):return [a*720,b*720]
pieza('KT_BOQUILLAS','KT-1410','Boquillas / paquete Hot Gas Path',{'OEM':mes(12,18),'terceros':sem(2,6)},1)
pieza('KM_COJINETE','KM-1410','Cojinetes especializados',{'base':sem(10,22)},1)
pieza('K1_DGS','K-1410','Cartucho sello seco DGS',{'base':sem(20,34)},2)
pieza('K1_ROTOR','K-1410','Rotor balanceado',{'base':sem(26,42)},2)
pieza('K2_ROTOR','K-1420','Rotor y diafragmas',{'base':sem(26,42)},2)
pieza('K2_COJINETE','K-1420','Cojinetes radiales/axiales',{'base':sem(10,22)},2,False)
pieza('K3_COJINETE','K-1430','Cojinete axial',{'base':sem(10,22)},3)
pieza('K3_DGS','K-1430','Cartucho DGS',{'base':sem(20,34)},3,False)
pieza('FF_HAZ','E-1410/11/20','Haz de tubos aletados',{'base':sem(10,22)},3,False)
pieza('FF_VENTILADOR','E-1410/11/20','Conjunto ventilador y motor',{'base':sem(2,3)},3,False)
pieza('KETTLE_TUBOS','E-1421–1424','Tubería o haz U-tube',{'base':sem(8,16)},3,False)
pieza('FV_KIT','FV-1405','Kit de empaquetadura, asientos, sellos y bujes',{'base':sem(10,26),'local':sem(10,12)},4)
pieza('TK_INSTRUMENTACION','TK-LNG','PSV, reguladores e instrumentación térmica',{'base':sem(8,16)},5,False)
for id,tag,pag in [('V1_DEMISTER','V-1410',5),('V2_DEMISTER','V-1412',6),('V3_DEMISTER','V-1403',6)]:
    opciones={'base':sem(4,6),'especial':sem(10,22)}
    if tag=='V-1410':opciones['expres']=sem(2,2)
    pieza(id,tag,'Malla demister',opciones,pag)
pieza('F_CARTUCHO','F-1410A/B','Cartuchos coalescedores',{'OEM':sem(6,8),'especializado':sem(8,16),'compatible':sem(1,2)},7)
pieza('AI_MODULO','AI-1405','Componentes analíticos / módulo cromatografía',{'base':sem(8,10)},7)
CONFIG=dict(version='2.0',semilla=20261203,replicas=12,horas=8760,
    inicio='2025-01-01T00:00:00',cortes_h=[5832,7296],ventanas_h=[6,24,72],
    duracion_degradacion_h=[190,320],episodios_anuales={'A':13,'B':6},
    preparacion_h=[4,16],reinicio_h=[2,8],revision_reserva_h=336,
    stock_inicial=1,stock_objetivo=1,
    politica_proveedor='primera opción de cada pieza; alternativas solo sensibilidad explícita',
    lead_time_interpretacion='total pedido-a-disponibilidad; incluye transporte, sin sumarlo dos veces',
    grupos_paran_planta=['A'],distribucion_tiempos='uniforme entera dentro del rango',
    ruido_autocorrelacion=.65,ruido_severidad=.015,
    fuente_stock_reparacion='supuestos académicos; iguales en AS-IS y To-Be')

# Escenario pedagógico autorizado: tiempos de degradación ampliados, no plazos de proveedor.
CONFIG.update(version='3.0',semilla=20261204,paso_h=6,ventanas_h=[36,144,432],
    margen_h=168,multiplicador_duracion=3,revision_reserva_h=20000,stock_inicial=0,stock_objetivo=0)

for _obsoleto in ('duracion_degradacion_h','episodios_anuales','revision_reserva_h'):
    CONFIG.pop(_obsoleto,None)
CONFIG['regla_duracion']='max(960, 3*(lead_max + 168 + 16 + reparacion_max + 8)) * U(1,1.15), redondeado a 6 h'
CONFIG['politica_inventario']='Stock inicial cero en ambas políticas; compra por demanda, sin reposición automática adicional.'

CONFIG.update(version='4.0')
