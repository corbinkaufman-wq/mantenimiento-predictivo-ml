# Mantenimiento predictivo con ML y Power Automate

Proyecto de Corbin Caleb Kaufman Monzon que simula mantenimiento predictivo y abastecimiento anticipado: detectar degradación, revisar una alerta y anticipar el pedido de repuestos para reducir la espera con equipos detenidos.

## Qué abarca el proyecto

- **Datos y preparación:** generación de señales sintéticas de sensores, escenarios de degradación, características en ventanas temporales y separación cronológica de datos.
- **Machine learning:** entrenamiento y evaluación de modelos para estado, diagnóstico, tiempo hasta intervención y detección de anomalías.
- **Mantenimiento y abastecimiento:** simulación de revisión de alertas, pedidos, plazos de proveedores, recepción de repuestos, paradas, reparación y reinicio. Compara el proceso reactivo AS-IS con el proceso anticipado To-Be.
- **Plataforma visual:** mapa de planta, detalle de equipos y sensores, predicciones, bitácora, comparación de escenarios y resultados. La reproducción tiene controles de velocidad, pausas manuales y una línea de tiempo que se construye sin mostrar eventos futuros.
- **Notificaciones con Power Automate:** integración HTTP para convertir las alertas ML del visor en correos de Outlook con equipo, diagnóstico, indicador, repuesto y acción sugerida.
- **Registro de participantes por QR:** un QR abre Microsoft Forms; los asistentes escriben su correo y un flujo lo guarda en una tabla de Excel en OneDrive. El flujo de alertas consulta esa tabla e incorpora los participantes en CCO, manteniendo los destinatarios fijos en Para.

```mermaid
flowchart TD
    A[Datos sintéticos de sensores] --> B[Preparación y modelos ML]
    B --> C[Predicciones y alertas guardadas]
    C --> D[Visor y simulación AS-IS / To-Be]
    D -->|Alerta ML durante Play en To-Be| E[Power Automate: disparador HTTP]
    E --> F[Interpretar JSON y consultar destinatarios]
    F --> G[Outlook: correo de alerta]
    Q[QR de registro] --> H[Microsoft Forms]
    H --> I[Power Automate: registrar respuesta]
    I --> J[Excel en OneDrive]
    J --> F
```

## Modelos

- **Grupo A — ExtraTrees:** clasificadores para estado operacional y diagnóstico de equipo/modo de falla, y un regresor para estimar el tiempo hasta el límite de intervención.
- **Grupo B — Isolation Forest:** detector de anomalías entrenado con operación normal.

Las señales sintéticas se procesan en ventanas temporales. Los umbrales y la persistencia de las alertas se seleccionan en validación, con particiones cronológicas de entrenamiento, validación y prueba. La simulación compara AS-IS y To-Be. El pronóstico de tiempo es orientativo; no sustituye la revisión de la alerta.

## Demo

Abre `presentacion/ABRIR_PRESENTACION.html` en un navegador. Incluye los resultados compactos necesarios para reproducir los escenarios sin instalar Python. El visor reproduce predicciones guardadas; no ejecuta inferencia en vivo.

La línea de tiempo revela los eventos conforme avanza el reloj. Con «Pausa en hitos» activada, permanece detenido hasta reanudar manualmente.

## Integración con Power Automate

Para habilitar solicitudes de correo, copia `presentacion/config_demo.example.js` como `presentacion/config_demo.js`, configura la URL HTTP de tu flujo de Power Automate y establece `activo: true`. El archivo privado está excluido de Git. El flujo debe interpretar el cuerpo JSON y enviar `asunto` y `cuerpo_html`; `esquema_correo.json` define los campos. Los destinatarios se administran en Power Automate, no en el arreglo informativo `destinatarios`.

Solo cruzar una alerta ML durante Play en To-Be dispara la solicitud; los saltos manuales y los demás eventos no envían. Se evita repetir una alerta al pausar o retroceder; reiniciar o cambiar de caso rearma los envíos. Una solicitud completada no confirma la entrega: esta se verifica en el historial del flujo. La integración contempla dos flujos externos:

1. **Registro:** nueva respuesta de Forms → obtener detalles de la respuesta → agregar el correo a la tabla `Participantes` de `Participantes_ML.xlsx`.
2. **Alertas:** solicitud HTTP del visor → Parse JSON → leer la tabla de Excel → filtrar correos vacíos → normalizar espacios y mayúsculas → eliminar duplicados → enviar correo con Outlook. Los responsables permanecen en Para y los participantes registrados se agregan en CCO.

El registro no dispara correos de alerta: incorpora destinatarios para las próximas alertas ML. Los eventos de revisión, pedido, recepción y mantenimiento tampoco disparan correos por sí mismos.

El código del visor y el esquema JSON están incluidos. El formulario, el QR, el Excel, las conexiones de Outlook y los flujos se configuran en la cuenta de Microsoft 365; no se exportan ni se aprovisionan al clonar el repositorio. La recepción final se comprueba en el historial de Power Automate y en los buzones destinatarios.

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
