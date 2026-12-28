"""One cancellable ARMSX2 launch attempt. The service owns PINE after handoff."""
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup
from kivy.utils import platform

from emulator import AndroidEmulator, probe
from host import GAMES
from mobile_locale import tr
from navigation import dialog_message


class Preparation:
    def __init__(self, app):
        self.app = app
        self.android = AndroidEmulator()
        self.completed = self.cancelled = None
        self.pending = None
        self.popup = None
        self.waiting_permission = False
        self.buttons = {}
        saved = app.prefs.get('game_documents')
        self.documents = {}
        for game in GAMES:
            entry = saved.get(game) if isinstance(saved, dict) else None
            if (isinstance(entry, dict) and isinstance(entry.get('uri'), str)
                    and entry['uri'].startswith('content://') and isinstance(entry.get('name'), str)):
                self.documents[game] = entry

    def settings(self, parent):
        self.app.label_in(parent, 'Juegos para inicio automático', 17, 40)
        for game in GAMES:
            button = self.app.button(parent, '', lambda g=game: self.configure(g))
            button.shorten = True
            button.shorten_from = 'center'
            self.buttons[game] = button
        self.labels()

    def labels(self):
        for game, button in self.buttons.items():
            name = self.documents.get(game, {}).get('name', tr('Elegir ISO o CHD'))
            button.text = f'{game.upper()}  ·  {name}'

    def configure(self, game):
        if platform != 'android':
            self.app.say('El selector de juegos se abre en Android.')
            return
        if self.pending or self.app.busy or self.app.active_mobile_session():
            self.app.say('Termina la preparación o la partida antes de cambiar el juego.')
            return
        if game not in self.documents:
            self.pick(game)
            return
        self.dialog(game, self.documents[game]['name'], [
            ('Cambiar archivo', lambda: self.pick(game)),
            ('Olvidar selección', lambda: self.save(game, None))])

    def save(self, game, entry):
        old = self.documents.pop(game, None)
        if entry:
            self.documents[game] = entry
        try:
            self.app.persist()
        except OSError:
            self.documents.pop(game, None)
            if old:
                self.documents[game] = old
            raise
        if old and all(d['uri'] != old['uri'] for d in self.documents.values()):
            self.android.release(old['uri'])
        self.labels()

    def pick(self, game):
        attempt = self.pending
        origin = self.app.sections.current
        owner = self.app.account.session
        previous = self.documents.get(game)

        def current():
            if self.app.closed or attempt is not self.pending:
                return False
            if attempt:
                return self.valid()
            return (self.app.sections.current == origin and self.app.account.session == owner
                    and self.documents.get(game) is previous and not self.app.active_mobile_session())

        def selected(uri):
            if not current():
                return
            if self.app.busy:
                self.cancel()
                self.app.say('Espera a que termine la consulta actual.')
                return
            if not uri:
                self.cancel()
                self.app.say('Selección cancelada.')
                return

            def read():
                try:
                    return self.android.document(uri, persist=True)
                except Exception:
                    return None

            def done(name):
                if not current():
                    if name and all(d['uri'] != uri for d in self.documents.values()):
                        self.android.release(uri)
                    return
                if not name:
                    self.dialog(game, 'Elige una ISO o CHD con acceso de lectura persistente.',
                                [('Elegir otro archivo', lambda: self.pick(game))])
                    return
                try:
                    self.save(game, dict(uri=uri, name=name))
                except OSError:
                    if all(d['uri'] != uri for d in self.documents.values()):
                        self.android.release(uri)
                    self.cancel()
                    self.app.say('No se pudo guardar la selección.')
                    return
                if attempt and attempt.get('setup'):
                    self.setup_game()
                elif attempt:
                    self.check()
                else:
                    self.app.say('Juego guardado para el inicio automático.')
            self.app.run_job(read, done)

        try:
            self.android.pick(selected)
        except Exception:
            self.cancel()
            self.app.say('No se pudo abrir el selector de archivos de Android.')

    def setup(self, game):
        """Standalone setup never starts a match or publishes a room."""
        app = self.app
        if platform != 'android':
            app.say('El selector de juegos se abre en Android.')
            return
        if self.pending or app.busy or app.active_mobile_session():
            app.say('Ya hay una operación en curso.')
            return
        try:
            port = int(app.inputs['pine_slot'].text)
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            app.say('Puerto PINE inválido.')
            return
        if game not in GAMES:
            app.say('Selecciona UN5 o UN6.')
            return
        self.pending = dict(game=game, pine_slot=port, setup=True)
        self.snapshot = self.context()
        self.setup_options()

    def setup_options(self, error=None):
        if not self.valid():
            return
        game = self.pending['game']
        message = tr('Elige la carpeta sstates de ARMSX2 para preparar el slot 1 sin reemplazar partidas. Si Android bloquea la carpeta, crea un ZIP para restaurar en el emulador.')
        if error:
            message = tr(error) + '\n' + message
        self.dialog(game, message, [('Elegir sstates', self.setup_folder),
                                    ('Crear ZIP', lambda: self.setup_files(None))])

    def setup_folder(self):
        attempt = self.pending

        def selected(uri):
            if self.pending is attempt and self.valid():
                if uri:
                    self.setup_files(uri)
                else:
                    self.setup_options('Selección cancelada.')
        try:
            self.android.pick_states(selected)
        except Exception:
            self.setup_options('No se pudo abrir el selector de archivos de Android.')

    def setup_files(self, uri):
        from arms_setup import prepare_slot
        if not self.valid():
            return
        if self.app.busy:
            self.setup_options('Espera a que termine la consulta actual.')
            return
        attempt = self.pending
        game = attempt['game']
        directory = self.app.user_data_dir

        def prepare():
            try:
                return prepare_slot(directory, game, uri, cancelled=lambda: self.pending is not attempt)
            except Exception:
                return None

        def finished(result):
            if self.pending is not attempt or not self.valid():
                return
            self.app.say('Listo.' if result else 'No se pudo verificar el destino o la descarga. Revisa la conexión, los permisos y el espacio libre.')
            if not result:
                self.setup_options('No se pudo verificar el destino o la descarga. Revisa la conexión, los permisos y el espacio libre.')
            elif result == 'occupied':
                self.dialog(game, 'El slot 1 contiene otro estado. Se conservó intacto. Haz una copia y libera ese slot en ARMSX2 antes de reintentar.',
                            [('Abrir ARMSX2', self.setup_emulator), ('Reintentar', self.setup_options)])
            elif result in ('installed', 'verified'):
                self.setup_game()
            else:
                message = tr('ZIP verificado en Descargas/NarutoNetplay/{file}. Haz una copia del slot 1 antes de restaurar este ZIP en ARMSX2. Restaurarlo puede reemplazar ese slot. Si no existe la opción Restaurar, usa la guía manual.', file=result)
                self.dialog(game, message, [('Abrir ARMSX2', self.setup_emulator),
                                            ('Cómo instalar los estados', self.setup_guide)])
        progress = tr('Descargando y verificando estado {game}…', game=game.upper())
        self.dialog(game, progress, [])
        self.app.run_job(prepare, finished)

    def setup_guide(self):
        self.cancel()
        self.app.hub.state_guide()

    def setup_emulator(self):
        self.cancel()
        self.app.open_emulator()

    def setup_game(self):
        if not self.valid():
            return
        game = self.pending['game']
        entry = self.documents.get(game)
        message = tr('Estado verificado en la carpeta elegida. Comprueba el juego por PINE. La partida validará NetPad al cargar el slot 1.')
        actions = [('Elegir ISO o CHD', lambda: self.pick(game))]
        if entry:
            message += '\n' + entry['name']
            actions.append(('Probar juego', self.setup_launch))
        else:
            actions.append(('Comprobar PINE', self.setup_probe))
        self.dialog(game, message, actions, close='Cerrar')

    def setup_launch(self):
        if not self.valid():
            return
        attempt = self.pending
        game = attempt['game']
        uri = self.documents[game]['uri']

        def inspect():
            try:
                self.android.document(uri)
            except Exception:
                return False, None
            return True, probe(attempt['pine_slot'])

        def launch():
            if self.pending is not attempt or not self.valid():
                return
            try:
                self.android.open(self.android.intent(uri))
                self.waiting_permission = True
            except Exception:
                self.dialog(game, 'No se pudo abrir ARMSX2. Comprueba su instalación o abre el juego manualmente.',
                            [('Reintentar', self.setup_launch), ('Abrir manualmente', self.open_manual)])

        def done(result):
            if self.pending is not attempt or not self.valid():
                return
            self.app.say('Listo.')
            readable, crc = result
            if not readable:
                self.dialog(game, 'Elige una ISO o CHD con acceso de lectura persistente.',
                            [('Elegir otro archivo', lambda: self.pick(game))])
            elif crc == GAMES[game]:
                self.setup_result(crc)
            else:
                self.dialog(game, 'Guarda el progreso que tengas abierto. Al volver desde ARMSX2 se comprobará el juego por PINE.',
                            [(tr('Abrir {game}', game=game.upper()), launch)])
        self.dialog(game, 'Comprobando PINE y el juego seleccionado…', [])
        self.app.run_job(inspect, done)

    def setup_probe(self):
        if not self.valid():
            return
        attempt = self.pending
        if self.app.busy:
            self.dialog(attempt['game'], 'Espera a que termine la consulta actual.',
                        [('Reintentar', self.setup_probe)])
            return
        self.dialog(attempt['game'], 'Comprobando PINE y el juego seleccionado…', [])
        self.app.run_job(lambda: probe(attempt['pine_slot']),
                         lambda crc: self.setup_result(crc) if self.pending is attempt else None)

    def setup_result(self, crc):
        if not self.valid():
            return
        game = self.pending['game']
        self.app.say('Listo.')
        if crc == GAMES[game]:
            self.dialog(game, tr('PINE conectado. Juego correcto · CRC {crc}. La prueba no carga ni modifica la partida.', crc=crc),
                        [], close='Cerrar')
        else:
            reason = ('PINE no responde. Comprueba el puerto y activa PINE.' if crc is None else
                      'El juego abierto no coincide.' if crc else 'No hay un juego abierto.')
            self.dialog(game, reason, [('Reintentar', self.setup_probe), ('Abrir ARMSX2', self.open_manual)])

    def dialog(self, game, message, actions, *, close='Cancelar'):
        self.dismiss()
        body = BoxLayout(orientation='vertical', spacing=dp(6))
        label = dialog_message(self.app, body, message)
        row = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(6))
        body.add_widget(row)
        popup = self.popup = Popup(title='ARMSX2 · ' + game.upper(), content=body,
                                   size_hint=(.96, .96), size_hint_max_y=dp(246))
        popup.message_label = label
        def choose(action):
            if self.popup is not popup:
                return
            self.dismiss()
            try:
                action()
            except Exception as exc:
                self.cancel()
                self.app.say(str(exc))

        for title, action in actions + [(close, self.cancel)]:
            button = self.app.button(row, title, lambda a=action: choose(a))
            button.height = row.height
            button.font_size = dp(13)

        def dismissed(*_):
            if self.popup is popup:
                self.popup = None
                self.cancel()
        popup.bind(on_dismiss=dismissed)
        popup.open(animation=False)

    def dismiss(self):
        popup, self.popup = self.popup, None
        if popup:
            popup.dismiss(animation=False)

    def cancel(self):
        callback = self.cancelled
        self.completed = self.cancelled = None
        self.pending = None
        self.waiting_permission = False
        self.dismiss()
        if callback:
            callback()

    def context(self):
        app = self.app
        menu = app.hub.home.battle
        room = app.selected_pvp_room or {}
        return (app.account.session, app.sections.current, app.match_roles.current,
                app.game.text, app.client_game.text, app.client_transport.text,
                app.host_transport.text, app.inputs['pine_slot'].text, app.hub.auto,
                app.inputs['zt_address'].text, app.selected_room_id, room.get('tag'),
                menu.step, menu.game, menu.connection, menu.table.selection(),
                getattr(app, 'tournament_id', None))

    def valid(self):
        if not self.pending or self.app.closed:
            return False
        if (self.snapshot != self.context() or self.app.active_mobile_session()
                or self.pending.get('setup') and self.app.export_game.text != self.pending['game']):
            self.cancel()
            self.app.say('La selección o la sesión cambió. Vuelve a iniciar la partida.')
            return False
        return True

    def start(self, config, *, completed=None, cancelled=None):
        if self.pending or self.app.busy or self.app.active_mobile_session():
            self.app.say('Ya hay una operación en curso.')
            return
        self.completed, self.cancelled = completed, cancelled
        self.pending = dict(config)
        self.snapshot = self.context()
        self.check()
        return True

    def check(self):
        if not self.valid():
            return
        attempt = self.pending
        game = attempt['game']
        try:
            needs_permission = attempt.get('overlay') and not self.android.overlay_allowed()
        except Exception:
            needs_permission = True
        if needs_permission:
            self.dialog(game, 'El control flotante necesita permiso para mostrarse sobre ARMSX2.', [
                ('Dar permiso', self.permission), ('Jugar sin control flotante', self.without_overlay)])
            return

        entry = self.documents.get(game) if self.app.hub.auto else None

        def inspect():
            crc = probe(attempt['pine_slot'])
            if entry and crc != GAMES[game]:
                try:
                    self.android.document(entry['uri'])
                except Exception:
                    return crc, None
            return crc, entry

        def finish(result):
            if self.pending is not attempt or not self.valid():
                return
            self.dismiss()
            crc, document = result
            if crc == GAMES[game]:
                self.commit()
            elif not self.app.hub.auto:
                reason = ('PINE no responde. Comprueba el puerto y activa PINE.' if crc is None else
                          'El juego abierto no coincide.' if crc else 'No hay un juego abierto.')
                self.dialog(game, tr(reason) + ' ' + tr('Abre el juego correcto y vuelve a comprobar.'),
                            [('Abrir ARMSX2', self.open_manual), ('Reintentar', self.check)])
            elif not document:
                self.dialog(game, 'Selecciona una ISO o CHD para este juego o abre ARMSX2 y reanuda manualmente.',
                            [('Elegir ISO o CHD', lambda: self.pick(game)), ('Abrir y reanudar', self.open_manual)])
            elif crc:
                self.dialog(game, 'Hay otro juego abierto. Guarda tu progreso antes de cambiar.',
                            [(tr('Abrir {game}', game=game.upper()), lambda: self.commit(document['uri'])),
                             ('Reintentar', self.check)])
            else:
                self.commit(document['uri'])

        self.dialog(game, 'Comprobando PINE y el juego seleccionado…', [])
        self.app.run_job(inspect, finish)

    def permission(self):
        self.waiting_permission = True
        self.android.overlay_settings()

    def without_overlay(self):
        self.pending['overlay'] = False
        self.check()

    def open_manual(self):
        self.waiting_permission = True
        self.android.open(self.android.intent())

    def resume(self):
        if self.waiting_permission:
            self.waiting_permission = False
            attempt = self.pending
            check = self.setup_probe if attempt and attempt.get('setup') else self.check
            Clock.schedule_once(lambda _: check() if self.pending is attempt else None)

    def commit(self, uri=None):
        if not self.valid():
            return
        config = self.pending
        try:
            intent = self.android.intent(uri) if self.app.hub.auto else None
        except Exception:
            self.dialog(config['game'], 'No se pudo abrir ARMSX2. Comprueba su instalación o abre el juego manualmente.',
                        [('Reintentar', self.check), ('Abrir manualmente', self.open_manual)])
            return
        start = self.completed or self.app._start_service
        self.cancelled = None
        self.cancel()
        start(config, intent)
