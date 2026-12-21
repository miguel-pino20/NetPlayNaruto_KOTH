# Plan de adaptación de Netplay a Android

Este es el punto de partida para retomar la adaptación móvil. Cada bloque tiene una comprobación concreta. La [guía de referencias](REFERENCIAS-ANDROID-NETPLAY.md) indica dónde empezar y cómo registrar un fallo.

## Objetivo acordado para Android

**Llevar el mismo Narutimate Online Netplay de PC a Android**, con las mismas vistas, acciones, configuración compatible y juego cruzado PC ↔ Android. Referencia revisada el 20 de diciembre de 2026 en la rama `menu`, revisión `0b8ce45`. Antes de implementar, comparar con el launcher de PC vigente y registrar las diferencias nuevas.

Este apartado recoge el diseño y las pruebas para una ejecución futura. Las casillas indican tareas de adaptación o verificación. El registro técnico de slots y conexiones se conserva más abajo. No generar distribuciones hasta alcanzar un punto estable.

### Punto de partida

PC usa Tkinter y PCSX2. Android usa Kivy y ARMSX2. Mantener los servicios Android, controles flotantes, autenticación Discord, actualizaciones, descarga de estados, PINE y protocolos existentes. Reutilizar lógica independiente de la interfaz, datos de Tourney, recursos y reglas de negocio. Construir las vistas con Kivy y conservar las preferencias existentes al actualizar.

Android ya incluye flujos de anfitrión y cliente, salas, espectadores, KOTH, torneos, historial y parte de la tienda y personalización. Actualmente usa navegación vertical por pestañas y abre ARMSX2 mediante el paquete instalado. Verificar cada flujo en el dispositivo antes de marcarlo como completo.

### Interfaz horizontal

- [ ] Forzar orientación horizontal en el launcher y permitir ambos sentidos horizontales. Revisar el manifiesto generado y probar el regreso desde Discord, permisos, selector de archivos y ARMSX2. La orientación del emulador depende de su propia actividad.
- [ ] Pantalla completa con barras del sistema ocultables. Respetar las áreas seguras existentes, recortes, cámara y gestos. Probar 16:9, 18:9, 19.5:9, 20:9, tablets y plegables. Prever ventanas redimensionables cuando el sistema ignore la orientación solicitada. Revisar las [restricciones de Android 16](https://developer.android.com/about/versions/16/behavior-changes-16) al pasar de API 35 a 36.
- [ ] Encabezado con logo, Narutimate Online, subtítulo Netplay, noticias y perfil con avatar, nombre, puntos, bandera y bandana. Menú izquierdo con kunai, fondo central y Comunidad a la derecha. Proporción inicial sugerida de 25 %, 50 % y 25 %. En pantallas estrechas permitir contraer Comunidad sin perder su acceso.
- [ ] Mantener Acordeón y Storm. Usar fondo fijo por sección y reservar el fondo y personaje equipados para el perfil. Conservar proporciones, animaciones disponibles y contraste. Cargar imágenes bajo demanda y medir memoria al cambiar de sección.

| Vista | Archivo en `assets/Banner_Menu/` |
|---|---|
| Inicio y Combate libre | `menu1.png` |
| Monte Myōboku | `monte_myoboku.png` |
| Torneos y Oficial | `torneo_1.png` |
| Torneo casual | `Torneo_2.png` |
| Misiones | `misiones.png` |
| Colección | `coleccion.png` |
| Tienda | `tienda.png` |
| Inventario | `inventario.png` |
| Juegos | `juegos.png` |

### Menú y comportamiento esperado

- **Combate libre**. Mostrar directamente Netplay, P2P y ZeroTier en acordeón. Elegir UN5 o UN6 y después Crear partida o Buscar partida. Crear inicia el flujo de anfitrión. Buscar sustituye Comunidad por Salas, filtra por juego y conexión y permite seleccionar, unirse o ver una partida llena si el anfitrión admite espectadores. Mostrar estado, ping y tiempo cuando estén disponibles. Al volver, restaurar Comunidad y selección. Mantener Permitir espectadores, Observar con código, IPv6, IP y códigos privados donde correspondan.
- **Monte Myōboku**. Conservar el funcionamiento de Rey de la Colina, categorías Casual y Oficial, creación, búsqueda, ingreso y observación según permisos.
- **Torneos**. Casual y Oficial, eventos, inscripción, cuadros, cruces y resultados. Mantener las reglas de premios del servidor.
- **Misiones**. Reproducir la vista y acciones vigentes de PC.
- **Colección**. Tienda, Inventario y Juegos. Conservar saldo, categorías, búsqueda, previsualización, compra y equipamiento. Moverse por filas y columnas sin saltos laterales al subir o bajar. No añadir Clasificación por ahora.
- **Comunidad**. Lista en Inicio y Combate libre con Activo, Jugando y Desconectado. Permitir consultar cualquier perfil, retar solo a jugadores conectados y disponibles, elegir juego y recibir «Jugador {usuario Discord} te está retando» con Aceptar y Rechazar. Validar retos en ambos sentidos entre PC y Android.
- **Perfil**. Integrado en la pantalla principal. En el primer acceso con datos incompletos pedir aldea y país con iconos, bandana y bandera. Mostrar avatar, fondo completo, personaje en primer plano, partidas, victorias, derrotas y porcentaje general. Cinco tarjetas horizontales con retrato, nombre, partidas, victorias y porcentaje individual. Permitir desplazamiento horizontal si no caben. Incluir Historial de peleas, Personalizar perfil, Aldea y país, Privacidad y Cerrar sesión.
- **Privacidad y personalización**. El propietario ve sus estadísticas. En privado, los visitantes ven los favoritos en orden con nombre y retrato, sin cifras. Comprobar la protección en la respuesta de Tourney. Compartir posición, tamaño y encuadre entre plataformas. Permitir arrastrar, ampliar, restablecer, cancelar y guardar mediante tacto y acciones equivalentes de mando.
- **Opciones**. Menú, Idioma, ZeroTier, ARMSX2, Ayuda, Actualizaciones y Salir. Mantener el interruptor de apertura automática también en Combate libre, sincronizado con Opciones. Guardar rutas, permisos y ajustes propios del dispositivo localmente.

### Entradas y navegación

| Acción | Teclado | Xbox | PlayStation | Switch |
|---|---|---|---|---|
| Aceptar | Enter | A | ✕ | B |
| Atrás | Esc | B | ○ | A |
| Opciones | F1 | Start | Options | + |
| Perfil | F2 | View | Share | − |
| Comunidad | F3 | Y | △ | X |
| Cambiar categoría | Q / E | LB / RB | L1 / R1 | L / R |

Usar las acciones de `launcher_gamepad.py` como referencia. Detectar el dispositivo activo y adaptar la barra inferior. Con tacto, permitir selección directa y botones Atrás, Opciones, Perfil y Comunidad. Admitir teclado Bluetooth, cruceta y stick. Mantener foco visible y desplazamiento automático, restaurar selección al volver y evitar dobles activaciones. Cubrir listas, formularios, permisos, diálogos y errores. Suspender la captura del launcher mientras se juega en ARMSX2. Probar cada flujo con mando físico o virtual y registrar las limitaciones de los selectores del sistema.

### ARMSX2 y ciclo de la partida

1. Detectar el emulador instalado, comprobar PINE (puerto predeterminado 28011), juego y estado. Conservar diagnóstico, descarga de estados, verificación de compatibilidad y controles flotantes.
2. Si se activa el inicio automático y falta configuración, solicitarla. Al crear o unirse, revalidar, guardar y retomar el intento solo si siguen vigentes el juego, la sala y la sesión. Cancelar debe devolver el foco sin publicar ni unir una sala.
3. Investigar si ARMSX2 permite iniciar una ISO o CHD concreta mediante una interfaz pública y permisos persistentes. Mientras no se compruebe, conservar el procedimiento de abrir, reanudar y verificar CRC. Con inicio manual, verificar el juego abierto.
4. Mantener la verificación de estados y símbolos, carga del slot correcto, validación de NetPad y liberación de controles. Descargar un estado en Netplay no equivale a instalarlo en ARMSX2. Consultar el registro de slots inferior antes de cambiar las variantes.
5. Si se cierra el emulador, detener Netplay y retirar la sala o presencia correspondiente. Distinguir cierre confirmado de pausa, cambio de aplicación y fallo temporal de PINE. Evitar clientes PINE simultáneos que interfieran con el servicio.
6. Al terminar Netplay, liberar controles y solicitar el cierre solo de la sesión iniciada por el launcher si ARMSX2 lo admite. Proteger las sesiones abiertas manualmente. Sin integración compatible, informar y permitir cierre manual. No forzar procesos ajenos. Véanse las [restricciones de Android 14](https://developer.android.com/about/versions/14/behavior-changes-all).

### Mapa técnico para retomar el trabajo

| Área | Referencia PC | Destino Android |
|---|---|---|
| Menús, vistas y orientación | `launcher.py`, `launcher_menu.py`, `launcher_theme.py` | `mobile/main.py`, `mobile/buildozer.spec`, áreas seguras de `mobile/java/` |
| Recursos y traducciones | `assets/aldeas/symbols.json`, fondos, fuentes, `i18n.py` | `mobile/prepare.py`, `mobile/mobile_locale.py` |
| Mando y táctil | `launcher_gamepad.py` | Navegación Kivy y `mobile/floating.py` |
| Cuenta, perfil, retos | `launcher_account.py`, `launcher_profile.py`, `launcher_social.py` | `mobile/backend.py` y vistas Kivy. Verificar contratos de Tourney para ninja y social |
| Conexión y emulador | `launcher_core.py`, `launcher.py` | `mobile/host.py`, `mobile/host_service.py`, `mobile/android_queries.xml` |
| Monte y torneos | `launcher_koth.py`, `launcher_tournaments.py` | `mobile/koth.py`, `mobile/main.py` |

### Orden propuesto y criterios de entrega

- [ ] 1. Orientación horizontal y áreas seguras. Capturar varias proporciones sin controles recortados.
- [ ] 2. Encabezado, menús Acordeón y Storm, fondos y recursos. Comparar capturas con PC.
- [ ] 3. Navegación por mando, teclado y tacto. Verificar cambio de dispositivo y regreso desde otras aplicaciones.
- [ ] 4. Combate libre y salas. Probar UN5 y UN6 como anfitrión, invitado y espectador.
- [ ] 5. ARMSX2. Probar configuración incompleta, inicio manual y automático, cancelación, desconexión y recuperación. Documentar qué admite realmente el emulador.
- [ ] 6. Discord, perfil, aldeas, países, historial y privacidad. Comparar la misma cuenta y un visitante desde ambas plataformas.
- [ ] 7. Comunidad, presencia y retos. Validar aceptación, rechazo, cancelación y desconexión.
- [ ] 8. Monte Myōboku y torneos. Validar ingreso, observación, cruces y resultados.
- [ ] 9. Misiones y Colección. Comprobar compras, inventario, juegos y persistencia.
- [ ] 10. Estabilidad. Medir memoria, tiempo de carga y reconexión. Validar partidas reales PC ↔ Android y Android ↔ Android en redes distintas, registrar versiones, dispositivos, transporte y evidencias. Distinguir pruebas simuladas de partidas reales.

Para retomar la interfaz, empezar por la fase 1 y conservar el protocolo actual. Para estados y slots, seguir el bloque técnico A1. Consultar también [Android](../mobile/README.md), [validación](../mobile/VALIDATION.md) y [guía Kivy](GUIA-KIVY-INTERFAZ-ANDROID.md).

---

## Último avance técnico

**Siguiente bloque: A1 · Slots de ARMSX2.** El análisis está terminado y queda por implementar la carga por variante. Hay evidencia de carga del slot 1. Los slots 2 y 3 están pendientes de prueba en un teléfono.

Trabaja un bloque por vez. Marca el bloque como terminado cuando pase su comprobación. Si ya está implementado y falta probarlo en un teléfono, deja la casilla abierta y anota **Implementado, pendiente de dispositivo**. Al cerrar una sesión, actualiza esta sección con el bloque, el resultado, el enlace a la evidencia y el siguiente paso.

## Base disponible en Android

- [x] PVP como P1 o P2 por Netplay público y por IP de ZeroTier.
- [x] Exportación de estados a Descargas y carga del slot 1 de ARMSX2.
- [x] Creación casual de Rey de la Colina con juego y estado.
- [x] Lista de torneos, inscripción, cuadro y conexión a cruces.
- [x] Acreditación de premios en Django. Los torneos casuales individuales entregan 20 puntos de tienda al primero y 15 al segundo. Los torneos oficiales individuales de Round Robin, Eliminación Simple y Eliminación Doble tienen premios configurables por puesto.

## Slots objetivo en Android

| Juego | Estado | Slot visible | Índice PINE |
|---|---|---:|---:|
| UN5 | Netplay original | 1 | 0 |
| UN6 | Netplay original | 1 | 0 |
| UN6 | Despertar | 2 | 1, por verificar |
| UN6 | Despertar con volumen al 20 % | 3 | 2, por verificar |

Netplay público usa el original. Las variantes de UN6 se ofrecen en ZeroTier y en eventos con esa configuración. La instalación de los archivos en ARMSX2 es manual en el flujo actual. La comprobación de memoria disponible distingue el original de Despertar, pero es igual en las dos variantes de Despertar. A1 incluye verificar cómo distinguirlas en una partida real. [Carga actual](../mobile/host.py#L139) · [Evidencia del slot 1](../mobile/VALIDATION.md#045--slot-1-exclusivamente-en-android)

## Bloques pendientes

- [ ] **A1 · Slots.** Resolver el slot por juego y variante en PVP, Rey de la Colina y Torneos. **Comprobación:** probar los tres slots en ARMSX2 y confirmar qué variante se cargó.
- [ ] **A2 · Descargas.** Exportar las variantes con nombres distintos e indicar su slot. En el flujo de Netplay público, exportar el original. **Comprobación:** verificar los archivos contra el catálogo e instalarlos por separado en el slot indicado.
- [ ] **A3 · Navegación.** Crear **Jugar** con PVP, Rey de la Colina y Torneos, **Juegos** con catálogo y descargas, **Ayuda** con configuración, guías y registros, e **Historial** con su acceso. **Comprobación:** cambiar de pantalla durante una sesión y conservar los controles para detenerla o volver a ARMSX2.
- [ ] **A4 · PVP.** Reunir P1 y P2, preseleccionar UN6 y ofrecer variantes al anfitrión de ZeroTier. El invitado usa el estado anunciado por el anfitrión. Conservar la conexión por IP y evaluar el descubrimiento de salas sobre la VPN por separado. **Comprobación:** jugar Android ↔ PC con el original por Netplay público y ambas variantes de Despertar por ZeroTier.
- [ ] **A5 · Rey de la Colina.** Separar Casual y Oficial, mostrar juego y variante, y preseleccionar UN6 al crear un casual. Los oficiales se crean en Django Tournament. Los eventos antiguos sin configuración conservan la selección manual. **Comprobación:** crear un casual y unirse a un oficial desde Android, comprobando el slot en ambos.
- [ ] **A6 · Torneos.** Separar Casual y Oficial. Permitir crear e iniciar casuales de Round Robin, Eliminación Simple y Eliminación Doble. Mostrar juego, estado y premios, y cargar lo que fija Django para el cruce. **Comprobación:** crear un evento de cada formato, completar un casual, verificar el abono de 20 y 15 una sola vez y comprobar los premios de un torneo oficial.
- [ ] **A7 · Historial y saldo.** Mostrar el historial de peleas con sesión de Discord, actualización y paginación. Mostrar el saldo confirmado por Django. **Comprobación:** probar historial vacío, cambio de página, sesión vencida y actualización tras un premio.
- [ ] **A8 · APK y prueba final.** Compilar e instalar la APK en un teléfono. **Comprobación:** verificar navegación, descargas, slots, conexión, reconexión y cierre de partida.

## Registro breve al retomar

Usa una línea por avance. Por ejemplo, `A1 [ ] · Slot 1 comprobado · Pendientes slots 2 y 3 · Evidencia en VALIDATION.md`. En la siguiente sesión basta con abrir este plan y continuar por el primer bloque pendiente.
