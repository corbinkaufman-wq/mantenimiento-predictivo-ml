const fs=require('fs'),http=require('http'),cp=require('child_process'),path=require('path'),os=require('os');
const base=__dirname;
const captures=[],errors=[];let browser,ws,server;const pending=new Map();let id=0;
const delay=ms=>new Promise(r=>setTimeout(r,ms));
function assert(ok,label){if(!ok)throw new Error(label);console.log('OK:',label);}
async function main(){
 server=http.createServer((req,res)=>{let body='';req.on('data',b=>body+=b);req.on('end',()=>{if(req.method==='POST'){const p=JSON.parse(body);captures.push(p);console.log('POST local:',p.caso,p.equipo,p.hora_alerta_h);}res.writeHead(200,{'Access-Control-Allow-Origin':'*','Content-Type':'application/json'});res.end('{"ok":true}');});});
 await new Promise(r=>server.listen(8766,'127.0.0.1',r));
 const profile=fs.mkdtempSync(path.join(os.tmpdir(),'chrome-ml-demo-'));
 browser=cp.spawn(process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new','--no-first-run','--no-default-browser-check','--remote-debugging-port=9333','--user-data-dir='+profile,'--window-size=1600,1000','about:blank'],{stdio:'ignore'});
 let tabs;for(let i=0;i<80;i++){try{tabs=await(await fetch('http://127.0.0.1:9333/json')).json();break;}catch{await delay(100);}}
 ws=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise(r=>ws.addEventListener('open',r));
 ws.addEventListener('message',e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(m.error):p.resolve(m.result);}else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text+': '+m.params.exceptionDetails.exception?.description);});
 const send=(method,params={})=>new Promise((resolve,reject)=>{const n=++id;pending.set(n,{resolve,reject});ws.send(JSON.stringify({id:n,method,params}));});
 const evaluate=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw new Error(r.exceptionDetails.exception?.description);return r.result.value;};
 await send('Runtime.enable');await send('Network.enable');
 // Defensa adicional: ninguna prueba puede invocar el flujo real.
 await send('Network.setBlockedURLs',{urls:['*powerplatform.com*','*logic.azure.com*']});
 const url='file://'+base.replaceAll(' ','%20')+'/ABRIR_PRESENTACION.html#caso=R04_A_12&t=241380&pol=TO_BE&v=mapa&sel=KM-1410&z=120';
 await send('Page.navigate',{url});
 for(let i=0;i<100;i++){if(await evaluate("typeof S!=='undefined' && document.getElementById('caso')?.options.length===38"))break;await delay(100);}
 await evaluate("window.requestAnimationFrame=()=>0;window.DEMO_CORREO={activo:true,modo:'power_automate',url:'http://127.0.0.1:8766/alerta',destinatarios:[]};");await delay(100);
 assert(await evaluate("S.caso.id==='R04_A_12'&&S.t===241380&&S.pol==='TO_BE'&&S.sel==='KM-1410'"),'hash y visor cargados sin cambios');
 // Arrastre y pasos de reloj no disparan correo.
 await evaluate("setT(primeraAlerta(S.caso).alerta_h+6);setT(primeraAlerta(S.caso).alerta_h-6);$('b24').click();");
 await delay(100);assert(captures.length===0,'sin correo por arrastre o +24');
 await evaluate("setT(primeraAlerta(S.caso).alerta_h-1);$('autoP').checked=true;$('bPlay').click();tick(1000);tick(1250);");
 await delay(600);assert(captures.length===1,'un POST local al cruzar alerta en PLAY');
 const p=captures[0];assert(p.grupo==='A'&&p.valor_indicador!==null&&p.horas_estimadas!==null&&p.leyenda==='Simulación académica con datos sintéticos'&&p.asunto&&p.cuerpo_html,'payload completo A');
 assert(await evaluate("!S.play && !!avisoPendiente && $('toast').style.display==='block'"),'pausa de aviso');
 const snapshot=await evaluate("JSON.stringify(payloadCorreo(S.caso,primeraAlerta(S.caso)))");assert(JSON.stringify(p)===snapshot,'payload recibido idéntico a window.DATOS');
 await evaluate("document.dispatchEvent(new KeyboardEvent('keydown',{key:' ',code:'Space',bubbles:true}));tick(2000);tick(2250);tick(2500);");
 await delay(100);assert(captures.length===1,'sin duplicado al continuar por teclado');
 await evaluate("S.play=false;cerrarAviso(false);$('bPlay').click();tick(3000);tick(3250);");await delay(100);assert(captures.length===1,'sin duplicado al volver a PLAY después de la alerta');
 await evaluate("S.play=false;reiniciarCorreo();setT(primeraAlerta(S.caso).alerta_h-1);$('bPlay').click();tick(4000);tick(4250);");await delay(200);assert(captures.length===2,'reinicio explícito rearma envío');
 await evaluate("cerrarAviso(false);S.play=false;setPol('AS_IS');setT(primeraAlerta(S.caso).alerta_h-1);$('bPlay').click();tick(5000);tick(5250);");await delay(100);assert(captures.length===2,'AS-IS no envía');
 await evaluate("cargarCaso('R00_B_06');setPol('TO_BE');setT(primeraAlerta(S.caso).alerta_h-1);$('bPlay').click();tick(6000);tick(6250);");await delay(200);assert(captures.length===3&&captures[2].grupo==='B'&&captures[2].horas_estimadas===null&&captures[2].tipo_indicador.includes('Índice'),'B envía índice sin inventar RUL');
 await evaluate("cargarCaso('CAL_R02');$('bPlay').click();tick(7000);tick(7250);");await delay(100);assert(captures.length===3,'calibración sin alerta ML no envía');
 // Temporizadores reales y lapso B.
 await evaluate("cargarCaso('R00_B_06');setPol('AS_IS');const stop=eventosDe(S.caso,S.pol).find(e=>e.tipo==='parada'&&e.eq===S.caso.foco);S.t=stop.h-1;iniciarPlay();tick(8000);tick(8250);");
 assert(await evaluate("$('toast').textContent.includes('Equipo V-1410 fuera de servicio ·')&&/\\d+,\\d días/.test($('toast').textContent)"),'aviso B con duración total y decimal');
 const shot=await send('Page.captureScreenshot',{format:'png'});fs.writeFileSync('/tmp/demo_ml_aviso.png',Buffer.from(shot.data,'base64'));
 await delay(10300);assert(await evaluate('!S.play && !!avisoPendiente'),'permanece pausado después de 10 segundos');
 await evaluate("document.body.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));document.dispatchEvent(new KeyboardEvent('keydown',{key:'a',bubbles:true}));");
 assert(await evaluate('!S.play && !!avisoPendiente'),'fondo y tecla accidental no reanudan');
 await evaluate("S.play=false;cargarCaso('R04_A_12');setPol('AS_IS');const stopA=eventosDe(S.caso,S.pol).find(e=>e.tipo==='parada'&&e.eq===S.caso.foco);setT(stopA.h);");
 assert(await evaluate("$('toast').textContent.includes('Planta detenida ·')"),'arrastre muestra parada A');
 await delay(4000);assert(await evaluate("$('toast').style.display==='block'"),'aviso manual visible después de 4 segundos');
 await delay(4300);assert(await evaluate("$('toast').style.display==='none' && !S.play"),'aviso manual termina a los 8 segundos sin reproducir');
 // Fallo de red controlado, sin flujo real.
 await evaluate("window.DEMO_CORREO.url='http://127.0.0.1:1/alerta';cargarCaso('R04_A_12');setPol('TO_BE');setT(primeraAlerta(S.caso).alerta_h-1);iniciarPlay();tick(9000);tick(9250);");await delay(400);
 assert(await evaluate("$('demoCorreoEstado').textContent.includes('no enviado')"),'error de red no rompe visor');
 await evaluate("window.DEMO_CORREO.activo=false;S.play=false;setT(primeraAlerta(S.caso).alerta_h-1);iniciarPlay();tick(10000);tick(10250);");await delay(100);assert(captures.length===3,'desactivar modo correo impide envío');
 // Todas las alertas del escenario, incluidos equipos de contexto, y exclusión de otros hitos.
 const antes=captures.length;
 const esperado=await evaluate("window.DEMO_CORREO={activo:true,modo:'power_automate',url:'http://127.0.0.1:8766/alerta'};cargarCaso('R04_A_12');setPol('TO_BE');alertasML(S.caso).filter(j=>j.alerta_h>H0()&&j.alerta_h<=H1()).length");
 await evaluate("(async()=>{for(const j of alertasML(S.caso).filter(j=>j.alerta_h>H0()&&j.alerta_h<=H1())){S.play=false;setT(j.alerta_h-1);iniciarPlay();tick(11000);tick(11250);await new Promise(r=>setTimeout(r,100));}})()");
 assert(captures.length===antes+esperado,'cada alerta ML de R04_A_12 produce correo, incluidos A y B');
 assert(new Set(captures.slice(antes).map(p=>p.equipo)).size===esperado,'correos para todos los equipos con alerta dentro de la ventana');
 await evaluate("correoAlCruzar(H0(),H1())");
 assert(captures.length===antes+esperado,'volver a cruzar alertas no duplica envíos');
 await evaluate("(async()=>{for(const e of eventosDe(S.caso,'TO_BE').filter(e=>e.tipo!=='alerta'))await correoAlCruzar(e.h-0.01,e.h);})()");
 assert(captures.length===antes+esperado,'revisión, pedido, recepción y mantenimiento no generan correos adicionales');
 await evaluate("reiniciarCorreo();correoAlCruzar(H0(),H1())");
 assert(captures.length===antes+2*esperado,'procesa varias alertas cruzadas en un mismo avance');
 await send('Network.setBlockedURLs',{urls:['*powerplatform.com*','*logic.azure.com*','*config_demo.js*']});
 await send('Page.navigate',{url});await send('Page.reload',{ignoreCache:true});await delay(700);
 assert(await evaluate("typeof S!=='undefined'&&S.caso.id==='R04_A_12'&&window.DEMO_CORREO?.activo===false"),'visor funciona sin config_demo.js');
 if(errors.length)console.log('EXCEPCIONES:',JSON.stringify(errors));assert(errors.length===0,'sin excepciones JavaScript');
 fs.writeFileSync('/tmp/demo_ml_payloads.json',JSON.stringify(captures,null,2));
 console.log('PRUEBAS COMPLETAS. Ningún correo real enviado.');
}
main().catch(e=>{console.error('FALLO',e);process.exitCode=1;}).finally(()=>{if(ws)ws.close();if(browser)browser.kill();if(server)server.close();});
