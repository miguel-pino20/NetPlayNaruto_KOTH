# Validación de la base móvil

Fecha: 2026-11-14.

## Estado actual: APK 0.2.0 / host P1 experimental

La APK permite crear un host directo P1 desde Android, con servicio en primer
plano y control flotante pequeño/movible. Se verificaron NetPad, host UDP y
servidores de archivos desde Fedora hacia el teléfono. No se ha validado todavía
una pelea completa con P2 real ni el transporte por ZeroTier en Android.


## Comprobado en este equipo

- 31 pruebas pasaron con `python -m unittest test_mobile_base test_pine test_koth_client test_zerotier_networks`.
- El diagnóstico utiliza el protocolo PINE existente sobre un socket TCP real de
  loopback con respuestas fragmentadas. Solo solicita estado, ID, CRC y versión.
- La detección de sockets Unix de PCSX2 y las pruebas existentes de KOTH y ZeroTier
  siguen pasando.
- La interfaz Kivy se abrió en Linux, construyó sus tres pestañas y cerró correctamente.
- Una segunda prueba de interfaz, con ventana oculta, consultó los eventos desde
  la propia app, actualizó la pestaña KOTH y cerró correctamente.
- La API KOTH pública respondió correctamente: tres eventos y esquema compatible
  con la presentación de esta base. No se inscribieron participantes.

## Pendiente al generar la primera APK (ver pruebas posteriores abajo)

No había ningún teléfono conectado por ADB. No se certifican todavía:

- Instalación y ejecución del APK en un dispositivo real.
- Conexión PINE a una APK concreta de ARMSX2.
- Login completo de Discord en Android y regreso del navegador.
- Consumo de memoria, CPU o batería de la app móvil.
- Continuidad en segundo plano (el servicio de partida está pendiente).
- Carga del estado Naruto, NetPad, determinismo ni juego cruzado.

El socket de prueba no representa un emulador completo. La consulta de eventos
no representa una sesión KOTH. La compilación de un APK no sustituye estas pruebas.

## APK generado

- Archivo: `../dist/UN5-Netplay-Android-arm64-debug.apk`.
- Versión: `0.1.0`, paquete `org.un5.narutonetplay`.
- Tamaño: 20,67 MiB.
- Android mínimo: API 26 (Android 8); target API 35; arquitectura ARM64.
- Firma debug verificada mediante `apksigner`, esquema v2 válido.
- Integridad ZIP comprobada. La app empaquetada contiene solamente `main`,
  `backend`, `pine`, `appdata`, `discord_auth`, `koth_client`, `hill` y archivos
  del entorno de ejecución. Sin módulos D.O.N/Digimon ni sesiones/configuración privadas.
- Único permiso declarado por la aplicación: `android.permission.INTERNET`.
- SHA256: `63963b6a10fddc6bd0f20197f61664b5b00d61d32ef7d985a377f239bb02f790`.

El APK y su archivo `.sha256` están en `dist/`, ignorado por Git. Se conservan
también el APK original en `mobile/bin/` y los registros locales de compilación.

## Actualización 0.1.1: diagnóstico de timeout

- Capturas del usuario: PINE habilitado, puerto 28011 en ambas apps y mensaje literal `timed out`.
- Se identifica explícitamente el timeout al abrir TCP, antes de enviar comandos. No se ha demostrado todavía su causa en el teléfono.
- 32 pruebas pasaron. APK recompilado, firma y alineación verificadas.
- Archivo: `../dist/UN5-Netplay-Android-arm64-0.1.1-debug.apk`; el nombre sin versión también apunta a esta entrega.
- SHA256: `a362ab5a4d04d6f684a9fd443bf9c6bd805edf7684b6eb782f191b036bd8a902`.
- La entrega 0.1.0 queda conservada en `mobile/bin/`; el apartado anterior describe esa versión.

## Prueba física por USB: Infinix X6855 / Android 16

Se conectó el teléfono mediante ADB y se comprobó:

- ARMSX2 instalado: 2.9.3, identificador PINE `ARMSX2 eef110eff6`.
- App móvil instalada durante la prueba: 0.1.0.
- Juego abierto: `SLUS-55606`, CRC `688C83D6`.
- PINE escuchando en `127.0.0.1:28011`, confirmado por el registro del emulador.
- Lecturas desde Fedora mediante un forward temporal `38011 -> 28011`:
  estado 0 con el juego ejecutándose; estado 1 al cambiar de aplicación.
- El estado pausado respondió correctamente: la pausa de la VM no implica por
  sí sola que PINE esté desconectado.
- Al dejar ARMSX2 en segundo plano se reprodujo un timeout. El registro del
  fabricante (`Usf_Hiber`) confirmó transición de su proceso de `Frozen` a
  `Running` al volver al emulador. Las peticiones pendientes se atendieron al
  descongelarse. Esto identifica la congelación como causa del fallo reproducido;
  no prueba que todo timeout futuro tenga esa misma causa.
- Prueba directa desde la app: pulsar Probar PINE, volver enseguida a ARMSX2,
  esperar la respuesta y regresar a nuestra app. El diagnóstico completó estado,
  ID, CRC y versión. La captura local está en
  `mobile/build/device/roundtrip-confirmed.png` (ignorada por Git).
- El puente temporal ADB se retiró al terminar. No se modificaron opciones globales
  de batería ni ajustes de congelación del teléfono.

El siguiente cambio funcional debe permitir preparar la conexión y dejar ARMSX2
visible mientras un servicio de nuestra app realiza PINE y red. Evitar depender
exclusivamente de mantener la interfaz Kivy en primer plano. Las excepciones de
batería del fabricante pueden ayudar, pero no se han configurado ni validado en
esta prueba. Siguen pendientes NetPad, estado inicial, combate cruzado y medición
prolongada de consumo y persistencia.

## Validación física de host P1 (0.2.0)

- Se guardó una instantánea nativa de prueba en slot 9 y se conservó copia local
  en `mobile/build/device/native-slot9.p2s`. La carpeta sstates estaba vacía antes
  de crear esa instantánea. Se instaló el estado UN6 compartido de PC en ese slot.
- ARMSX2 aceptó el estado de PC y `resolve_base` validó `g_np_report`, base
  `0x00A15458`, tamaño esperado y `PineCore.frozen()`. Se conservó la ISO existente.
- ARMSX2 informó una diferencia de BIOS y configuración de mando al cargar el
  estado. No se ha certificado la configuración de mandos ni determinismo.
- El teléfono descargó el estado y los símbolos del mismo servidor de PC,
  verificando tags `613a17e2973ea6a8` y `e785298325987dad`.
- El servicio real abrió host P1 en UDP 47400, delay 3. Un cliente de prueba en
  Fedora recibió HELLO del miembro 1, slot 0, nombre Player1 y tag correcto.
- Se recibieron HELLO/DATA en ocho muestras durante unos 20 segundos desde LAN
  `192.168.68.112` hacia `192.168.68.103`. El cliente no envió DATA de confirmación:
  esto prueba el protocolo de entrada al host, no una pelea ni hashes de combate.
- TCP 47400 respondió `UN5S` con estado 0 al tag del estado compartido. TCP 47402
  respondió `SAME e785298325987dad` a la comprobación de símbolos.
- El hibernador del fabricante congelaba el servicio incluso con notificación,
  inicio automático permitido, excepción estándar de batería y bloqueo de la app
  en recientes. Un bloqueo de CPU tampoco evitó la congelación y se retiró del
  código y del manifiesto final.
- Con el control flotante visible, el servicio permaneció actualizando su estado
  y respondiendo en red. ARMSX2 conservó el foco. Se arrastró la barra y se comprobó
  que conservara la posición. La pulsación larga de 1,3 s detuvo la sesión sin
  abrir el launcher; luego PINE confirmó VM en ejecución, `active=0`, `hold=0`.
- La versión final se recompiló, reinstaló y volvió a crear un host en espera.
  Se eliminó el archivo fuente desplegado temporalmente para depurar JNI: la
  prueba final usa los módulos compilados del APK.
- Se restauraron los ajustes globales temporales de pantalla encendida y freezer
  a sus valores originales. Se retiró el puente ADB temporal 38011. ARMSX2 quedó
  reanudado, con su propio KEEP_SCREEN_ON, y el host esperando a P2.
- Se dejaron activados para nuestra app: notificaciones, permiso del control
  flotante, batería Sin restricciones y protección en recientes. El inicio
  automático ya estaba permitido. No se desactivó el ahorro global como ajuste
  permanente.

Artefactos locales ignorados por Git: capturas, registros, verificación del APK,
resultado de las muestras de red y copia de la instantánea nativa en
`mobile/build/device/`. No contienen un estado de combate validado entre PCs.

APK: `../dist/UN5-Netplay-Android-arm64-0.2.0-debug.apk`, 20,77 MiB; firma debug,
integridad ZIP y alineación de 16 KiB verificadas. Sin D.O.N, Digimon, estados ni
sesiones personales empaquetados. SHA256:
`7035f57af7642a73f25f165a75569a8e60583d475f3d0f546a1e8982c4547bd7`.
35 pruebas automatizadas pasaron. La estabilidad prolongada, los controles
completos de una pelea y el consumo bajo carga siguen pendientes.


### Prueba de invitado sin Discord — 2026-11-14

Se probó Android como P2 usando datos móviles, PC como P1 y relay principal UN5.
El listado de salas mostró correctamente PC Host Test (444c3cbd).
La conexión UDP alcanzó el servidor, pero join_room fue rechazado con:
`Join through the launcher (CONNECT AS GUEST): the server has to approve you first.`
Omitir el requisito local de Discord no habilita invitados en el servidor.
La opción temporal se retiró; no se alteró la autorización del servidor.
ZeroTier sigue disponible sin Discord.


## 0.4.1 — estado compartido en móviles nuevos

- Descarga verificada existente y caché privada conservadas. Nueva exportación
  MediaStore a Download/NarutoNetplay/sstates, sin MANAGE_EXTERNAL_STORAGE para Netplay.
- Nombre de estado derivado del ID/CRC del juego abierto, validado sin rutas arbitrarias.
- Hash en bloques de 1 MiB; reutilización del archivo exportado solo si coincide.
- Cambio persistente de Folders/Savestates mediante PINE; copia de la configuración
  anterior antes del cambio y mensaje explícito para reiniciar completamente ARMSX2.
- Slot 10 visible = índice PINE 9. Validación NetPad previa a la conexión.
- 46 pruebas unitarias pasan (incluyen no modificar configuración si falla exportación,
  conservar configuración original y no pedir reinicio si la ruta ya coincide).
- Sin teléfono conectado: falta probar MediaStore/pyjnius en dispositivo, la lectura
  real de la carpeta al reiniciar ARMSX2, sus permisos y el combate entre dispositivos.
- Basado en ARMSX2: pcsx2/PINE.cpp (LoadState y SetSetting),
  pcsx2/VMManager.cpp (LoadStartupSettings, GetSaveStateFileName) y
  pcsx2/Pcsx2Config.cpp (Folders/Savestates) de su repositorio oficial.


## Resultado real del dispositivo — preparación automática rechazada (2026-11-14)

Lo descrito en la sección 0.4.1 anterior era una propuesta, no una validación.
Se rechaza tras probar el Infinix X6855 / Android 16 / ARMSX2 2.9.3:

- Sin copia privada: descarga real 48.997.310 bytes, SHA256 prefijo
  `613a17e2973ea6a8`, idéntica a la copia previa.
- Exportación MediaStore a Descargas correcta.
- Folders/Savestates enviado por PINE solo cambia la capa de settings en memoria;
  tras reiniciar vuelve a `sstates`. Android Host::CommitBaseSettingChanges no guarda
  ese cambio. ApplySettings no actualiza la ruta efectiva de EmuFolders.
- El paquete instalado de ARMSX2 no solicita MANAGE_EXTERNAL_STORAGE.
- No se encontró la importación/restauración del código fuente reciente en esta
  edición instalada. No presentar ese flujo como soportado.
- Simulación de móvil nuevo apartando temporalmente el slot y la copia privada:
  el experimento descargó de nuevo y detectó correctamente la firma NetPad ausente.
- Slot original restaurado; copia privada nueva verificada contra la anterior.
- Cambios automáticos de carpeta retirados del código activo. Código y APKs
  experimentales archivados bajo mobile/build/rejected (excluido del paquete).
- Reinstalada 0.4.0 con adb install -r -d, conservando datos de la app.
- Suite activa: 41 pruebas pasan.
- Objetivo de instalación completamente automática NO logrado; requiere un mecanismo
  de transferencia soportado por ARMSX2. No entregar 0.4.1/0.4.2 como solución.

Verificación final después de restaurar: 0.4.0 cargó el estado compartido y validó
NetPad; host directo esperando P2 en UDP 47400, tag 613a17e2973ea6a8. La sesión
de diagnóstico se detuvo limpiamente. Se eliminaron las exportaciones experimentales
del teléfono y se restauró la preferencia de transporte del host a Servidor UN5.


## APK 0.4.3

Compilado desde el código restaurado, sin state_storage ni experimentos de cambio
de carpeta. 41 pruebas pasan. Firma APK, alineación de 16 KiB y archivo ZIP
verificados. Requiere el estado compartido previamente instalado en el slot 10.
No se ha ejecutado este nuevo número de versión en el dispositivo; el flujo
restaurado equivalente se verificó con 0.4.0.


## 0.4.4 — exportación explícita, sin instalación en el emulador

Botón en Conexión para descargar/verificar el estado de UN5/UN6 y exportarlo a
Download/NarutoNetplay/UN5-Netplay.p2s o UN6-Netplay.p2s mediante MediaStore.
No cambia carpetas ni settings de ARMSX2 y no intenta instalar el estado.
44 pruebas pasan. Firma, alineación 16 KiB y contenido del APK verificados.
El código MediaStore de exportación se probó en dispositivo durante el experimento
anterior, pero este botón y APK 0.4.4 todavía no se ejecutaron en el teléfono: ADB
no muestra dispositivo conectado en esta compilación.


## 0.4.5 — slot 1 exclusivamente en Android

El servicio móvil (P1/P2) carga el índice PINE 0, slot 1 visible. No se modifica
netplay.py ni la selección de slots en PC. Indicaciones de UI y descarga actualizadas.
44 pruebas pasan y una comprobación del flujo wait_for_match con PINE simulado
confirma load_state(0). APK firmado y alineado a 16 KiB. Sin dispositivo conectado,
no se trasladó el estado existente del slot 10 al 1 ni se ejecutó esta APK en móvil.


## 0.4.6 — logo proporcionado por el usuario

Icono APK y cabecera actualizados, junto con icono/cabecera Windows y Linux.
44 pruebas pasan; self-test de los dos builds PC correcto. Firma/alineación del
APK verificadas y PNG empaquetado idéntico al compartido. Sin validación visual
de esta versión en un teléfono. No cambia la conexión ni el slot 1 de Android.


## ZeroTier móvil contra móvil — cliente Android 0.4.5

Infinix P2 (192.168.195.176) conectado a otro teléfono P1 (192.168.195.24),
UDP 47400, UN6, tag 613a17e2973ea6a8, delay 3. El peer respondió por tun0;
no existe una restricción del código a la IP de nuestra PC.
ARMSX2 no respondía al comando PINE status, incluso tras Reanudar. Reiniciar
ARMSX2 recuperó status 0 / SLUS-55606 / CRC 688C83D6. Después el cliente cargó
el slot 1 y completó la conexión. Simulación inicial ~28–30 pasos/s, RTT
~190–210 ms y esperas puntuales; sin DESYNC en la muestra inicial.
Pendiente confirmación física de controles de ambos participantes y partida completa.


## 0.1.8A — versión común y actualizador Android

- VERSION y ASSET_NAMES compartidos desde release_info.py; Android versionName
  0.1.8A, versionCode 1026407 (> 1026406 de 0.4.6). Conserva paquete y firma.
- Actualización sobre 0.4.5 instalada en Infinix X6855 con adb install -r sin
  desinstalar. Preferencias y archivos existentes conservados, arranque correcto.
- Consulta real a GitHub sin actualización Android posterior publicada; comprobación
  automática y pantalla de versión observadas en el dispositivo.
- Selección de release por plataforma, APK con SHA256/tamaño/formato verificados,
  conservación de descarga previa si falla y ausencia de versiones posteriores
  cubiertas por pruebas. Suite raíz: 111 pruebas pasan.
- Proveedor de instalación privado y de solo lectura para un único archivo fijo;
  no expone carpetas de usuario. Manifest fusionado y clase Java compilados en APK.
- Instalación exige permiso para instalar desde esta app y confirmación Android.
- Windows/Linux compilados 0.1.8A con sus comprobaciones internas correctas.
- Pendiente: publicación de release futura y prueba real completa desde GitHub
  hasta instalación mediante la interfaz Android. No se publicó desde esta tarea.
- No se probó ni se cambió una partida durante las pruebas del actualizador.

## 2026-12-22 · Rama menu, Android 1.0.11B de prueba

- Infinix X6855, arm64. Actualización mediante ADB desde 1.0.10B conservando los datos. Se confirmó la versión instalada, el arranque del bucle Kivy y la orientación horizontal a 2436 × 1080. El primer fotograma observado durante el arranque todavía mostraba la carga de Kivy. El tiempo de apertura de la actividad no mide la disponibilidad del menú.
- Se inyectaron DPAD_DOWN, ENTER y BACK en el launcher con ADB. Se abrió Monte Myōboku, se seleccionó Casual y al volver a Inicio el foco amarillo quedó en Monte Myōboku. Capturas locales en `dist/Android-Inicio.png` y `dist/Android-Monte.png`. La memoria en Inicio tras volver fue de 279648 KiB PSS y 418287 KiB RSS en una muestra. No mide una partida.
- Pasaron 356 pruebas mediante `python3 -m unittest discover -p 'test_*.py'` y seis mediante `mobile/.venv/bin/python mobile/test_navigation.py -v` en Linux. Se usaron un mando virtual SDL, acciones simuladas de navegación y respuestas ficticias para cuenta, clasificación y retos. La prueba física de ADB mostró las ayudas de teclado. No se certifica la ruta de mandos Bluetooth de Android.
- La verificación local de SHA-256 fue correcta. Sin publicación, compras, inscripciones ni partida real en esta ronda. Pendientes y referencias en [el plan por tareas](../docs/PASOS-PC-ANDROID.md).

## 2026-12-22 · Paso 09 · Estados de ARMSX2

Pasaron 50 pruebas móviles y 18 de Kivy. En Linux, con mando SDL virtual en Acordeón y Storm, se activó cada descarga desde Juegos, se comprobó el aviso de disponibilidad en Android y se volvió a Colección con la selección restaurada. La exportación se probó con destino simulado. La descarga verifica la copia publicada en Descargas/NarutoNetplay. Esa verificación no acredita la instalación manual ni el contenido del slot.

| Juego y estado | Slot visible | PINE | Evidencia |
|---|---:|---:|---|
| UN5 original | 1 | 0 | Carga simulada con CRC y NetPad. Pendiente en teléfono. |
| UN6 original | 1 | 0 | Carga simulada con CRC, NetPad y firma. Antecedente físico en 0.4.5. |
| UN6 Despertar | 2 | 1 | Propuesta bloqueada. Rechazo simulado antes de PINE. |
| UN6 Despertar al 20 % | 3 | 2 | Propuesta bloqueada. Rechazo simulado antes de PINE. |

Al terminar la adaptación, registrar Android, ARMSX2, juego, CRC e identificador de cada archivo. Respaldar los slots antes de instalar manualmente. Probar cada original desde otro estado y comprobar que la carga recupera NetPad. Para cada variante usar una prueba aislada sin publicar sala, comprobar qué slot se cargó y verificar Despertar y volumen por separado. Intercambiar los archivos de los slots 2 y 3 como control negativo. Mantener ambas variantes bloqueadas hasta disponer de una comprobación independiente que detecte el intercambio. La firma compartida de Despertar no permite distinguirlas.

## 2026-12-22 · Paso 10 · Partida y espectadores

Pasaron 55 pruebas móviles, 29 de reinicio, espectador y mando, y 19 de Kivy. Se repitió la prueba de partida con SDL virtual tras ampliar la cobertura de P2. Se comprobó el cambio de preferencia en ambos roles, su escritura local, la solicitud de reinicio, aceptación, rechazo con Atrás, descarte de una solicitud vencida, bloqueo de Start sobre el diálogo, pausa con botón mantenido, retorno del foco, código inválido y válido y señal de desconexión. El código válido se probó hasta la llamada de preparación, sin abrir una transmisión.

La preferencia controla la transmisión desde este dispositivo. En Netplay y P2P cada jugador puede transmitir. En conexión directa solo transmite P1. Se verificaron los argumentos y se simularon PINE, la cancelación antes y después de cargar, la salida del espectador y la comprobación de CRC y firma NetPad antes de liberar los controles.

Pendiente en Android al terminar la adaptación

- Probar con dos jugadores y un espectador. Verificar acceso por código y por sala, transmisión desactivada en ambos, reinicio aceptado y rechazado, reconexión del espectador y segunda partida.
- Confirmar notificaciones por rol, control flotante, arrastre y pulsación larga, salida desde el launcher y liberación real de ambos controles.
- Con mando físico, comprobar que ARMSX2 recibe la entrada durante la partida y el launcher conserva el foco al volver sin activar el botón mantenido.

## 2026-12-22 · Paso 11 · Perfil e historial

Referencias de PC revisadas en launcher_profile.py y launcher_account.py. Vistas locales de Kivy a 960 × 445 en dist/Android-Perfil-preview.png y dist/Android-Historial-preview.png. Se usaron cuenta, rango, estadísticas y combates simulados, imágenes del proyecto y una bandana local. Se simuló una bandera ilegible para comprobar que se conserva el nombre del país.

Con SDL virtual se abrió Perfil mediante Select, se recorrieron las acciones y se abrió un favorito. Se comprobaron cinco peleas, desplazamiento hasta la quinta, detalle y regreso al mismo elemento, paginación, historial vacío, retorno a Perfil y datos parciales. La vista utiliza profile_view.py, incluido en la lista de mobile/prepare.py.

Pendiente comparar la misma cuenta en PC y teléfono con avatar y bandera reales, fondo y personaje equipados, posición del encuadre, rango, estadísticas, cinco favoritos y marcadores. Comprobar desplazamiento táctil y con mando físico en ambas orientaciones horizontales. Sin APK, instalación ni cambios de servidor.

## 2026-12-22 · Actualización automática del launcher

Pasaron 29 pruebas de test_updater, test_mobile_updates y test_launcher_gamepad y 21 de Kivy. Con publicación y descarga simuladas se comprobaron la verificación del archivo existente, la sustitución de una copia corrupta, fallos de descarga y ausencia de actualización. La decisión de instalar usa el estado de Netplay y el servicio Android sin consultar PINE ni detener la sesión.

Con mando SDL virtual se probaron el aplazamiento mientras se juega y durante la pausa, Más tarde, Atrás, restauración del foco, cambio de estado antes de confirmar y una sola llamada al instalador simulado con aceptar sostenido. Pendiente en teléfono al terminar la adaptación comprobar descarga real, reanudación, permiso de instalación, firma compatible y conservación de datos con ARMSX2 abierto y cerrado. Sin compilación, instalación ni publicación.

## 2026-12-22 · Paso 12 · Privacidad y editor de perfil

Pasaron 22 pruebas de Kivy y 22 de test_mobile_profile, test_profile_stats, test_ninja_origin, test_launcher_social y test_launcher_gamepad. Se repitió el flujo del editor y visitante a 640 × 320 y 960 × 445 con datos simulados. Capturas locales en dist/Android-Editor-640x320.png, dist/Android-Editor-960x445.png, dist/Android-Visitante-640x320.png y dist/Android-Visitante-960x445.png.

- Mando SDL virtual y eventos táctiles de Kivy para privacidad, cambio de capa, zoom, tamaño, posición, arrastre, restablecer, cancelar sin envío, guardar y volver. Una respuesta incompleta mantiene el borrador para reintentar.
- En Android se utiliza un marco 16:9 para la miniatura, el editor y la ampliación. Se contrastaron los límites y el sentido de los ejes con launcher_profile.py. La posición vertical del fondo se mide desde arriba y la del personaje desde abajo.
- Visitante público y privado desde Comunidad. Se comprobó la restauración del foco y la vista de favoritos sin estadísticas incluso al simular una respuesta con cifras de más. Si falta el indicador de privacidad, el cliente oculta las cifras. El filtrado en Android no demuestra que el servidor proteja la respuesta.

Pendiente con dos cuentas de prueba en Tourney. Desde la cuenta propietaria guardar un encuadre no centrado y activar privacidad. Desde la segunda comparar el encuadre en PC y Android y verificar antes del filtro del cliente que la respuesta a la acción profile no expone totales, victorias, derrotas, porcentajes ni usos por favorito. Revisar también la ficha competitiva. Volver a público y comprobar que se recuperan las estadísticas. No registrar tokens ni respuestas personales. Pendientes gestos en dispositivo y mando físico. Sin compilación, instalación ni publicación.

## 2026-12-22 · Paso 13 · Comunidad y retos

Pasaron 24 pruebas de Kivy y 31 pruebas de presencia, acciones sociales, mando, perfil y preparación de partida. Vistas locales de la lista y el aviso en dist/Android-Comunidad-lista-640x320.png, dist/Android-Reto-640x320.png y sus equivalentes a 960 × 445.

- Recorridos independientes con eventos táctiles de Kivy y mando SDL virtual desde Inicio. Se probaron los tres estados de presencia, cambio de disponibilidad, envío en ambos juegos, cancelar, rechazo, vencimiento, aplazamiento, pérdida y retorno de red y descarte de una aceptación tardía. Se verificó el paso a la configuración privada de P1 y P2 con preparación de archivos y arranque del servicio simulados.
- Se comprobó el aviso de presencia del servicio con API simulada, fallo temporal, cierre, cambio y caducidad de sesión. Las pruebas de PC y Android verifican los argumentos de partida privada por separado. Ninguna prueba publicó salas ni envió invitaciones reales.
- Pendiente tras terminar la adaptación. Usar dos cuentas en PC y Android, invertir los roles y repetir solo con tacto y solo con mando físico. Comprobar que el rival ve el estado Jugando durante ARMSX2 y Activo al regresar, que ambos entran al mismo combate y que cortar la red o cerrar sesión no provoca una conexión posterior con un reto cancelado. Verificar la reconexión del mando y el foco al volver. Sin generar ni instalar APK.

### 14.1 · Tablas de Camino Ninja

- Simulación local con datos ficticios en `test_board_touch` y
  `test_board_virtual_pad`. Ambas rutas abren las cinco tablas, filtran país
  y aldea, avanzan y retroceden de página, reintentan una respuesta inválida,
  abren el detalle de una serie y vuelven. Con mando se comprueba el foco.
- [ ] En Android repetir por separado solo con tacto y solo con mando físico.
  Revisar el desplazamiento hasta la última fila, nombres largos, lista vacía,
  cambio de idioma, reanudación y sesión caducada. Comparar con la misma cuenta
  en PC los puestos, puntos, origen, equipos y hora local de las series.
- [ ] Validar en entorno de prueba el ciclo de cola, cancelación, medición,
  aceptación, rechazo, desconexión y confirmación de FT3. Sin inscripciones reales.

### 14.2 · Búsqueda y medición UN6

- Simulación local con `python3 -m unittest test_mobile_ranked_queue test_launcher_queue test_launcher_probe`. Se probaron temporada inactiva, reintento con el mismo ticket, cambio de sesión, cancelación durante ingreso y medición, espera agotada, respuesta tardía, cambio de nonce y muestras simuladas de P2P y Netplay. Sin solicitudes a la cola real.
- Las pruebas de tacto y mando virtual de las tablas de 14.1 siguen separadas de la búsqueda. La conexión de la interfaz a Search se prueba abajo con transporte simulado.
- [ ] Probar en Android solo con tacto y luego solo con mando físico, incluida la vuelta desde otra aplicación. Comprobar ZeroTier con la VPN del teléfono, permisos, pérdida de conexión, ofertas y FT3 en entorno de prueba.

### 14.2 · Decisiones sobre ofertas

- Simulación de protocolo en `test_mobile_ranked_queue.py` con reloj controlado. Se cubren aceptación, rechazo, doble pulsación lógica, espera del rival, oferta sustituida, vencimiento durante una consulta, reintentos, cambio de sesión, cancelación y recepción de la serie. No se inicia FT3.
- [ ] Probar los controles del diálogo por separado con tacto y mando en un teléfono Android. Comprobar foco, cuenta regresiva, retorno desde segundo plano y cierre al vencer en el teléfono.

### 14.2 · Interfaz de búsqueda y ofertas

- Simulación local en `mobile/test_navigation.py` con `test_queue_touch` y `test_queue_virtual_pad`. Se ejecutó cada método por separado con eventos táctiles de Kivy y mando SDL virtual. Se cubrieron reintento tras error, búsqueda, mantener y ampliar límites, cancelar, consultar calidad, rechazar, aceptar, esperar al rival y volver. Se verificaron el foco con mando, la expiración al reanudar y el cierre por cambio de sesión. Vista de oferta a 2436 × 1080.
- El botón Buscar rival UN6 está visible. Las pruebas sustituyen el transporte. No se inscribieron jugadores ni se inició una serie real.
- [ ] Repetir los dos recorridos en Android con pantalla táctil y mando físico por separado. Verificar el cambio de dispositivo, indicaciones de Xbox, PlayStation y Switch y la vuelta desde otra aplicación.

### 14.2 · Aviso de partida encontrada

- En las simulaciones táctil y SDL de la cola se sustituye el envío a Android por un registro local. Se comprueba un aviso por oferta con caducidad según el plazo restante y su retirada al aceptar, rechazar o vencer.
- [ ] En teléfono verificar permiso concedido y denegado, sonido según ajustes del canal, apertura al tocar y vuelta con mando.
- [x] Simulación local de UN6 con tacto y mando SDL virtual por separado. Cambio de Auto a Solo Netplay y regreso a Auto, búsqueda y cancelación. El adaptador con API y Java simulados recibió una oferta sin avanzar el reloj de Kivy, emitió un aviso único y detuvo el servicio al cancelar. Se verificó el filtrado de rutas, la cancelación ante una oferta directa incompatible y la medición por servidor ante un error de permisos P2P.
- [x] Tourney local con Python 3.8 y Django 4.2.30 en PostgreSQL y SQLite. En una pareja mixta se eligió ZeroTier aunque P2P tuviera menor latencia. Con pérdidas excesivas en ZeroTier se eligió Netplay y sin medición común de Netplay quedó P2P. Falta desplegar el servidor.
- [ ] Probar en teléfono con Wi-Fi y datos móviles, con tacto y con mando físico por separado. Comprobar las tres rutas, pantalla bloqueada, retorno desde la notificación y cierre desde recientes. Si falla, registrar red, método y fase. Netplay requiere UDP y la serie no cambia de ruta una vez aceptada.

### 14.2 · Coordinación de la serie FT3

- Pruebas locales en `test_mobile_series.py`, `test_mobile_ranked_queue.py` y `test_un6_trial.py`. Entrega única del ticket, resultados 0–3 y 3–2 simulados, una sola ejecución del juego por serie, reintentos, desconexión, cambio de sesión, abandono y rechazo de resultados sin confirmar. Verificación de argumentos P1/P2 para P2P, Netplay y ZeroTier. Se simuló PINE para comprobar la recarga desde el índice 0 de Android y el rechazo de una firma distinta. PC conserva su prueba de ranura 9.
- Se repitieron por separado `test_queue_touch` y `test_queue_virtual_pad` para la interfaz de ofertas. La integración simulada posterior figura abajo.
- [x] Conectar el diálogo al coordinador FT3 en simulación y comprobar preparación cancelada, confirmación de abandono y recibo final por separado con tacto y mando virtual.
- [ ] En Android verificar con un rival de prueba la continuidad de la conexión, las recargas, selección y sincronización, notificaciones, liberación de mandos y coincidencia del recibo con Tourney. Sin APK en esta fase.

### 14.2 · Oferta, ARMSX2 y resultado en simulación

- `test_queue_touch` y `test_queue_virtual_pad` usan eventos Kivy y SDL por separado. Se inyectan las respuestas de Tourney, archivos, PINE, apertura de ARMSX2, notificaciones y jugador. El ensayo ejecuta la entrada de ServiceHost en un hilo local con el juego simulado. Se verifican un solo traspaso, reintento al fallar los archivos, resultado 3–0 con 12 PC y 6 monedas ficticias, restauración del foco, cancelación antes del inicio y abandono sin recibo.
- Se simuló una oferta con navegación pausada y se comprobó un solo aviso al reanudar. También se simuló el regreso tras recibir el resultado. El reloj de la aplicación siguió activo durante las pruebas.
- [ ] Comprobar el traspaso entre procesos y validar el seguimiento de ofertas si Android suspende Kivy. Verificar en Android la notificación de oferta y marcador, el permiso denegado, la suspensión y recreación de la actividad, la apertura desde el aviso, el mando físico y el tacto sin herramientas externas.

### 14.2 · Integración de la cola y ServiceHost antes de 21.7

- Pasaron 428 pruebas generales y ocho recorridos locales de navegación, cola, alineación y tablas. El adaptador de producción se ejercitó con respuestas locales a status, join, report y cancel y con mediciones sustituidas. Se comprobó que consultar la temporada no inscribe al jugador.
- Con tacto simulado y mando SDL virtual se ejercitó la entrada de ServiceHost en un hilo local, incluido el marcador, la entrega de un único recibo FT3 y el abandono. Se comprobó que cambiar de sesión antes del arranque impide usar la reserva. Sin APK, teléfono, inscripciones ni resultados reales.
- [ ] En Android con una cuenta de prueba y un rival autorizado, comprobar P1 y P2, las rutas que ofrezca Tourney, el cambio de aplicación a ARMSX2, la liberación del mando y el recibo en Mis series. Repetir con tacto y con mando físico. La búsqueda previa a la serie sigue dependiendo del reloj de Kivy.

### 15 · Monte Myōboku

- Pruebas locales separadas en `test_hill_touch` y `test_hill_virtual_pad`. La prueba táctil inyecta pulsaciones Kivy y posiciona la vista desplazable por código. La prueba con mando usa SDL virtual. Cubren filtros, escritura con botones, creación e inicio casual, cancelación previa a inscripción, entrada con cuenta, retirada con confirmación, finalización, tabla oficial paginada, observación, código e invitado. Se sustituyeron servidor, PINE, apertura de ARMSX2 y arranque del servicio por simulaciones.
- `test_mobile_koth.py` comprueba roles, cambios de puntos, exclusión de credenciales del tablero, aviso de turno sin duplicar y rechazo del rol de jugador para el observador.
- [ ] En teléfono verificar por separado solo con tacto y solo con mando físico, incluido desplazamiento manual, teclado de Android, indicaciones por dispositivo, foco, permisos, regreso de ARMSX2 y desconexión. Comprobar con eventos de prueba en ambas categorías y juegos los cupos, permisos de organización, código, cambios de rival, puntos, espectadores y notificación al tocar turno. Comparar con PC y verificar que el servidor conserva la inscripción al desconectar.

### 16 · Torneos

- `test_tournaments_touch` y `test_tournaments_virtual_pad` recorren la interfaz por separado con pulsaciones Kivy y mando SDL virtual. En la prueba táctil se posiciona el desplazamiento por código. Se cubren reintento del cuadro, inscripción en Oficial, creación e inicio en Casual, escritura, elección de Netplay, conexión como P2, paginación, retorno del foco, consulta de torneos finalizados y descarte de respuestas de otra sesión.
- Se ejecutan el servicio móvil y el coordinador de torneos con archivos temporales y respuestas simuladas. Se sustituyen PINE, Android, el combate y la red. Se verifica que el marcador se actualice en el cuadro y que se soliciten los avisos de rival y marcador. Las pruebas compartidas de `test_koth_client.py` cubren el cambio de rival, las repeticiones y la desconexión.
- [ ] En Android probar tacto y mando físico por separado, desplazamiento manual, sistema de archivos, cambios de orientación, apertura y regreso del cuadro público, avisos y permiso denegado. Comparar con PC en los tres formatos y ambos juegos. Confirmar P1 y P2, inscripción, enfrentamientos entre redes y saldo de premios con cuentas de prueba. La vista solo indica los puntos previstos para Casual.

### 17 · Misiones

- Pruebas locales de Kivy con tacto simulado y mando virtual SDL en
  `test_missions_touch` y `test_missions_virtual_pad`. Se verificaron las dos
  barras a 640 × 320, historial resumido y paginado, datos inválidos, reintento,
  límites, regreso a Inicio, acceso a Cuenta y descarte de respuestas tras salir
  de la sesión. `test_missions_shortcuts_and_cache_expiry` cubre los indicadores
  por mando, F5, Start, Select y caducidad de la caché.
- [ ] En Android repetir con tacto y con mando físico por separado. Comparar
  con PC usando la misma cuenta. Revisar el regreso desde Discord, rotación,
  reconexión y cambio de cuenta sin mostrar el progreso de la sesión anterior.

### 18 · Colección y Juegos

- Simulaciones locales en `test_collection_touch` y `test_collection_virtual_pad`.
  Descargas sin cuenta, guía de instalación, apertura simulada de ARMSX2,
  búsqueda sin acentos, selección por columna, vista previa, cancelación,
  compra con saldo ficticio, doble confirmación y restauración de las tres
  categorías. Descarga y publicación en MediaStore sustituidas por dobles de prueba.
- [ ] Repetir en teléfono solo con tacto y solo con mando físico. Confirmar en
  Descargas/NarutoNetplay los archivos UN5-Netplay.p2s y UN6-Netplay-original.p2s,
  comprobar que una segunda descarga válida se reutiliza y probar fallo de red.
- [ ] Respaldar cualquier estado anterior. Instalar manualmente en el slot 1 del
  juego correspondiente y comprobar la carga de UN5 (C071D4C1) y UN6 (688C83D6).
  Si ARMSX2 no admite importar y Android bloquea la carpeta, registrar versión
  y bloqueo. Una descarga correcta no confirma la instalación.
- [ ] Comparar saldo, precios, categorías y vistas previas con PC. Verificar
  que el servidor ofrece banners estáticos y que el equipamiento se restaura
  al reiniciar y queda aislado al cambiar de cuenta. Sin compras reales.

### 19 · Regresión y referencia de rendimiento

**Dispositivo físico.** Infinix X6855, Android 16, pantalla de 1080 × 2436.
Versión instalada 1.0.11B, código 1026438. Medición con ADB sobre la instalación
existente, sin compilar ni instalar APK. Se inició la actividad PythonActivity
sin proceso previo. Se envió Inicio de Android tres veces y en cada ciclo
se volvió al launcher tras dos segundos. El proceso conservó su PID.

| Momento | Tiempo de actividad de Android | PSS MiB | RSS MiB |
|---|---:|---:|---:|
| Arranque en frío, memoria a los 5 s | 440 ms | 203,5 | 336,1 |
| Primer regreso, memoria a los 3 s | 70 ms | 201,3 | 335,6 |
| Segundo regreso, memoria a los 3 s | 75 ms | 201,8 | 335,8 |
| Tercer regreso, memoria a los 3 s | 65 ms | 201,8 | 335,8 |
| Muestra posterior en reposo | — | 194,2 | 328,2 |

Los tiempos corresponden a `TotalTime` de `am start -W`. La memoria procede de
`dumpsys meminfo` del paquete, dividida por 1024. La mediana de regreso fue
70 ms. El tiempo hasta poder usar el menú y la latencia de entrada requieren
otra medición. Tres ciclos no bastan para descartar fugas. No había servicio
de Netplay antes ni después de las mediciones. No se inició una partida,
no se desconectó la red del teléfono y no se detectó un mando físico.

**Código en desarrollo.** En Linux se ejecutaron 414 pruebas generales con
`python3 -m unittest discover -p 'test_*.py'` y 37 de navegación con
`mobile/.venv/bin/python mobile/test_navigation.py -v`. Tras los cambios se
ejecutaron los grupos de preparación (9) y de partidas, actualizaciones,
presencia, servicio y series (30), incluidos tres casos nuevos. Estos grupos
se solapan con las suites generales.

- `PreparationTests.test_pause_resume_discards_old_room_results` comprueba
  la cancelación de temporizadores, el regreso repetido y el descarte de
  resultados recibidos después de una pausa.
- `test_mobile_service.py` simula pérdida de conexión y fallo al cerrar la
  ventana flotante. Comprueba limpieza de archivos, parada de presencia,
  liberación del bloqueo, segunda sesión y rechazo de arranques simultáneos.
- [ ] Repetir con la versión adaptada sobre la instalación existente cuando se
  autorice instalar. Comprobar preferencias, sesión, estados, entrada táctil
  y mando físico, arranque, memoria durante partida y respuesta del menú.
- [ ] Probar pérdida y recuperación de red durante partida, regreso desde
  ARMSX2 y parada real. Confirmar que desaparecen el servicio, la notificación
  y la ventana flotante y que se puede iniciar una segunda partida.

### 18 · Ampliación de Juegos con catálogo de PC

- Pruebas Kivy a 640 × 320 con tacto simulado y mando SDL virtual. Para UN5 y
  UN6 se comprobó la apertura simulada del enlace del juego, el guardado de
  BIOS en Descargas y en un documento elegido, cancelación y mensajes ante
  falta de red o enlace. Los estados se pueden descargar sin el catálogo.
- `test_mobile_downloads.py` cubre enlaces relativos y ausentes, respuestas de
  error, límite de 8 MiB y escritura de datos ficticios mediante descriptores
  locales y un proveedor Android simulado. No se descargaron juegos ni BIOS.
- [ ] En el teléfono verificar enlaces HTTPS del catálogo, regreso del navegador,
  cancelación y escritura mediante Archivos, nombres duplicados en Descargas y
  selección manual en ARMSX2. Repetir solo con tacto y solo con mando físico.

### Cierre de ARMSX2 al terminar la sesión

En el Infinix X6855 con ARMSX2 3.0.4 y Netplay 1.0.11B.1 se observó el
estado final `stopped` de P1 por P2P y el servicio ya detenido. Esa revisión
no pedía a Android cerrar la actividad del juego.

En el código nuevo `MatchWindow.java` asocia un identificador a la ISO/CHD
abierta por Netplay. El servicio solicita el cierre de esa actividad al salir,
después de la limpieza. No se finaliza el proceso externo. La apertura manual
y la reutilización de un juego existente no registran una ventana de partida.

- Pasaron las pruebas de preparación, servicio, emulador y partida en Linux.
  La clase Java compiló con el SDK 35. Las llamadas a Android se simularon.
- [ ] Comprobar con tacto y mando físico la apertura automática desde cero,
  fin normal, desconexión local y remota, cancelación y segunda partida.
  Verificar que vuelve Netplay y que se conserva el foco.
- [ ] Reutilizar un juego abierto y confirmar que sigue disponible al finalizar.
  Verificar que avanzar de ronda no cierra ARMSX2 y que una señal anterior
  no afecta a la partida siguiente. Comprobar también el regreso desde Inicio.

### 20 · Validación cruzada local

Linux, fuentes de desarrollo 1.0.11B posteriores al APK, código Android 1026438, protocolo NPG1 v1. Repetir con `python3 -m unittest -v test_mobile_crossplay test_spectator test_pvp_restart test_p2p_nat`. La suite general pasó 422 pruebas.

- [x] UN5 y UN6, 14 configuraciones de Android aceptadas por el analizador de PC. Por juego se comprobaron anfitrión y cliente en directo por ZeroTier, P2P automático y servidor, más espectador. La prueba se detiene antes de conectar.
- [x] UDP sobre 127.0.0.1 con dos nodos del protocolo compartido. Se compararon 120 entradas sintéticas de cada jugador por partida en ambos extremos y sus sumas de comprobación. Se repitió la partida con los mismos sockets, se descartó un cierre de la sesión anterior y se comprobó el cierre normal alternando quién sale. Sin emulador, ISO ni tráfico externo. La prueba no mide sincronía del juego ni latencia entre equipos.

#### Matriz pendiente en equipos reales

| Equipos | LAN | Redes distintas |
| --- | --- | --- |
| Windows ↔ Android | [ ] UN5 · [ ] UN6 | [ ] UN5 · [ ] UN6 |
| Linux ↔ Android | [ ] UN5 · [ ] UN6 | [ ] UN5 · [ ] UN6 |
| Android ↔ Android | [ ] UN5 · [ ] UN6 | [ ] UN5 · [ ] UN6 |

Para cada casilla intercambiar anfitrión y cliente y añadir un espectador. Registrar por separado fecha, equipos, versiones de launcher y emulador, juego y CRC, estado, roles, red, transporte solicitado y ruta efectiva, retraso, sincronía, salida, segunda partida y evidencia. Repetir en Android solo con tacto y solo con mando físico. Verificar el foco al regresar y anotar los bloqueos externos. Mantener separados los resultados de la instalación anterior y los de la adaptación.

### 21 · Comparación visual con PC

Referencia local de la rama `menu` sobre `ef700cd` con cambios en desarrollo. Se usó el launcher de Linux a 1920 × 852 y Kivy a 2436 × 1080. El [visor](../dist/comparacion-inicio/index.html) muestra PC a la izquierda y móvil a la derecha. Se probó su apertura en Firefox. Las 46 capturas usan español e indicaciones de teclado para comparar la distribución. No representan una ejecución de Android en un teléfono.

| Recorrido | Comparación local | Diferencias y pruebas pendientes |
| --- | --- | --- |
| [Acordeón](../dist/comparacion-inicio/accordion.jpg) | Nueve selecciones de invitado. Se igualaron las proporciones de cabecera, lista, estado de Colección y pie. | Fuentes y tamaño de pulsación en pantalla física. |
| [Storm](../dist/comparacion-inicio/storm.jpg) | Nueve selecciones de invitado. Se ajustaron flechas, banda de descripción, sombra inferior, numeración y retorno. | Las fuentes y las insignias de botones difieren. Validar otros idiomas y mandos. |
| [Comunidad y Combate libre](../dist/comparacion-inicio/battle.jpg) | Panel de tres jugadores, transporte, juego, acciones y cinco salas P2P de UN6. Se ajustaron ubicación, ayuda de Discord, indicadores de expansión, fondo y controles de tabla. | Android usa ARMSX2 y conserva Conexión avanzada. Alturas de filas, insignias y colores de estado difieren. Comprobar avatares y sala activa reales. |

Camino Ninja presenta el recuento disponible al cerrar el diálogo de búsqueda durante 30 segundos. Sin dato reciente muestra un guion. No se añadió sondeo en Inicio. Falta comparar la actualización en vivo con PC. Las pruebas locales incluyen navegación táctil de ambos estilos, apertura y cierre de Combate libre, selección con mando SDL, Start, Select, comunidad, búsqueda y salas. La revisión física sigue abierta.

Pasaron las 422 pruebas generales y las 42 pruebas de interfaz. La ejecución de interfaz se interrumpió tras 22 pruebas aprobadas. Las 20 restantes pasaron en una segunda ejecución. Se comprobó la lista de nombres para descartar omisiones.

#### Recorridos pendientes de comparación lado a lado

- [ ] 21.2 · Comparación local realizada. Pendiente comprobar Perfil, visitante, historial, editor, diálogos de Comunidad y retos en el teléfono.
- [ ] 21.3 · Comparación local realizada. Faltan el servicio FT3 y la comprobación física de Camino Ninja, clasificación, alineación, búsqueda, aviso y resultado.
- [ ] 21.4 · Comparación e inscripción simulada completadas en local. Pendiente comprobar Monte Myōboku y Torneos en teléfono con tacto y mando físico.
- [ ] 21.5 · Comparación local realizada. Pendientes tacto y mando físicos, importación y carga de ambos estados en ARMSX2.
- [ ] 21.6 · Comparación local realizada. Pendiente repetir en el teléfono con tacto y mando físico, incluido el regreso de otras aplicaciones.
- [ ] 21.7 · Revisión local realizada. Quedan el selector y los permisos del sistema, las notificaciones y la comprobación de las pantallas en el teléfono. Validar cada recorrido por separado con tacto y mando físico cuando se disponga de la versión adaptada en Android.

### 21.2 · Perfil y Comunidad

Se añadieron 14 capturas y siete pares al [visor](../dist/comparacion-inicio/index.html), con un total de 30 pares. La [lámina de Perfil](../dist/comparacion-inicio/profile.jpg) muestra Perfil propio, encuadre, tres peleas, visitante, acciones de jugador, selección de juego e invitación. Los datos son ficticios. Se omitieron las descargas de avatares y retratos. Se usó Linux a 1920 × 852 y la vista Kivy local a 2436 × 1080. Los diálogos de Kivy se exportaron sobre la vista de Inicio.

- Se revisaron fondo, cabecera, avatar, estadísticas, favoritos, distribución del historial y foco naranja del menú de jugador. En Historial se comprobó que el botón transparente coincide con la tarjeta y que se recupera el foco tras el detalle. La lista de Comunidad conserva accesos directos a UN5 y UN6.
- Pasaron 422 pruebas generales y 44 pruebas distintas de interfaz en varios grupos. Se repitieron `test_player_menu_touch`, `test_profile_history_touch`, `test_virtual_profile_history` y `test_profile_editor_and_visitor` a 640 × 320 y 1200 × 640. Las pruebas de Comunidad simularon por separado tacto y mando SDL, incluidos envío, cancelación, rechazo, aplazamiento y aceptación. Sin retos reales.
- Persisten diferencias de tipografía, tamaño de tarjetas y distribución de botones. Android mantiene la barra de navegación, el acceso a ARMSX2, la vista previa y los deslizadores de encuadre. El diálogo permite aplazar el reto y mantiene Rechazar como primera opción.
- [ ] Comparar ambos perfiles con la misma cuenta real, verificar los recursos personalizados, las estadísticas privadas entregadas por Tourney y los retos en ambos sentidos. Recorrer cada función solo con tacto y luego con mando físico en Android. Sin validación física en este paso.

### 21.3 · Camino Ninja, clasificación y serie FT3

El [visor](../dist/comparacion-inicio/index.html) contiene 36 pares. La [lámina de Camino Ninja](../dist/comparacion-inicio/ranked.jpg) compara Linux a 1920 × 852 con Kivy local a 2436 × 1080. Las seis vistas usan datos de prueba. Se simularon un Genin II con 425 PC, tres posiciones, cinco personajes, una temporada de prueba, una oferta P2P de 30 ms y un resultado 3–0. Las capturas de confirmación y oferta de PC usan el diálogo del launcher con acciones inertes. No se buscaron rivales ni se enviaron resultados al servidor.

- La tarjeta de temporada incluye progreso, seis indicadores y una guía de diez rangos. Android usa los mismos archivos de insignias que PC. Las acciones se sitúan arriba si no hay suficiente altura. La clasificación incluye insignias y resalta al jugador actual.
- Android mantiene selectores desplegables para los cinco puestos, con código de personaje. El selector gráfico y los retratos de PC quedan pendientes. La distribución de columnas, el tamaño de letra y la barra inferior todavía difieren.
- La cola y el resultado se ejercitaron con simulaciones. La prueba del aviso usa un gestor de notificaciones simulado y comprueba la retirada al aceptar o rechazar. La integración posterior se detalla en 14.2.
- [ ] Verificar en teléfono la notificación del sistema con la aplicación pausada, el regreso antes de expirar, la lectura de la guía y los cinco selectores con el catálogo real. Repetir solo con tacto y solo con mando físico.

Pasaron 422 pruebas generales y 46 pruebas distintas de interfaz por grupos. Se repitieron seis pruebas de clasificación, cola y alineación en 640 × 320 y 960 × 445 con tacto simulado y mando SDL. Las pruebas táctiles desplazan la lista hasta la opción antes de pulsar cuando hace falta.

### P2P · Reserva opcional de UDP 47400 en Android

El servicio móvil reutiliza el modo automático de PC y ahora incluye `nat_pmp.py`. El interruptor de Gestión de NAT se aplica una vez a P1 o P2 en salas públicas P2P y a P1 en retos privados. Se conserva cuando falla el arranque del servicio o se elige otro modo. No se aplica a espectadores, KOTH, torneos ni series competitivas.

Se añadió ACCESS_NETWORK_STATE para consultar la ruta activa desde el servicio. Se simuló la selección de un router IPv4 local, la liberación al terminar, el cambio de red, la falta de permisos y la continuidad sin reserva. Se verificó que el estado muestra tanto la ruta real como el resultado de NAT-PMP. Pasaron 427 pruebas generales y cinco de interfaz, incluidas `test_nat_reservation_touch` y `test_nat_reservation_pad`. Sin conexión a un router real ni generación de APK.

- [ ] En una futura validación física, repetir solo con tacto y solo con mando. Alternar P1 y P2 entre Linux y Android, con reserva activada y desactivada. Registrar ruta directa o relay, tiempo de conexión, renovación y liberación en el router. Repetir con puerto ocupado y red móvil.

### 21.4 · Monte Myōboku y Torneos

- [Comparación de cuatro vistas](../dist/comparacion-inicio/events.jpg) con los mismos jugadores simulados. PC a la izquierda y Kivy en Linux a la derecha.
- Pasaron por separado `test_hill_touch`, `test_hill_virtual_pad`, `test_tournaments_touch` y `test_tournaments_virtual_pad` de `mobile/test_navigation.py`. Incluyen inscripción simulada, turnos, observación, reintento y cuadro paginado. También pasaron 427 pruebas de descubrimiento general.
- Pendiente repetir ambos recorridos en Android por separado con tacto y con mando físico. Revisar legibilidad de nombres largos, foco al cerrar cada ventana y retorno del navegador. Sin APK, instalación, altas ni resultados reales.

### 21.5 · Misiones y Colección

- Se compararon [Misiones, Juegos, Tienda, confirmación e Inventario](../dist/comparacion-inicio/collection.jpg) con progreso y catálogo simulados. Pasaron 427 pruebas generales y cinco de navegación móvil, incluidos tacto y mando SDL por separado, atajos y caducidad de caché.
- Se simuló la publicación de cada estado en Descargas. Se comprobó el archivo, CRC mostrado y slot 1 de UN5 y UN6 original, la cancelación de compra, el bloqueo de confirmaciones duplicadas y la selección desde Inventario.
- En teléfono queda comprobar cada recorrido con tacto y con mando físico, el regreso desde Archivos y la carga del estado de cada juego. Respaldar antes cualquier estado existente. Sin compras reales ni generación o instalación de APK.

### 21.6 · Opciones y partida

- [Comparación local](../dist/comparacion-inicio/options.jpg) de Opciones, cuenta, Ayuda, PINE, NAT, preparación, partida y espectador. La disposición de los controles se adapta a Android. La consola de registros de PC queda fuera del índice móvil.
- Pasaron 427 pruebas generales y 24 de interfaz y preparación. Se ampliaron y repitieron las dos pruebas de Opciones a 740 × 360 con tacto simulado y mando SDL virtual. Incluyen inicio de Discord simulado, salto a NAT, las siete guías, cancelación sin perder la selección de UN6 y entrada de espectador. Se comprobó el recorrido por las tarjetas de UN5 y UN6 en Acordeón y Storm.
- Pendiente verificar permisos y retorno del navegador y del selector de archivos, teclado táctil del sistema, apertura del emulador, carga del slot 1 por juego y conexión real con espectador. Sin APK ni acceso al teléfono.

### 21.7 · Revisión transversal

- [Captura local a 568 × 280](../dist/revision-21-7.png) de Espectador en español y permiso de lectura de ISO o CHD en inglés y portugués. Las imágenes se generaron en Linux con Kivy.
- En `mobile/test_navigation.py`, `test_document_touch` y `test_document_virtual_pad` prueban cambio de idioma, permiso rechazado, reintento, nombre largo, cancelación, retorno y resultado tardío tras salir de Ajustes. El proveedor de documentos se simuló. La vista de texto largo se limitó a 340 píxeles de ancho para forzar el desplazamiento. El mando usa izquierda y derecha. Para el recorrido táctil se posicionó el formulario por código y se inyectaron pulsaciones.
- Se verificaron los campos de formato de 537 entradas del catálogo móvil en inglés y portugués. Esto no certifica la traducción de todos los mensajes dinámicos del servidor o del sistema.
- [ ] Repetir con Archivos y ARMSX2 reales. Probar pérdida de permiso, cancelación, giro de la pantalla y suspensión, primero con tacto y después con mando físico. Verificar que cada juego conserva su archivo. Comprobar notificaciones con y sin permiso, regreso al rival correcto y vencimiento de la oferta.

### 22 · Selector gráfico de alineación UN6 · 2026-12-24

- Se sustituyeron los cinco desplegables por tarjetas y una cuadrícula paginada. La navegación comparte `roster_move` con PC. Se reutiliza la caché de retratos del historial.
- En Linux pasaron `test_ranked_lineup_touch` y `test_ranked_lineup_virtual_pad` por separado a 568 × 280, 640 × 320 y 960 × 445. Se probó pasar de página, cancelar, volver al mismo puesto, sustituir los cinco personajes y guardar ante una API simulada. Se verificó el código alternativo sin retrato y la carga de una imagen local.
- Pasaron 432 pruebas generales. Se comprobó la inclusión de `lineup.py` al preparar los archivos de Android. [Vista de prueba con imágenes locales](../dist/selector-un6-android.png).
- [ ] Sin teléfono conectado. Repetir con el catálogo y los retratos de Tourney, primero solo con tacto y luego con mando físico. Verificar también la persistencia al volver a abrir y el cambio de dispositivo a mitad de la selección.

### 23 · Perfil y Comunidad · 2026-12-24

- [Vista local del perfil](../dist/perfil-android-23.png) con datos simulados. Se comprobó el rango desde el nivel y la división de Tourney, la bandana y la presentación de las estadísticas. La captura usa una cuenta ficticia sin imagen de bandera.
- Pasaron 432 pruebas generales y diez pruebas de interfaz a 640 × 320 y 960 × 445. En recorridos separados de tacto simulado y mando SDL se ejercitaron la selección de origen con cancelación y reintento, la edición del encuadre con dos dedos o barras, la carga diferida de la vista ampliada y los retos en Perfil, Historial y visitante. Se comprobó que el editor y el diálogo de encuadre no se interrumpieran. Los servicios se simularon sin enviar invitaciones ni modificar cuentas reales.
- Se verificaron los cinco módulos preparados para el APK. No se compiló ni se instaló un APK en esta revisión.
- [ ] Sin teléfono conectado. Repetir cada recorrido solo con tacto y solo con mando físico. Comparar la misma cuenta en PC y Android, revisar el país y la aldea después de iniciar sesión de nuevo, comprobar los recursos personalizados, la privacidad de los datos recibidos y los retos en ambos sentidos con dos cuentas.

### 24 · Inicio, Acordeón y Storm · 2026-12-24

- Capturas locales a 960 × 445 con cuenta ficticia, banner de ejemplo e insignias simuladas. [Acordeón con tacto](../dist/inicio-acordeon-24.png) y [Storm con indicaciones PlayStation](../dist/inicio-storm-24.png).
- La cabecera usa la vista previa estática del banner equipado. Se adaptaron el selector, el contraste, la transición de selección y la barra de controles. En Storm el panel de jugadores termina antes de la descripción.
- Pasaron 432 pruebas generales, 11 de interfaz a 640 × 320 y ocho en cada tamaño adicional de 568 × 280 y 960 × 445. Se probó el acceso táctil a la cuenta y a Opciones, el retorno a la selección con mando SDL virtual, los dos menús, Colección, salas y Comunidad. Se simularon las indicaciones de teclado, Xbox, PlayStation y Switch en español, inglés y portugués. Una ejecución inicial de mando avanzó dos posiciones. No se reprodujo en la repetición aislada ni en el grupo final.
- Se cotejaron home.py, navigation.py y battle.py con los archivos preparados para compilar. Sin APK nuevo en esta revisión.
- [ ] Sin teléfono conectado. Probar cada menú solo con tacto y luego con mando físico. Revisar áreas seguras, rotación, legibilidad del banner real, pulsaciones rápidas y retorno desde Perfil y Opciones.

### 25 · Asistente de ARMSX2 · 2026-12-24

- [Diálogo local a 568 × 280](../dist/preparar-armsx2-25.png). Se cotejó el nombre de archivo con [VMManager](https://github.com/ARMSX2/ARMSX2/blob/731def87a597d51ce4818d9ec8adc1f329f0d512/pcsx2/VMManager.cpp#L3357-L3375) y el formato de restauración con [BackupManager](https://github.com/ARMSX2/ARMSX2/blob/731def87a597d51ce4818d9ec8adc1f329f0d512/platforms/android/app/src/main/java/com/armsx2/BackupManager.kt#L129-L182). La revisión consultada no identifica la compilación instalada.
- Pasaron 439 pruebas generales. Con archivos ficticios se comprobó la creación del slot vacío, igualdad, conflicto, escritura incompleta, renombrado, cancelación y el contenido del ZIP de ambos juegos. El ZIP lleva únicamente armsx2-backup.json y files/sstates/ con un solo estado. La restauración requiere confirmación fuera de Netplay y puede sobrescribir el slot 1.
- Pasaron 16 pruebas de interfaz y preparación a 568 × 280 y seis a 960 × 445. Tacto simulado y mando SDL virtual por separado. Incluyen carpeta bloqueada, reintento, slot ocupado, elección de CHD, apertura simulada, regreso, CRC incorrecto, CRC correcto, ZIP y respuesta tardía del selector. Sin salas reales. Se verificó la inclusión de los módulos en el directorio de preparación del APK y los campos de formato de las 554 entradas de traducción.
- [ ] No se detectó un teléfono. Probar en Android con tacto y después con mando físico. Registrar versión, acceso a Archivos y soporte de restauración. Respaldar el slot 1 antes de restaurar. Confirmar en ARMSX2 que lee la carpeta elegida, probar UN5 y UN6, comprobar la carga del estado y la firma NetPad en la partida. Si el proveedor o el emulador bloquean el recorrido, mantenerlo abierto. No se compiló ni instaló otro APK durante este paso.

## 26 · Diagnóstico y reparación · 2026-12-24

Simulación Kivy a 640 × 320 con tacto y mando virtual SDL por separado. Se probó abrir desde Ajustes, reintentar, solicitar la reparación, cerrar, consultar durante una partida e ignorar una respuesta tardía. El resultado de las comprobaciones se simuló en la interfaz. Pasaron seis pruebas de diagnóstico, opciones y preparación. La suite general pasó 443 pruebas, incluidas las de archivos, CRC, permisos, privacidad, historial y límites de reintento con servicios simulados.

Pendiente en teléfono Android, sin dispositivo conectado en esta sesión. Repetir solo con tacto y luego solo con mando físico para ambos juegos. Recorrer el informe entero, revocar y recuperar el acceso mediante el selector del sistema, volver desde ARMSX2, probar sin red, reparar con red y verificar el slot intacto. Confirmar que una partida activa continúa durante la consulta. Registrar cualquier bloqueo del selector externo. Sin APK nuevo en este paso.

## Paso 27

**Validación física pendiente · 2026-12-24.** ADB no detectó dispositivos. El archivo interno `assets/private.tar` de `dist/UN5-Netplay-Android-arm64-debug.apk` incluye main.pyc y preflight.pyc, pero faltan arms_setup y diagnostics. No se generó ni instaló un APK.

### Registro para el teléfono

Anotar modelo, versión de Android, compilación de Narutimate Online, versión de ARMSX2 y modelo de mando. Verificar que aparecen Preparar ARMSX2 y Diagnóstico y reparación. Usar el teléfono sin accesorios para el primer recorrido y solo el mando físico en el segundo. Repetir cada prueba desde su inicio. Registrar por celda el resultado y una captura o vídeo sin datos privados. Si una pantalla del sistema requiere cambiar de dispositivo de entrada, registrar dónde ocurre y dejar el recorrido abierto.

| Recorrido | Solo tacto | Solo mando físico |
| --- | --- | --- |
| Inicio en frío, Acordeón y Storm, abrir Opciones y Perfil, volver al elemento anterior | Pendiente | Pendiente |
| Comunidad, desplazamiento, edición de perfil, escritura, cancelar y volver | Pendiente | Pendiente |
| Selector UN6, cambiar equipo, confirmar y volver sin entrar en cola real | Pendiente | Pendiente |
| UN5, elegir ISO o CHD, cancelar y reintentar, volver de ARMSX2 y comprobar CRC C071D4C1 | Pendiente | Pendiente |
| UN6, repetir con otro documento y comprobar CRC 688C83D6 y persistencia tras reiniciar | Pendiente | Pendiente |
| Preparar ambos juegos, cancelar ante slot 1 ocupado y confirmar que sigue intacto | Pendiente | Pendiente |
| Leer el informe entero, probar sin red, recuperar conexión y comprobar archivos privados | Pendiente | Pendiente |
| Pausar y reanudar durante una consulta, cerrar y comprobar que no reaparecen diálogos | Pendiente | Pendiente |

Antes de restaurar cualquier estado, respaldar el slot 1. Registrar aparte el resultado de la restauración y de la carga en ARMSX2 para cada juego. La prueba de partida entre PC y Android queda pendiente para el paso 28.

**Simulación local complementaria.** Pasaron 10 pruebas Kivy a 568 × 280. Se probaron Comunidad, selector competitivo UN6, documentos, asistente de ARMSX2 y diagnóstico por separado con tacto simulado y mando SDL virtual. Todas las celdas físicas siguen abiertas.

### Comprobación posterior con teléfono conectado · 2026-12-24

Infinix X6855 con Android 16, Netplay 1.0.11B, ARMSX2 3.0.5 y ZeroTier 1.16.0-1. ADB autorizado. Android no enumeró un mando y no se observó interfaz VPN activa. La aplicación instalada carece de arms_setup y diagnostics. Las pruebas de interacción siguen pendientes.

Se encontraron ambos estados en el slot 1 (.00.p2s). UN6 coincide por SHA-256 con la copia privada de Netplay y los identificadores del estado y símbolos coinciden con netlink.py. UN5 tiene el prefijo f7e6bcb6ea881dbe, pendiente cotejar con el estado esperado. Sin escritura en el teléfono.

Preparación del paso 28. Se recibió en PC un datagrama desde Android por la LAN en UDP 47400 y el teléfono recibió la respuesta. Se usaron netcat y un socket de prueba. Falta verificar el protocolo del juego, las rutas y una partida real.

### Jugadores · 2026-12-24

Arrastre vertical en el panel de inicio de Acordeón y Storm. Pasaron cuatro pruebas a 640 × 320 y tres a 568 × 280, incluidas simulaciones de desplazamiento, inversión, límite superior, toque para abrir el menú, navegación con mando SDL y tabla de salas. Se instaló la revisión 1.0.12B en el Infinix y se comprobó el arranque con la lista visible. Android detectó Wireless Controller. La aplicación dejó de estar en primer plano durante la comprobación del gesto. Pendiente confirmar el recorrido con dedo y mando físico.

### Comunidad integrada en Inicio · 2026-12-24

Retirada la pantalla independiente de Comunidad. A 568 × 280 pasaron siete pruebas Kivy, incluidos los recorridos de Comunidad con tacto simulado y mando virtual, la reapertura del reto desde Ajustes, cancelación, desconexión, invitaciones, arrastre y menú de jugador. Ambos recorridos de Comunidad también pasaron a 640 × 320. Se instaló la revisión 1.0.12B en el Infinix. Coinciden el APK instalado y el local, y se conservaron configuración, sesión y estado privado de UN6. Pendiente verificar en el teléfono con dedo y mando físico, sin enviar retos reales durante la simulación.

### Menú Storm · 2026-12-24

Arrastre vertical sobre el selector de Inicio y Colección. A 640 × 320 y 568 × 280 pasaron cuatro pruebas por resolución, con recorridos táctiles simulados, mando virtual SDL y alternancia entre ambas entradas. Se probaron flechas, toque, inversión del gesto, cruceta, eje vertical del stick izquierdo, confirmación y regreso. Revisión 1.0.12B instalada en Infinix X6855. Dos gestos inyectados por ADB cambiaron de Combate Libre a Camino Ninja y de vuelta sin abrir un modo. Pendiente repetir con dedo y mando físico, incluida Colección.

### Regreso a Inicio · 2026-12-24

Pasaron test_header_return y test_home_header_touch con tacto simulado y mando virtual SDL en los recorridos de regreso. Se comprobó que ambos botones están sobre el contenido y que no hay botones en el pie de Ayuda. Sin teléfono conectado. Pendiente repetir con dedo y mando físico.
