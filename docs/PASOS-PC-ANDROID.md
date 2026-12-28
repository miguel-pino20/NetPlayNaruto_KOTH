# Narutimate Online · De PC a Android, una tarea por sesión

**No generar ni instalar otro APK hasta terminar la adaptación**, por indicación del usuario. Trabajar con código y vistas locales. La versión instalada anteriormente no contiene los cambios siguientes.

**27 · Validación física abierta.** [Registro de pruebas por dispositivo de entrada](../mobile/VALIDATION.md#paso-27). El APK disponible del 23 de diciembre carece de los módulos de los pasos 25 y 26.

**26 · Diagnóstico y reparación implementados y simulados.** [Vista local](../dist/diagnostico-26.png). Pendiente la validación física del paso 27 con tacto y mando.

**25 · Preparación de ARMSX2 implementada y simulada.** [Asistente](../dist/preparar-armsx2-25.png). Mantener abierto hasta verificar carpeta, restauración, CRC y slot 1 por juego con tacto y mando físico. El siguiente paso es diagnóstico y recuperación de errores.

**24 · Inicio, Acordeón y Storm actualizados.** [Vista Acordeón](../dist/inicio-acordeon-24.png) y [vista Storm](../dist/inicio-storm-24.png). Pendiente validar en Android con tacto y mando físico.

**23 · Perfil y Comunidad adaptados en Kivy.** [Pruebas locales y validación física pendiente](../mobile/VALIDATION.md).

**22 · Selector gráfico UN6 implementado y simulado.** Ver [pruebas y validación física pendiente](../mobile/VALIDATION.md).

**21.7 · Revisión local realizada.** [Vista compacta](../dist/revision-21-7.png). Mantener pendiente la comprobación física. El seguimiento de ofertas de UN6 en pausa (14.2) pasó la simulación local. No inscribir jugadores reales durante las simulaciones.

Mantener el paso 20 abierto para las pruebas entre equipos reales de `mobile/VALIDATION.md`. Sin APK, instalación ni acceso al teléfono. Mantener abiertos el servicio en segundo plano de 14.2 y las comprobaciones físicas de 15–19. No generar ni instalar APK. No inscribir jugadores reales durante las pruebas. Quedan pendientes las comprobaciones físicas de 07–14, los retos reales en ambos sentidos, la comparación de perfiles con la misma cuenta y la privacidad en la respuesta real de Tourney. Mantener 04 abierta para comprobar la cabecera y los controles en el teléfono. Para los rótulos de Storm ejecutar `python3 mobile/render_home.py` desde la raíz con Pillow y Tk. Solo genera PNG. Probar con `mobile/.venv/bin/python mobile/test_navigation.py -v`.

### Estado de la versión instalada de prueba Android 1.0.11B

- **01–03** · `mobile/navigation.py` y `launcher_gamepad.py`. Entrada SDL virtual probada en Linux. En Infinix X6855 se comprobó la pantalla a 2436 × 1080 y una tecla de cruceta inyectada por ADB. Eso verifica la ruta de teclado, no la detección de un mando Android real. Pendientes conexión en caliente, indicaciones por modelo, retorno desde ARMSX2 y rotación inversa.
- **04–06** · `mobile/hub.py` y `mobile/main.py`. Inicio de seis modos con fondos de PC, cuadrícula compacta y selector Storm simplificado. Select abre Perfil, Start abre Ajustes. La apertura automática de ARMSX2 se sincroniza entre Ajustes y Partida. Pendientes diseño final de ambos estilos, completar traducciones y validar navegador Discord con cuenta real.
- **07–10** · Partida conserva anfitrión, cliente y espectador. Filtro por juego en salas y verificación de sesión al terminar la preparación. `mobile/host.py` admite retos privados y mantiene la comprobación del CRC y del estado original en slot 1. No habilitar variantes de Despertar hasta validar en ARMSX2 su correspondencia con los slots y sus firmas. Falta comprobar carga de ISO y partidas completas.
- **11–13** · Perfil, favoritos, avatar, historial, editor con vista previa, privacidad y aldea/país. Comunidad usa la API de PC y permite consultar perfiles y gestionar retos. Inicio, Partida, Perfil, visitantes e Historial permiten responder retos. Los aplazados se retoman en Comunidad. Insignias, gestos, encuadre de visitantes y primera selección de origen simulados en el paso 23. Faltan pruebas con dos cuentas. Verificar privacidad también en la respuesta del servidor.
- **14** · Temporada y alineación con validación compartida en `ranked_roster.py`. `mobile/standings.py` muestra Mundial, País, Aldea, Equipos y Mis series. Pendientes la prueba con Tourney y la cola. PC usa FT3 aunque el módulo se llame `launcher_ft2.py`. No enviar jugadores a la cola sin poder completar la serie.
- **15–18** · Inicio enlaza los flujos existentes de Monte Myōboku y Torneos. Misiones usa los límites de PC (3 partidas y 5 victorias). Colección incluye tienda, inventario filtrado por propiedad y Juegos con CRC y descarga de estados. Faltan equivalencia de catálogo y comprobaciones reales de inscripción, observación, resultados y compras. No realizar compras ni inscripciones reales durante las pruebas automatizadas.
- **19–20** · Referencia de rendimiento de 1.0.11B en Infinix X6855 registrada en `mobile/VALIDATION.md`. APK de depuración arm64 en `dist/UN5-Netplay-Android-arm64-debug.apk`. Pendientes mediciones de memoria y reconexión, pruebas multijugador Windows/Linux ↔ Android y Android ↔ Android entre redes y revisión antes de publicar. Sin publicación ni cambios de servidor.


## Cómo continuar con poco contexto

Copia esta petición al iniciar una sesión.

> Lee AGENTS.md y el inicio de docs/PASOS-PC-ANDROID.md. Ejecuta la tarea indicada como siguiente sin compilar APK hasta finalizar la adaptación. Busca por símbolo en los archivos de esa fila y consulta únicamente la sección relacionada del plan anterior si hace falta. Comprueba el resultado, actualiza el estado y deja el próximo paso. No publiques nada.

Usa `git status -sb` y `git rev-parse --short HEAD`. Si cambió la referencia, revisa solo las diferencias relevantes para la tarea. Para localizar una fila usa `rg '^\| 01 ' docs/PASOS-PC-ANDROID.md` cambiando el número. Evita cargar registros completos, binarios, carpetas de compilación o todo `mobile/main.py`. Las rutas son relativas a la raíz. En la tabla, «app» significa `mobile/main.py`.

**Estado**. Una casilla vacía indica trabajo o verificación pendiente. Marca [x] únicamente con evidencia. Si falta dispositivo, deja [ ] y anota qué parte se simuló. Al terminar sustituye el número de arriba y añade una línea al registro final. Si una tarea resulta grande, deja como siguiente su primer subpaso pendiente.

## Decisión técnica

Mantener Python y Kivy inicialmente. PC usa Tkinter. Android ya cuenta con servicio de partida, ventanas flotantes, Discord, descargas, actualizaciones y funciones de juego. `mobile/prepare.py` copia módulos comunes como `pine.py`, `netplay.py`, `rooms.py` y `wire.py`. Reescribirlos duplicaría el mantenimiento del protocolo. Reconstruir en Kivy las vistas que lo requieran y conservar los servicios. El objetivo incluye las mismas acciones, ajustes y resultados con mando y tacto. Los botones del juego dentro de ARMSX2 se verifican por separado.

La configuración actual usa pantalla completa en ambos sentidos horizontales. El empaquetado incluye `launcher_gamepad.py` y la navegación de Kivy usa `mobile/navigation.py`. Si faltan eventos, comparar lo que recibe Android con lo que recibe Kivy. Si Android los recibe, probar un adaptador Java o Kotlin mediante el puente Android. Si tampoco llegan a Android, revisar dispositivo y mapeo. Considerar sustituir toda la interfaz por Kotlin/Compose solo tras reproducir un bloqueo persistente de entrada, ciclo de vida o rendimiento y demostrar que un prototipo nativo lo resuelve con el mismo mando y teléfono. Comparar latencia, memoria, arranque, tamaño del APK y coste de integrar Python. Conservar la versión funcional hasta verificar el reemplazo.

## Reglas para cada pantalla

**Criterio de cierre obligatorio para los pasos 01–20.** Cada flujo debe funcionar directamente en Android sin depender de un PC, ADB ni periféricos de escritorio. Verificar dos recorridos completos e independientes en el teléfono, uno solo con tacto y otro solo con mando físico. Incluir entrada de texto, permisos, archivos, errores y retorno desde otras aplicaciones cuando corresponda. Comprobar además el cambio de dispositivo durante el recorrido. Las simulaciones se registran como avance local. Mantener abiertos los pasos con bloqueos, incluso si proceden de Android o ARMSX2.

- Reutilizar `direction`, `MenuInput` y `controller_layout` de `launcher_gamepad.py`. Normalizar ejes y botones antes de aplicarlos. Evitar depender de XInput en Android. Compartir acciones entre tacto, ratón, teclado y mando.
- Cruceta o stick para mover. En orden Xbox / PlayStation / Switch, aceptar A / ✕ / B, volver B / ○ / A, Opciones Start / Options / +, Perfil Select o View / Share / −, Comunidad Y / △ / X, categorías LB-RB / L1-R1 / L-R. Teclado Enter, Esc, F1, F2, F3 y Q/E respectivamente. Mostrar indicaciones del último dispositivo activo y controles táctiles equivalentes.
- Verificar con mando físico o virtual entrada, selección visible, desplazamiento, confirmación, cancelación, error y regreso al mismo elemento. Solo la capa superior procesa la pulsación. Esperar neutral al cambiar de foco. Probar desconexión y reconexión, Atrás del sistema y cambio a tacto. Registrar aparte las limitaciones de diálogos externos.
- Mantener la ruta móvil anterior disponible durante la transición. Conservar preferencias y sesiones. Revisar que cada módulo y recurso nuevo llegue al APK. Si cambia código común, ejecutar también las pruebas de PC.

## Tareas y comprobación de cierre

| ID | Estado | Trabajo y punto de entrada | Evidencia mínima adicional |
|---|---|---|---|
| 01 | [ ] | Crear prueba aislada de entrada en Android. Revisar `launcher_gamepad.py`, `test_launcher_gamepad.py`, `mobile/prepare.py` y app `build`. Empaquetar las acciones comunes y conectar una lista de tres opciones y un diálogo de prueba en modo desarrollo. | Registrar eventos y acciones. Mantener aceptar abre una sola vez. Al volver no se activa el fondo. Repetición vertical tras 420 ms y cada 130 ms. Comprobar en APK de prueba antes de elegir otro lenguaje. |
| 02 | [ ] | Generalizar foco, pila de vistas, retorno y barra de ayudas. App `page`, `button`, `field`, `on_pause`, `on_resume`. | Lista larga, formulario con teclado en pantalla, selector, botón deshabilitado, error y retorno de otra app. Ningún evento duplicado. |
| 03 | [ ] | Horizontal en ambos sentidos, pantalla completa y áreas seguras. `mobile/buildozer.spec`, app `watch_android_safe_area`, `SafeArea.java`. | Revisar manifiesto y capturas 16:9, 18:9, 19.5:9, 20:9, tablet y ventana redimensionada. Sin recortes tras rotar o volver de permisos. |
| 04 | [ ] | Inicio, encabezado, Acordeón y Storm. Comparar `launcher.py` función `_navigation`, `launcher_menu.py`, `test_menu_structure.py`. Incluir fondos de `assets/Banner_Menu/` mediante `mobile/prepare.py`. | Comparar capturas, orden, textos, fondos y selección restaurada en ambos estilos. Identificar entradas de PC aún sin funcionalidad. |
| 05 | [ ] | Opciones e idioma. App `persist`, `change_language`, `check_updates`, `mobile/mobile_locale.py`, `mobile/updates.py`. | Menú, idioma, ZeroTier, ARMSX2, ayuda, actualizar y salir. Reiniciar conserva cambios. Inicio automático coincide en Opciones y Combate libre. |
| 06 | [ ] | Discord y cuenta. `launcher_account.py`, `discord_auth.py`, app `login`, `cancel_login`, `logout`. | Primer acceso, cancelar navegador, caducidad, reconectar y cerrar sesión. Validar identidad sin registrar secretos. |
| 07 | [ ] | Combate libre. App `transport_mode`, `start_host`, `start_client`, `refresh_rooms`, `mobile/backend.py`. Replicar Netplay, P2P y ZeroTier, UN5/UN6, crear y buscar. | Salas reemplaza Comunidad y vuelve al salir. Filtros, ping, tiempo, IP, IPv6, códigos privados, sala vacía, llena o desaparecida. Verificar rutas reales del código vigente. |
| 08 | Local | Preparación del emulador. `mobile/preflight.py`, `mobile/emulator.py`. App `open_emulator`, `test_pine`, `mobile/downloads.py`, `mobile/host.py`. Revisar inicio manual y automático, permisos y soporte real para abrir ISO/CHD. | PINE 28011, CRC, símbolos, estado y firma NetPad. Si falta configuración, cancelar sin publicar sala. Revalidar sesión antes de reanudar. Mantener apertura manual si hace falta. |
| 09 | [ ] | Estados. Revisar bloque A1 del plan anterior y `mobile/VALIDATION.md`. Diferenciar descarga, instalación manual y carga. | Original UN5/UN6 en slot visible 1, índice 0. Verificar por separado UN6 Despertar y volumen 20 % en slots propuestos 2 y 3. No asumir que la firma común distingue variantes. |
| 10 | [ ] | Partida y espectadores. `mobile/host_service.py`, `mobile/floating.py`, `spectator.py`, `pvp_restart.py`. | P1/P2, permitir o denegar espectador, observar por código, reiniciar, rechazar, desconectar y liberar controles. ARMSX2 recibe el mando sin mover menús ocultos. Recuperar foco al salir. |
| 11 | [ ] | Perfil e historial. `launcher_profile.py`, app `load_history`, `apply_appearance`. | Aldea, país, bandana, bandera, avatar, fondo, personaje, estadísticas y cinco tarjetas desplazables. Comparar misma cuenta en PC y móvil. |
| 12 | [ ] | Privacidad y editor de perfil. `mobile/profile_editor.py`, `mobile/profile_view.py`, `mobile/backend.py` y `mobile/hub.py`. `launcher_avatar.py`, `launcher_profile.py`, app `appearance_picker`. | Mover, ampliar, restablecer, cancelar y guardar con mando y tacto. Verificar encuadre entre plataformas. Visitante de perfil privado recibe favoritos sin cifras en la respuesta del servidor. |
| 13 | [ ] | Comunidad y retos. `mobile/hub.py`, `mobile/battle.py`, `mobile/presence.py`, `launcher_social.py`, `test_launcher_social.py`. | Activo, jugando y desconectado. Consultar perfiles, retar disponibles, elegir juego, aceptar, rechazar, cancelar y perder conexión en ambos sentidos PC ↔ Android. |
| 14 | [ ] | Clasificación. Revisar `launcher_ranked.py`, `launcher_queue.py`, `test_launcher_ranked.py` y `test_launcher_queue.py`. | El plan anterior la excluía. La prueba actual de PC incluye `menu.ranked`. Comprobar qué acciones están habilitadas y replicar solo esas, incluida salida de cola si corresponde. |
| 15 | [ ] | Monte Myōboku. `launcher_koth.py`, `mobile/koth.py`, app `join_koth`. | Casual y Oficial, crear, buscar, entrar, observar, cola, turnos, puntos, cambio de rival y salida. |
| 16 | [ ] | Torneos. `launcher_tournaments.py`, `mobile/tournament_menu.py`, app `render_tournaments`, `connect_tournament`. | Casual y Oficial, inscripción, cuadro, cruce, partida, resultado y premios según servidor. |
| 17 | [ ] | Misiones. Buscar `menu.missions` en PC y seguir su acción actual. | Igualar contenido, disponibilidad y retorno. Si PC solo muestra información, documentarlo. |
| 18 | [ ] | Colección. App `open_store`, `render_store_cards`, `purchase_store_item`, `open_collection`. | Tienda, Inventario y Juegos. Saldo, categorías, búsqueda, vista previa, compra simulada y equipamiento persistente. Conservar columna y evitar compras duplicadas. Desde Juegos ofrecer juego, BIOS y estado por separado. Verificar los estados de Netplay UN5 y UN6 para instalarlos manualmente en el slot 1 de cada juego en ARMSX2. |
| 19 | [ ] | Regresión y rendimiento. Revisar `test_mobile_*.py` y las pruebas de cada módulo compartido. | Actualizar sobre instalación existente. Medir arranque, memoria y respuesta en el mismo dispositivo. Probar pausa, red perdida, reconexión y cierre sin servicio huérfano. |
| 20 | [ ] | Validación cruzada en equipos reales. Registrar en `mobile/VALIDATION.md`. | Windows y Linux frente a Android, Android frente a Android, LAN y redes distintas. Alternar anfitrión, cliente y espectador. Verificar ambos juegos, sincronía, fin y segunda partida. Separar resultados por transporte y versión. |
| 21 | [ ] | Capturar cada pantalla del launcher de PC y reproducir su diseño en Android. Incluir ambos estilos de Inicio, menús, listas, diálogos y estados de selección y error. | Comparar las capturas de PC y móvil lado a lado con los mismos datos. Igualar distribución, fondos, iconos, textos y foco, adaptando tamaños y áreas táctiles. Verificar cada recorrido en el teléfono sin depender del PC, primero solo con tacto y después solo con mando físico. Registrar las diferencias en `mobile/VALIDATION.md`. |

## Referencias y registro

Consultar por sección el [plan de diseño y slots](PLAN-ANDROID-NETPLAY.md), la [guía Kivy](GUIA-KIVY-INTERFAZ-ANDROID.md) y las [pruebas de dispositivo](../mobile/VALIDATION.md). Esta lista ordena la ejecución y adelanta la prueba de mando para decidir pronto si Kivy es suficiente.

- 2026-12-22 · Base PC `ef700cd` · `python3 -m unittest test_launcher_gamepad test_menu_structure` · 10 pruebas aprobadas. Sin APK ni mando físico en esta revisión. Sigue 01.
- Plantilla para continuar · Fecha y tarea · revisión y archivos · equipo, mando y transporte · prueba y resultado · limitación · siguiente acción concreta.

### 2026-12-22 · Registro histórico de la primera implementación de 01–03

- 01 · `launcher_gamepad.py` comparte SDLController con Kivy sin consumir su cola de eventos. `mobile/prepare.py` incluye ese módulo y `mobile/navigation.py`. La lista de tres controles y el diálogo de desarrollo viven en `mobile/test_navigation.py`, separados de la app distribuida. El APK utiliza directamente los controles del launcher.
- 02 · Navegación lineal, borde visible, desplazamiento, historial de pantallas, selectores, botones, campos, interruptores y pausa. Start abre Ajustes. Select enfoca la cuenta Discord en Ajustes hasta implementar Perfil (11). Los botones superiores recorren las pestañas existentes. Pendientes las pruebas reales de reconexión, escritura con teclado del sistema, diálogos externos y regreso desde ARMSX2. Comunidad llegará en 13.
- 03 · `mobile/buildozer.spec` configura pantalla completa y sensorLandscape. `mobile/main.py` compacta las barras y conserva SafeArea. Se comprobó el espacio disponible en 640×360, 720×360, 780×360, 800×360, 1024×768 y 640×320 con Kivy en Linux. Falta comprobar recortes, gestos, rotación física y plegables.
- Pruebas · `mobile/.venv/bin/python mobile/test_navigation.py -v` pasó 5 pruebas con SDL virtual, acciones simuladas y pantalla Kivy sin ventana visible. `python3 -m unittest test_launcher_gamepad test_menu_structure test_mobile_base test_mobile_downloads test_mobile_updates test_mobile_koth` pasó 52. APK arm64 local en `dist/UN5-Netplay-Android-arm64-debug.apk`, SHA-256 y módulos empaquetados verificados.
- Siguiente comprobación · En el teléfono abrir Partida, recorrer los roles con cruceta y stick, desplegar el juego, mantener aceptar, cancelar y volver. Verificar que solo se active una opción. Probar Start, Select, desconectar y reconectar el mando, alternar con tacto y girar el teléfono. Si falla, registrar modelo del mando y acciones SDL antes de evaluar un puente nativo.

### 2026-12-22 · Verificación del APK instalado

Infinix X6855 actualizado a 1.0.11B. Se verificó Inicio → Monte Myōboku → Atrás con foco restaurado mediante teclas ADB. 356 pruebas generales y 6 de Kivy aprobadas. Véase [registro de dispositivo](../mobile/VALIDATION.md). Antes de marcar las fases completas, seguir las comprobaciones pendientes del encabezado.


### 2026-12-22 · Inicio en desarrollo, posterior al último APK

Se compararon las capturas del launcher de PC como invitado y Kivy local a 2436 × 1080. Vistas locales en `dist/Android-Inicio-Acordeon-preview.png` y `dist/Android-Inicio-Storm-preview.png`. Pruebas SDL virtuales de ambos estilos, apertura de Colección, Inventario como selección, Juegos, Atrás, Start y Select. Pendiente validar con sesión real y móvil al final.

### 2026-12-22 · Comunidad y Combate libre en desarrollo

Referencia recapturada desde la ventana de PC con sesión iniciada. Las vistas locales de Kivy usan jugadores y salas ficticias, más el cartel de temporada que se obtuvo del servidor. `mobile/home.py` comparte el encabezado. `mobile/battle.py` implementa Comunidad, el acordeón de transporte, juego, acciones y las salas. `mobile/community_art.py` carga los recursos. La ruta avanzada de Partida mantiene los controles de dirección IP, IPv6, invitaciones y espectador. Se conserva ARMSX2 en Android. La pantalla de Salas aún tiene menos columnas que en PC y la cabecera no rota noticias.

Pasaron 356 pruebas generales y 8 de Kivy. Mando SDL virtual con Acordeón y Storm, 45 jugadores simulados, acciones por disponibilidad, reto simulado, Netplay, P2P, ZeroTier, crear, buscar, unirse, observar, descartar respuestas tardías y volver. Las llamadas de partida y retos se sustituyeron por simulaciones. Sin APK ni instalación. Capturas locales en `dist/Android-Comunidad-preview.png`, `dist/Android-Combate-preview.png` y `dist/Android-Salas-preview.png`.

### 2026-12-22 · Tabla de Salas, paso 07

Se comparó la vista de PC con Kivy local a 2436 × 1080. `mobile/room_table.py` presenta anfitrión, invitado, ping, estado, tiempo y juego. Los datos ausentes muestran un guion. Separa selección y confirmación. Los botones superiores de mando o Q/E recorren los accesos de la barra. Atrás sale primero de la barra y luego de Salas. La disponibilidad del espectador se comprueba en segundo plano para la selección actual. El paso al servicio móvil revalida la selección. La gestión de NAT, los códigos privados, IPv6 e IP de ZeroTier usan las vistas móviles existentes.

Vistas con salas simuladas en `dist/Android-Salas-preview.png` y `dist/Android-Salas-Observar-preview.png`. Se probaron selección y arrastre sintéticos, mando virtual con Acordeón y Storm, 45 salas, datos faltantes, descarte de respuestas tardías y cancelación al cambiar de sala. Sin partidas, transmisiones reales, instalación ni compilación de APK.


### 08 · Preparación de ARMSX2

El modo manual espera el CRC correcto. El automático reutiliza el juego activo si coincide o permite elegir una ISO o CHD por juego mediante el [selector de Android](https://developer.android.com/training/data-storage/shared/documents-files). El acceso se guarda localmente y puede olvidarse desde ajustes. Se revisó la recepción de documentos en [ARMSX2 2.9.3](https://github.com/ARMSX2/ARMSX2/blob/2.9.3/platforms/android/app/src/main/java/com/armsx2/runtime/MainActivityRuntime.kt#L6256-L6269).

Antes de iniciar el servicio se comprueban selección, sesión y permiso del control flotante. Se puede omitir el control solo para esa partida. El servicio vuelve a comprobar CRC, símbolos, estado y firma de NetPad antes de continuar. Vista local en `dist/Android-ARMSX2-preview.png`.

Pendiente al finalizar la adaptación en el teléfono — comprobar el selector del sistema y sus permisos tras reiniciar, el regreso desde ajustes con mando físico, el arranque de ambas imágenes, PINE, NetPad y una partida real. No se ha generado un APK para este paso.

### 09 · Estados y slots de ARMSX2

Juegos y Ajustes explican la instalación manual. El servicio indica el juego y slot al cargar. PVP, Monte Myōboku y Torneos admiten solo los originales. Se probaron el índice 0 con PINE simulado y el rechazo independiente de las variantes. El paso sigue abierto para las pruebas físicas de [VALIDATION.md](../mobile/VALIDATION.md). Sin APK.

### 10 · Partida y espectadores

P1 y P2 comparten la preferencia local de transmisión. Atrás rechaza el reinicio y las respuestas se validan contra la solicitud vigente. El servicio intenta liberar NetPad también al cancelar la preparación después de cargar el estado. Pasaron las pruebas locales de mando virtual, protocolos y servicio simulado. Pendientes las partidas reales y el regreso desde ARMSX2 en [VALIDATION.md](../mobile/VALIDATION.md). Sin APK.

### 11 · Perfil e historial

La cuenta propia usa la disposición de identidad, estadísticas y cinco favoritos de PC en una vista compacta. El historial muestra resultado, marcador, fecha, evento y rival. Cada tarjeta abre el detalle de ambos jugadores. Vista y navegación comprobadas con datos simulados en Linux. Pendiente comparar la misma cuenta real y validar el dispositivo según [VALIDATION.md](../mobile/VALIDATION.md). Sin APK.

### 05 · Actualizaciones automáticas en desarrollo

Al iniciar se busca y descarga una versión posterior en segundo plano. La instalación se ofrece al volver al launcher sin partida activa y requiere confirmación. ARMSX2 puede seguir abierto. Pruebas locales en [VALIDATION.md](../mobile/VALIDATION.md). Se mantiene 12 como siguiente tarea.

### 12 · Privacidad y editor de perfil

Editor con controles de mando, teclado y arrastre táctil. Fondo y personaje usan los seis porcentajes de PC. El perfil del visitante se abre desde Comunidad y permite ampliar el encuadre. En privado el cliente filtra las estadísticas y solo conserva nombre y retrato de cada favorito. Falta comprobar la respuesta original con dos cuentas de Tourney y comparar con PC en dispositivo. Véase [VALIDATION.md](../mobile/VALIDATION.md). Sin APK ni cambios de servidor.

### 13 · Comunidad y retos

La versión en desarrollo permite elegir UN5 o UN6 junto a cada jugador activo, responder desde Inicio o Partida y retomar un reto desde Comunidad. El servicio mantiene la presencia durante la sesión. Se simularon ambos roles, caída de red, recuperación, cancelación y respuestas tardías. Pendientes las partidas cruzadas con dos cuentas reales y ambos métodos de control en Android según [VALIDATION.md](../mobile/VALIDATION.md). Sin APK.

### 14.1 · Clasificación UN6

Las cinco tablas de PC tienen recorrido en Android con tacto y mando SDL simulados. Se probaron filtros, paginación, recuperación de errores, detalle y retorno. Falta comparar con datos reales y verificar en teléfono. La vista móvil representa el rango y origen con texto. No se generó APK.

PC permite buscar durante una temporada activa y cancelar la búsqueda. `launcher_queue.py` usa protocolo 8, ticket y oferta. `launcher_probe.py` mide rutas y la cola envía muestras por nonce antes de aceptar o rechazar. `launcher_ft2.py` mantiene una conexión para una serie de hasta cinco combates, sigue el progreso y devuelve el resultado a la cola. El coordinador móvil se prueba con respuestas simuladas de Tourney. En las pruebas locales sustituir la API y la medición para evitar inscripciones reales.

### 14.2 · Cola competitiva y servicio FT3

Camino Ninja → Buscar rival UN6 consulta la temporada con la sesión de Discord. Solo Buscar confirma la entrada en una temporada activa. Android comparte con PC el protocolo 8 de Tourney y la medición de rutas de `launcher_probe.py`. La app mantiene la búsqueda y notifica cada reserva. Auto prioriza ZeroTier con IPv4 privada configurada, luego Netplay y finalmente P2P. Solo Netplay sigue disponible. La prioridad depende del cambio local de Tourney en home/un6_queue.py y home/un6_routes.py, pendiente de despliegue. Un servicio en primer plano mantiene la prioridad del proceso durante la búsqueda. Cuando Kivy se pausa, un hilo continúa consultando la misma reserva. Si Android termina el proceso, la búsqueda se interrumpe.

Tras la aceptación de ambos, Android prepara el estado original de UN6, comprueba ARMSX2 y entrega la reserva una sola vez a ServiceHost. El servicio lee la sesión privada, comprueba que coincide con la de la reserva y coordina la serie con Tourney. El diálogo consume solo el estado de su propia serie y actualiza la clasificación al cerrar el resultado confirmado. Android usa el slot visible 1, índice PINE 0.

La integración se probó localmente con Tourney, emulador, notificaciones y arranque del servicio simulados. Falta validar la separación de procesos Android, la suspensión y recreación de la actividad y la partida con rival. Ver [validación](../mobile/VALIDATION.md).

### 14.2 · Recorrido completo en simulación

Se probaron por separado tacto y mando virtual desde Buscar rival hasta el recibo final. La preparación conserva el ticket y lo entrega al iniciar la serie. Se simularon error de archivos y reintento, cancelación en ARMSX2, aviso con la navegación pausada, confirmación de abandono y regreso desde segundo plano. Vista local en `dist/Android-UN6-resultado-preview.png`. La simulación sigue ejecutando el reloj de Kivy. Falta comprobar avisos con la actividad Android suspendida y partida real con rival.

### 15 · Monte Myōboku

En desarrollo local con `mobile/koth_menu.py`, `mobile/main.py`, `mobile/koth.py` y `mobile/host_service.py`. Filtros Casual y Oficial por UN5 y UN6, creación, inicio según permisos, finalización casual, entrada por cuenta, invitado o código, observación y tabla paginada de turnos y puntos. Desconectar conserva la inscripción. Salir de la cola casual pide confirmar la pérdida de puntos. Se comprueba ARMSX2 antes de inscribirse. Aviso de turno para P1 y P2.

Vista local en `dist/Android-Monte-turnos-preview.png`. Falta comparación visual final con PC, comprobación del servidor, cambio real de rival, notificación y controles en Android según [VALIDATION.md](../mobile/VALIDATION.md). Sin APK.

### 16 · Torneos

Implementación local en `mobile/tournament_menu.py` y `mobile/main.py`. La categoría Casual admite creación e inicio según permiso del servidor y mínimo de dos participantes. Ambas categorías muestran inscripciones, cuadro por rondas, marcadores individuales y por equipos, actualizaciones cada cinco segundos mientras el torneo está en curso y resultados finales. La inscripción confirmada se asocia a cuenta, servidor y evento.

La prueba simulada conecta el cruce desde la interfaz al servicio y comprueba la actualización del cuadro. Avisos para rival y marcador en `mobile/host_service.py`. Se muestran los premios previstos de Casual según PC. Los endpoints consultados no devuelven un recibo de acreditación individual. Vista local en `dist/Android-Torneos-preview.png`. Pendiente validación física en [VALIDATION.md](../mobile/VALIDATION.md). Sin APK ni inscripciones reales.

### 17 · Misiones

`launcher.py` en `open_missions` muestra el progreso acumulado sin puntos ni acciones de cobro. PC y Android comparten las metas de 3 partidas y 5 victorias en `profile_summary.py`. La pantalla de `mobile/missions.py` muestra las dos barras en paralelo, permite actualizar y conserva la última lectura válida ante errores. Si Tourney devuelve páginas en vez de resumen, basta con los resultados de los combates.

Probados por separado tacto simulado y mando SDL virtual. Sigue abierta la comparación de la misma cuenta en PC y teléfono y la prueba con mando físico según [VALIDATION.md](../mobile/VALIDATION.md). Sin APK.

### 18 · Colección y estados de Netplay

Juegos muestra CRC, nombre del archivo y descarga independiente de UN5 y UN6 original. La guía de instalación manual se abre al verificar el archivo y también se consulta sin descargar. No requiere Discord. Pendiente comprobar en Android los permisos de Archivos y la importación externa en ARMSX2. Juegos también consulta el catálogo de PC mediante `koth_client.game_downloads`. El enlace del juego abre el navegador de Android. La BIOS se descarga con la validación compartida de PC y puede guardarse en Descargas o mediante el selector de documentos del sistema. Se probaron ambas rutas con datos simulados. Pendiente verificar navegador y selector con mando físico y tacto en Android.

Tienda e Inventario incorporan banners estáticos en la cabecera, navegación por columnas, cambio de categoría, teclado en pantalla y protección contra confirmaciones duplicadas. Se simularon compras, uso, restauración por cuenta, descargas y retorno con tacto y mando SDL. Pendientes catálogo real, animación de banners y comprobación física en [VALIDATION.md](../mobile/VALIDATION.md). Sin compras reales ni APK.

### 19 · Regresión, pausa y rendimiento

La suite general pasó 414 pruebas y la de navegación 37. Se añadieron dos pruebas del servicio y una de pausa y reanudación de salas, verificadas por separado. El launcher suspende las consultas periódicas de salas y estado al pausar, descarta respuestas antiguas y evita duplicar temporizadores al volver. El servicio elimina invitaciones y órdenes de reinicio al terminar y libera el bloqueo aunque falle el cierre de la ventana flotante.

En Infinix X6855 con Android 16 se midió la versión instalada 1.0.11B sin sustituirla. Android registró 440 ms al abrir la actividad en frío y 65–75 ms al volver. Véanse metodología y límites en [VALIDATION.md](../mobile/VALIDATION.md). Quedan abiertos la actualización sobre instalación existente, la respuesta del menú, el consumo durante una partida, la reconexión y el cierre del servicio real con la versión adaptada.

### 20 · Validación cruzada local

Se probaron 14 configuraciones móviles con el intérprete de argumentos compartido y dos nodos UDP en Linux con entradas simuladas, reinicio y cierre desde ambos lados. Pasaron 422 pruebas generales. Queda abierta la validación entre equipos y redes reales. Consultar la matriz en [VALIDATION.md](../mobile/VALIDATION.md).

### 21.1 · Inicio, panel de jugadores, Combate libre y Salas

Se compararon las nueve selecciones en cada estilo de Inicio y cinco vistas del recorrido hasta Salas. Las capturas de Linux y Kivy se pueden consultar en el [visor local](../dist/comparacion-inicio/index.html). Para regenerarlas ejecutar `python3 tools/compare_android_home.py` con sesión gráfica de Linux, ImageMagick y el entorno de desarrollo móvil.

Se ajustaron la escala, la selección de Colección, Storm, el contador de Camino Ninja, la tarjeta de conexión y la tabla de salas. Los textos y las fuentes aún presentan diferencias. Se conservan las opciones propias de Android. El paso 21 sigue abierto para los demás recorridos y la prueba en el teléfono.

### 21.2 · Perfil y Comunidad

Se añadieron [siete comparaciones](../dist/comparacion-inicio/profile.jpg) al [visor local](../dist/comparacion-inicio/index.html). Para reproducir este bloque ejecutar `PROFILE_ONLY=1 python3 tools/compare_android_home.py` desde la raíz. Para regenerar todas las vistas usar el mismo comando sin la variable.

Se ajustaron Perfil propio y visitante, Editor, Historial, lista de Comunidad y menús de jugador y retos. Historial usa dos columnas cuando dispone de al menos 960 dp. Se mantienen los controles de encuadre táctiles y el acceso para aplazar retos. Véanse las diferencias y las pruebas pendientes en [VALIDATION.md](../mobile/VALIDATION.md). Sin APK ni acceso al teléfono.

### 21.3 · Camino Ninja

Se incorporaron [seis pares de capturas de UN6](../dist/comparacion-inicio/ranked.jpg) al [visor local](../dist/comparacion-inicio/index.html). Para reproducir solo este bloque ejecutar `RANKED_ONLY=1 python3 tools/compare_android_home.py`. Se compararon la tarjeta de temporada, la clasificación mundial, los cinco puestos de la alineación, la confirmación de búsqueda, el aviso de rival y el resultado FT3.

Las insignias y los colores de PC se comparten con la interfaz móvil. En pantallas bajas se muestran primero los controles. Las capturas de cola usan datos inyectados para simulación. La integración de la cola se describe en 14.2. No se generó APK ni se empleó el teléfono.

### 21.4 · Monte Myōboku y Torneos

Comparación local con cuatro participantes de UN6. Android comparte la cabecera, el color de selección y los datos de rey, retador y siguiente jugador con PC. Torneos muestra los tres primeros cruces y permite recorrer el cuadro completo. Se conserva la distribución móvil con filas táctiles y ventanas paginadas. Faltan las pruebas físicas.

Para regenerar las ocho imágenes ejecutar `EVENTS_ONLY=1 python3 tools/compare_android_home.py`. Abrir `dist/comparacion-inicio/index.html` o `dist/comparacion-inicio/events.jpg`.

### 21.5 · Misiones y Colección

[Cinco pares de capturas](../dist/comparacion-inicio/collection.jpg) en el [visor local](../dist/comparacion-inicio/index.html). Regenerar con `COLLECTION_ONLY=1 python3 tools/compare_android_home.py`. Misiones conserva ambas barras en paralelo para pantallas bajas. Tienda muestra artículos disponibles y los adquiridos pasan a Inventario, desde donde se elige Usar. La confirmación empieza en Cerrar.

Android conserva la descarga del estado por juego junto a los accesos al juego y la BIOS. UN5 usa `UN5-Netplay.p2s` y UN6 usa `UN6-Netplay-original.p2s`. Ambos corresponden al slot 1 de su respectivo juego. La instalación en ARMSX2 sigue siendo manual y queda pendiente su comprobación física.

### 21.6 · Opciones y partida

[Ocho pares de capturas](../dist/comparacion-inicio/options.jpg) en el [visor local](../dist/comparacion-inicio/index.html). Regenerar con `OPTIONS_ONLY=1 python3 tools/compare_android_home.py`. Los diálogos de PC se centran en el montaje. En Android la cuenta y la red están en Ajustes, y la preparación usa ARMSX2. Partida conserva pestañas para anfitrión, cliente y espectador.

Start vuelve a los accesos directos de Ajustes. Ayuda permite elegir una guía y volver al mismo tema. Los campos de red aceptan el teclado del launcher con mando y el del sistema con tacto. Sigue pendiente la prueba en teléfono de Discord, Archivos, ARMSX2, conexión y espectador.

### 21.7 · Errores, avisos, foco e idiomas

Se corrigió el fallo al cambiar de idioma. La preparación, los avisos de la cola y las indicaciones del mando incluyen inglés y portugués de Brasil. En los mensajes largos de preparación y competitivo se puede desplazar el texto con el dedo o con izquierda y derecha del mando. Arriba y abajo permiten elegir una acción.

El selector conserva el archivo anterior al cancelar y descarta respuestas que ya no corresponden a la pantalla, cuenta o selección actual. Se ajustó la vista de Espectador para pantallas bajas. Consultar [las pruebas y límites](../mobile/VALIDATION.md).
