# Naruto Netplay Android · Python/Kivy

Versión 0.1.8A (compartida con Windows y Linux). Reutiliza el protocolo y el núcleo Python de PC. No incluye D.O.N,
Digimon, BIOS, juegos, estados empaquetados ni credenciales.

Para continuar la adaptación, consulta el [plan y la lista de avance](../docs/PLAN-ANDROID-NETPLAY.md)
y la [guía de referencias por bloque](../docs/REFERENCIAS-ANDROID-NETPLAY.md).
Para practicar la interfaz y el menú, empieza por la [guía básica de Kivy](../docs/GUIA-KIVY-INTERFAZ-ANDROID.md).

## Colección → Juegos

UN5 y UN6 tienen tres descargas independientes. No hace falta iniciar sesión
en Discord. Para el juego y la BIOS se consulta el catálogo de Tourney de PC
al pulsar el botón. Si falta un enlace o falla la conexión, vuelve a pulsarlo
para reintentar. Los estados usan su propio servidor.

- **Descargar juego** abre el enlace HTTPS en el navegador de Android. Tras
  descargarlo, selecciona la ISO o el CHD en ARMSX2 o en Ajustes del launcher.
- **Descargar BIOS** ofrece **Guardar en Descargas** (Android 10 o superior)
  o **Elegir ubicación…** mediante Archivos. El destino automático está en
  `Descargas/NarutoNetplay/` con nombre sugerido `UN5-BIOS.bin` o `UN6-BIOS.bin`.
  Selecciona la BIOS en ARMSX2. El launcher no la instala automáticamente.
- **Descargar estado** guarda el archivo de Netplay y muestra la guía.

### Preparar ARMSX2 desde el teléfono

Abre **Ajustes → ARMSX2**, elige UN5 o UN6 en **Estado compartido para ARMSX2** y pulsa **Preparar ARMSX2**. Guarda tu progreso y cierra el juego antes de preparar los archivos. Repite la operación para el otro juego.

- **Elegir sstates** abre Archivos. Elige únicamente la carpeta activa de estados de ARMSX2. Netplay descarga y verifica el original y los símbolos. Si falta el archivo del slot 1 lo crea y vuelve a leerlo. Si ya existe, compara el contenido sin sobrescribirlo. Una carpeta distinta con el mismo nombre puede pasar la comprobación. Confirma en ARMSX2 que el estado aparece en el juego correcto.
- **Crear ZIP** guarda un archivo con el estado y el manifiesto en Descargas/NarutoNetplay en Android 10 o posterior. Si ARMSX2 ofrece restaurar copias de seguridad, respalda primero tu slot 1 y selecciona ese ZIP desde el emulador. **Restaurarlo puede reemplazar tu slot 1.** El launcher no ejecuta la restauración. Si tu versión carece de esa opción, consulta la guía manual.
- Tras verificar la carpeta, selecciona la ISO o el CHD y pulsa **Probar juego**. Si necesitas abrirlo, confirma y vuelve al launcher para comprobar el CRC por PINE. La prueba no inicia una sala ni carga un estado sobre tu partida. La carga del slot y la verificación de NetPad se hacen al jugar. Puedes configurar la ISO o el CHD directamente en Ajustes si usas el ZIP.

Son funciones en prueba. No se ha confirmado la restauración con la versión del teléfono. Si Android bloquea la carpeta y ARMSX2 no dispone de importación o restauración, la instalación queda pendiente.

### Instalar manualmente los estados de Netplay en ARMSX2

En **Colección → Juegos**, pulsa **Descargar estado UN5** o **Descargar estado UN6**.
También se puede elegir el juego desde Ajustes. La app descarga y verifica el estado,
reutiliza la copia válida y guarda el archivo en:

- `Descargas/NarutoNetplay/UN5-Netplay.p2s`
- `Descargas/NarutoNetplay/UN6-Netplay-original.p2s`

No requiere PINE, emulador abierto, Discord, USB ni permiso de acceso general al
almacenamiento. Usa MediaStore en Android 10 o posterior. El usuario se encarga
de importar/copiar ese archivo a ARMSX2; el botón no modifica su configuración.
Tras la descarga se abre la guía. También puedes consultarla en **Cómo instalar los estados**.
En ARMSX2 abre el juego correspondiente, respalda el estado anterior e importa el
archivo al **slot 1 visible de ese juego**. Repite el proceso por separado para el
otro juego. UN6 usa el original de Netplay en PvP, KOTH y torneos. Si tu versión
carece de importación y Archivos no permite acceder a la carpeta de estados, la
instalación manual queda pendiente. Comprueba la carga antes de jugar.

## Tienda e Inventario

Con Discord verificado, elige Fondos, Personajes o Banners. Usa los botones
o los gatillos superiores LB/RB, L1/R1 o L/R para cambiar de categoría.
**Escribir** abre el teclado en pantalla. **Ver artículo** permite consultar
la vista previa y confirmar el precio. En Inventario aparecen los artículos
adquiridos. Pulsa **Usar** para guardar la selección de esa cuenta.
Los banners se muestran como imagen estática en la cabecera.

## Al terminar una partida

Si Netplay abre la ISO o el CHD seleccionado para la partida, al finalizar
la sesión solicita a Android que cierre esa ventana de ARMSX2. Si el juego
ya estaba abierto o lo abriste manualmente, conserva la ventana. En torneos
y Monte Myōboku se espera al final de la sesión completa. Android puede
mantener el proceso del emulador en memoria después de cerrar la ventana.

## Preparación y conexión (P1 o P2)

1. Activar PINE en ARMSX2, puerto 28011, y abrir UN5 o UN6.
2. El estado compartido debe estar previamente instalado en el **slot 1 visible**
   (índice PINE 0). En el Infinix de pruebas se instaló por USB. La descarga a la
   carpeta privada de Netplay no lo instala en ARMSX2.
3. Host P1 crea la partida; Cliente P2 selecciona Directo/ZeroTier e introduce
   la IP del host, o Servidor UN5 y elige una sala del listado. El servidor
   principal exige autorización de Discord para entrar como cliente.
4. La app descarga y verifica estado y símbolos privados si faltan o cambiaron.
   Si ya existe una copia válida, la reutiliza. Abre ARMSX2 y pide Reanudar.
5. Prepara los puertos virtuales como DualShock2 si estaban desconectados,
   carga el slot 1 y valida la firma NetPad antes de conectar.
6. Para ZeroTier, ambos dispositivos deben estar autorizados en la misma red.
   El cliente introduce la IP ZeroTier del host. El relay principal usa sus salas.
   En salas públicas P2P ambos jugadores deben actualizar el launcher. Se
   intenta UDP 47400 y, si está ocupado, un puerto automático. Si la prueba
   directa falla durante 5 segundos, se usa Netplay por relay. El servicio
   muestra la ruta activa y el diagnóstico de conexión durante la espera.

   En **Ajustes → Gestión de NAT** puedes activar la reserva temporal de UDP
   47400 para la próxima partida pública P2P como P1 o P2, o al alojar un
   reto privado. El interruptor se desactiva al iniciar el servicio compatible.
   No se guarda entre aperturas. Requiere Wi-Fi o Ethernet y un router local
   compatible con NAT-PMP. Si la red no lo admite, continúa la conexión habitual.
   El servicio pide 60 segundos, renueva a mitad del plazo concedido y solicita
   la liberación al salir. Si cambias de red, deja caducar la reserva anterior.
   No elimina el CGNAT del operador.

El asistente usa el selector de archivos de Android. No cambia la carpeta del emulador por PINE. Los experimentos 0.4.1 y 0.4.2 usaban otro método que falló en ARMSX2 2.9.3 y siguen descartados.

**Detener partida** pide finalizar de forma limpia. Volver enseguida a ARMSX2
permite liberar los controles si el fabricante lo había congelado. La liberación
se reintenta durante 30 segundos. Si no se logra, el estado del servicio lo indica:
recargar un estado o reiniciar el juego para recuperar los mandos. No cerrar la
app desde recientes durante una sesión: el servicio no se reinicia automáticamente.

## Batería y segundo plano

El servicio está separado de la interfaz Kivy; esta deja de sondear su estado
cuando está pausada. La notificación usa un canal visible de baja prioridad.
El control flotante es una vista nativa de 128 × 30 dp, inicialmente arriba y
centrada, con transparencia. No ocupa ni captura los toques del resto de la
pantalla y no toma el foco de ARMSX2. Arrastrar para mover; mantener un segundo
y soltar para detener la partida. La posición se conserva. No necesita mantener
una ventana Kivy renderizando ni un bloqueo de CPU permanente.

En el Infinix de pruebas, el control visible evitó la congelación del servicio
que persistía incluso con notificación y excepción de batería. Esta prueba no
garantiza persistencia en todas las marcas ni durante sesiones prolongadas.
En dispositivos que congelan procesos, revisar **Ajustes → Apps → Naruto Netplay
→ Batería → Permitir uso en segundo plano → Sin restricciones**. No se debe
suponer que un servicio en primer plano basta para todos los fabricantes.
Consultar `VALIDATION.md` para los resultados reales y límites de las pruebas.

## Otras funciones

- Diagnóstico PINE de solo lectura: estado, ID, CRC y versión; distingue timeout
  al conectar TCP de timeout esperando respuesta a un comando.
- Configuración privada del puerto, IP local y URL KOTH.
- En **KOTH**, elige **Auto (P2P → ZeroTier → Netplay)** en ambos equipos.
  El launcher prueba UDP directo, añade ZeroTier a los 3 segundos si está
  configurado y usa el relay a los 5 segundos si no hay respuesta directa.
  Para usar ZeroTier como respaldo, introduce su IPv4 en **Conexión**.
  Para permitir espectadores, ambos deben elegir ZeroTier manualmente.
- En **KOTH**, actualiza la
  lista y selecciona un evento. Con una sesión Discord verificada puedes inscribirte o recuperar
  tu inscripción sin duplicarla. Si la IP registrada para ese evento cambia,
  Django descuenta un punto hasta un mínimo de cero. Selecciona el mismo juego
  que abriste en ARMSX2. Tras conectar, vuelve al emulador y pulsa Reanudar.
  El servicio comprueba el estado ya instalado en el slot 1 y muestra el rol
  asignado por Django: En espera, P1, P2 o Espectador.
- Flujo Discord existente mediante `DiscordMixin`, navegador externo y sesión
  privada. El secreto OAuth permanece en servidor.

## Perfil y origen

Si todavía falta tu aldea o país, Inicio te ofrece elegirlos una vez por sesión.
Puedes aplazarlo y entrar desde **Perfil → Aldea y país**. Elige ambas opciones,
pulsa **Guardar** y revisa los nombres. Solo la segunda confirmación envía el
cambio. Si falla, comprueba la selección antes de volver a intentarlo.

En **Perfil → Privacidad y encuadre**, elige Fondo o Personaje. Arrastra con
un dedo y cambia el tamaño con dos. Con mando selecciona cada barra y usa
izquierda o derecha. Guarda para aplicar o cancela para descartar.

## Volver a Inicio

En la esquina superior izquierda, **Atrás** vuelve a la pantalla anterior e **Inicio** regresa directamente al menú principal. Con mando, usa el botón de cancelar para retroceder o selecciona **Inicio** con la cruceta y confirma. Si hay un diálogo abierto, ciérralo primero. En Inicio se ocultan ambos botones.

## Comunidad y retos

Con Discord conectado, **Comunidad** selecciona el panel de Jugadores de Inicio.
Con mando pulsa Y en Xbox, triángulo en PlayStation o X en Switch. Desliza el
dedo o usa arriba y abajo para recorrer la lista. Toca un nombre o confirma
con el mando para consultar su perfil o retar a un jugador activo en UN5 o UN6.

El diálogo del reto permite actualizar su estado o cancelarlo. **Atrás** cierra
el diálogo y mantiene el reto pendiente. Vuelve a pulsar **Comunidad** para
consultarlo. Si te retan en Inicio, Partida, Perfil, Historial o al ver otro perfil,
puedes aceptar, rechazar o elegir **Más tarde**. Para responder después, abre Comunidad antes de que venza el reto.

Quien envía el reto prepara P1 y quien acepta prepara P2. El launcher usa el
código privado recibido del servidor. Ambos necesitan el juego y el estado
correctos. Si se corta la conexión, comprueba el estado del reto con **Actualizar**
antes de volver a enviarlo.

## Ejecutar la interfaz en Linux

```bash
uv venv --python 3.12 mobile/.venv
uv pip install --python mobile/.venv/bin/python -r mobile/requirements.txt
mobile/.venv/bin/python mobile/main.py
```

La interfaz usa datos separados del launcher de PC. Los servicios P1/P2 requieren
Android; en Linux se sigue usando el launcher de escritorio.

## Compilar APK

Requiere JDK compatible, compilador C/C++, make, autoconf, automake, libtool,
cmake, pkg-config, git, zip/unzip y dependencias. La primera compilación descarga
SDK/NDK y requiere varios GB. En este equipo las herramientas faltantes se
prepararon localmente en `.toolchain/`; esa carpeta no se versiona.

```bash
uv pip install --python mobile/.venv/bin/python buildozer 'Cython<3' pip setuptools wheel
./mobile/build_apk.sh
```

`prepare.py` copia una lista explícita de módulos compartidos a `build/app/`.
No copia el repositorio entero ni datos personales. El APK debug queda en `bin/`;
las entregas verificadas se copian a `../dist/`. Android mínimo 8/API 26, ARM64,
target API 35. `buildozer.spec` permite aceptar las licencias SDK.

Los permisos nuevos corresponden al servicio de conexión y su notificación:
FOREGROUND_SERVICE, FOREGROUND_SERVICE_CONNECTED_DEVICE, CHANGE_NETWORK_STATE
(que satisface el requisito del tipo connectedDevice) y POST_NOTIFICATIONS.
El código no cambia las redes del usuario. INTERNET permite PINE y el transporte
con el rival. El manifiesto permite encontrar las variantes previstas de ARMSX2
para abrirlas, sin pedir visibilidad de todas las aplicaciones.
SYSTEM_ALERT_WINDOW se usa exclusivamente para el control flotante opcional;
requiere autorización especial de Android. No se solicita WAKE_LOCK.

## Pruebas y trabajo pendiente

```bash
mobile/.venv/bin/python -m unittest test_mobile_base test_pine test_koth_client test_zerotier_networks
```

Pendiente: importación general de estados al emulador, validación física de mandos y rotaciones KOTH,
prueba completa con P2 real y comparación de hashes,
espectadores y medición prolongada de RAM, CPU, batería y FPS. No confundir una
prueba de diagnóstico o handshake con una pelea validada. Ver `VALIDATION.md` y
`../ANDROID_PLAN.md`.


## Actualizaciones

Al abrir, el launcher consulta las publicaciones de GitHub del repositorio de
`release_info.py`. Si hay una versión posterior, descarga el APK en segundo plano
y comprueba su tamaño, SHA-256 y estructura. Puede usar datos móviles. Si el APK
guardado coincide con la publicación, lo verifica de nuevo y evita otra descarga.

ARMSX2 puede seguir abierto. Al volver al launcher sin partida activa se ofrecen
**Instalar actualización** y **Más tarde**. Atrás también aplaza el aviso.
En Ajustes siguen disponibles la búsqueda, la descarga y la instalación manual.
Si Android pide autorización para instalar desde esta aplicación, concédela y
vuelve a pulsar **Instalar actualización**. Android solicita la confirmación final.
Consulta [UPDATES.md](../UPDATES.md) antes de publicar.

### Camino Ninja y clasificación UN6

Con la sesión de Discord verificada, abre **Camino Ninja → Tablas**. Elige
**Mundial**, **País**, **Aldea**, **Equipos** o **Mis series**. Usa los botones
laterales del filtro para cambiar el origen. Anterior y Siguiente conservan
el filtro. Selecciona una fila para leer el detalle y vuelve con Atrás.
Con mando usa la cruceta, confirmar y cancelar. El historial muestra la hora
local y el cambio de puntos.

Prepara el estado original de UN6 en el slot 1 de ARMSX2. En **Mi alineación**,
toca un puesto o ábrelo con el mando. Elige el retrato de la cuadrícula.
Si falta una imagen, puedes elegir por nombre y código. Cambia de página con
**Anterior** y **Siguiente**, LB/RB, L1/R1 o L/R. Cancelar conserva el personaje
anterior. Completa los cinco puestos y pulsa **Guardar**.

En **Camino Ninja → Buscar rival UN6** revisa
la temporada. Al abrir el diálogo, **Auto** da prioridad a ZeroTier si configuraste
su IPv4 privada. Si esa ruta no funciona para ambos jugadores, se prioriza
Netplay y por último P2P. Se miden las rutas en paralelo y Tourney elige entre
las que cumplen los límites. El cambio requiere la versión de Tourney que
reconoce `mobile_priority`. Para excluir las rutas directas, toca **Auto**
o confírmalo con el mando para pasar a **Solo Netplay**.
**Buscar** te inscribe en la cola activa. Permite las notificaciones para
recibir ofertas al cambiar de aplicación. Vuelve desde el aviso antes de que
venza la reserva. Si Android bloquea el servicio o los avisos, mantén la app
visible. Puedes ampliar los límites, cancelar, rechazar
o aceptar al rival.

Si ambos aceptan, el servicio coordina la serie hasta tres victorias.
Reanuda UN6 en ARMSX2 y vuelve al launcher para ver el resultado de Tourney.
Falta validar el recorrido en un teléfono y el aviso con la app suspendida.

### Misiones

En Inicio abre **Misiones** con tu cuenta de Discord. Las barras muestran
hasta 3 partidas y 5 victorias acumuladas. Se vuelven verdes al completar
cada objetivo. No otorgan puntos. Pulsa **Actualizar** para consultar otra
vez el historial, o usa X en Xbox, □ en PlayStation, Y en Switch o F5 con
teclado. Si falla la consulta, se mantienen los últimos datos de esa cuenta.

### Diagnóstico y reparación en Android

En Ajustes, elige UN5 o UN6 y abre **Diagnóstico y reparación**. Desliza el informe o pulsa izquierda y derecha con el mando. Usa arriba y abajo para seleccionar una acción. El diagnóstico revisa ARMSX2, el acceso a la ISO o CHD, PINE y el CRC, el servidor HTTPS y los archivos privados de Netplay. HTTPS no comprueba la conectividad UDP entre jugadores.

Si PINE no responde, se consulta una segunda vez. La preparación de archivos reintenta una vez ciertos errores temporales de red. **Reparar archivos** descarga solo el estado y los símbolos que falten o no coincidan. Cerrar el panel permite terminar la descarga. El slot 1 del emulador se prepara por separado desde **Preparar ARMSX2**. Durante una partida solo se muestra el historial local de la sesión.
