# Mantenimiento predictivo con ML

Proyecto de Corbin Caleb Kaufman Monzon que simula mantenimiento predictivo y abastecimiento anticipado: detectar degradación, revisar una alerta y anticipar el pedido de repuestos para reducir la espera con equipos detenidos.

## Modelos

- **Grupo A — ExtraTrees:** clasificadores para estado operacional y diagnóstico de equipo/modo de falla, y un regresor para estimar el tiempo hasta el límite de intervención.
- **Grupo B — Isolation Forest:** detector de anomalías entrenado con operación normal.

Las señales sintéticas se procesan en ventanas temporales. Los umbrales y la persistencia de las alertas se seleccionan en validación, con particiones cronológicas de entrenamiento, validación y prueba. La simulación compara AS-IS y To-Be. El pronóstico de tiempo es orientativo; no sustituye la revisión de la alerta.

## Demo

Abre `presentacion/ABRIR_PRESENTACION.html` en un navegador. Incluye los resultados compactos necesarios para reproducir los escenarios sin instalar Python. El visor reproduce predicciones guardadas; no ejecuta inferencia en vivo.

La línea de tiempo revela los eventos conforme avanza el reloj. Con «Pausa en hitos» activada, permanece detenido hasta reanudar manualmente.

Para habilitar solicitudes de correo, copia `presentacion/config_demo.example.js` como `presentacion/config_demo.js`, configura la URL HTTP de tu flujo de Power Automate y establece `activo: true`. El archivo privado está excluido de Git. El flujo debe interpretar el cuerpo JSON y enviar `asunto` y `cuerpo_html`; `esquema_correo.json` define los campos. Los destinatarios se administran en Power Automate, no en el arreglo informativo `destinatarios`.

Solo cruzar una alerta ML durante Play en To-Be dispara la solicitud; los saltos manuales y los demás eventos no envían. Se evita repetir una alerta al pausar o retroceder; reiniciar o cambiar de caso rearma los envíos. Una solicitud completada no confirma la entrega: esta se verifica en el historial del flujo. El registro opcional por QR requiere configurar Microsoft Forms, la tabla de destinatarios y los flujos externos; esas configuraciones no se incluyen aquí.

## Reproducir el procesamiento

Entorno de referencia: Python 3.13. Desde la raíz del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements_ml.txt
python preparar_datos.py
python entrenar_ml.py
python entrenar_ml_B.py
python evaluar_abastecimiento.py
python verificar.py
python presentacion/exportar_presentacion.py
```

En Windows, activa el entorno con `.venv\Scripts\Activate.ps1`. Los datos completos, modelos y resultados se generan localmente y no se versionan. Los parámetros necesarios están en `especificacion.py`; no se requieren los documentos PDF originales para ejecutar el código.

Para verificar el visor con un receptor local, usa Node.js 22 o posterior y Google Chrome:

```bash
node presentacion/verificar_demo.cjs
```

La prueba bloquea los dominios del flujo real y usa los puertos locales 8766 y 9333. En macOS utiliza la ruta habitual de Chrome; en otros sistemas define `CHROME_PATH` con la ruta al ejecutable.

## Alcance y asistencia

Es una simulación académica con datos sintéticos, no una validación sobre una planta real. Los resultados dependen de los escenarios y supuestos de generación.

**Autor y responsable:** Corbin Caleb Kaufman Monzon.

**Asistencia de Codex:** modificaciones del visor, envío de solicitudes para las alertas ML del escenario, corrección de pausas, simplificación visual, línea de tiempo progresiva, pruebas locales, orientación para conectar Forms y Power Automate, y preparación de este repositorio. Esta asistencia no incluye atribuirse la generación original de datos ni el entrenamiento o ajuste de los modelos.
