"""Translations for the mobile activity and Android foreground service."""

LANGUAGES = {'es': 'Español', 'en': 'English', 'pt': 'Português (Brasil)'}
_language = 'es'


def set_language(code):
    from i18n import set_lang
    global _language
    _language = code if isinstance(code, str) and code in LANGUAGES else 'es'
    set_lang(_language)
    return _language


def tr(message, **values):
    translations = TRANSLATIONS.get(message)
    if translations and _language != 'es':
        message = translations[0 if _language == 'en' else 1]
    return message.format(**values) if values else message


# Spanish source text maps to English and Brazilian Portuguese.
TRANSLATIONS = {
    'Diagnóstico y reparación': ('Diagnostics and repair', 'Diagnóstico e reparo'),
    'Reparar archivos': ('Repair files', 'Reparar arquivos'),
    'Partida activa. Solo lectura.': ('Match active. Read only.', 'Partida ativa. Somente leitura.'),
    'Preparación': ('Preparation', 'Preparação'),
    'Espera': ('Waiting', 'Espera'),
    'En partida': ('Playing', 'Em partida'),
    'Cerrando': ('Stopping', 'Encerrando'),
    'Fin': ('End', 'Fim'),
    'Error': ('Error', 'Erro'),
    'Sin historial.': ('No history.', 'Sem histórico.'),
    'Última sesión': ('Last session', 'Última sessão'),
    'P2P directo': ('Direct P2P', 'P2P direto'),
    'Netplay (relay)': ('Netplay (relay)', 'Netplay (relay)'),
    'Puerto inválido': ('Invalid port', 'Porta inválida'),
    'Activa PINE y reanuda ARMSX2.': ('Enable PINE and resume ARMSX2.', 'Ative o PINE e retome o ARMSX2.'),
    'Abre el juego.': ('Open the game.', 'Abra o jogo.'),
    'CRC incorrecto. Se espera {crc}.': ('Wrong CRC. Expected {crc}.', 'CRC incorreto. Esperado {crc}.'),
    'Archivos verificados.': ('Files verified.', 'Arquivos verificados.'),
    'Falló la reparación. Revisa la red y el espacio libre.': ('Repair failed. Check your connection and free space.', 'Falha no reparo. Confira a rede e o espaço livre.'),
    'ARMSX2 no disponible.': ('ARMSX2 unavailable.', 'ARMSX2 indisponível.'),
    'Elige el archivo de nuevo.': ('Choose the file again.', 'Selecione o arquivo novamente.'),
    'No se pudo consultar PINE.': ('PINE check failed.', 'Falha ao consultar o PINE.'),
    'Servidor HTTPS sin verificar. Revisa la red.': ('HTTPS server unverified. Check your connection.', 'Servidor HTTPS não verificado. Confira a rede.'),
    'Estado': ('State', 'Estado'),
    'Símbolos': ('Symbols', 'Símbolos'),
    'Falta o no coincide': ('Missing or mismatched', 'Ausente ou diferente'),
    'Archivos sin verificar.': ('Files unverified.', 'Arquivos não verificados.'),
    'Reparando archivos. Cerrar no interrumpe la descarga.': ('Repairing files. Closing keeps the download running.', 'Reparando arquivos. Fechar não interrompe o download.'),
    'Preparar ARMSX2': ('Set up ARMSX2', 'Preparar ARMSX2'),
    'Elegir sstates': ('Select sstates', 'Escolher sstates'),
    'Crear ZIP': ('Create ZIP', 'Criar ZIP'),
    'Probar juego': ('Test game', 'Testar jogo'),
    'Comprobar PINE': ('Check PINE', 'Verificar PINE'),
    'Elige la carpeta sstates de ARMSX2 para preparar el slot 1 sin reemplazar partidas. Si Android bloquea la carpeta, crea un ZIP para restaurar en el emulador.': ('Choose the ARMSX2 sstates folder to prepare slot 1 without replacing saves. If Android blocks access, create a ZIP to restore in the emulator.', 'Escolha a pasta sstates do ARMSX2 para preparar o slot 1 sem substituir partidas. Se o Android bloquear a pasta, crie um ZIP para restaurar no emulador.'),
    'No se pudo verificar el destino o la descarga. Revisa la conexión, los permisos y el espacio libre.': ('Could not verify the destination or download. Check your connection, permissions and free space.', 'Não foi possível verificar o destino ou o download. Confira a conexão, as permissões e o espaço livre.'),
    'El slot 1 contiene otro estado. Se conservó intacto. Haz una copia y libera ese slot en ARMSX2 antes de reintentar.': ('Slot 1 contains another save. It was left untouched. Back up and clear that slot in ARMSX2 before retrying.', 'O slot 1 contém outro estado e foi preservado. Faça uma cópia e libere esse slot no ARMSX2 antes de tentar de novo.'),
    'ZIP verificado en Descargas/NarutoNetplay/{file}. Haz una copia del slot 1 antes de restaurar este ZIP en ARMSX2. Restaurarlo puede reemplazar ese slot. Si no existe la opción Restaurar, usa la guía manual.': ('ZIP verified in Downloads/NarutoNetplay/{file}. Back up slot 1 before restoring this ZIP in ARMSX2. Restoring can overwrite this slot. If Restore is unavailable, use the manual guide.', 'ZIP verificado em Downloads/NarutoNetplay/{file}. Faça uma cópia do slot 1 antes de restaurar este ZIP no ARMSX2. A restauração pode substituir esse slot. Se não houver a opção Restaurar, use o guia manual.'),
    'Estado verificado en la carpeta elegida. Comprueba el juego por PINE. La partida validará NetPad al cargar el slot 1.': ('Save verified in the selected folder. Check the game with PINE. NetPad will be validated when the match loads slot 1.', 'Estado verificado na pasta escolhida. Confira o jogo pelo PINE. A partida validará o NetPad ao carregar o slot 1.'),
    'Guarda el progreso que tengas abierto. Al volver desde ARMSX2 se comprobará el juego por PINE.': ('Save your current progress. PINE will check the game when you return from ARMSX2.', 'Salve o progresso atual. O jogo será verificado pelo PINE ao voltar do ARMSX2.'),
    'PINE conectado. Juego correcto · CRC {crc}. La prueba no carga ni modifica la partida.': ('PINE connected. Correct game · CRC {crc}. This test does not load or modify the game.', 'PINE conectado. Jogo correto · CRC {crc}. O teste não carrega nem altera a partida.'),
    'Solo Netplay': ('Netplay only', 'Apenas Netplay'),
    'Buscando rival UN6…': ('Finding a UN6 opponent…', 'Buscando adversário UN6…'),
    'Mantén la aplicación abierta para recibir ofertas.': ('Keep the app open to receive offers.', 'Mantenha o aplicativo aberto para receber ofertas.'),
    'ARMSX2 local': ('Local ARMSX2', 'ARMSX2 local'),
    'Actualiza los torneos con la cuenta actual.': ('Refresh tournaments with the current account.', 'Atualize os torneios com a conta atual.'),
    'Buscar eventos': ('Find events', 'Buscar eventos'),
    'Cambió la selección o la sesión. Revisa la inscripción antes de continuar.': ('Your selection or session changed. Check registration before continuing.', 'A seleção ou a sessão mudou. Confira a inscrição antes de continuar.'),
    'Cambió la selección. Vuelve a consultar el cruce.': ('Selection changed. Check the match again.', 'A seleção mudou. Consulte o confronto novamente.'),
    'Cerrar': ('Close', 'Fechar'),
    'Conectando al evento.': ('Connecting to the event.', 'Conectando ao evento.'),
    'Conectar por IPv6': ('Connect via IPv6', 'Conectar por IPv6'),
    'Código personal': ('Personal code', 'Código pessoal'),
    'Descargar estado del evento': ('Download event save state', 'Baixar estado do evento'),
    'Detén la partida antes de probar PINE.': ('Stop the match before testing PINE.', 'Encerre a partida antes de testar o PINE.'),
    'El evento no corresponde a la selección actual.': ('This event does not match your selection.', 'Este evento não corresponde à seleção atual.'),
    'Estado de partida': ('Match status', 'Estado da partida'),
    'Evento finalizado.': ('Event finished.', 'Evento encerrado.'),
    'Finalizar evento': ('End event', 'Encerrar evento'),
    'Iniciar evento': ('Start event', 'Iniciar evento'),
    'Instala el estado compartido en el slot que indica Ayuda.\nLa app descarga una copia privada, pero no puede instalarla en ARMSX2 automáticamente.\nServidor UN5: la sala aparece en PC. Directo/ZeroTier: P2 conecta a tu IP, UDP 47400.': ('Install the shared save state in the slot shown in Help. The app downloads a private copy. Import it manually into ARMSX2. UN5 server rooms appear on PC. For direct or ZeroTier play, P2 connects to your IP on UDP 47400.', 'Instale o estado compartilhado no slot indicado na Ajuda. O aplicativo baixa uma cópia privada. Importe-a manualmente no ARMSX2. As salas do servidor UN5 aparecem no PC. Na conexão direta ou ZeroTier, P2 usa seu IP na porta UDP 47400.'),
    'Juego': ('Game', 'Jogo'),
    'La sesión cambió. Vuelve a iniciar la partida.': ('Session changed. Start the match again.', 'A sessão mudou. Inicie a partida novamente.'),
    'No se pudo abrir ARMSX2. Comprueba su instalación.': ('Could not open ARMSX2. Check the installation.', 'Não foi possível abrir o ARMSX2. Confira a instalação.'),
    'No se pudo abrir ARMSX2. Se solicitó detener la preparación.': ('Could not open ARMSX2. Requested setup cancellation.', 'Não foi possível abrir o ARMSX2. O cancelamento da preparação foi solicitado.'),
    'Observar evento': ('Watch event', 'Assistir ao evento'),
    'Preparación cancelada al cambiar de pantalla.': ('Setup canceled after switching screens.', 'Preparação cancelada ao trocar de tela.'),
    'Preparación cancelada al cambiar de sala.': ('Setup canceled after switching rooms.', 'Preparação cancelada ao mudar de sala.'),
    'Prueba P2P sin Discord': ('P2P test without Discord', 'Teste P2P sem Discord'),
    'Puedes entrar como invitado. Para observar necesitas Discord.': ('You can join as a guest. Sign in with Discord to watch.', 'Você pode entrar como convidado. Entre com Discord para assistir.'),
    'Pulsa Buscar eventos para consultar la lista.': ('Select Find events to view the list.', 'Toque em Buscar eventos para ver a lista.'),
    'Salir del evento': ('Leave event', 'Sair do evento'),
    'Sin Discord ni relay. Si la dirección empieza por fe80, conéctate a la misma red Wi-Fi que P1.': ('No Discord or relay. If the address starts with fe80, connect to the same Wi-Fi network as P1.', 'Sem Discord ou relay. Se o endereço começar com fe80, conecte-se à mesma rede Wi-Fi de P1.'),
    'Turnos y puntos': ('Turns and points', 'Turnos e pontos'),
    'Abrir ARMSX2': ('Open ARMSX2', 'Abrir ARMSX2'),
    'Actualizar': ('Refresh', 'Atualizar'),
    'Detén la partida antes de salir.': ('Stop the match before exiting.', 'Encerre a partida antes de sair.'),
    'Inicia sesión con Discord.': ('Sign in with Discord.', 'Entre com Discord.'),
    'Listo.': ('Ready.', 'Pronto.'),
    'No se pudo cargar la lista de personajes.': ('Could not load the character list.', 'Não foi possível carregar a lista de personagens.'),
    'Selecciona aldea y país.': ('Select a village and country.', 'Selecione a aldeia e o país.'),
    'Selecciona los cinco personajes.': ('Select all five characters.', 'Selecione os cinco personagens.'),
    'Borrar': ('Delete', 'Apagar'),
    'Conectar': ('Connect', 'Conectar'),
    'Confirmar': ('Confirm', 'Confirmar'),
    'Entrar': ('Join', 'Entrar'),
    'Espacio': ('Space', 'Espaço'),
    'Para dejar de observar usa Desconectar de KOTH.': ('To stop watching, select Disconnect from KOTH.', 'Para parar de assistir, selecione Desconectar do KOTH.'),
    'Saliste del evento.': ('You left the event.', 'Você saiu do evento.'),
    'Crear': ('Create', 'Criar'),
    'Crear torneo casual': ('Create casual tournament', 'Criar torneio casual'),
    'Cupo de jugadores (2–32)': ('Player limit (2–32)', 'Limite de jogadores (2–32)'),
    'Inicia sesión con Discord para crear un torneo.': ('Sign in with Discord to create a tournament.', 'Entre com Discord para criar um torneio.'),
    'Iniciar torneo': ('Start tournament', 'Iniciar torneio'),
    'No hay una partida de torneo activa.': ('No tournament match is active.', 'Não há partida de torneio ativa.'),
    'No se pudo actualizar el cuadro.': ('Could not refresh the bracket.', 'Não foi possível atualizar a chave.'),
    'Nombre del torneo': ('Tournament name', 'Nome do torneio'),
    'Ver cuadro y resultados': ('View bracket and results', 'Ver chave e resultados'),
    'A OK    B Atrás    Start Opciones    View Perfil    Y Comunidad': ('A OK    B Back    Start Options    View Profile    Y Community', 'A OK    B Voltar    Start Opções    View Perfil    Y Comunidade'),
    '✕ OK    ○ Atrás    Options Opciones    Share Perfil    △ Comunidad': ('✕ OK    ○ Back    Options Menu    Share Profile    △ Community', '✕ OK    ○ Voltar    Options Opções    Share Perfil    △ Comunidade'),
    'B OK    A Atrás    + Opciones    − Perfil    X Comunidad': ('B OK    A Back    + Options    − Profile    X Community', 'B OK    A Voltar    + Opções    − Perfil    X Comunidade'),
    'Aceptar / Atrás    Start Opciones    Select Perfil': ('Accept / Back    Start Options    Select Profile', 'Aceitar / Voltar    Start Opções    Select Perfil'),
    'Enter OK    Esc Atrás    F1 Opciones    F2 Perfil    F3 Comunidad': ('Enter OK    Esc Back    F1 Options    F2 Profile    F3 Community', 'Enter OK    Esc Voltar    F1 Opções    F2 Perfil    F3 Comunidade'),
    'Categoría': ('Category', 'Categoria'),
    'Buscar rival UN6': ('Find a UN6 opponent', 'Buscar adversário UN6'),
    'Abandonar': ('Leave', 'Abandonar'),
    'Abandonar serie': ('Leave series', 'Abandonar série'),
    'Abre Camino Ninja para aceptar o rechazar.': ('Open Ninja Path to accept or decline.', 'Abra o Caminho Ninja para aceitar ou recusar.'),
    'Aceptaste': ('Accepted', 'Você aceitou'),
    'Buscar': ('Search', 'Buscar'),
    'Camino Ninja · UN6': ('Ninja Path · UN6', 'Caminho Ninja · UN6'),
    'Cancelar búsqueda': ('Cancel search', 'Cancelar busca'),
    'Cerrando la serie…': ('Closing the series…', 'Encerrando a série…'),
    'Comprobando ARMSX2…': ('Checking ARMSX2…', 'Verificando o ARMSX2…'),
    'Comprobando el estado original de UN6…': ('Checking the original UN6 save state…', 'Verificando o estado original de UN6…'),
    'Comprueba el puerto PINE y los archivos de UN6.': ('Check the PINE port and UN6 files.', 'Confira a porta PINE e os arquivos de UN6.'),
    'Consultando temporada…': ('Checking the season…', 'Consultando a temporada…'),
    'Continuar': ('Continue', 'Continuar'),
    'Hay otra operación en curso.': ('Another operation is in progress.', 'Há outra operação em andamento.'),
    'La oferta dejó de estar disponible.': ('The offer is no longer available.', 'A oferta não está mais disponível.'),
    'La oferta venció. Consultando la cola…': ('Offer expired. Checking the queue…', 'A oferta expirou. Consultando a fila…'),
    'No se pudieron preparar los archivos de UN6.': ('Could not prepare the UN6 files.', 'Não foi possível preparar os arquivos de UN6.'),
    'No se pudo iniciar el servicio competitivo.': ('Could not start the ranked service.', 'Não foi possível iniciar o serviço competitivo.'),
    'No se recibió una serie activa de Tourney.': ('Tourney did not return an active series.', 'O Tourney não retornou uma série ativa.'),
    'Preparación cancelada.': ('Setup canceled.', 'Preparação cancelada.'),
    'Preparando la serie FT3…': ('Preparing the FT3 series…', 'Preparando a série FT3…'),
    'Rechazando oferta…': ('Declining offer…', 'Recusando a oferta…'),
    'Rechazaste': ('Declined', 'Você recusou'),
    'Reintentar': ('Retry', 'Tentar novamente'),
    'Se perdió el servicio competitivo. Serie sin confirmar.': ('Lost connection to the ranked service. Series unconfirmed.', 'Conexão com o serviço competitivo perdida. Série sem confirmação.'),
    'Sin temporada activa': ('No active season', 'Nenhuma temporada ativa'),
    'UN6 · Resultado confirmado': ('UN6 · Result confirmed', 'UN6 · Resultado confirmado'),
    'UN6 · Serie FT3': ('UN6 · FT3 series', 'UN6 · Série FT3'),
    'UN6 · Serie sin confirmar': ('UN6 · Unconfirmed series', 'UN6 · Série sem confirmação'),
    '¿Quieres abandonar la serie FT3?': ('Leave the FT3 series?', 'Abandonar a série FT3?'),
    'Detén la partida antes de buscar rival.': ('Stop the match before searching.', 'Encerre a partida antes de buscar um adversário.'),
    'Juegos para inicio automático': ('Games for automatic launch', 'Jogos para início automático'),
    'Elegir ISO o CHD': ('Choose ISO or CHD', 'Escolher ISO ou CHD'),
    'El selector de juegos se abre en Android.': ('The game picker opens on Android.', 'O seletor de jogos abre no Android.'),
    'Termina la preparación o la partida antes de cambiar el juego.': ('Finish setup or the match before changing games.', 'Termine a preparação ou a partida antes de mudar de jogo.'),
    'Cambiar archivo': ('Change file', 'Trocar arquivo'),
    'Olvidar selección': ('Forget selection', 'Esquecer seleção'),
    'Selección cancelada.': ('Selection canceled.', 'Seleção cancelada.'),
    'Elige una ISO o CHD con acceso de lectura persistente.': ('Choose an ISO or CHD that allows persistent read access.', 'Escolha uma ISO ou CHD que permita acesso permanente de leitura.'),
    'Elegir otro archivo': ('Choose another file', 'Escolher outro arquivo'),
    'No se pudo guardar la selección.': ('Could not save your selection.', 'Não foi possível salvar a seleção.'),
    'Juego guardado para el inicio automático.': ('Game saved for automatic launch.', 'Jogo salvo para início automático.'),
    'No se pudo abrir el selector de archivos de Android.': ('Could not open the Android file picker.', 'Não foi possível abrir o seletor de arquivos do Android.'),
    'La selección o la sesión cambió. Vuelve a iniciar la partida.': ('Selection or session changed. Start the match again.', 'A seleção ou a sessão mudou. Inicie a partida novamente.'),
    'Ya hay una operación en curso.': ('An operation is already in progress.', 'Já há uma operação em andamento.'),
    'El control flotante necesita permiso para mostrarse sobre ARMSX2.': ('The floating control needs permission to appear over ARMSX2.', 'O controle flutuante precisa de permissão para aparecer sobre o ARMSX2.'),
    'Dar permiso': ('Grant permission', 'Dar permissão'),
    'Jugar sin control flotante': ('Play without overlay', 'Jogar sem controle flutuante'),
    'PINE no responde. Comprueba el puerto y activa PINE.': ('PINE is not responding. Check the port and enable PINE.', 'O PINE não responde. Confira a porta e ative o PINE.'),
    'El juego abierto no coincide.': ('The wrong game is open.', 'O jogo aberto não corresponde.'),
    'No hay un juego abierto.': ('No game is open.', 'Nenhum jogo está aberto.'),
    'Abre el juego correcto y vuelve a comprobar.': ('Open the correct game and check again.', 'Abra o jogo correto e verifique novamente.'),
    'Selecciona una ISO o CHD para este juego o abre ARMSX2 y reanuda manualmente.': ('Choose an ISO or CHD for this game or open ARMSX2 and resume manually.', 'Escolha uma ISO ou CHD para este jogo ou abra o ARMSX2 e retome manualmente.'),
    'Abrir y reanudar': ('Open and resume', 'Abrir e retomar'),
    'Hay otro juego abierto. Guarda tu progreso antes de cambiar.': ('Another game is open. Save your progress before switching.', 'Outro jogo está aberto. Salve o progresso antes de trocar.'),
    'Abrir {game}': ('Open {game}', 'Abrir {game}'),
    'Comprobando PINE y el juego seleccionado…': ('Checking PINE and the selected game…', 'Verificando o PINE e o jogo selecionado…'),
    'No se pudo abrir ARMSX2. Comprueba su instalación o abre el juego manualmente.': ('Could not open ARMSX2. Check the installation or open the game manually.', 'Não foi possível abrir o ARMSX2. Confira a instalação ou abra o jogo manualmente.'),
    'UN6 FT3 · Preparando la serie…': ('UN6 FT3 · Preparing series…', 'UN6 FT3 · Preparando a série…'),
    'UN6: serie cancelada': ('UN6: series canceled', 'UN6: série cancelada'),
    'UN6: conexión perdida durante FT3': ('UN6: connection lost during FT3', 'UN6: conexão perdida durante FT3'),
    'UN6: la sesión cambió antes de iniciar la serie.': ('UN6: the session changed before the series started.', 'UN6: a sessão mudou antes do início da série.'),
    'Estados de Netplay   ·   Instalación manual en ARMSX2': ('Netplay save states   ·   Manual installation in ARMSX2', 'Estados de Netplay   ·   Instalação manual no ARMSX2'),
    'Cómo instalar los estados': ('How to install save states', 'Como instalar os estados'),
    'Escribir': ('Type', 'Escrever'),
    'Limpiar': ('Clear', 'Limpar'),
    'No se pudo cargar la tienda.': ('Could not load the store.', 'Não foi possível carregar a loja.'),
    'Descarga verificada': ('Download verified', 'Download verificado'),
    'Ver reto': ('View challenge', 'Ver desafio'),
    'Esperando respuesta al reto.': ('Waiting for a response.', 'Aguardando resposta ao desafio.'),
    'Cancelar reto': ('Cancel challenge', 'Cancelar desafio'),
    'Aceptar': ('Accept', 'Aceitar'),
    'Rechazar': ('Decline', 'Recusar'),
    'Retar · UN5': ('Challenge · UN5', 'Desafiar · UN5'),
    'Retar · UN6': ('Challenge · UN6', 'Desafiar · UN6'),
    'Arrastra la capa o ajusta cada barra con izquierda y derecha.': (
        'Drag the layer or press left and right on each slider.',
        'Arraste a camada ou use esquerda e direita em cada controle.'),
    'Ver encuadre': ('View framing', 'Ver enquadramento'),
    'Perfil público': ('Public profile', 'Perfil público'),
    'Estadísticas privadas': ('Private statistics', 'Estatísticas privadas'),
    'Estadísticas no disponibles.': ('Statistics unavailable.', 'Estatísticas indisponíveis.'),
    'Favoritos': ('Favorites', 'Favoritos'),
    'Restablecer encuadre': ('Reset framing', 'Redefinir enquadramento'),
    'Guardar': ('Save', 'Salvar'),
    'Tamaño': ('Size', 'Tamanho'),
    'Base': ('Bottom', 'Base'),
    'No se confirmó el cambio de perfil.': ('Profile change not confirmed.', 'Alteração de perfil não confirmada.'),
    'Versión {version} verificada. ¿Instalar ahora?': (
        'Version {version} verified. Install now?', 'Versão {version} verificada. Instalar agora?'),
    'La instalación se ofrecerá cuando Netplay esté libre.': (
        'Installation will be offered when Netplay is idle.', 'A instalação será oferecida quando o Netplay estiver livre.'),
    'Pulsa Actualizar para cargar tu perfil.': ('Press Refresh to load your profile.', 'Pressione Atualizar para carregar seu perfil.'),
    'Historial de peleas · {page} / {pages}': ('Fight history · {page} / {pages}', 'Histórico de lutas · {page} / {pages}'),
    'Historial · {page} / {pages}': ('History · {page} / {pages}', 'Histórico · {page} / {pages}'),
    'Partidas': ('Matches', 'Partidas'),
    'Victorias': ('Wins', 'Vitórias'),
    'Derrotas': ('Losses', 'Derrotas'),
    'Porcentaje': ('Win rate', 'Taxa de vitória'),
    'Favoritos · Partidas / Victorias': ('Favorites · Matches / Wins', 'Favoritos · Partidas / Vitórias'),
    '{uses} partidas · {wins} victorias': ('{uses} matches · {wins} wins', '{uses} partidas · {wins} vitórias'),
    'Sin personajes registrados.': ('No characters recorded.', 'Nenhum personagem registrado.'),
    'No se pudo cargar todo el perfil. Pulsa Actualizar.': (
        'Some profile data is missing. Press Refresh.', 'Faltam dados do perfil. Pressione Atualizar.'),
    '{player} · mantener: parar': ('{player} · hold to stop', '{player} · segure para parar'),
    'Deteniendo {player}…': ('Stopping {player}…', 'Parando {player}…'),
    'Descarga el original de tu juego e instálalo manualmente en el slot 1 de ARMSX2. Al iniciar la partida, el launcher carga ese slot.': (
        'Download the original save state for your game and manually install it in ARMSX2 slot 1. The launcher loads that slot when the match starts.',
        'Baixe o estado original do jogo e instale-o manualmente no slot 1 do ARMSX2. O launcher carrega esse slot ao iniciar a partida.'),
    'Cargando {game} desde el slot {slot} de ARMSX2…': (
        'Loading {game} from ARMSX2 slot {slot}…', 'Carregando {game} do slot {slot} do ARMSX2…'),
    'Catálogo de juegos': ('Game catalog', 'Catálogo de jogos'),
    'Descargar juego UN5': ('Download game UN5', 'Baixar jogo UN5'),
    'Descargar juego UN6': ('Download game UN6', 'Baixar jogo UN6'),
    'Descargar BIOS UN5': ('Download BIOS UN5', 'Baixar BIOS UN5'),
    'Descargar BIOS UN6': ('Download BIOS UN6', 'Baixar BIOS UN6'),
    'Descargar estado UN5': ('Download UN5 save state', 'Baixar estado de UN5'),
    'Descargar estado UN6': ('Download UN6 save state', 'Baixar estado de UN6'),
    'Inicio': ('Home', 'Início'),
    'Perfil': ('Profile', 'Perfil'),
    'Comunidad': ('Community', 'Comunidade'),
    'Camino Ninja': ('Ninja Path', 'Caminho Ninja'),
    'Combate libre': ('Free battle', 'Combate livre'),
    'Misiones': ('Missions', 'Missões'),
    'Colección': ('Collection', 'Coleção'),
    'Inventario': ('Inventory', 'Inventário'),
    'Juegos': ('Games', 'Jogos'),
    'Estilo del menú': ('Menu style', 'Estilo do menu'),
    'Aldea y país': ('Village and country', 'Vila e país'),
    'Perfil privado': ('Private profile', 'Perfil privado'),
    'Privacidad y encuadre': ('Privacy and framing', 'Privacidade e enquadramento'),
    'Personalizar perfil': ('Customize profile', 'Personalizar perfil'),
    'Clasificación mundial': ('World ranking', 'Classificação mundial'),
    'Abrir ARMSX2 automáticamente': ('Open ARMSX2 automatically', 'Abrir ARMSX2 automaticamente'),
    'Salir': ('Exit', 'Sair'),
    'Atrás': ('Back', 'Voltar'),
    'Crear sala P2P': ('Create P2P room', 'Criar sala P2P'),
    'Gestión de NAT': ('NAT settings', 'Gestão de NAT'),
    'Comprobar NAT': ('Check NAT', 'Testar NAT'),
    'Prueba UDP antes de jugar. Ambos deben elegir P2P.': ('Test UDP before playing. Both players must select P2P.', 'Teste o UDP antes de jogar. Ambos devem escolher P2P.'),
    'Comprobando UDP…': ('Checking UDP…', 'Testando UDP…'),
    'No se pudo comprobar la red.': ('Network check failed.', 'Falha ao testar a rede.'),
    'Diagnóstico terminado.': ('Check complete.', 'Teste concluído.'),
    'Conexión P2P directa': ('Direct P2P connection', 'Conexão P2P direta'),
    'Observar sala seleccionada': ('Watch selected room', 'Assistir à sala selecionada'),
    'Permitir espectadores': ('Allow spectators', 'Permitir espectadores'),
    'Observar partida': ('Watch match', 'Assistir à partida'),
    'Copiar código de espectador': ('Copy spectator code', 'Copiar código de espectador'),
    'Código copiado. Compártelo junto con tu IPv4 de LAN o ZeroTier.': ('Code copied. Share it along with your LAN or ZeroTier IPv4 address.', 'Código copiado. Compartilhe com seu IPv4 da LAN ou do ZeroTier.'),
    'IPv4 del anfitrión': ('Host IPv4 address', 'IPv4 do anfitrião'),
    'Código de espectador': ('Spectator code', 'Código de espectador'),
    'Detén la sesión activa antes de observar una partida.': ('Stop the active session before watching a match.', 'Encerre a sessão ativa antes de assistir a uma partida.'),
    'Conectando como espectador…': ('Connecting as a spectator…', 'Conectando como espectador…'),
    'Solicitar reinicio': ('Request restart', 'Solicitar reinício'),
    'Aceptar reinicio': ('Accept restart', 'Aceitar reinício'),
    'Rechazar reinicio': ('Decline restart', 'Recusar reinício'),
    'Tu rival quiere reiniciar la partida.': ('Your opponent wants to restart the match.', 'Seu adversário quer reiniciar a partida.'),
    'Esperando confirmación del rival.': ('Waiting for your opponent to confirm.', 'Aguardando a confirmação do adversário.'),
    'Reinicio aceptado. Esperando al rival.': ('Restart accepted. Waiting for your opponent.', 'Reinício aceito. Aguardando o adversário.'),
    'Recargando el estado inicial…': ('Reloading the initial save state…', 'Recarregando o estado inicial…'),
    'El rival rechazó el reinicio.': ('Your opponent declined the restart.', 'O adversário recusou o reinício.'),
    'La solicitud de reinicio venció.': ('The restart request expired.', 'A solicitação de reinício expirou.'),
    'Partida reiniciada.': ('Match restarted.', 'Partida reiniciada.'),
    'Partida activa.': ('Match in progress.', 'Partida em andamento.'),
    'Netplay todavía está iniciando la partida.': ('Netplay is still starting the match.', 'O Netplay ainda está iniciando a partida.'),
    'Sesión finalizada.': ('Session ended.', 'Sessão encerrada.'),
    'Cerrando el servicio de Netplay para actualizar…': (
        'Closing the Netplay service to update…', 'Encerrando o serviço do Netplay para atualizar…'),
    'El servicio de Netplay aún no se cerró. Intenta actualizar de nuevo.': (
        'The Netplay service has not stopped. Try updating again.', 'O serviço do Netplay ainda não encerrou. Tente atualizar novamente.'),
    'Buscar por nombre': ('Search by name', 'Buscar por nome'),
    'No se encontraron artículos con ese nombre.': ('No items match that name.', 'Nenhum artigo corresponde a esse nome.'),
    'Vista previa': ('Preview', 'Prévia'),
    'Vista previa no disponible': ('Preview unavailable', 'Prévia indisponível'),
    'Ver artículo': ('View item', 'Ver artigo'),
    'Abrir tienda de fondos y personajes': ('Open backgrounds and characters store', 'Abrir loja de fundos e personagens'),
    'Inicia sesión con Discord para abrir la tienda.': ('Sign in with Discord to open the store.', 'Entre com Discord para abrir a loja.'),
    'Volver a Ajustes': ('Back to Settings', 'Voltar às Configurações'),
    'Fondos': ('Backgrounds', 'Fundos'),
    'Personajes': ('Characters', 'Personagens'),
    'Saldo: {points} puntos': ('Balance: {points} points', 'Saldo: {points} pontos'),
    '{points} puntos': ('{points} points', '{points} pontos'),
    'Actualizar tienda': ('Refresh store', 'Atualizar loja'),
    'No hay artículos disponibles.': ('No items available.', 'Nenhum artigo disponível.'),
    'En tu colección': ('In your collection', 'Na sua coleção'),
    'Gratis': ('Free', 'Grátis'),
    'Usar': ('Use', 'Usar'),
    'Puntos insuficientes.': ('Not enough points.', 'Pontos insuficientes.'),
    'Precio: {points} puntos': ('Price: {points} points', 'Preço: {points} pontos'),
    'Confirmar compra': ('Confirm purchase', 'Confirmar compra'),
    'Añadir a mi colección': ('Add to my collection', 'Adicionar à minha coleção'),
    'El precio cambió. Actualiza la tienda antes de comprar.': (
        'The price changed. Refresh the store before buying.', 'O preço mudou. Atualize a loja antes de comprar.'),
    'Artículo añadido a tu colección.': ('Item added to your collection.', 'Item adicionado à sua coleção.'),
    'Para ZeroTier, instala el estado original de UN6 en el slot 1 de ARMSX2.': (
        'For ZeroTier, install the original UN6 save state in ARMSX2 slot 1.',
        'Para o ZeroTier, instale o estado original de UN6 no slot 1 do ARMSX2.'),
    'UN6 requiere el estado original.': (
        'UN6 requires the original save state.', 'UN6 exige o estado original.'),
    'Instálalo en el slot {slot} de ARMSX2.': ('Install it in ARMSX2 slot {slot}.', 'Instale no slot {slot} do ARMSX2.'),
    'La descarga no modifica el emulador.': ('Downloading leaves the emulator files untouched.', 'O download não modifica o emulador.'),
    'Falta el estado compartido preparado en el slot {slot} de ARMSX2.': (
        'The prepared save state is missing from ARMSX2 slot {slot}.',
        'O estado compartilhado está faltando no slot {slot} do ARMSX2.'),
    'El estado de UN6 en el slot {slot} de ARMSX2 no coincide con el de esta partida.': (
        'The UN6 save state in ARMSX2 slot {slot} differs from this match.',
        'O estado de UN6 no slot {slot} do ARMSX2 difere desta partida.'),
    'Descargar estado del anfitrión': ('Download host save state', 'Baixar estado do anfitrião'),
    'Descargar estado de esta sala': ('Download room save state', 'Baixar estado desta sala'),
    'El anfitrión todavía no anuncia el estado de la partida.': (
        'The host is not advertising the match save state yet.', 'O anfitrião ainda não está anunciando o estado da partida.'),
    'El estado anunciado por el anfitrión no está disponible para este juego.': (
        'The save state advertised by the host is unavailable for this game.',
        'O estado anunciado pelo anfitrião não está disponível para este jogo.'),
    'Personaje sin registrar': ('Character not recorded', 'Personagem não registrado'),
    'Tienda': ('Store', 'Loja'),
    'Actualizar colección de la tienda': ('Refresh store collection', 'Atualizar coleção da loja'),
    'Inicia sesión con Discord para ver tu colección.': (
        'Sign in with Discord to see your collection.', 'Entre com Discord para ver sua coleção.'),
    'Actualiza para ver tus fondos y personajes.': (
        'Refresh to see your backgrounds and characters.', 'Atualize para ver seus fundos e personagens.'),
    'Colección actualizada.': ('Collection updated.', 'Coleção atualizada.'),
    'Tu colección aún no tiene fondos ni personajes.': (
        'You have no backgrounds or characters in your collection yet.', 'Sua coleção ainda não tem fundos nem personagens.'),
    'Apariencia aplicada.': ('Appearance applied.', 'Aparência aplicada.'),
    'La tienda devolvió una imagen inválida.': ('The store returned an invalid image.', 'A loja retornou uma imagem inválida.'),
    'Ayuda': ('Help', 'Ajuda'),
    'Abrir cuenta Discord en Ajustes': ('Open Discord account in Settings', 'Abrir conta Discord nas Configurações'),
    'El inicio de sesión abre el navegador. Vuelve a Netplay cuando termines.': (
        'Sign-in opens your browser. Return to Netplay when you finish.',
        'O login abre o navegador. Volte ao Netplay quando terminar.'),
    'Casual': ('Casual', 'Casual'),
    'Oficial': ('Official', 'Oficial'),
    'Torneos actualizados.': ('Tournaments updated.', 'Torneios atualizados.'),
    'El estado configurado no es compatible.': ('The configured save state is unsupported.', 'O estado configurado não é compatível.'),
    'Partida': ('Play', 'Partida'),
    'Partida en línea': ('Online match', 'Partida online'),
    'Ajustes': ('Settings', 'Configurações'),
    'Fondo': ('Background', 'Fundo'),
    'Personaje': ('Character', 'Personagem'),
    'Historial': ('History', 'Histórico'),
    'Historial de peleas': ('Fight history', 'Histórico de lutas'),
    'Actualizar historial': ('Refresh history', 'Atualizar histórico'),
    'Actualiza para ver tus peleas.': ('Refresh to see your fights.', 'Atualize para ver suas lutas.'),
    'Inicia sesión con Discord en Ajustes para ver tus peleas.': (
        'Sign in with Discord in Settings to see your fights.', 'Entre com Discord nas Configurações para ver suas lutas.'),
    'Todavía no hay peleas registradas.': ('No fights recorded yet.', 'Nenhuma luta registrada ainda.'),
    'Historial actualizado.': ('History updated.', 'Histórico atualizado.'),
    'Anterior': ('Previous', 'Anterior'),
    'Siguiente': ('Next', 'Próxima'),
    'Rival: {name}': ('Opponent: {name}', 'Rival: {name}'),
    'Partida casual': ('Casual match', 'Partida casual'),
    'P1 {p1} · P2 {p2} · Empates {draws}': ('P1 {p1} · P2 {p2} · Draws {draws}', 'P1 {p1} · P2 {p2} · Empates {draws}'),
    'Buscar salas ZeroTier': ('Find ZeroTier rooms', 'Buscar salas ZeroTier'),
    'Conectar por IP': ('Connect by IP', 'Conectar por IP'),
    'IPv4 del anfitrión': ('Host IPv4', 'IPv4 do anfitrião'),
    'Último número de la IP del anfitrión · {prefix}': ('Last number of the host IP · {prefix}', 'Último número do IP do anfitrião · {prefix}'),
    'Configura tu IPv4 de ZeroTier en Ajustes para buscar salas.': (
        'Set your ZeroTier IPv4 in Settings to find rooms.', 'Configure seu IPv4 do ZeroTier nas Configurações para buscar salas.'),
    'No se encontraron salas en tu red ZeroTier.': ('No rooms found on your ZeroTier network.', 'Nenhuma sala encontrada na sua rede ZeroTier.'),
    'Conecta y autoriza la red desde ZeroTier.\nPuedes crear una sala desde Partida → Host P1.': (
        'Connect and authorize the network in ZeroTier.\nCreate a room from Play → Host P1.',
        'Conecte e autorize a rede no ZeroTier.\nCrie uma sala em Partida → Host P1.'),
    'Torneos': ('Tournaments', 'Torneios'),
    'Actualizar torneos': ('Refresh tournaments', 'Atualizar torneios'),
    'No hay torneos disponibles.': ('No tournaments available.', 'Nenhum torneio disponível.'),
    'Inscribirme en el torneo': ('Register for tournament', 'Inscrever-se no torneio'),
    'Juego del cruce': ('Match game', 'Jogo da partida'),
    'Conectar a mi cruce': ('Connect to my match', 'Conectar à minha partida'),
    'Abrir cuadro público': ('Open public bracket', 'Abrir chave pública'),
    'Cuadro del torneo': ('Tournament bracket', 'Chave do torneio'),
    'El cuadro todavía no está disponible.': ('The bracket is not available yet.', 'A chave ainda não está disponível.'),
    'Inicia sesión con Discord para conectar al cruce.': ('Sign in with Discord to connect to your match.', 'Entre com Discord para conectar à partida.'),
    'Todavía no tienes un cruce listo en este torneo.': ('No match is ready for you in this tournament yet.', 'Ainda não há uma partida pronta para você neste torneio.'),
    'El cruce necesita una dirección local de ZeroTier.': ('The match requires a local ZeroTier address.', 'A partida precisa de um endereço local do ZeroTier.'),
    'Inscripciones': ('Registration', 'Inscrições'),
    'En curso': ('In progress', 'Em andamento'),
    'Finalizado': ('Finished', 'Finalizado'),
    'Pendiente': ('Pending', 'Pendente'),
    'Listo': ('Ready', 'Pronto'),
    'Pase libre': ('Bye', 'Avanço automático'),
    'Cancelado': ('Cancelled', 'Cancelado'),
    'Ganadores': ('Winners', 'Chave superior'),
    'Perdedores': ('Losers', 'Chave inferior'),
    'Gran final': ('Grand final', 'Grande final'),
    'Final decisiva': ('Grand final reset', 'Grande final decisiva'),
    'Desempate': ('Tiebreak', 'Desempate'),
    'Todos contra todos': ('Round robin', 'Todos contra todos'),
    '{stage} · Ronda {number}': ('{stage} · Round {number}', '{stage} · Rodada {number}'),
    'Ganador #{number}': ('Winner of #{number}', 'Vencedor de #{number}'),
    'Perdedor #{number}': ('Loser of #{number}', 'Perdedor de #{number}'),
    'Pulsa Actualizar eventos para buscar eventos KOTH.': ('Tap Refresh events to find KOTH events.', 'Toque em Atualizar eventos para buscar eventos KOTH.'),
    'Para ZeroTier, instala el estado actualizado en el slot 1 de ARMSX2.': ('For ZeroTier, install the updated state in ARMSX2 slot 1.', 'Para o ZeroTier, instale o estado atualizado no slot 1 do ARMSX2.'),
    'Inscripción a torneos': ('Tournament registration', 'Inscrições em torneios'),
    'No hay torneos con inscripción abierta.': ('No tournaments open for registration.', 'Nenhum torneio com inscrições abertas.'),
    'Inscribirme en {event}': ('Register for {event}', 'Inscrever-se em {event}'),
    'Inicia sesión con Discord para inscribirte.': ('Sign in with Discord to register.', 'Entre com Discord para se inscrever.'),
    'Inscripción confirmada en {name} (#{id}).': ('Registered for {name} (#{id}).', 'Inscrição confirmada em {name} (#{id}).'),
    'Cancelar': ('Cancel', 'Cancelar'),
    'Crear evento casual': ('Create casual event', 'Criar evento casual'),
    'Iniciar evento casual': ('Start casual event', 'Iniciar evento casual'),
    'Nombre del evento': ('Event name', 'Nome do evento'),
    'Puntos para ganar (1–1000)': ('Points to win (1–1000)', 'Pontos para vencer (1–1000)'),
    'Cupo de jugadores (2–100)': ('Player limit (2–100)', 'Limite de jogadores (2–100)'),
    'Revisa el nombre, la meta y el cupo.': ('Check the name, target and player limit.', 'Confira o nome, a meta e o limite de jogadores.'),
    'Evento creado: {event}.': ('Event created: {event}.', 'Evento criado: {event}.'),
    'Evento iniciado: {event}.': ('Event started: {event}.', 'Evento iniciado: {event}.'),

    'Idioma': (
        'Language',
        'Idioma',
    ),
    'Base Android · PINE / ZeroTier / KOTH': (
        'Android · PINE / ZeroTier / KOTH',
        'Android · PINE / ZeroTier / KOTH',
    ),
    'Conexión': (
        'Connection',
        'Conexão',
    ),
    'Versión {version}': (
        'Version {version}',
        'Versão {version}',
    ),
    'Actualizaciones de GitHub': (
        'GitHub updates',
        'Atualizações do GitHub',
    ),
    'Buscar actualizaciones': (
        'Check for updates',
        'Buscar atualizações',
    ),
    'Descargar actualización': (
        'Download update',
        'Baixar atualização',
    ),
    'Instalar actualización': (
        'Install update',
        'Instalar atualização',
    ),
    'Puerto PINE': (
        'PINE port',
        'Porta PINE',
    ),
    'Probar PINE (solo lectura)': (
        'Test PINE (read-only)',
        'Testar PINE (somente leitura)',
    ),
    'Estado compartido para ARMSX2': (
        'Shared save state for ARMSX2',
        'Estado salvo compartilhado para ARMSX2',
    ),
    'Red del combate': ('Match network', 'Rede da partida'),
    'Descargar estado en Descargas': (
        'Save state to Downloads',
        'Salvar estado em Downloads',
    ),
    'Se guarda en Descargas/NarutoNetplay. Debes pasarlo a ARMSX2 por tu cuenta.': (
        'Saved to Downloads/NarutoNetplay. Transfer it to ARMSX2 manually.',
        'Salvo em Downloads/NarutoNetplay. Transfira o arquivo manualmente para o ARMSX2.',
    ),
    'Tu IPv4 de ZeroTier': (
        'Your ZeroTier IPv4',
        'Seu IPv4 do ZeroTier',
    ),
    'Guardar configuración': (
        'Save settings',
        'Salvar configurações',
    ),
    'Conecta y autoriza la red desde ZeroTier.\nEl host experimental se inicia en la pestaña Host P1.': (
        'Join and authorize the network in ZeroTier.\nStart the experimental host from the Host P1 tab.',
        'Conecte-se à rede e autorize-a no ZeroTier.\nInicie o host experimental na aba Host P1.',
    ),
    'Control flotante movible': (
        'Movable floating control',
        'Controle flutuante móvel',
    ),
    'Crear partida como jugador 1': (
        'Host a match as player 1',
        'Criar partida como jogador 1',
    ),
    'Detener partida': (
        'Stop match',
        'Encerrar partida',
    ),
    'Volver a ARMSX2': (
        'Return to ARMSX2',
        'Voltar ao ARMSX2',
    ),
    'Host detenido.': (
        'Host stopped.',
        'Host encerrado.',
    ),
    'El slot 1 de ARMSX2 debe contener el estado compartido preparado.\nLa app descarga una copia privada, pero no puede instalarla en ARMSX2 automáticamente.\nServidor UN5: la sala aparece en PC. Directo/ZeroTier: P2 conecta a tu IP, UDP 47400.': (
        'ARMSX2 slot 1 must contain the prepared shared save state.\nThe app downloads a private copy. Install it in ARMSX2 manually.\nUN5 server: the room appears on PC. Direct/ZeroTier: P2 connects to your IP on UDP 47400.',
        'O slot 1 do ARMSX2 deve conter o estado salvo compartilhado.\nO app baixa uma cópia privada. Instale-a manualmente no ARMSX2.\nServidor UN5: a sala aparece no PC. Direto/ZeroTier: P2 conecta ao seu IP pela porta UDP 47400.',
    ),
    'Cliente P2': (
        'Client P2',
        'Cliente P2',
    ),
    'Servidor UN5': (
        'UN5 server',
        'Servidor UN5',
    ),
    'Directo / ZeroTier': (
        'Direct / ZeroTier',
        'Direto / ZeroTier',
    ),
    'IPv4 del host P1 · puerto 47400': (
        'P1 host IPv4 · port 47400',
        'IPv4 do host P1 · porta 47400',
    ),
    'IP del host': (
        'Host IP',
        'IP do host',
    ),
    'Actualizar salas UN5': (
        'Refresh UN5 rooms',
        'Atualizar salas UN5',
    ),
    'Pulsa Actualizar salas para buscar jugadores.': (
        'Tap Refresh UN5 rooms to find players.',
        'Toque em Atualizar salas UN5 para encontrar jogadores.',
    ),
    'Conectar como jugador 2': (
        'Connect as player 2',
        'Conectar como jogador 2',
    ),
    'Desconectar': (
        'Disconnect',
        'Desconectar',
    ),
    'Sin conexión.': (
        'Disconnected.',
        'Desconectado.',
    ),
    'Usa tus controles locales del mando 1: netplay los asigna al jugador 2. Ambos puertos virtuales se preparan como DualShock 2.': (
        'Use your local controller 1. Netplay assigns it to player 2. Both virtual ports use DualShock 2.',
        'Use o controle local 1. O netplay o atribui ao jogador 2. As duas portas virtuais usam DualShock 2.',
    ),
    'Servidor KOTH (HTTPS)': (
        'KOTH server (HTTPS)',
        'Servidor KOTH (HTTPS)',
    ),
    'Actualizar eventos': (
        'Refresh events',
        'Atualizar eventos',
    ),
    'Pulsa Actualizar eventos para buscar torneos.': (
        'Tap Refresh events to find tournaments.',
        'Toque em Atualizar eventos para encontrar torneios.',
    ),
    'Inscribirme y conectar': (
        'Sign up and connect',
        'Inscrever-se e conectar',
    ),
    'Desconectar de KOTH': (
        'Disconnect from KOTH',
        'Desconectar do KOTH',
    ),
    'KOTH desconectado.': (
        'KOTH disconnected.',
        'KOTH desconectado.',
    ),
    'Sin sesión verificada': (
        'No verified session',
        'Sem sessão verificada',
    ),
    'Iniciar sesión con Discord': (
        'Sign in with Discord',
        'Entrar com Discord',
    ),
    'Cancelar login': (
        'Cancel sign-in',
        'Cancelar login',
    ),
    'Cerrar sesión': (
        'Sign out',
        'Sair',
    ),
    'El login abre el navegador y usa el servidor existente.\nLa sesión se guarda en los datos privados de esta app.\nNunca se incluye el secreto de Discord en el APK.': (
        'Sign-in opens your browser and uses the existing server.\nThe session is stored in this app’s private data.\nThe APK never contains the Discord secret.',
        'O login abre o navegador e usa o servidor existente.\nA sessão fica nos dados privados do app.\nO APK nunca contém o segredo do Discord.',
    ),
    'Listo. Activa PINE en ARMSX2 antes de probar.': (
        'Ready. Enable PINE in ARMSX2 before testing.',
        'Pronto. Ative o PINE no ARMSX2 antes de testar.',
    ),
    'Discord debe abrirse mediante HTTPS.': (
        'Discord must open over HTTPS.',
        'O Discord deve abrir via HTTPS.',
    ),
    'Espera a que termine la consulta actual.': (
        'Wait for the current request to finish.',
        'Aguarde a conclusão da solicitação atual.',
    ),
    'Consultando…': (
        'Working…',
        'Processando…',
    ),
    'Puerto PINE inválido.': (
        'Invalid PINE port.',
        'Porta PINE inválida.',
    ),
    'Configuración guardada. La conectividad ZeroTier aún debe probarse en una partida.': (
        'Settings saved. Test your ZeroTier connection in a match.',
        'Configurações salvas. Teste a conexão ZeroTier em uma partida.',
    ),
    'Buscando actualizaciones…': (
        'Checking for updates…',
        'Buscando atualizações…',
    ),
    'No se pudo comprobar: {error}': (
        'Update check failed: {error}',
        'Falha ao buscar atualizações: {error}',
    ),
    'Consulta de actualizaciones completada.': (
        'Update check complete.',
        'Busca por atualizações concluída.',
    ),
    'Disponible: {version}': (
        'Available: {version}',
        'Disponível: {version}',
    ),
    'No hay una actualización posterior a {version}': (
        'No update newer than {version}',
        'Nenhuma atualização posterior à versão {version}',
    ),
    'Nueva versión {version}. ¿Descargar APK?': (
        'New version {version}. Download the APK?',
        'Nova versão {version}. Baixar o APK?',
    ),
    'Actualización disponible': (
        'Update available',
        'Atualização disponível',
    ),
    'Descargar': (
        'Download',
        'Baixar',
    ),
    'Más tarde': (
        'Later',
        'Mais tarde',
    ),
    'Detén la partida antes de descargar o instalar una actualización.': (
        'Stop the match before downloading or installing an update.',
        'Encerre a partida antes de baixar ou instalar uma atualização.',
    ),
    'Descargando {version} y verificando SHA256…': (
        'Downloading {version} and verifying SHA256…',
        'Baixando {version} e verificando o SHA256…',
    ),
    'No se pudo descargar: {error}': (
        'Download failed: {error}',
        'Falha no download: {error}',
    ),
    'APK {version} verificado. Pulsa Instalar actualización.': (
        'APK {version} verified. Tap Install update.',
        'APK {version} verificado. Toque em Instalar atualização.',
    ),
    'Guardar en Descargas está disponible en Android 10 o posterior.': (
        'Saving to Downloads is available on Android 10 or later.',
        'Salvar em Downloads está disponível no Android 10 ou posterior.',
    ),
    'Descargando y verificando estado {game}…': (
        'Downloading and verifying the {game} save state…',
        'Baixando e verificando o estado salvo de {game}…',
    ),
    'Inicia sesión con Discord para inscribirte y conectar.': (
        'Sign in with Discord to sign up and connect.',
        'Entre com Discord para se inscrever e conectar.',
    ),
    'Actualiza los eventos del servidor KOTH.': (
        'Refresh the events from the KOTH server.',
        'Atualize os eventos do servidor KOTH.',
    ),
    'Selecciona un evento disponible.': (
        'Select an available event.',
        'Selecione um evento disponível.',
    ),
    'Si tu IP de ZeroTier registrada cambia, perderás hasta 1 punto.': (
        'If your registered ZeroTier IP changes, you will lose up to 1 point.',
        'Se o IP do ZeroTier cadastrado mudar, você perderá até 1 ponto.',
    ),
    'No hay eventos disponibles.': (
        'No events available.',
        'Nenhum evento disponível.',
    ),
    'Eventos disponibles: {count}': (
        'Available events: {count}',
        'Eventos disponíveis: {count}',
    ),
    'KOTH requiere tu IPv4 de ZeroTier. Configúrala en la pestaña Conexión.': (
        'KOTH requires your ZeroTier IPv4. Set it in the Connection tab.',
        'O KOTH precisa do seu IPv4 do ZeroTier. Configure-o na aba Conexão.',
    ),
    'Revisa la IPv4 de ZeroTier en la pestaña Conexión.': (
        'Check your ZeroTier IPv4 in the Connection tab.',
        'Confira seu IPv4 do ZeroTier na aba Conexão.',
    ),
    'Ya hay una conexión activa. Desconéctala antes de cambiar de evento o IP.': (
        'A connection is active. Disconnect before changing events or IP addresses.',
        'Já há uma conexão ativa. Desconecte-a antes de mudar de evento ou IP.',
    ),
    'Revisa el puerto PINE en la pestaña Conexión.': (
        'Check the PINE port in the Connection tab.',
        'Confira a porta PINE na aba Conexão.',
    ),
    'Cuenta Discord': (
        'Discord account',
        'Conta do Discord',
    ),
    'No se pudo identificar tu cuenta. Vuelve a iniciar sesión con Discord.': (
        'Could not identify your account. Sign in with Discord again.',
        'Não foi possível identificar sua conta. Entre com Discord novamente.',
    ),
    'Inscripción confirmada en {event}. Puntos: {points}.': (
        'Registration confirmed for {event}. Points: {points}.',
        'Inscrição confirmada em {event}. Pontos: {points}.',
    ),
    'Desconexión de KOTH solicitada.': (
        'KOTH disconnection requested.',
        'Desconexão do KOTH solicitada.',
    ),
    'Hay una operación de cuenta en curso.': (
        'An account operation is already in progress.',
        'Já há uma operação de conta em andamento.',
    ),
    'Completa el login en el navegador. Puedes volver a esta app después.': (
        'Finish signing in in the browser, then return to this app.',
        'Conclua o login no navegador e volte para este app.',
    ),
    'Sesión: {name}': (
        'Signed in as {name}',
        'Sessão: {name}',
    ),
    'Sesión restaurada.': (
        'Session restored.',
        'Sessão restaurada.',
    ),
    'Sesión iniciada.': (
        'Signed in.',
        'Login concluído.',
    ),
    'Sesión cerrada.': (
        'Signed out.',
        'Sessão encerrada.',
    ),
    'Sin actualización reciente: revisa batería y bloqueo de pantalla.': (
        'No recent activity. Check battery and screen lock settings.',
        'Sem atividade recente. Confira as configurações de bateria e de bloqueio de tela.',
    ),
    'El servicio host se inicia desde la APK Android.': (
        'Start the host service from the Android app.',
        'Inicie o serviço de host pelo app Android.',
    ),
    'Permite Mostrar sobre otras apps, vuelve y pulsa Crear partida.': (
        'Allow Display over other apps, return and try again.',
        'Permita a exibição sobre outros apps, volte e tente novamente.',
    ),
    'Ya hay una partida activa. Deténla antes de crear otra.': (
        'Stop the active match before starting another.',
        'Encerre a partida ativa antes de iniciar outra.',
    ),
    'Selecciona una sala de la lista.': (
        'Select a room from the list.',
        'Selecione uma sala na lista.',
    ),
    'Inicia sesión con Discord para entrar al servidor principal.': (
        'Sign in with Discord to join the main server.',
        'Entre com Discord para acessar o servidor principal.',
    ),
    'Servicio iniciando…': (
        'Starting service…',
        'Iniciando serviço…',
    ),
    'Vuelve a ARMSX2 y pulsa Reanudar.': (
        'Return to ARMSX2 and tap Resume.',
        'Volte ao ARMSX2 e toque em Continuar.',
    ),
    'Vuelve a ARMSX2 y pulsa Reanudar. El servicio prepara la partida.': (
        'Return to ARMSX2 and tap Resume. The service prepares the match.',
        'Volte ao ARMSX2 e toque em Continuar. O serviço prepara a partida.',
    ),
    'Parada solicitada. Vuelve a ARMSX2 para liberar el juego.': (
        'Stop requested. Return to ARMSX2 to release the game.',
        'Encerramento solicitado. Volte ao ARMSX2 para liberar o jogo.',
    ),
    'Abre ARMSX2 en el teléfono.': (
        'Open ARMSX2 on your phone.',
        'Abra o ARMSX2 no celular.',
    ),
    'Abre ARMSX2 manualmente y pulsa Reanudar.': (
        'Open ARMSX2 manually and tap Resume.',
        'Abra o ARMSX2 manualmente e toque em Continuar.',
    ),
    'Cancela primero el login y espera a que termine.': (
        'Cancel sign-in and wait for it to finish.',
        'Cancele o login e aguarde a conclusão.',
    ),
    'No hay jugadores esperando en este momento.': (
        'No players are waiting right now.',
        'Nenhum jogador está esperando no momento.',
    ),
    'Salas disponibles: {count}': (
        'Available rooms: {count}',
        'Salas disponíveis: {count}',
    ),
    'Usa una URL HTTPS para proteger tu sesión.': (
        'Use an HTTPS URL to protect your session.',
        'Use uma URL HTTPS para proteger sua sessão.',
    ),
    'Introduce la IPv4 asignada por ZeroTier.': (
        'Enter the IPv4 address assigned by ZeroTier.',
        'Informe o IPv4 atribuído pelo ZeroTier.',
    ),
    'El puerto PINE debe estar entre 1 y 65535.': (
        'The PINE port must be between 1 and 65535.',
        'A porta PINE deve estar entre 1 e 65535.',
    ),
    'PINE responde. Abre Naruto en el emulador para identificar el juego.': (
        'PINE is responding. Open Naruto in the emulator to identify the game.',
        'O PINE está respondendo. Abra Naruto no emulador para identificar o jogo.',
    ),
    'PINE conectado: {endpoint}': (
        'PINE connected: {endpoint}',
        'PINE conectado: {endpoint}',
    ),
    'Estado: {status}': (
        'Status: {status}',
        'Estado: {status}',
    ),
    'en ejecución': (
        'running',
        'em execução',
    ),
    'pausado': (
        'paused',
        'pausado',
    ),
    'Juego: {game}': (
        'Game: {game}',
        'Jogo: {game}',
    ),
    'Emulador: {version}': (
        'Emulator: {version}',
        'Emulador: {version}',
    ),
    'Diagnóstico de solo lectura. No valida todavía NetPad ni la sincronía.': (
        'Read-only diagnostic. NetPad and synchronization still need testing.',
        'Diagnóstico de somente leitura. O NetPad e a sincronização ainda precisam ser testados.',
    ),
    'La actualización no corresponde al APK del repositorio configurado.': (
        'The update does not match the APK from the configured repository.',
        'A atualização não corresponde ao APK do repositório configurado.',
    ),
    'Descarga primero la actualización.': (
        'Download the update first.',
        'Baixe a atualização primeiro.',
    ),
    'Permite instalar desde Naruto Netplay, vuelve y pulsa Instalar actualización.': (
        'Allow installs from Naruto Netplay, return and tap Install update.',
        'Permita instalações pelo Naruto Netplay, volte e toque em Instalar atualização.',
    ),
    'Actualización': (
        'Update',
        'Atualização',
    ),
    'Confirma la actualización en el instalador de Android.': (
        'Confirm the update in the Android installer.',
        'Confirme a atualização no instalador do Android.',
    ),
    'Guardar en Descargas requiere Android 10 o posterior.': (
        'Saving to Downloads requires Android 10 or later.',
        'Salvar em Downloads requer Android 10 ou posterior.',
    ),
    'No se pudo leer el estado compartido.': (
        'Could not read the shared save state.',
        'Não foi possível ler o estado salvo compartilhado.',
    ),
    'Android no permitió guardar el estado en Descargas.': (
        'Android blocked saving the state to Downloads.',
        'O Android impediu que o estado fosse salvo em Downloads.',
    ),
    'No se pudo abrir el destino del estado.': (
        'Could not open the save state destination.',
        'Não foi possível abrir o destino do estado salvo.',
    ),
    'El estado guardado en Descargas no pasó la verificación.': (
        'The save state in Downloads failed verification.',
        'O estado salvo em Downloads falhou na verificação.',
    ),
    'Partida Naruto Netplay': (
        'Naruto Netplay match',
        'Partida Naruto Netplay',
    ),
    'Coordinando turnos con Django': (
        'Coordinating turns with Django',
        'Coordenando turnos com o Django',
    ),
    'Sala UN5 · esperando jugador 2': (
        'UN5 room · waiting for player 2',
        'Sala UN5 · aguardando jogador 2',
    ),
    'Esperando jugador 2 · UDP 47400': (
        'Waiting for player 2 · UDP 47400',
        'Aguardando jogador 2 · UDP 47400',
    ),
    'Sala UN5: {room}': (
        'UN5 room: {room}',
        'Sala UN5: {room}',
    ),
    'HOST P1 · Sala publicada en el servidor UN5. Esperando jugador 2.': (
        'HOST P1 · Room published on the UN5 server. Waiting for player 2.',
        'HOST P1 · Sala publicada no servidor UN5. Aguardando jogador 2.',
    ),
    'CLIENTE P2 · Conectando a P1. Mantén ARMSX2 visible y reanudado.': (
        'CLIENT P2 · Connecting to P1. Keep ARMSX2 visible and running.',
        'CLIENTE P2 · Conectando a P1. Mantenha o ARMSX2 visível e em execução.',
    ),
    'HOST P1 · Esperando jugador 2. Mantén ARMSX2 visible y reanudado.': (
        'HOST P1 · Waiting for player 2. Keep ARMSX2 visible and running.',
        'HOST P1 · Aguardando jogador 2. Mantenha o ARMSX2 visível e em execução.',
    ),
    'HOST P1 · Esperando jugador 2 en UDP 47400. Mantén ARMSX2 visible y reanudado.': (
        'HOST P1 · Waiting for player 2 on UDP 47400. Keep ARMSX2 visible and running.',
        'HOST P1 · Aguardando jogador 2 na porta UDP 47400. Mantenha o ARMSX2 visível e em execução.',
    ),
    'Host P1 iniciando. Vuelve a ARMSX2 y pulsa Reanudar.': (
        'Starting Host P1. Return to ARMSX2 and tap Resume.',
        'Iniciando Host P1. Volte ao ARMSX2 e toque em Continuar.',
    ),
    'Sesión finalizada (código {code}).': (
        'Session ended (code {code}).',
        'Sessão encerrada (código {code}).',
    ),
    'Selecciona UN5 o UN6.': (
        'Select UN5 or UN6.',
        'Selecione UN5 ou UN6.',
    ),
    'El servidor no publicó un identificador válido para {kind}': (
        'The server did not publish a valid identifier for {kind}',
        'O servidor não publicou um identificador válido para {kind}',
    ),
    'El archivo excede el tamaño esperado.': (
        'The file exceeds the expected size.',
        'O arquivo excede o tamanho esperado.',
    ),
    'La descarga no coincide con el archivo publicado: {kind}': (
        'The download does not match the published file: {kind}',
        'O download não corresponde ao arquivo publicado: {kind}',
    ),
    'Los símbolos no contienen NetPad.': (
        'The symbols do not include NetPad.',
        'Os símbolos não incluem o NetPad.',
    ),
    'Modo de conexión desconocido.': (
        'Unknown connection mode.',
        'Modo de conexão desconhecido.',
    ),
    'Rol desconocido.': (
        'Unknown role.',
        'Função desconhecida.',
    ),
    'Selecciona una sala válida del servidor.': (
        'Select a valid server room.',
        'Selecione uma sala válida do servidor.',
    ),
    '{section}: selecciona DualShock 2 en ARMSX2 (actual: {value}).': (
        '{section}: select DualShock 2 in ARMSX2 (current: {value}).',
        '{section}: selecione DualShock 2 no ARMSX2 (atual: {value}).',
    ),
    'Abre Naruto en ARMSX2.': (
        'Open Naruto in ARMSX2.',
        'Abra Naruto no ARMSX2.',
    ),
    'El juego abierto no coincide con el seleccionado.': (
        'The running game does not match your selection.',
        'O jogo aberto não corresponde ao jogo selecionado.',
    ),
    'Falta el estado compartido preparado en el slot 1 de ARMSX2.': (
        'The prepared shared save state is missing from ARMSX2 slot 1.',
        'O estado salvo compartilhado está faltando no slot 1 do ARMSX2.',
    ),
    'Creación cancelada.': (
        'Match creation canceled.',
        'Criação da partida cancelada.',
    ),
    'No se pudo preparar NetPad en 90 s. {detail}': (
        'NetPad setup timed out after 90 s. {detail}',
        'Não foi possível preparar o NetPad em 90 s. {detail}',
    ),
    'Prepara primero los archivos compartidos.': (
        'Prepare the shared files first.',
        'Prepare os arquivos compartilhados primeiro.',
    ),
    'No se pudo verificar Discord. Revisa la sesión en la pestaña Discord.': (
        'Could not verify Discord. Check your session on the Discord tab.',
        'Não foi possível verificar o Discord. Confira a sessão na aba Discord.',
    ),
    'La sala no usa el estado del juego seleccionado.': (
        'The room does not use the save state for the selected game.',
        'A sala não usa o estado salvo do jogo selecionado.',
    ),
    'Estado, mandos y hook comprobados. Conectando…': (
        'Save state, controllers and hook verified. Connecting…',
        'Estado salvo, controles e hook verificados. Conectando…',
    ),
    'Liberando controles. Mantén ARMSX2 visible…': (
        'Releasing controls. Keep ARMSX2 visible…',
        'Liberando os controles. Mantenha o ARMSX2 visível…',
    ),
    'No se pudieron liberar los controles. Abre ARMSX2 y recarga un estado o reinicia el juego.': (
        'Could not release the controls. Open ARMSX2 and reload a save state or restart the game.',
        'Não foi possível liberar os controles. Abra o ARMSX2 e recarregue um estado salvo ou reinicie o jogo.',
    ),
    'KOTH · Descargando los archivos de la partida. Vuelve a ARMSX2.': (
        'KOTH · Downloading match files. Return to ARMSX2.',
        'KOTH · Baixando os arquivos da partida. Volte ao ARMSX2.',
    ),
    'KOTH · La sesión terminó: {error}': (
        'KOTH · Session ended: {error}',
        'KOTH · A sessão terminou: {error}',
    ),
    'KOTH perdió la conexión con Django.': (
        'KOTH lost its connection to Django.',
        'O KOTH perdeu a conexão com o Django.',
    ),
    'KOTH móvil requiere que la pareja utilice ZeroTier.': (
        'Mobile KOTH requires both players to use ZeroTier.',
        'O KOTH no celular exige que os dois jogadores usem ZeroTier.',
    ),
    'Falta permitir el control flotante en los ajustes de Android.': (
        'Allow the floating control in Android settings.',
        'Permita o controle flutuante nas configurações do Android.',
    ),
    'No se pudo mostrar el control flotante: {error}': (
        'Could not show the floating control: {error}',
        'Não foi possível exibir o controle flutuante: {error}',
    ),
    'sin respuesta de Android': (
        'no response from Android',
        'sem resposta do Android',
    ),
    '{player}. Arrastra para mover. Mantén pulsado un segundo y suelta para detener.': (
        '{player}. Drag to move. Hold for one second and release to stop.',
        '{player}. Arraste para mover. Pressione por um segundo e solte para parar.',
    ),
    'Estado guardado: {path}': (
        'Save state saved: {path}',
        'Estado salvo: {path}',
    ),
    'Estado existente verificado: {path}': (
        'Existing save state verified: {path}',
        'Estado salvo existente verificado: {path}',
    ),
    '\nCárgalo o cópialo en ARMSX2 por tu cuenta. Netplay usa el slot 1; este botón no modifica el emulador.': (
        '\nLoad or copy it into ARMSX2 manually. Netplay uses slot 1. The emulator was left untouched.',
        '\nCarregue ou copie o arquivo manualmente para o ARMSX2. O netplay usa o slot 1. O emulador não foi alterado.',
    ),
    'Espectador': (
        'Spectator',
        'Espectador',
    ),
    'En espera': (
        'Waiting',
        'Aguardando',
    ),
    'Esperando que Django actualice la ronda.': (
        'Waiting for Django to update the round.',
        'Aguardando a atualização da rodada pelo Django.',
    ),
    'Reproduciendo el combate.': (
        'Watching the match.',
        'Assistindo à luta.',
    ),
    'Conectando con el rival.': (
        'Connecting to the opponent.',
        'Conectando ao adversário.',
    ),
    '{event} · Preparación': (
        '{event} · Preparing',
        '{event} · Preparação',
    ),
    '{event} · En curso': (
        '{event} · Running',
        '{event} · Em andamento',
    ),
    'Inscripción confirmada en {event}. Puntos: {points}. IP actualizada. Puntos descontados: {deducted}.': (
        'Registration confirmed for {event}. Points: {points}. IP updated. Points deducted: {deducted}.',
        'Inscrição confirmada em {event}. Pontos: {points}. IP atualizado. Pontos descontados: {deducted}.',
    ),
}


_HELP_CONTENT = (
    (
        ('Configurar PINE en ARMSX2', 'Set up PINE in ARMSX2', 'Configurar o PINE no ARMSX2'),
        (
            ('En los ajustes de ARMSX2, busca PINE, actívalo y deja el puerto en 28011.',
             'In ARMSX2 settings, find PINE, enable it, and leave the port at 28011.',
             'Nas configurações do ARMSX2, procure PINE, ative-o e deixe a porta em 28011.'),
            ('Abre UN5 o UN6 en ARMSX2. En Netplay, ve a Ajustes → Puerto PINE, confirma que diga 28011 y pulsa Guardar configuración.',
             'Open UN5 or UN6 in ARMSX2. In Netplay, go to Settings → PINE port, confirm it says 28011, and tap Save settings.',
             'Abra UN5 ou UN6 no ARMSX2. No Netplay, vá a Configurações → Porta PINE, confirme 28011 e toque em Salvar configuração.'),
            ('Pulsa Probar PINE (solo lectura). Si no responde, vuelve a ARMSX2, reanuda el juego y prueba otra vez.',
             'Tap Test PINE (read-only). If it does not respond, return to ARMSX2, resume the game, and try again.',
             'Toque em Testar PINE (somente leitura). Se não responder, volte ao ARMSX2, retome o jogo e tente novamente.'),
        ),
    ),
    (
        ('Descargar e instalar los estados', 'Download and install save states',
         'Baixar e instalar os estados'),
        (
            ('En Ajustes → ARMSX2 elige UN5 o UN6 y pulsa Preparar ARMSX2. Selecciona la carpeta sstates del emulador para crear el slot 1 si está libre. Si ya existe, se compara sin reemplazarlo.',
             'In Settings → ARMSX2 choose UN5 or UN6 and select Set up ARMSX2. Choose the emulator’s sstates folder to create slot 1 if empty. An existing save is checked without replacing it.',
             'Em Ajustes → ARMSX2 escolha UN5 ou UN6 e toque em Preparar ARMSX2. Escolha a pasta sstates do emulador para criar o slot 1 se estiver vazio. Um estado existente será verificado sem ser substituído.'),
            ('Si Android bloquea la carpeta, elige Crear ZIP. Haz una copia del slot 1 antes de restaurar el ZIP desde ARMSX2. Si tu versión no ofrece Restaurar, sigue los pasos manuales.',
             'If Android blocks access, select Create ZIP. Back up slot 1 before restoring the ZIP in ARMSX2. If Restore is unavailable, follow the manual steps.',
             'Se o Android bloquear a pasta, selecione Criar ZIP. Faça uma cópia do slot 1 antes de restaurar o ZIP no ARMSX2. Se não houver a opção Restaurar, siga os passos manuais.'),
            ('En Colección → Juegos descarga el estado de UN5 o UN6. Busca el archivo .p2s en Descargas/NarutoNetplay.',
             'In Collection → Games download the UN5 or UN6 save state. Find the .p2s file in Downloads/NarutoNetplay.',
             'Em Coleção → Jogos baixe o estado de UN5 ou UN6. Procure o arquivo .p2s em Downloads/NarutoNetplay.'),
            ('Usa el slot 1 de cada juego en ARMSX2. En UN6 usa el original de Netplay. La descarga no instala el estado.',
             'Use slot 1 for each game in ARMSX2. For UN6 use the original Netplay state. Downloading does not install it.',
             'Use o slot 1 de cada jogo no ARMSX2. Para UN6 use o estado original do Netplay. O download não instala o estado.'),
            ('Abre el mismo juego en ARMSX2. Si el menú de estados ofrece Importar, respalda cualquier estado que ya tengas en el slot correspondiente, déjalo libre, selecciona el .p2s descargado y confirma que quedó en el slot correcto.',
             'Open the same game in ARMSX2. If the save state menu offers Import, back up any save already in the corresponding slot, free that slot, select the downloaded .p2s, and confirm it was imported into the correct visible slot.',
             'Abra o mesmo jogo no ARMSX2. Se o menu de estados oferecer Importar, faça uma cópia do estado que já estiver no slot correto, deixe-o livre, selecione o .p2s baixado e confirme que foi importado no slot correto.'),
            ('Sin Importar, crea un estado en el slot 1 solo si está vacío y cierra ARMSX2. Si Archivos permite abrir Android/data/come.nanodata.armsx2/files/sstates, respalda el original y copia el .p2s con el nombre exacto del original. Si no tienes acceso, detente. Falta instalar el estado.',
             'Without Import, save to slot 1 only if empty and close ARMSX2. If Files allows access to Android/data/come.nanodata.armsx2/files/sstates, back up the original and copy the .p2s using the exact original name. If access is denied, stop. Installation is pending.',
             'Sem Importar, salve no slot 1 apenas se estiver vazio e feche o ARMSX2. Se Arquivos permitir acesso a Android/data/come.nanodata.armsx2/files/sstates, faça uma cópia de segurança e copie o .p2s com o nome exato do original. Se não tiver acesso, pare. A instalação está pendente.'),
            ('Vuelve a abrir el juego y confirma que aparece el estado en el slot correcto. Para jugar, ambos deben usar el mismo juego y estado compartido.',
             'Open the game again and confirm the save state is in the correct slot. Both players need the same game and shared save state.',
             'Abra o jogo novamente e confirme que o estado aparece no slot correto. Os dois jogadores precisam usar o mesmo jogo e estado compartilhado.'),
        ),
    ),
    (
        ('Crear una partida como P1', 'Create a match as P1', 'Criar uma partida como P1'),
        (
            ('Con el juego abierto en ARMSX2 y el estado listo en el slot correspondiente, abre Partida → Host P1 y selecciona el mismo juego.',
             'With the game open in ARMSX2 and its save state ready in the correct slot, open Play → Host P1 and select the same game.',
             'Com o jogo aberto no ARMSX2 e o estado pronto no slot correto, abra Partida → Host P1 e selecione o mesmo jogo.'),
            ('Elige Netplay o ZeroTier. Para ZeroTier, conecta ambos dispositivos a la misma red y guarda tu IPv4 de ZeroTier en Ajustes.',
             'Choose Netplay or ZeroTier. For ZeroTier, connect both devices to the same network and save your ZeroTier IPv4 in Settings.',
             'Escolha Netplay ou ZeroTier. Para ZeroTier, conecte os dois dispositivos à mesma rede e salve seu IPv4 do ZeroTier nas Configurações.'),
            ('Pulsa Crear partida como jugador 1. Si Android pide permiso para el control flotante, concédelo y vuelve a pulsar Crear partida. Regresa a ARMSX2, pulsa Reanudar y espera al P2.',
             'Tap Create match as player 1. If Android asks for floating control permission, grant it and tap Create match again. Return to ARMSX2, tap Resume, and wait for P2.',
             'Toque em Criar partida como jogador 1. Se o Android solicitar permissão para o controle flutuante, conceda-a e toque novamente em Criar partida. Volte ao ARMSX2, toque em Retomar e aguarde o P2.'),
        ),
    ),
    (
        ('Unirte a una partida como P2', 'Join a match as P2', 'Entrar em uma partida como P2'),
        (
            ('Abre el mismo juego que el anfitrión en ARMSX2 con el estado listo en el slot correspondiente. Ve a Partida → Cliente P2 y elige la misma red que el anfitrión.',
             'Open the same game as the host in ARMSX2 with the save state ready in the correct slot. Go to Play → Client P2 and choose the same network as the host.',
             'Abra o mesmo jogo do anfitrião no ARMSX2 com o estado pronto no slot correto. Vá a Partida → Cliente P2 e escolha a mesma rede do anfitrião.'),
            ('Netplay. Inicia sesión con Discord en Ajustes, pulsa Actualizar salas UN5, selecciona la sala y pulsa Conectar como jugador 2.',
             'Netplay. Sign in with Discord in Settings, tap Refresh UN5 rooms, select the room, and tap Connect as player 2.',
             'Netplay. Entre com Discord nas Configurações, toque em Atualizar salas UN5, selecione a sala e toque em Conectar como jogador 2.'),
            ('ZeroTier. En la misma red, pulsa Buscar salas ZeroTier y elige la sala. También puedes usar Conectar por IP. Si guardaste tu IPv4 en Ajustes y comparten los tres primeros números, basta con escribir el último número de la IP del anfitrión. También puedes pegar la IPv4 completa.',
             'ZeroTier. On the same network, tap Find ZeroTier rooms and choose the room. You can also use Connect by IP. If you saved your IPv4 in Settings and the first three numbers match, enter only the last number of the host IP. You can also paste the full IPv4.',
             'ZeroTier. Na mesma rede, toque em Buscar salas ZeroTier e escolha a sala. Você também pode usar Conectar por IP. Se salvou seu IPv4 nas Configurações e os três primeiros números coincidem, digite só o último número do IP do anfitrião. Você também pode colar o IPv4 completo.'),
            ('Vuelve a ARMSX2 y pulsa Reanudar para completar la conexión.',
             'Return to ARMSX2 and tap Resume to complete the connection.',
             'Volte ao ARMSX2 e toque em Retomar para concluir a conexão.'),
        ),
    ),
    (
        ('Crear un evento en Monte Myōboku', 'Create a Mount Myōboku event', 'Criar evento no Monte Myōboku'),
        (
            ('Inicia sesión con Discord. En Monte Myōboku elige Casual, selecciona el juego y pulsa Crear evento casual.',
             'Sign in with Discord. In Mount Myōboku choose Casual, select the game and press Create casual event.',
             'Entre com Discord. No Monte Myōboku escolha Casual, selecione o jogo e toque em Criar evento casual.'),
            ('Revisa la meta y el límite de jugadores antes de confirmar. Selecciona el evento y abre Turnos y puntos para consultar la fila.',
             'Check the goal and player limit before confirming. Select the event and open Turns and points to see the queue.',
             'Confira a meta e o limite de jogadores antes de confirmar. Selecione o evento e abra Turnos e pontos para ver a fila.'),
        ),
    ),
    (
        ('Crear un torneo casual', 'Create a casual tournament', 'Criar torneio casual'),
        (
            ('En Torneos elige Casual y pulsa Crear torneo casual. Revisa el formato, el juego y el número de participantes.',
             'In Tournaments choose Casual and press Create casual tournament. Review the format, game and player count.',
             'Em Torneios escolha Casual e toque em Criar torneio casual. Confira o formato, o jogo e o número de participantes.'),
            ('Con dos o más inscritos, el organizador puede iniciar el torneo. Consulta Ver cuadro y resultados para encontrar tu cruce.',
             'With at least two entrants, the organizer can start the tournament. Open the bracket and results to find your match.',
             'Com dois ou mais inscritos, o organizador pode iniciar o torneio. Abra a chave e os resultados para encontrar sua partida.'),
        ),
    ),
    (
        ('Observar una partida', 'Watch a match', 'Assistir a uma partida'),
        (
            ('El anfitrión debe permitir espectadores y compartir su IPv4 y el código de espectador.',
             'The host must allow spectators and share their IPv4 address and spectator code.',
             'O anfitrião deve permitir espectadores e compartilhar o IPv4 e o código de espectador.'),
            ('En Partida elige Espectador. Introduce ambos datos y pulsa Observar partida. Para salir pulsa Desconectar.',
             'In Play choose Spectator. Enter both values and press Watch match. Press Disconnect to leave.',
             'Em Partida escolha Espectador. Informe os dois dados e toque em Assistir à partida. Para sair toque em Desconectar.'),
        ),
    ),
)

HELP_GUIDES = []
for (title, title_en, title_pt), steps in _HELP_CONTENT:
    TRANSLATIONS[title] = (title_en, title_pt)
    messages = []
    for step, step_en, step_pt in steps:
        key = '{number}. ' + step
        TRANSLATIONS[key] = ('{number}. ' + step_en, '{number}. ' + step_pt)
        messages.append(key)
    HELP_GUIDES.append((title, messages))

STATE_GUIDE = dict(HELP_GUIDES)['Descargar e instalar los estados']
