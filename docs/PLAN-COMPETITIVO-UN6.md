# Camino Ninja · Plan del competitivo de Narutimate Online

Documento de diseño para una implementación futura en Tourney, PC y Android. «Camino Ninja» es el nombre propuesto. Ninguna fase se considera implementada por estar descrita aquí.

## Seguimiento por sesiones

**Próxima sesión — 3.4 · Validación PC y Temporada 0.** La prueba FT3 entre redes distintas fue satisfactoria. Revisar las incidencias pendientes y preparar la Temporada 0.

Al comenzar, revisar el registro, el estado de ambos repositorios y sus instrucciones. Al terminar, marcar con `[x]` cada tarea verificada, actualizar la próxima sesión y registrar fecha, archivos o revisión, pruebas, limitaciones y siguiente paso. Si falta una prueba, dejar la casilla abierta e indicar «Implementado, pendiente de prueba» con el caso exacto. Marcar una sesión **Hecha** cuando se cumplan sus criterios. Conservar el progreso parcial sin repetir pasos ya comprobados.

### Sesión 0 · Preparación — Hecha

- [x] Documentar alcance, decisiones, propuestas y pruebas de Camino Ninja.
- [x] Crear y verificar el [fondo competitivo](../assets/Banner_Menu/competitivo_5_aldeas.png). Su integración corresponde a la sesión 1.2.
- [x] Dividir la ejecución en sesiones y habilitar el registro de cierre.

### Etapa 1 · Rangos e interfaz

- [x] **1.1 · Reglas y puntuación en Tourney — Hecha.** Inventariar UN6, separar PC, MMR y saldo, concretar posicionamiento, ascenso y descenso. Validar con datos simulados los ejemplos de Elo y fronteras de rango. Cubrir comprobaciones 1 y 6 del apartado 8 en lo relativo a puntuación.
- [x] **1.2 · Camino Ninja en PC — Hecha.** Integrar menú, fondo, ficha de rango y progreso en Acordeón y Storm. Comprobar idiomas, resoluciones, teclado, ratón, mando y vuelta al menú. Mantener la búsqueda inactiva hasta que tenga servicio.
- [x] **1.2.1 · Insignias competitivas — Hecha.** [Once insignias](../previews/insignias-competitivas.png), estrellas por división (III, II, I equivalen a una, dos y tres), [guía de PC](../previews/camino-ninja-1.2.1.png) y [distintivo público en el perfil](../previews/perfil-insignia.png). La guía sigue las reglas de temporada 0, con 300 PC por rango y 100 por división.
- [x] **1.3 · Perfiles y tablas — Hecha.** Validar clasificación mundial, país, aldea, equipos de aldeas, historial, privacidad y jugadores sin clasificar. Cambiar de origen no debe alterar puntos ni rivales.

### Etapa 2 · Cola y aceptación

- [x] **2.1 · Cola mundial en Tourney — Hecha en local.** Verificar la comprobación 2 con solicitudes concurrentes. Probar que las cuentas duplicadas y UN5 se rechazan, y que reservas y desconexiones no inflan los contadores.
- [x] **2.1.1 · PostgreSQL y SQLite — Hecha en local.** Documentar la configuración del servidor, coordinar reservas y retos y verificar concurrencia en ambos motores.
- [x] **2.2 · Búsqueda y oferta en PC.** Hecha en local con dos clientes y mediciones simuladas.

### Etapa 3 · Conexión y resultados

- [ ] **3.1 · Selección de ruta. Implementado, pendiente de prueba entre redes.** Completar la comprobación 3 para Netplay, P2P y ZeroTier con mediciones reales por pareja. Probar ampliación voluntaria, límites mutuos y recuperación ante fallo.
- [ ] **3.1.1 · Sin acceso al relay original.** Protocolo 4 desplegado en Tourney. Pendiente comprobar la oferta estimada con dos clientes sin ruta directa.
  - [x] Oferta P2P, aceptación mutua y segunda medición con dos jugadores.
- [ ] **3.2 · Series FT3. Serie real verificada, quedan casos de fallo.** Completar la comprobación 5 con cuentas de prueba.
  - [x] Validación del marcador compartido y de los seis marcadores, duplicados y concurrencia en SQLite y PostgreSQL.
  - [x] Dos launchers de prueba con teclado y mando virtual, procesos de juego simulados y servidor local.
  - [ ] Confirmar dos partidas reales consecutivas, desempate, cierre de emulador y caída de red en dos equipos.
- [x] **3.3 · Temporadas y recompensas en simulación.** Tourney incorpora la migración 0057 y el comando de administración `un6_season`. Véase `UN6-TEMPORADAS.md` en Tourney. Se ensayaron el cierre repetido, la clasificación, el reinicio parcial y las sanciones. Quedan pendientes confirmar los importes finales, los títulos y las reglas antes de activar premios reales.
- [x] **3.3.1 y 3.3.2 · Catálogo local.** [84 casillas y 12 variantes](un6/personajes.md).
- [x] **3.3.3 · Banlist en Tourney.** Implementada para el catálogo inicial. Confirmar migraciones 0058 y 0059 en producción antes de integrar.
- [x] **3.3.4 · Apoyos. Hecha.** [84 posiciones](un6/apoyos.tsv) verificadas en 42 parejas con mandos virtuales. Ambos cursores en Nenhum antes de confirmar.
- [x] **3.3.5 · Escenarios locales. Hecha.** Se recorrieron 35 mapas en PCSX2 y se verificaron visualmente las seis [opciones competitivas](un6/README.md#335--escenarios). Prueba de selección coincidente con dos núcleos simulados.
- [x] **3.3.6 · Selector competitivo. Hecha en local.** Camino Ninja → Elegir personaje. Consulta autenticada a `/api/netplay/ranked/un6/characters/`, retratos por ID y elección temporal mientras el panel esté abierto. No modifica las peleas.
- [x] **3.3.7 · Alineación. Hecha en local.** Cinco posiciones ordenadas por cuenta de Discord, con repetición. [Uso y validación](un6/README.md#alineación-competitiva). Pendiente desplegar la migración 0060 de Tourney y verificar la sesión de producción.
- [x] **3.3.8 · Sincronización. Hecha en local.** [Protocolo 7](un6/README.md#sincronización-338). Alineaciones y mapas fijos. Selección automática en la primera pelea.
- [x] **Validación remota 3.3.8.** Arranque confirmado durante la serie FT3 entre redes distintas.
- [x] **3.3.9 · Restricciones competitivas. Hecha en local.** [Control de entradas](un6/README.md#restricciones-339) en la apertura automática y bloqueo de Start en NetPad.
- [x] **3.3.10 · Recarga entre peleas. Hecha en local.** [Protocolo 8](un6/README.md#recarga-3310). Cada resultado confirmado abre un nuevo intento salvo al alcanzar tres victorias. El empate repite personajes y escenario.
- [x] **3.3.11 · Validación FT3 completada.** El usuario confirmó el funcionamiento de la serie tras corregir la lectura de vida en 0x12.
- [ ] **3.4 · Validación PC y Temporada 0.**
  - [x] **3.4.1 · Administración de temporadas.** Gestión desde Django Admin y avisos en el launcher. Despliegue pendiente.
  - [x] Búsqueda rápida UN6. Reserva al entrar el segundo jugador compatible, consultas cada segundo y finalización anticipada de mediciones completas. Validada localmente con dos clientes UDP. Pendiente medir entre redes.
  - [x] Serie FT3 PC ↔ PC entre redes distintas confirmada por el usuario.
  - [ ] Completar el registro técnico de la comprobación 7 y revisar incidencias.
  - [ ] Evaluar las métricas de Temporada 0 según la comprobación 8.
- [ ] **3.5 · Android y juego cruzado.** Coordinar con el plan móvil y completar la comprobación 7 para PC ↔ Android y Android ↔ Android. Registrar cada combinación por separado y habilitar únicamente las verificadas.

### Registro de cierre

| Fecha | Sesión | Estado y evidencia | Continuación |
|---|---|---|---|
| 2026-12-20 | 0 | Hecha. Plan organizado en este archivo. Fondo PNG verificado con ImageMagick, 1672 × 941. | 1.1. Implementación pendiente. |
| 2026-12-20 | 1.1 | Hecha en Tourney. 255 pruebas aprobadas en cada entorno, Python 3.8.10 con Django 4.2.30 y Python 3.14.10 con Django 5.2.18. Pasaron check, makemigrations --check --dry-run y migrate --plan. Simulación en memoria con semilla 42, 12 jugadores, 50 rondas y 300 series, 300 victorias y 300 derrotas. | 1.2. Sin despliegue ni conexión a resultados reales. |
| 2026-12-20 | 1.2 | Hecha. Integración de menú y ficha en launcher.py, launcher_ranked.py, i18n.py y listas de recursos de Windows y AppImage. 301 pruebas del launcher aprobadas, incluidos test_menu_structure.py y test_launcher_ranked.py. [Captura con datos de ejemplo](../previews/camino-ninja-1.2.png). | 1.3. Buscar partida queda deshabilitado. |
| 2026-12-20 | 1.2.1 | Hecha. 303 pruebas del launcher y 20 de Tourney en cada entorno Django 4.2.30 y 5.2.18. En Linux se verificaron las 30 divisiones con datos locales en Acordeón y Storm a 980 × 560 y 1600 × 920, teclado, ratón y mando virtual SDL. Se comprobó el perfil propio y el de otro jugador con estadísticas privadas. | 1.3. Pendientes despliegue en Tourney, Windows nativo y mando físico. Sin distribuciones. |
| 2026-12-20 | 1.3 | Hecha en local. [Tablas](../previews/tablas-un6-1.3.png), [equipos](../previews/equipos-un6-1.3.png), [historial](../previews/historial-un6-1.3.png) y [perfil](../previews/perfil-un6-1.3.png) con datos de prueba. 305 pruebas del launcher y 259 de home en cada entorno de Tourney. | 2.1. Pendiente desplegar Tourney y aplicar la migración 0053. |
| 2026-12-20 | 2.1 | Cola de prueba en home/un6_queue.py, models.py, launcher_social.py, DJBase/urls.py y migración 0054_un6_queue. En ambos entornos pasaron 265 pruebas de home, check, makemigrations --check --dry-run, migrate --plan y una prueba adicional con clientes API concurrentes y SQLite en archivo. | 2.2. Sin despliegue, launcher sin cambios. |
| 2026-12-20 | 2.1.1 | Tourney, AGENTS.md, home/un6_queue.py, launcher_social.py, views.py y pruebas. PostgreSQL 16 aislado y SQLite, con Python 3.8.10 y Django 4.2.30 y con Python 3.14.10 y Django 5.2.18. | 2.2. Sin despliegue ni cambios de settings.py. |
| 2026-12-20 | 2.2 | [Ficha](../previews/camino-ninja-2.2.png), [búsqueda](../previews/busqueda-2.2.png), [oferta](../previews/oferta-2.2.png) y [aceptación](../previews/aceptacion-2.2.png). 310 pruebas del launcher aprobadas. En Tourney pasaron 268 en cada entorno Django 4.2 y 5.2 con SQLite, con una omitida por requerir PostgreSQL. | 3.1. Sin despliegue ni distribuciones. Pendientes Windows nativo y mando físico. |
| 2026-12-20 | 3.1 | Implementado en local. [Oferta medida](../previews/oferta-3.1.png) y [ampliación](../previews/ampliar-3.1.png). Pasaron 314 pruebas del launcher. En cada versión de Django pasaron 274 pruebas de home con SQLite y se omitió una exclusiva de PostgreSQL. Pasaron las 16 de cola en PostgreSQL 16 aislado. | Pendiente la comprobación entre redes. Sin despliegue ni distribuciones. |
| 2026-12-21 | 3.2 | [Serie](../previews/serie-ft2-3.2.png) y [resultado](../previews/resultado-ft2-3.2.png) con datos de prueba. 318 pruebas de PC. En cada entorno de Django, 282 de home aprobadas en SQLite y una omitida, 24 de cola aprobadas en PostgreSQL 16. | Migración 0056 y actualización conjunta pendientes. Sin premios reales. |
| 2026-12-21 | 3.3.4 y 3.3.5 | Prueba local en Linux, UN6 A35 original. [Herramienta](../tools/prepare_un6.py) y [selección](../un6_selection.py). 71 pruebas aprobadas. PCSX2 confirmó las posiciones de apoyo y los seis escenarios. La prueba se detiene en la vista previa del mapa. | 3.3.6. Validar sincronización real en 3.3.8. |
| 2026-12-21 | 3.3.6 | `launcher_ranked.py`, `i18n.py`, `test_launcher_ranked.py`. 33 pruebas aprobadas. Tk con mando SDL virtual, teclado, ratón, API simulada e imágenes locales de Tourney. Reintento y retirada de personaje vetado verificados. Faltan los retratos 118 y 120 en el catálogo estático local. | 3.3.7. Verificar sesión de producción y guardar alineación. |
| 2026-12-21 | 3.3.7 | Launcher y Tourney con base temporal, autenticación simulada, SDL virtual, teclado y ratón. Guardado, reapertura, veto entre lectura y escritura, sustitución de las posiciones afectadas. Pruebas de servidor en Django 4.2.30 y 5.2.18. | 3.3.8. La selección en PCSX2 sigue siendo manual. |
| 2026-12-21 | 3.3.8 | Dos instancias locales de PCSX2 A35 por UDP. Ambos núcleos llegaron a combate con los mapas 25 y 10 en pruebas separadas. Se probó Tourney por separado y el aviso con mando virtual SDL. | Verificar dos equipos y continuar con 3.3.9. |
| 2026-12-21 | 3.3.9 | Dos PCSX2 locales, escenario 10, Start sostenido y Triángulo intermitente en ambos mandos simulados. 351 fotogramas de red sin desincronización detectada. 345 pruebas aprobadas. Atajos del launcher verificados con SDL virtual. | 3.3.10. |
| 2026-12-21 | 3.3.10 | Dos PCSX2 locales, UDP, tres arranques con recargas inducidas. Tourney probado por separado con empate, informes alternados y cierre 3–2. Mando SDL virtual en el diálogo de abandono. | 3.3.11. Probar resultados reales y recarga con Tourney conectado. |
| 2026-12-21 | 3.3.11 | Empate real en escenario 21, marcador 0–0 y nueva selección idéntica. En la siguiente pelea ambos clientes descartaron la vida en 0x12. Corregido en competitivo y cubierto por prueba automatizada. | El usuario confirmó que la serie FT3 funcionó correctamente entre redes distintas. |
| 2026-12-21 | 3.4.1 | 62 pruebas en PostgreSQL con Django 4.2.30 y 352 del launcher aprobadas. Diálogos comprobados con mando virtual. | Aplicar 0061, actualizar clientes y abrir la temporada desde Django Admin. Ver UN6-TEMPORADAS.md en Tourney. |

**Verificación 2.1.1.** Según el administrador, producción usa PostgreSQL configurado en DJBase/settings.py del servidor. Desarrollo conserva SQLite. En cada entorno pasaron check, makemigrations --check --dry-run y migrate --plan. PostgreSQL completó 268 pruebas de home y 9 comprobaciones adicionales con cliente API y Discord simulado. SQLite completó 267 pruebas y omitió la carrera exclusiva de PostgreSQL. Se probaron entrada simultánea, aceptación doble, rechazo frente a sondeo, cancelación y reto casual frente a entrada en cola. Se corrigió la comparación del identificador JSON del historial y el doble cierre de respuestas en dos pruebas. No se requiere migración adicional a 0054.

En PostgreSQL se bloquean los perfiles por orden de clave y se serializan las transiciones de la cola UN6 mediante un bloqueo asesor transaccional entre procesos. Antes de aumentar el volumen medir latencia y contención con carga representativa. No se probó la instancia de producción.


**Pruebas 2.1.** Python 3.8.10 con Django 4.2.30 y Python 3.14.10 con Django 5.2.18. En home/test_un6_queue.py se comprueban UN5, reglas, métodos, actividad, bloqueos, retos, tiempos, desconexiones, reintentos y reservas. Cuatro solicitudes concurrentes de una cuenta obtuvieron un éxito y tres conflictos. Seis cuentas formaron tres reservas, con cero buscando. La primera prueba con SQLite compartido en memoria detectó contención. Se reintenta la transacción completa con espera acotada. Se repitió la carrera por la API contra SQLite en archivo, con verificación de Discord simulada. Para activar el servicio en Tourney aplicar las migraciones pendientes hasta 0054 y reiniciar.

### Sesión 3.3 · Simulación de temporadas

La simulación reconstruye las series FT3 terminadas por fecha de cierre. El administrador elige la fecha inicial y ejecuta el cierre. Se conserva el archivo de resultados con PC, máximo, rachas y premios previstos. La temporada 0 dura 30 días por defecto y las siguientes 90. Se conserva el 50 % de la diferencia de MMR respecto a 900. El bono por rango final tiene base cero hasta su aprobación. La simulación no modifica la cola, la tienda ni las tablas públicas.

### Sesión 3.2 · FT3 de prueba, protocolo 6

El usuario confirmó que el mejor de tres funcionó salvo por el cierre de PCSX2 en Linux. Se añadió el cierre del grupo de procesos propio y de la instancia Flatpak iniciada por el launcher. Se probó con procesos auxiliares. Falta comprobar el cierre real en Linux con FT3.

**Incidencia del 21 de diciembre de 2026.** En una serie P2P de 271 s, ambos clientes mantuvieron la sesión. P1 informó una victoria de P2, mientras P2 siguió enviando una lista vacía. Tras 30 s sin confirmación se anuló la serie. Falta determinar en qué punto de P2 se perdió la lectura. En FT3 se redujo el intervalo del detector de 100 a 20 ms y se omitieron las lecturas de personajes. Ambos clientes actualizados adjuntan números de combate. Repetir con dos PCSX2 y revisar en ambas consolas las líneas `FT3 fight=` para comparar transiciones, disponibilidad de vida y ganador.

Tourney crea UN6TrialSeries con el UUID de la oferta revalidada. Los clientes reciben roles P1 y P2 estables y conservan una sesión para toda la serie. La opción de apertura automática de PCSX2 se respeta. En modo manual, abrir UN6 antes de aceptar. P2P reutiliza la coordinación privada de retos por UDP 47601. ZeroTier utiliza la dirección virtual de P1 y Netplay usa una sala del servidor original que podría ser visible en su listado. No se cambia de ruta tras comenzar.

Se verifican CRC 688C83D6, estado y símbolos. El detector de vida registra los combates sin llamar al marcador casual. Usar la revancha o volver a elegir personaje dentro de la misma sesión. Los empates no dan puntos. El launcher y el marcador en pantalla usan el resultado compartido de Tourney. Para cancelar, enfocar el launcher, usar F5 o el botón indicado y confirmar. Solo se cierra automáticamente un emulador iniciado por el launcher.

Los clientes envían una secuencia acumulativa. Una vez conectados ambos jugadores, basta la detección de cualquiera de los dos. Tourney cuenta cada número de combate una sola vez. Si llegan ganadores distintos para el mismo combate antes del cierre, la serie pasa a revisión. Al llegar a tres victorias el resultado queda cerrado. Los clientes antiguos sin números de combate usan la posición del informe y pueden confundir peleas si omiten una lectura. Actualizar ambos equipos. La preparación admite tres minutos y el máximo de serie es 45 minutos desde la reserva. La pérdida de presencia durante 20 segundos puede anular la serie. No se deduce abandono intencional. Se conserva un único comprobante de prueba, sin pagos ni escrituras en la clasificación real. Los informes del cliente no acreditan por sí solos la integridad de la partida.

El archivo UN6-FT2.md de Tourney contiene los pasos de actualización. En local se comprobaron los archivos oficiales y el análisis de argumentos para los seis casos de método y rol. No se verificó una partida de extremo a extremo con dos emuladores, Windows o mando físico.

### Sesión 3.1.1 · Protocolo 4 anterior

Tourney coordina sin reenviar paquetes. Las rutas directas viables tienen prioridad. El cliente consulta por UDP la dirección observada en el servidor original mediante mensajes W, sin abrir salas. Solo si faltan rutas directas viables se ofrece la suma de ambas medianas como estimación del RTT. También se suman las variaciones, pérdidas y amplitudes para filtrar de forma conservadora. Se repite al aceptar. Esta estimación no comprueba la capacidad de reenviar tráfico de juego.

[Oferta con servidor local de prueba](../previews/oferta-3.1.1.png). Dos clientes Linux, teclado y mando virtual, 314 pruebas del launcher. Con Django 4.2 y 5.2 pasaron 276 pruebas en SQLite por entorno y se omitió una exclusiva de PostgreSQL. Pasaron las 18 de cola con PostgreSQL 16 en cada entorno. La guía UN6-SONDAS.md de Tourney sustituye la instalación anterior. Tourney desplegado con el coordinador UDP activo.

Las capturas de la prueba con dos jugadores muestran una oferta P2P de 45 ms de RTT, 2 ms de variación, 0 % de pérdida y 2 fotogramas de retardo estimado. Ambos aceptaron y la revalidación terminó correctamente. El aviso de hasta 20 s corresponde al vencimiento de la reserva de prueba. No se inició una serie ni se registraron resultados.

### Sesión 3.1 · Medición de rutas (histórico del protocolo 3)

El protocolo 3 sustituye las cifras fijas de la 2.2. Se mantiene `simulation=true` porque la aceptación aún no inicia una serie. En Tourney consultar `UN6-SONDAS.md` para instalar la migración 0055 y el servicio UDP. La cola de simulación anterior tiene sus propios contadores y participantes.

- Una pareja compatible por MMR recibe un permiso temporal de medición. Cada extremo envía 20 sondas por método común. P2P usa la dirección observada por el servicio, Netplay pasa por el relay de medición y ZeroTier exige interfaz local detectada y ruta por esa interfaz.
- Tourney toma el peor valor bilateral de cada métrica. Los límites de prueba son 1 pérdida de 20, 30 ms de variación media y 80 ms entre mínimo y máximo. Compara RTT mediano, variación, pérdida y amplitud con pesos 40/30/20/10. Las medidas se descartan al cambiar de reserva. Se prueba una pareja por vez.
- La ventana de RTT crece de 80 a 250 ms. Después de un minuto se ofrece llegar a 500 ms como límite experimental de la prueba UDP. Requiere consentimiento mutuo y conserva la espera y el límite de MMR. Las preferencias manuales por transporte y los perfiles de conexión de la sección 5 siguen como propuestas.
- Tras la doble aceptación se mide de nuevo el mismo método. Si falla, empeora el retardo estimado o sube el RTT más de 25 ms, se conserva la antigüedad y se evitan nuevos intentos con ese rival durante 3 segundos. No hay premios, emulador ni penalización.
- Verificación local con dos launchers Linux, mando virtual SDL y teclado en Acordeón y Storm. Se probaron aceptación, rechazo, cancelación y ampliación con antigüedad adelantada en la base temporal. Para repetir las pruebas UDP de bucle local usar `PYTHONPATH=.:/ruta/a/djToruney python tools/check_un6_probe.py`. Incluye solo relay, P2P sin ZeroTier y ambos simultáneos.
- Pendiente verificar conexiones reales entre redes, NAT restrictiva, pérdida inducida en red, cambio de conexión, ZeroTier autorizado y su posible retransmisión interna, Windows y mando físico. El servicio de sondas usa un puerto distinto del relay del combate. Comparar ambos antes de habilitar partidas.

### Sesión 2.2 · Verificación local y contrato

En Camino Ninja, confirmar Buscar partida y navegar por otras vistas. Para cancelar usar F5, X en Xbox, cuadrado en PlayStation o Y en Switch. La oferta aparece durante 15 segundos con Rechazar seleccionado. Elegir con izquierda o derecha y confirmar. Tourney puede incluir el rango anónimo en `opponent_tier`. Se mantiene la migración 0054 sin cambios adicionales.

Se probaron Acordeón y Storm en Linux, español, inglés y portugués, teclado, ratón y mando virtual SDL. Dos clientes conectados a Tourney local aceptaron la misma oferta. También se probaron rechazo, vencimiento con recuperación de antigüedad, cancelación, reconexión con el mismo ticket y restauración del foco sobre una compra pendiente sin ejecutarla.

Los valores de 65 ms de ping, 4 ms de variación, 0 % de pérdida y 3 fotogramas de retardo son ejemplos fijos. La oferta solo prueba el flujo de decisión.

- POST `/api/netplay/ranked/un6/queue/` con `X-Netplay-Session`, JSON, `game=UN6` y `action`. Usar `status` para consultar contadores sin renovar presencia. No incluye nombres, tickets ajenos ni direcciones.
- `join` requiere `ticket` (UUID aleatorio nuevo por búsqueda, guardar antes de enviar), `rules=un6-s0-v1` y `methods` (lista no vacía entre netplay, p2p y zerotier). Repetir con el mismo ticket ante pérdida de respuesta. Una sola entrada activa por perfil. Las entradas cerradas se conservan 24 h contra reintentos tardíos.
- `poll` cada 2 s durante la búsqueda y cada segundo durante la oferta con el mismo ticket, incluso en otras vistas. Renueva 20 s de vigencia y busca una pareja compatible por métodos comunes y ventanas mutuas de MMR. La antigüedad se calcula desde `joined`. Al reconectar dentro del plazo conservar el ticket. `cancel` retira al titular. La depuración ocurre al consultar la cola.
- Estados `idle`, `searching`, `reserved` y `ready`. Para `accept` o `reject` enviar ticket y UUID de `offer`. Plazo de 15 s desde reserva según `deadline` y `server_time`. Al cancelar, rechazar o desconectarse uno, el otro conserva antigüedad mientras siga vigente. Al vencer una oferta sin respuesta vuelve quien aceptó y se retira a quienes no respondieron. Con doble aceptación la reserva simulada caduca en 20 s. No lanzar emulador, registrar resultados ni premiar.
- `counts.searching` incluye al propio buscador y excluye reservados. `reserved` cuenta personas, incluidas las que ya aceptaron. `online` usa presencia del launcher y `today` series confirmadas. `compatible`, `fighting` y `mean_wait` son nulos hasta disponer de datos reales. Mostrar como no disponibles. Ante error conservar la antigüedad de la última lectura y distinguirlo de cero.
- HTTP 409 con `reason` busy, unavailable, expired, stale_offer o already_accepted. No cancelar otra sesión. Ante oferta antigua volver a consultar con poll. Ante 503 retry usar el mismo ticket tras la espera indicada. No registrar credenciales.
- `simulation=true` en toda respuesta correcta. La 2.1 valida el reglamento de prueba. La versión del ejecutable, el estado oficial, las mediciones reales y la preparación de la serie deben verificarse antes de activar partidas puntuables en la etapa 3.


**Verificación 1.3.** En Linux se usaron respuestas generadas por Tourney con base de pruebas. Se recorrieron Acordeón y Storm, pestañas, filtros, páginas, Comunidad, perfiles públicos, privados y sin rango, Opciones y regreso con teclado y mando SDL virtual. Se comprobó el clic en pestañas, 980 × 560 y 1600 × 920. En Python 3.8 con Django 4.2.30 y Python 3.14 con Django 5.2.18 pasaron check, makemigrations --check --dry-run, migrate --plan y test home. Sin despliegue, distribuciones, Windows nativo ni mando físico.

**Reglas de la sesión 1.3**
- Camino Ninja → Tablas. Q/E, LB/RB, L1/R1 o L/R cambian la pestaña. Izquierda y derecha recorren orígenes disponibles, arriba y abajo cambian de página. Aceptar actualiza. Atrás conserva el foco en Tablas.
- Tourney sirve GET `/api/netplay/ranked/un6/board/` con sesión autenticada y parámetros kind (world, country, village, teams o history), code y page. Cinco filas por página. Las tablas individuales incluyen cuentas activas que completaron diez series, ordenadas por PC descendente y por identificador de perfil ascendente en empates. Los filtros incluyen el origen propio y los de jugadores clasificados.
- País y aldea individuales reflejan el perfil actual. En equipos se conserva la primera aldea disponible al validar una serie durante la temporada. La migración 0053 toma la aldea actual de participantes anteriores. Cuentan los cinco mejores clasificados con al menos una serie confirmada en los últimos 30 días. Empates por código de aldea ascendente. Con uno a cuatro jugadores se muestra el avance sin promedio ni puesto. Con cero se omite la aldea.
- Nombre, origen, insignia, división, PC y puestos son visibles para usuarios autenticados. La privacidad oculta a terceros victorias, derrotas, porcentaje, rachas y máximo. Comunidad muestra solo la insignia competitiva junto a la identidad habitual. Mis series es personal y presenta únicamente resultados validados. El MMR no sale del servidor.
- Para habilitarlo en producción actualizar Tourney, ejecutar `./manage.py migrate` con su entorno activo y reiniciar el servicio. La sesión 3.3 tratará títulos y recompensas de temporada.


La API social devuelve un6_badge en settings y profile incluso con estadísticas privadas. Solo comunica tier y division. El valor nulo representa a un jugador sin clasificar. Si falta la clave, el [perfil propio](../previews/perfil-propio-insignia.png) consulta el endpoint de rango personal. Para otro jugador se muestra «Rango no disponible» hasta actualizar Tourney.

**Pruebas de interfaz 1.2.** En Linux se probaron Acordeón y Storm, teclado, ratón y mando virtual SDL, retorno desde Opciones, Perfil y acceso de invitado. Se revisaron 980 × 560 y 1600 × 920, textos en español, inglés y portugués, respuestas locales de ejemplo generadas con el serializador de Tourney, posicionamiento, rango máximo, error de red y servidor sin endpoint. Una ejecución automatizada con teclado en Storm abrió Misiones en lugar de Camino Ninja. No se reprodujo en tres repeticiones posteriores. Vigilarlo en la siguiente sesión. Quedan fuera de esta comprobación el servidor de producción, Windows nativo y mando físico. No se generaron distribuciones.


### Contrato verificado en 1.1

- Tourney, archivos `home/un6_rating.py`, `home/models.py`, `home/discord_auth.py`, `DJBase/urls.py`, `home/test_un6_rating.py` y migraciones `0051_un6_rating` y `0052_un6_coins`. Aplicar las migraciones al desplegar antes de consultar el saldo. No se añadieron dependencias.
- Consulta autenticada de solo lectura `GET /api/netplay/ranked/un6/me/` con `X-Netplay-Session`. Devuelve game, season, rules, placed, placement_count, placement_total, provisional_rank, rank, pc, peak_pc, protected, played, wins, losses, win_rate, streak y best_streak. El MMR queda en servidor. Antes del posicionamiento, rank, pc y peak_pc son nulos. Después, rank incluye tier (desde cero), name, division, progress y remaining. En la división máxima, progress y remaining son nulos.
- Temporada 0, versión `un6-s0-v1`. Semilla de 900 MMR y PC internos. Factor individual 160 durante las primeras diez series válidas y 40 después. Frente a rivales de igual MMR en cada encuentro, 0, 5 y 10 victorias dan 100, 900 y 1700 PC respectivamente. La dificultad real de cada rival modifica el resultado. En cruces mixtos cada uno usa su factor, por lo que los cambios no son necesariamente simétricos.
- El máximo se fija al completar el posicionamiento. Al superar por primera vez el mayor rango histórico de la temporada se protege la primera derrota posterior, limitando los PC al piso del rango. Se consume aunque no hubiera descenso. El MMR siempre recibe el ajuste completo. No se renueva por recuperar el mismo rango. Dios Shinobi I queda abierto desde 2900 PC.
- **Monedas de tienda por serie FT3 competitiva válida de UN6**. Seis en total al ganador y tres al otro participante, también durante el posicionamiento. No se acumulan seis más tres. El saldo se comparte con la tienda. Se mantiene casual con dos para el ganador y uno para el otro jugador por pelea elegible. Los importes de fin de temporada y rachas siguen pendientes.
- La función interna `score_series` recibe un UUID de serie, juego UN6, dos claves de DiscordProfile distintas y marcador final confirmado. Guarda el recibo, los cambios y los dos pagos en una transacción. Un reenvío idéntico devuelve el recibo, un resultado contradictorio se rechaza. Si falla el pago, se revierte la operación. No hay endpoint para que el cliente envíe puntos.
- **3.2 en pruebas**. El árbitro FT3 simula un único resultado sin alterar el saldo ni el rango. Queda pendiente activar la liquidación real tras validar la integridad, las partidas entre redes y las reglas de abandono.


## 1. Alcance y decisiones

- **Exclusivo de UN6**. Seleccionar el juego automáticamente y validar también en el servidor. UN5 conserva sus modos compatibles fuera de la clasificación.
- Una cola mundial compartida. Ambos jugadores deben estar buscando y aceptar la partida. Combate libre, retos directos, Monte Myōboku y torneos no modifican el rango.
- Emparejar por puntos de habilidad y calidad real de conexión, con prioridad creciente por espera. País y aldea sirven para tablas e identidad. No intervienen en la selección del rival.
- Mostrar cuántos jugadores buscan antes y durante la búsqueda. Mantener en privado sus identidades hasta que ambos acepten.
- Evaluar Netplay por relay, P2P directo y ZeroTier en la misma cola. Evitar excluir permanentemente a un jugador por tener ping alto con un servidor o una persona.
- PC y Android compartirán clasificación cuando se haya validado la equivalencia de versión, reglamento, estado y sincronización de UN6. Consultar el [plan de Android](PLAN-ANDROID-NETPLAY.md).
- Los nombres, cifras, fórmulas, sanciones y recompensas siguientes son propuestas para la Temporada 0. Hacerlas configurables y versionadas desde Tourney. La ampliación voluntaria sustituye el máximo global inicial de 160 ms. Queda descartada la clasificación competitiva separada de UN5.

## 2. Menú y experiencia de uso

Ubicar Camino Ninja entre Combate libre y Monte Myōboku. Mostrar junto al nombre el contador de búsqueda, incluso antes de entrar. Continuar con Torneos, Misiones y Colección. No añadir una segunda clasificación en la raíz.

| Sección de Camino Ninja | Contenido |
|---|---|
| Buscar partida | UN6, rango, progreso, actividad, búsqueda y cancelación |
| Mi rango | Insignia, división, PC, puntos para ascender, resultados, rachas y mejor rango |
| Clasificación | Mundial, por país, por aldea y clasificación colectiva de aldeas |
| Historial competitivo | Series, rivales, marcador, fecha, cambio de PC y estado de validación |
| Recompensas | Premios por rango y rachas, requisitos y entregas |
| Temporada | Reglamento, fechas, días restantes y archivo de temporadas |

**Pantalla inicial.** Proponer un fondo de exámenes Chūnin. A la izquierda, insignia, progreso, victorias, derrotas, porcentaje y racha. A la derecha, actividad y tres primeros puestos mundiales. Conservar noticias y perfil. Durante la búsqueda mostrar un shuriken animado, tiempo transcurrido, cola, rivales compatibles, rango, PC y condiciones actuales. Conservar Cancelar siempre accesible.

**Búsqueda en segundo plano.** Permitir explorar tienda, inventario, perfil e historial. Mantener una franja visible con tiempo, contador y cancelación. Una oferta interrumpe la navegación sin activar el control de fondo ni confirmar una compra. Al cerrarla, restaurar foco y desplazamiento. Para iniciar otro modo de juego, resolver primero la búsqueda o reserva. No aceptar retos simultáneos.

**Oferta.** Mostrar UN6, rangos aproximados, ruta, ping, estabilidad, pérdida, retardo estimado, aviso de latencia elevada y cuenta regresiva de 15 s. Acciones Aceptar y Rechazar. Ocultar nick, foto, país, aldea y banner hasta la aceptación mutua. La privacidad visual no garantiza anonimato de red en una medición directa.

**Entradas.** Mantener ratón, teclado, mando de principio a fin y tacto en Android. Reutilizar acciones de launcher_gamepad.py. Enter y Esc para aceptar y volver, Start/F1 para opciones, Select/F2 para perfil, F3 y botón Comunidad, L1/R1 o equivalentes para categorías. Mostrar símbolos Xbox, PlayStation y Switch. Probar también avisos, errores, reconexión y cancelación con mando físico o virtual.

## 3. Actividad en tiempo real

Actualizar cada 3–5 segundos como punto de partida. Tourney es la fuente de verdad. Distinguir una consulta fallida de un contador en cero. Mostrar antigüedad de los datos y evitar estimaciones sin suficiente historial.

| Indicador | Definición propuesta |
|---|---|
| Conectados | Cuentas únicas con presencia vigente en el launcher |
| Buscando | Cuentas únicas en cola con actividad vigente, incluido el propio usuario si está buscando. Excluir reservas, sancionados y partidas activas |
| Rivales compatibles | Otros jugadores con filtros mutuos cumplidos y ruta comprobada recientemente. Distinguir «Midiendo» de cero y no contar rutas como rivales |
| En combate | Jugadores en series competitivas activas, no espectadores ni número de salas |
| Espera media | Tiempo de cola de emparejamientos recientes. Definir ventana, muestra mínima y tratamiento de reingresos antes de publicar |
| Partidas hoy | Series competitivas completadas, contabilizadas una sola vez según el día del servidor |

Ejemplo de interfaz con datos ficticios. 24 conectados, 6 buscando, 2 rivales compatibles, 12 en combate y 35 s de espera media. No mostrar el listado de participantes de la cola.

## 4. Puntos, rangos y posicionamiento

Mantener separados el saldo de tienda (nombre propuesto Ryō), los puntos competitivos visibles (PC) y la estimación interna de habilidad (MMR). Comprar artículos o ganar premios no altera el MMR. Mantener PC y MMR próximos al inicio y registrar por separado cualquier protección o reinicio.

| Rango | PC |
|---|---:|
| Estudiante de Academia | 0–299 |
| Genin | 300–599 |
| Chūnin | 600–899 |
| Tokubetsu Jōnin | 900–1199 |
| Jōnin | 1200–1499 |
| ANBU | 1500–1799 |
| Sannin | 1800–2099 |
| Kage | 2100–2399 |
| Kage legendario | 2400–2699 |
| Dios Shinobi | 2700 en adelante |

Tres divisiones de 100 PC en orden III, II, I. Ejemplo, Jōnin II abarca 1300–1399. Con 1365 PC se muestra 65/100 y faltan 35 para Jōnin I. Propuesta para el último rango abierto, III de 2700 a 2799, II de 2800 a 2899 e I desde 2900 sin tope. Confirmar antes de programar.

**Posicionamiento (propuesta inicial, prevalece el contrato de 1.1).** Comenzar Sin clasificar. Completar 10 series válidas mostrando progreso, resultados y rango provisional. Evaluar fuerza del rival y evolución. Como referencia de simulación, 0–1 victorias Academia, 2–3 Genin, 4–5 Chūnin, 6–7 Tokubetsu Jōnin, 8–9 Jōnin y 10 ANBU. No convertir esto en una asignación fija por victorias. Definir MMR inicial, incertidumbre, factor provisional y límites de colocación mediante simulación. Con K=40 fijo, diez resultados desde una misma semilla no alcanzan por sí solos todo ese intervalo.

**Elo propuesto tras posicionamiento.** Probabilidad esperada de A igual a 1 / (1 + 10 elevado a ((MMR de B − MMR de A) / 400)). Cambio de A igual a 40 multiplicado por (resultado − probabilidad esperada). Victoria vale 1 y derrota 0. Usar las puntuaciones previas de ambos, redondear una vez y aplicar el cambio opuesto al rival. Actualizar una vez por serie. Probar inicialmente el mismo cambio en PC con mínimo visible de cero. Registrar por separado cualquier diferencia por protección. El ping, el país, el método de conexión y las rachas no otorgan puntos competitivos extra.

| MMR rival menos propio | Victoria | Derrota |
|---:|---:|---:|
| +400 | +36 | −4 |
| +300 | +34 | −6 |
| +200 | +30 | −10 |
| +100 | +26 | −14 |
| 0 | +20 | −20 |
| −100 | +14 | −26 |
| −200 | +10 | −30 |
| −300 | +6 | −34 |
| −400 | +4 | −36 |

Ejemplo con MMR y PC coincidentes. Si 1350 vence a 1550, quedan 1380 y 1520. Si gana el favorito, quedan 1340 y 1560. Ascender al cruzar el umbral, mostrar insignia y cambio de PC. Permitir descensos normales entre divisiones. Evaluar una protección visible de una derrota al alcanzar un rango nuevo, sin alterar MMR ni permitir renovaciones repetidas en la frontera.

## 5. Búsqueda, rutas y ping

### Requisitos y selección

1. Validar Discord, UN6, versiones, estado oficial, reglamento común, disponibilidad, ausencia de sanciones y una única participación por cuenta entre dispositivos. Retirar entradas caducadas mediante señales periódicas de presencia.
2. Preseleccionar un grupo pequeño por proximidad de MMR y espera. Rotar candidatos para evitar medir siempre las mismas parejas. Evitar una matriz completa de pruebas entre todos los conectados.
3. Cruzar métodos habilitados y disponibles. Medir la ruta real de cada pareja con pruebas breves, limitadas y autorizadas por la reserva de medición. Identificar la ruta efectiva si P2P o ZeroTier pasan por retransmisión. No sumar los pings individuales hacia Tourney para estimar el enfrentamiento.
4. Conservar resultados brevemente por pareja, transporte y ruta. Invalidar si cambia la red, caduca la medición o cambia el relay. Medir RTT, variación, pérdida y estabilidad con suficientes muestras. Distinguir método no disponible, prueba pendiente y ruta fallida.
5. Exigir que los dos intervalos de MMR y preferencias de conexión acepten la pareja. Aplicar el límite más restrictivo de ambos. Elegir la mejor ruta estable y ordenar parejas elegibles. Reservar ambos usuarios de manera atómica.
6. Revalidar la ruta al aceptar. Si empeora o cambia sustancialmente el retardo, solicitar nueva confirmación o devolver a cola sin sanción. Mantener la ruta acordada durante el combate salvo recuperación compatible con la sincronización.

| Método | Comprobación |
|---|---|
| Netplay por relay | Disponibilidad y rendimiento de extremo a extremo pasando por el servidor |
| P2P | Conectividad directa real, NAT y estabilidad. Si falla, probar otro método común |
| ZeroTier | Ambos configurados, autorizados y con conectividad mutua. Medir incluso si usa retransmisión |

Ejemplo ficticio. Con relay de 145 ms, P2P de 62 ms y ZeroTier de 85 ms, elegir P2P si las demás métricas son equivalentes. Si P2P falla y ZeroTier ofrece 65 ms frente a 130 ms por relay, elegir ZeroTier. Si solo funciona relay, evaluarlo normalmente.

### Ampliación adaptativa propuesta

| Espera individual | Diferencia máxima de MMR | RTT preferido | Prioridad |
|---|---:|---:|---|
| 0–5 s | ±50 | 80 ms | Normal |
| 5–10 s | ±100 | 100 ms | Normal |
| 10–20 s | ±150 | 130 ms | Media |
| 20–30 s | ±200 | 160 ms | Alta |
| 30–45 s | ±300 | 200 ms | Muy alta |
| 45–60 s | ±400 | 250 ms | Muy alta |
| Desde 1 min | ±400 | Ampliación internacional voluntaria | Máxima |

Al minuto ofrecer **Ampliar búsqueda** o **Seguir esperando** sin perder antigüedad. El límite ampliado es de 500 ms. Las conexiones de alta latencia requieren consentimiento de ambos y sincronización viable. No ampliar unilateralmente el margen de habilidad. Esperar más aumenta prioridad entre parejas elegibles, sin anular las preferencias del rival. Si no existe ninguna ruta viable, explicar el motivo y permitir seguir buscando o cancelar.

**Opciones → Competitivo.** Adaptativa por defecto, Estricta hasta 100 ms, Equilibrada hasta 160 ms e Internacional para latencias mayores con confirmación. Proponer interruptores para ampliación automática y para permitir cada transporte. Habilitar por defecto todos los compatibles. No crear colas por método, plataforma o región. Si se desactivan todas las rutas, mostrar cómo recuperar una y evitar ingresar en una cola imposible.

**Puntuación de candidatos.** Propuesta más reciente de 50 % similitud de MMR, 40 % calidad de ruta y 10 % espera. Dentro de calidad, 40 % RTT, 30 % jitter, 20 % pérdida y 10 % estabilidad. Normalizar antes de combinar, definir ventanas y umbrales con partidas reales. Dar prioridad a las esperas largas y evitar repetir rival cuando haya alternativas. Simular si el peso de espera resulta insuficiente para evitar postergaciones.

**Referencia visual de RTT.** 0–40 ms excelente, hasta 70 muy buena, hasta 100 buena, hasta 130 regular, hasta 160 limitada y por encima de 160 elevada. Un ping de 170 ms estable con 3 ms de jitter y sin pérdida puede resultar más consistente que 85 ms con jitter de 45 ms y 6 % de pérdida. La estabilidad no elimina el retardo. Evaluar la pareja, nunca etiquetar al jugador como incompatible globalmente.

**Retardo.** Para 60 FPS y trayecto simétrico, los frames teóricos de ida se estiman redondeando hacia arriba RTT en milisegundos × 60 / 2000. Para 30, 60, 90, 120, 150, 180, 210, 250 y 300 ms resultan 1 a 9 frames respectivamente. Verificar la frecuencia efectiva y los límites del algoritmo real de UN6. Usar el retardo automático negociado y común, sin cambios manuales durante el combate.

## 6. Reserva, partida y validación

Flujo propuesto. Disponible → buscando → midiendo → reservado → ambos aceptan → preparando → en combate → validando → finalizado, anulado o en revisión. Medir no debe eliminar al usuario del contador de búsqueda. Cada operación debe poder repetirse sin duplicar reservas ni pagos.

- Si uno rechaza, expira o desaparece, liberar la reserva y devolver al otro a la cola con su antigüedad si desea continuar. Cancelar voluntariamente antes de la oferta es libre. No sancionar rechazo por latencia elevada, cambios de ruta o fallos técnicos.
- Tras aceptación mutua, Tourney genera identificador único, fija temporada, reglamento, jugadores, P1/P2 y ruta. Preparar PCSX2 o ARMSX2 según configuración, comprobar CRC, estado y sincronización. Alternar P1/P2 cuando sea viable.
- FT3 al mejor de cinco. Marcadores válidos 3–0, 3–1, 3–2, 2–3, 1–3 y 0–3. Definir repetición de combates empatados y reconexiones antes de habilitar puntuación. No otorgar PC por combate suelto.
- Tourney valida identidad, participantes, secuencia y resultados de ambos clientes. Conservar evidencias mínimas de incidencias. Resolver puntos, historial y premios en una transacción única. No confiar en puntos declarados por el cliente. Informes contradictorios pasan a revisión. Un reporte ausente por sí solo no demuestra abandono.
- Fallo del servidor o desincronización sin responsable confirmado implica anulación y registro. Abandono intencional confirmado implica derrota. Distinguir pérdida de red, cierre del emulador y fallo técnico. No usar caída de PINE como única prueba de intención.
- Propuesta de sanciones por abandonos confirmados en 24 h. Primero advertencia, segundo 5 min, tercero 15 min, cuarto 1 h, quinto y posteriores 24 h. Definir aparte el tratamiento de rechazos repetidos sin motivo técnico. Auditar rivales repetidos y victorias regaladas sin bloquear a comunidades pequeñas.

## 7. Tablas, perfiles y temporadas

- Tablas individuales mundial, por país y por aldea. Mostrar posición, jugador, bandera, bandana, rango y PC. Predeterminar el país y aldea propios y permitir consultar otros. El cambio de origen no modifica los puntos.
- Tabla colectiva de aldeas por promedio de los cinco mejores jugadores activos elegibles. Definir actividad mínima, desempates y tratamiento de aldeas con menos de cinco. Fijar representación competitiva durante la temporada para impedir cambios oportunistas. Evaluar títulos Hokage, Kazekage, Mizukage, Raikage y Tsuchikage para ganadores elegibles.
- Integrar insignia en Comunidad y ficha UN6 en Perfil con PC, posiciones mundial, nacional y de aldea, victorias, derrotas, porcentaje, rachas y máximo rango. Mantener privadas las cifras de combate cuando corresponda. Definir qué información de clasificación será pública y comunicarlo antes de entrar.
- Propuesta de Temporada 0 de 30 días para calibrar. Después, temporadas de 90 días. Al cierre, archivar resultados y rango máximo, entregar premios una sola vez y aplicar reinicio parcial conservando parte de la habilidad histórica. Definir si los premios usan rango final o máximo, elegibilidad mínima, coeficiente de reinicio y gestión de series en curso.

| Rango | Recompensa tentativa |
|---|---|
| Academia | 25 Ryō |
| Genin | 50 Ryō |
| Chūnin | 100 Ryō |
| Tokubetsu Jōnin | 150 Ryō |
| Jōnin | 200 Ryō y banner |
| ANBU | 300 Ryō y personaje |
| Sannin | 400 Ryō y fondo |
| Kage | 500 Ryō y banner exclusivo |
| Kage legendario | 750 Ryō y conjunto exclusivo |
| Dios Shinobi | 1000 Ryō y título especial |

Rachas propuestas de 3, 5, 10, 15 y 20 victorias con 5, 10 y 25 Ryō, título y banner respectivamente. Definir frecuencia y límites para evitar explotación. Contrastar todos los importes con la economía real de la tienda.

## 8. Ejecución futura y pruebas de aceptación

**Tourney** en `/home/mangel/eras/codex/personal/djToruney`. Revisar AGENTS.md. Mantener Ubuntu 20.04.6, Python 3.8 y Django 4.2.30, además del entorno Django 5.2. Revisar identidad, presencia y retos en `home/launcher_social.py`, modelos y registros actuales de resultados. Diseñar persistencia de temporadas, ratings, entradas de cola, reservas, mediciones temporales, series, reportes, movimientos, sanciones y premios. Separar actividad competitiva de presencia general. Verificar transacciones y concurrencia con el motor de producción.

**Launcher y red.** Revisar `launcher.py`, `launcher_menu.py`, `launcher_gamepad.py`, `launcher_social.py`, `launcher_profile.py`, `launcher_core.py`, `netplay.py`, `netlink.py`, `rooms.py`, `zerotier_networks.py` e `i18n.py`. Comprobar las interfaces reales de sesión, medición, retardo y resultados. En Android revisar `mobile/main.py`, `mobile/backend.py`, `mobile/host.py` y `mobile/host_service.py`. Mantener controles flotantes y servicios durante una partida. No enviar credenciales ni publicar direcciones de red en los contadores.

### Comprobaciones de referencia por número

1. Inventariar el flujo real de UN6 y acordar reglamento, posicionamiento, límites técnicos, política de privacidad y sanciones. Simular una comunidad pequeña antes de activar premios.
2. Implementar primero cola y reservas de prueba en Tourney. Validar exclusión de UN5, doble sesión, búsquedas simultáneas, cancelación, expiración, reconexión, contadores y prioridad preservada.
3. Probar mediciones por pareja en redes distintas. Cubrir NAT restrictiva, ZeroTier ausente, relay único, pérdida, jitter, cambio de ruta, rival recién llegado y espera superior a un minuto. Verificar que nadie recibe una ampliación sin consentimiento.
4. Incorporar menú, búsqueda en segundo plano, oferta, indicadores y controles en PC. Comprobar ambos estilos, idiomas, teclado, ratón y mando. Probar visualmente estados sin datos y errores.
5. Ejecutar FT3 sin premios reales. Validar los seis marcadores, abandono, desincronización, caída del servidor, reportes ausentes, contradictorios o duplicados y cierres del emulador. Verificar una sola actualización por serie.
6. Probar Elo y tablas con casos de igual nivel, diferencia de 200 puntos, ascenso, descenso, protección, mínimo de cero, posicionamiento, cambios de país y aldea. Simular cierre de temporada dos veces y verificar que no se dupliquen premios.
7. Validar PC ↔ PC, PC ↔ Android y Android ↔ Android con partidas reales antes de habilitar cada combinación. Registrar versiones, dispositivos, método solicitado y efectivo, ping, estabilidad, retardo y resultado. Separar evidencia simulada de partidas reales.
8. Evaluar Temporada 0. Medir espera mediana y percentil 95, porcentaje sin rival, rechazos por latencia, fallos por ruta, diferencias de MMR y abandonos. Ajustar la configuración sin perjudicar a jugadores de alta latencia. No generar distribuciones hasta alcanzar un punto estable.
