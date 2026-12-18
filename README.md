# UN5 Netplay Launcher

## Agradecimientos / Acknowledgements / Agradecimentos

**Español**

Este proyecto está basado en [UN5-Netplay de zMath3usMSF](https://github.com/zMath3usMSF/UN5-Netplay/).
Agradecemos a **Matheus Silva (zMath3usMSF)**, creador original, por desarrollar
y compartir la base que hizo posible continuar este trabajo.

**English**

This project is based on [UN5-Netplay by zMath3usMSF](https://github.com/zMath3usMSF/UN5-Netplay/).
We thank **Matheus Silva (zMath3usMSF)**, the original creator, for developing
and sharing the foundation that made it possible to continue this work.

**Português (Brasil)**

Este projeto é baseado no [UN5-Netplay de zMath3usMSF](https://github.com/zMath3usMSF/UN5-Netplay/).
Agradecemos a **Matheus Silva (zMath3usMSF)**, criador original, por desenvolver
e compartilhar a base que tornou possível dar continuidade a este trabalho.

## Acerca del proyecto

Base Android en Python/Kivy: [instrucciones y alcance](mobile/README.md),
[validación del APK](mobile/VALIDATION.md) y [plan de integración](ANDROID_PLAN.md).
Incluye host P1 directo experimental con control flotante, diagnóstico PINE,
consulta de eventos y flujo Discord. El combate PC ↔ Android sigue pendiente
de validación completa con ARMSX2.

La aplicación de PC incluye únicamente Naruto UN5/UN6, KOTH y ZeroTier.

Los compilados comprueban las releases de GitHub al abrirse y se actualizan
automáticamente si hay una versión posterior para su plataforma.
La versión y el repositorio se configuran en `release_info.py`.
Consulta [cómo publicar actualizaciones](UPDATES.md).

Para compilar Linux, Windows y Android desde Linux con el Wine preparado del proyecto,
ejecuta `./build.sh`. También admite `./build.sh linux`, `./build.sh windows` y `./build.sh android`.
Lee la versión de `release_info.py` y genera los paquetes y sus SHA256 en `dist/`.

## P2P directo y gestión de NAT

Para una partida casual, ambos jugadores eligen **P2P** en la misma versión
actualizada. En PC, abre **Gestión de NAT** junto a las salas. En Android,
abre **Ajustes → Gestión de NAT**. Pulsa **Comprobar NAT** antes de jugar y
repite la prueba si cambias entre Wi-Fi y datos móviles.

En salas públicas, P1 y P2 comprueban simultáneamente el enlace directo.
Si en 5 segundos desde que conocen al rival no reciben respuesta de ida
y vuelta, usan Netplay por relay y siguen buscando una ruta directa.
Si la ruta activa pierde las respuestas durante 2 segundos, se reintenta
por relay. La Prueba P2P privada, IPv6 y la opción de consola `--p2p-only`
siguen siendo exclusivamente directas.

El diagnóstico compara el puerto y la IPv4 que observan los dos servidores
UDP de UN5 usando el mismo socket local (47400). Ambos intentan usar UDP 47400 en la
partida pública y eligen un puerto automático si no está disponible. La consulta UPnP solo busca un router y no cambia
sus ajustes. Una IP local en el rango compartido indica posible CGNAT.
La prueba no permite descartarlo ni determina el filtrado de entrada.

Al publicar una sala P2P, el anfitrión comprueba el mapeo desde el socket
de la partida. El listado muestra **NAT estable** si coinciden las dos
observaciones, **NAT variable** si difieren y **NAT ?** si falta la segunda.
El prefijo de sala reserva seis caracteres, por lo que el nombre anunciado
puede abreviarse a nueve. La cuenta de Discord conserva su nombre.

El servidor sigue coordinando la sala y recibe mensajes de mantenimiento.
Registros muestra el puerto local y la estimación NAT de cada equipo en su
propio launcher. Durante la espera muestra sondas enviadas, recibidas,
respuestas de ida y vuelta y tráfico del relay. Si en 25 segundos desde que
se conoce al rival no empieza la partida, se muestra la etapa alcanzada.
Si solo P1 espera que el servidor anuncie a P2, revisa el registro de P2.

### Reserva temporal de UDP para P1 y P2 en PC

En **Gestión de NAT**, marca **Reservar UDP 47400 por NAT-PMP** y cierra
el diálogo. La opción está desactivada por defecto y se consume al iniciar
la siguiente sesión pública **P2P** o al crear una **Prueba P2P**. No requiere
cambios en Android P2. La comprobación de NAT por sí sola nunca abre puertos.

Si obtuvo el puerto 47400, el launcher solicita al router una reserva de UDP 47400 durante 60 segundos, la
renueva a mitad del plazo durante la sesión y solicita su eliminación al
salir. Si el proceso se interrumpe, la reserva temporal caduca. El registro
informa si el router confirma o rechaza la solicitud. Ante un rechazo se
sigue intentando el enlace sin reserva. Una reserva local no garantiza
el paso por otras NAT del proveedor.

### IPv6 directo por invitación

Usa el mismo juego y estado en ambos equipos. En PC, selecciona **P2P → IPv6**.
Elige crear como P1 o pegar una invitación como P2. En Android, selecciona
**Partida → Host P1** o **Cliente P2** y elige **IPv6** como transporte.

1. P1 crea la partida y comparte la invitación copiada con P2 por un canal
   privado. Contiene la dirección IPv6 de P1 y una clave para validar los
   paquetes. La clave no cifra el tráfico. Genera otra invitación al reintentar.
2. P2 pega la invitación completa y se conecta. En Android, vuelve a ARMSX2
   y pulsa **Reanudar** si aparece el menú de pausa.
3. El registro debe indicar **IPv6 directo**. La sesión privada no utiliza
   Discord, relay ni clasificación. La descarga previa de archivos del juego
   sigue usando los servicios habituales.

En **Gestión de NAT** revisa la ruta IPv6 disponible. Una dirección que empieza
por fe80 solo funciona dentro del mismo enlace local, por ejemplo Ethernet y
Wi-Fi del mismo router. Para jugar entre redes se necesita conectividad IPv6
en ambos extremos y que P1 pueda recibir UDP en el puerto 47400. La detección
de ruta no garantiza que el puerto sea accesible. El modo IPv6 no cambia
automáticamente a IPv4 ni modifica el router.

### Prueba privada de Fedora P1 con Android P2

Selecciona el mismo juego en ambos dispositivos. Prepara ARMSX2 como en una
partida normal. En PC selecciona **P2P → Prueba P2P**. Copia los 12 caracteres
a **Partida → Cliente P2 → P2P** en Android. Acepta en PC y pulsa **Prueba P2P
sin Discord** en Android. El código es temporal y debe mantenerse privado.
Para reintentar genera otro código.

Durante 90 s, el coordinador UDP de Auxiliar-SSSS recibe un identificador
derivado del código e intercambia direcciones públicas y posibles rutas LAN.
Los dos jugadores tienen 25 s para completar el enlace directo. Esta prueba
no crea sala pública, no usa Discord para P2, no ofrece espectadores y no
registra resultados. No hay relay si la red móvil impide la conexión.

## Windows: un solo ejecutable

El paquete `dist/UN5-Netplay-Windows-x64.exe` incluye el launcher, Python y sus
dependencias. Abre únicamente netplay; el jugador inicia PCSX2 por separado.
No requiere Python instalado ni los `.bat`/`.sh` del proyecto.
Para construirlo con Python de Windows x64: `py windows/build_windows.py`.
Consulta [las instrucciones de Windows](windows/README.md).

## Linux: un solo AppImage

El paquete `dist/UN5-Netplay-x86_64.AppImage` incluye el launcher y sus dependencias.
Al abrirlo también ejecuta PCSX2, que debe estar instalado mediante Flatpak
(`net.pcsx2.PCSX2`). No incluye el emulador, BIOS ni juegos.
Para construirlo: `python3 appimage/build_appimage.py`.
Consulta [las instrucciones de AppImage](appimage/README.md) para distribuirlo y usarlo.

## Partida de dos jugadores por ZeroTier

Ambos equipos deben estar autorizados en la misma red ZeroTier y tener PCSX2
abierto con el juego y PINE habilitado.

1. En ambos equipos, abre **Mi cuenta → Configurar ZeroTier**, selecciona la red y pulsa **Guardar red**.
2. En **Jugar → PvP**, selecciona **ZeroTier**. Un jugador pulsa **Crear sala ZeroTier**.
3. El otro selecciona la sala en **Salas** y pulsa **Unirse a la sala**.

La conexión usa UDP 47400 para la partida y UDP multicast 47403 para descubrir
salas en la red seleccionada. El launcher comprueba y descarga el estado y los
símbolos antes de iniciar. UN6 usa el estado original de Netplay en PvP, KOTH y torneos.
El launcher lo carga en el **slot 9 de PCSX2**. En Android se instala
en el **slot 1 de ARMSX2**. **Detener** termina la sesión.

En **Jugar → PvP**, la pestaña **Netplay** muestra las salas del servidor en línea.
**Rey de la Colina** incluye el acceso por código personal. En **Torneos**
puedes consultar los torneos oficiales, inscribirte con Discord y revisar los cruces
por ronda. Las llaves se generan cuando el organizador inicia el torneo. Usa
**Refresh** para consultar resultados nuevos o **Tournament page** para abrir la vista pública.
Para jugar, ambos participantes eligen el torneo en curso y pulsan **Connect to my match**.
El launcher encuentra el cruce listo de cada cuenta de Discord. En **Round Robin**,
cada jugador elige **ZeroTier** o **Netplay** al conectar. Si ambos eligen ZeroTier,
el cruce va por UDP directo. Si cualquiera elige Netplay, ambos usan el relay y
el servidor principal debe aceptar el estado del evento. Los cruces de
eliminación usan ZeroTier. Django verifica el juego y los archivos de ambos y
asigna P1/P2 según sus cuentas de Discord.

## Rey de la Colina con Django

Django coordina los turnos. Para que el launcher elija la ruta en cada ronda,
ambos jugadores deben seleccionar **Auto (P2P → ZeroTier → Netplay)** en PC
o Android. Se conserva la sala del servidor principal durante el combate.

- Primero se comprueba el enlace UDP directo en ambos sentidos.
- A los 3 segundos se prueba también ZeroTier si ambos configuraron su IPv4
  privada, la sala comparte la dirección del rival y la red está activa.
- A los 5 segundos se usa el relay de Netplay si ninguna ruta directa responde.
  Si la ruta activa deja de responder durante 2 segundos, el launcher usa
  el relay mientras vuelve a probar las direcciones conocidas.

Auto requiere acceso al servidor principal incluso cuando el combate usa P2P.
Si un jugador usa Auto y el otro un modo manual, la pareja usa el relay.
Para habilitar espectadores, ambos deben seleccionar **ZeroTier** manualmente.
El servidor actual no publica espectadores para salas coordinadas por relay.

Ambos launchers y Django deben admitir la selección de red para usar el relay.
El servidor principal debe aceptar el estado configurado en el evento. Para UN6,
el servidor actual acepta Original como estado predeterminado. Los espectadores
pueden observar los combates de ZeroTier.

La URL pública de Django es `https://narutimateonline.servegame.com/`.
El launcher migra automáticamente los dominios anteriores
(`narutimateonline.sytes.net` y `narultimateonline.sytes.net`) en las
configuraciones guardadas de KOTH. Conserva los servidores
personalizados y las credenciales de inscripción existentes.

Para organizar un **Rey de la Colina casual**, inicia sesión con Discord en
Netplay de PC y abre **KOTH → Administrar eventos**. Cualquier usuario
con sesión de Discord puede crear un evento sin premios indicando nombre, meta
de puntos y cupo. Quien lo creó puede seleccionarlo e iniciarlo cuando haya al
menos dos jugadores o cerrarlo desde el mismo menú. Cuando P1 o P2 reporta una victoria, Django suma un punto al ganador y rota la cola una sola vez. El host del combate
cambia según la cola. Los jugadores de Android pueden inscribirse y jugar desde
su app.

Para un **Rey de la Colina oficial**, una cuenta de Discord vinculada a un
administrador web de Django también puede iniciar el torneo desde Netplay de PC. La creación y la configuración del premio se
hacen desde el navegador.

Para mirar un combate desde PC, inicia sesión con Discord, selecciona el
evento en **KOTH** y pulsa **Observar evento**. Usa la misma red ZeroTier, juego,
save state y símbolos que los jugadores. El host debe habilitar espectadores.
Observar no ocupa cupo. El tablero muestra la puntuación registrada por Django.

1. En Django, instala la actualización y ejecuta `python manage.py migrate`.
2. Para jugar por ZeroTier, ambos deben estar autorizados en la misma red.
   El host debe permitir UDP 47400 para jugar y TCP 47401 si habilita espectadores.
   Cada PC debe tener PCSX2 con PINE habilitado,
   el juego abierto y los mismos archivos de save state y symbols de UN5 o UN6.
   El launcher comprueba y descarga el estado y los símbolos del servidor de
   archivos habitual por HTTP antes de entrar.
3. En **Your Role** selecciona **KOTH**. El panel de salas cambia a una lista de
   eventos de Django. La URL del sitio se puede editar encima de la lista.
   Selecciona el evento y pulsa **JOIN KOTH** (también puedes hacer doble clic).
4. Confirma tu nombre y selecciona **Auto**, **ZeroTier** o **Netplay**. Si eliges ZeroTier,
   configura tu IPv4 de esa red.
   Si tienes la sesión de Discord del launcher activa,
   Django la verifica con el servidor principal y vincula la inscripción a tu
   misma cuenta de Discord. Sin esa sesión, te inscribe como invitado. Se guarda
   una credencial local por sitio y evento para reconocer la inscripción al
   volver; una reconexión no crea otro participante ni reinicia los puntos.
   Si ya estás inscrito desde la web, puedes usar el botón inferior
   **King of the Hill · personal code**, con tu código obtenido en la página del
   torneo mediante **Obtener código personal de Netplay**. Las dos formas de entrada
   muestran el mismo tablero en vivo: partida actual, siguiente jugador, cola,
   puntos y meta del evento. Al entrar con código personal en PC, ambos jugadores
   deben seleccionar su IPv4 de **ZeroTier** para la conexión directa. La pelea usa el nombre de la inscripción. El historial
   identifica esa entrada por nombre, participante y número de inscripción, incluso
   cuando hay una cuenta de Discord abierta en el launcher.
   El desplegable ZeroTier muestra `Nombre de red — IPv4`.
   **Refresh networks** vuelve a consultar las redes. Si Linux exige permisos,
   **Read network names…** solicita autorización solo para leer los nombres y
   los guarda para próximas aperturas; no hace falta ejecutar el launcher como
   administrador. También puedes escribir la IP. **Enable spectators** permite
   desactivar la transmisión y la observación sin salir de la cola.
   En Windows se consulta primero el servicio local de ZeroTier para obtener
   los nombres reales de las redes, usando la copia de autenticación del usuario
   que proporciona su instalador. Esa clave se utiliza solo en localhost y no
   se guarda ni se envía a Django. Si no se puede consultar el servicio, se
   buscan los adaptadores ZeroTier y sus IPv4 mediante PowerShell. Mantén
   ZeroTier abierto y pulsa **Refresh networks** después de conectar una red.
   Al entrar se comprueban los archivos y se carga el estado en PCSX2, congelado
   hasta tu turno. STOP libera el juego y desconecta, sin borrar la inscripción.
5. El organizador inicia el torneo desde Django. Cuando los dos jugadores del
   turno estén conectados y sus archivos coincidan, el launcher recarga el estado
   en el slot 9. El primero en la cola es P1/host; Django entrega su IP de ZeroTier
   al rival/P2. La pareja conecta directamente, sin crear una sala en el relay.
   Cada sesión tiene una identidad propia para rechazar paquetes de peleas anteriores.
6. Al detectar una victoria, tanto P1 como P2 envían el resultado a Django. Django acredita un solo punto por ronda. El launcher cierra la sesión anterior, el ganador sigue primero y
   el perdedor pasa al final. La siguiente pareja arranca automáticamente.

**STOP** desconecta del netplay; no retira tu inscripción del torneo. Para salir
de la cola usa la página del torneo. Si falla un combate, vuelve a entrar a este
modo para reintentar el mismo turno; no se asignan victorias por desconexión.
Cada combate comienza desde el save state compartido. Si el ganador antes era
P2, pasa a P1 en la siguiente sesión.

**Espectadores:** cuando la pareja está lista, los demás inscritos con el mismo
juego, estado y símbolos reciben una transmisión de controles de solo lectura
desde uno de los dos jugadores. Cada jugador habilitado sirve una copia del
historial en su TCP `port+1`. El espectador compara en paralelo el tiempo de
conexión y autenticación a ambas fuentes y conserva la más rápida disponible.
La medición aproxima la latencia desde el espectador; no usa el ping entre jugadores.
Sus mandos no se envían y sus conexiones no participan en las esperas
ni en la comparación de hashes de los jugadores. La cola sigue mostrándose en
la consola; al llegar tu turno, el launcher cierra la reproducción, recarga el
estado y te conecta como jugador.

La reproducción comienza desde el inicio del combate: si entras tarde, lo ves
con retraso, sin saltar al instante actual. Una transmisión interrumpida no te
retira de la cola: tras 5 segundos se recarga el estado y se vuelven a comparar
las fuentes, reproduciendo otra vez desde el comienzo. Cada jugador que transmite
conserva hasta 64 MiB de historial y atiende hasta 16 espectadores; si se agota
el búfer, desactiva la transmisión y los jugadores continúan. No se retransmite
video ni se consulta PINE desde los hilos que atienden espectadores. Elegir una
fuente más rápida no garantiza que la emulación local muestre la misma imagen:
PCSX2, el juego, el estado, los símbolos y la configuración deben ser compatibles.
Las transmisiones consumen ancho de banda y recursos del PC aunque no bloqueen
el protocolo de la pelea.

Para las dos fuentes actualiza también `home/netplay.py` de Django y reinicia
el servicio. Este cambio no requiere una migración adicional a la 0011.

Hay que actualizar el launcher en **todos los PCs**, `home/netplay.py`,
`home/models.py` y la migración `0011_koth_transport_spectators.py` en Django.
Ejecuta `python manage.py migrate`. Con `--port N`, la transmisión
usa TCP `N+1`. La API pública desplegada debe reiniciarse después de actualizarla.

También se puede ejecutar desde terminal, definiendo `UN5_HILL_TICKET` en el entorno:

```bash
python netplay.py --symbols /ruta/symbols.json hill \
  --api-url http://127.0.0.1:8000 --address 10.147.0.12 --game un6 \
  --state /ruta/match.p2s --state-dir /ruta/PCSX2/sstates --load-slot 9
```

El launcher y KOTH miden el ping entre jugadores antes de cada partida. El host
elige entre 2 y 10 frames y ambos mantienen ese valor durante la sesión. Con una
versión anterior se conserva el delay inicial de la sala. Desde terminal puedes indicar `--delay 0` para
calcularlo por el ping, o elegir 2–10 frames manualmente.
`--api-url` es la URL de Django. `--transport relay` selecciona Netplay para
KOTH. En ese modo puedes omitir `--address`.
`--no-spectators` permite comparar el comportamiento sin transmisión de espectadores.
`--port` permite cambiar el puerto del host (47400 por defecto).
Las pruebas automatizadas no sustituyen una prueba real con dos PCs y PCSX2.

For PCSX2 installed with Flatpak, close PCSX2 and start it using
`bash "2 - PCSX2 Flatpak.sh"` before opening the launcher. This puts the PINE
socket in Flatpak's shared application runtime directory, so the Linux launcher
can connect from outside the sandbox. Enable PINE (slot 28011) and start the game.
While using the local Linux fixes, launch with
`UN5_SKIP_UPDATE=1 bash "1 - Run.sh"` to avoid overwriting them with upstream files.

**Language / Idioma:** [English](#-english) · [Português (BR)](#-português-br)

---

## 🇺🇸 English

Desktop launcher (Python/Tkinter) for **UN5 Netplay**, a 2-player lockstep online mode for *Naruto Shippuden: Ultimate Ninja 5* running on PCSX2. It wraps the existing `netplay.py` as a subprocess: it does not replace or reimplement the network logic.

### Features

- **Discord login:** your name and avatar show up in the room list and in the game.
- **Room list** with host and guest avatars, match phase (`SELECTING` / `IN FIGHT`), real ping, and match time.
- **Automatic input delay:** the players measure the connection before the match and use the same delay throughout.
- **Match state sync:** the default save state and `symbols.json` are downloaded from the server when yours differ.
- **Owner-only PREPARE:** the room owner prepares the match state, which is then published to the server automatically.
- **Extra tools:** load the match state into PCSX2, solo test, PINE test, and release game.

### Requirements

- Windows with Python 3.10+ (Tkinter is included in the standard Windows distribution).
- The **original Naruto Shippuden: Ultimate Ninja 5 game ISO**. A modified or patched ISO is not required by the netplay launcher.
- The **latest available version of PCSX2**, with **PINE enabled** (default slot `28011`).
- [Pillow](https://pypi.org/project/Pillow/) (optional, install with `pip install pillow`): without it, the room list has no avatars.
- The netplay project files in the same folder as `launcher.py`: `netplay.py`, `core_link.py`, `node.py`, `netlink.py`, `statesync.py`, `pine.py`, `selftest_netpad.py`, `rooms.py`, `wire.py`, `lockstep.py`, `simgame.py`.
- The online server (relay / accounts) is **not included** in this repository. The address the launcher connects to is `SERVER_ADDR` in `launcher_core.py`.

### How to run

Run from a terminal:

```bash
python launcher.py
```

Or double-click `1 - Run.bat`.

User data (preferences, Discord session, and match state) is stored in `%APPDATA%\UN5 Netplay`.

### How to play

**Host**

1. Log in with Discord (top right).
2. Open **Play → PvP**, select **Netplay** and click **Host on Netplay**.
3. The launcher downloads the match state from the server, loads it into PCSX2 (frozen at frame 0), and opens your room.

**Guest**

1. Log in with Discord.
2. Click an open room in the **ROOMS** list.
3. Click **Join room**.

### Notes

- Loading the match state **overwrites PCSX2 save slot 9**. Use a slot you do not care about losing.
- Both players need pad 2 connected in PCSX2.
- Only one PINE client can run at a time. Close other PINE tools during a session.
- **STOP** asks the session to end cleanly so the real pads are restored. If the game stays frozen, use **Tools → RELEASE GAME**.
- Both PCs must have byte-identical match states; the launcher handles this by downloading the server's copy.
- Match state files (`.p2s`) and `symbols.json` are not part of the repository.

---

## 🇧🇷 Português (BR)

Launcher desktop (Python/Tkinter) do **UN5 Netplay**, um modo online lockstep para 2 jogadores de *Naruto Shippuden: Ultimate Ninja 5* rodando no PCSX2. Ele executa o `netplay.py` existente como subprocesso: não substitui nem reimplementa a lógica de rede.

### Recursos

- **Login com Discord:** seu nome e avatar aparecem na lista de salas e dentro do jogo.
- **Lista de salas** com avatar do host e do guest, fase da partida (`SELECTING` / `IN FIGHT`), ping real e tempo de partida.
- **Delay automático:** os jogadores medem a conexão antes da partida e usam o mesmo delay até o final.
- **Sincronização do estado da partida:** o save state padrão e o `symbols.json` são baixados do servidor quando os arquivos locais são diferentes.
- **PREPARE exclusivo do dono:** o dono da sala prepara o estado da partida, que é publicado automaticamente no servidor.
- **Ferramentas extras:** carregar o estado da partida no PCSX2, teste solo, teste do PINE e liberar o jogo.

### Requisitos

- Windows com Python 3.10+ (o Tkinter já vem na distribuição padrão do Python para Windows).
- A **ISO original de Naruto Shippuden: Ultimate Ninja 5**. O launcher de netplay não exige uma ISO modificada ou com patches.
- A **versão mais recente disponível do PCSX2**, com o **PINE habilitado** (slot padrão `28011`).
- [Pillow](https://pypi.org/project/Pillow/) (opcional, instale com `pip install pillow`): sem ele, a lista de salas fica sem avatares.
- Os arquivos do projeto de netplay na mesma pasta do `launcher.py`: `netplay.py`, `core_link.py`, `node.py`, `netlink.py`, `statesync.py`, `pine.py`, `selftest_netpad.py`, `rooms.py`, `wire.py`, `lockstep.py`, `simgame.py`.
- O servidor online (relay / contas) **não está incluído** neste repositório. O endereço usado pelo launcher é `SERVER_ADDR` em `launcher_core.py`.

### Como abrir

Execute pelo terminal:

```bash
python launcher.py
```

Ou dê dois cliques em `1 - Run.bat`.

Os dados do usuário (preferências, sessão do Discord e estado da partida) ficam em `%APPDATA%\UN5 Netplay`.

### Como jogar

**Host**

1. Faça login com o Discord (canto superior direito).
2. Abra **Jogar → PvP**, selecione **Netplay** e clique em **Hospedar no Netplay**.
3. O launcher baixa o estado da partida do servidor, carrega-o no PCSX2 (congelado no frame 0) e abre sua sala.

**Guest**

1. Faça login com o Discord.
2. Clique em uma sala aberta na lista **ROOMS**.
3. Clique em **Entrar na sala**.

### Observações

- Carregar o estado da partida **sobrescreve o slot 9 de save do PCSX2**. Use um slot cujo conteúdo você não se importe de perder.
- Os dois jogadores precisam do controle 2 conectado no PCSX2.
- Apenas um cliente PINE pode funcionar por vez. Feche outras ferramentas que usem PINE durante a sessão.
- **STOP** pede para a sessão encerrar de forma limpa e devolver os controles reais. Se o jogo continuar congelado, use **Tools → RELEASE GAME**.
- Os dois PCs precisam ter estados de partida idênticos, byte a byte. O launcher cuida disso baixando a cópia do servidor.
- Os arquivos de estado da partida (`.p2s`) e o `symbols.json` não fazem parte do repositório.

### Vinculación Discord entre el launcher y la web

Conecta Discord en el launcher, actualiza Django y vuelve a entrar al evento.
Django consulta el endpoint de confianza del servidor principal y utiliza su ID
de Discord para recuperar la misma cuenta que usa el navegador. Una inscripción
anterior de invitado se vincula solo si conservas su clave local o código
personal. Se mantienen los puntos, el puesto en la cola y el historial.

Para actualizar el Django publicado copia `home/netplay.py`,
`home/netplay_identity.py`, `DJBase/settings.py` y `DJBase/urls.py`, y reinicia
el servicio. No hay migraciones nuevas. El endpoint de identidad predeterminado
es `https://un5netplay.duckdns.org/accounts/me`; el administrador puede cambiarlo
con `NETPLAY_IDENTITY_URL` si cambia el servidor principal. La sesión del
servidor principal solo se envía en una cabecera HTTPS para comprobar la cuenta;
Django no la guarda. Si falla la comprobación, no se crea una inscripción de
invitado de forma silenciosa.

## Placar de vitorias (opcional)

`scoreboard.py` mantiene un marcador (`J1: 2 | J2: 5`) y lo publica en: archivos `placar.txt`/`placar.json`
(para OBS), API HTTP local con WebSocket (`/score`, `/text`, `/ws`), webhook (Discord o JSON) y Django.
Esta desactivado hasta crear `scoreboard.json` con `python scoreboard.py init` y poner `"enabled": true`.
Formato, nombres, puertos, URLs y tokens se configuran ahi (`python scoreboard.py show` muestra el resultado).
`python scoreboard.py test p1|p2|draw` prueba las salidas sin abrir el juego.

**Pendiente:** la deteccion automatica necesita la direccion de RAM que indica quien gano, aun no validada
(ver `docs/REGLAS-Y-PRUEBAS-KOTH.md`). Para encontrarla: `scoreboard.py probe --start 0x.. --end 0x.. --out p1.bin`
en la pantalla de victoria de P1, lo mismo con P2, y `scoreboard.py diff --start 0x.. p1=p1.bin p2=p2.bin`;
luego rellena `detector` (`result_addr`, `p1_value`, `p2_value`, `draw_value`). El endpoint de Django
(`outputs.django.path`) tambien debe existir en el servidor: no esta en este repositorio.
