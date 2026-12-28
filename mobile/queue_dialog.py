"""UN6 queue controls shared by touch, keyboard and SDL navigation."""
from contextlib import suppress
from math import ceil
from pathlib import Path
from uuid import uuid4
from time import monotonic

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.utils import platform
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup

from i18n import tr
from mobile_locale import tr as local
from navigation import dialog_message
from ranked_protocol import ROUTES
from ranked_queue import route_methods
from ranked_roster import TITLES


class OfferAlert:
    """One optional Android notification per reservation, separate from the host service."""
    notification_id = 6142

    def __init__(self):
        self.manager = self.last = None

    def prepare(self):
        if platform != 'android':
            return
        with suppress(Exception):
            from jnius import autoclass
            from android.permissions import check_permission, request_permissions
            permission = 'android.permission.POST_NOTIFICATIONS'
            if autoclass('android.os.Build$VERSION').SDK_INT >= 33 and not check_permission(permission):
                request_permissions([permission])

    def clear(self):
        if self.manager is not None:
            with suppress(Exception):
                self.manager.cancel(self.notification_id)
            self.manager = None

    def show(self, offer, seconds):
        if seconds <= 0 or self.last == offer:
            return
        self.clear()
        self.last = offer
        if platform == 'android':
            # Denied permission or a muted channel must never block the dialog.
            with suppress(Exception):
                self.post(max(1, int(seconds * 1000)))

    def post(self, timeout):
        from jnius import autoclass
        activity = autoclass('org.kivy.android.PythonActivity').mActivity
        manager = activity.getSystemService('notification')
        if not manager.areNotificationsEnabled():
            return
        channel = 'un6_ranked_offer'
        Channel = autoclass('android.app.NotificationChannel')
        Manager = autoclass('android.app.NotificationManager')
        manager.createNotificationChannel(Channel(channel, 'Camino Ninja · UN6', Manager.IMPORTANCE_HIGH))
        intent = activity.getPackageManager().getLaunchIntentForPackage(activity.getPackageName())
        Intent = autoclass('android.content.Intent')
        intent.addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP)
        Pending = autoclass('android.app.PendingIntent')
        pending = Pending.getActivity(activity, self.notification_id, intent,
                                      Pending.FLAG_IMMUTABLE | Pending.FLAG_UPDATE_CURRENT)
        Builder = autoclass('android.app.Notification$Builder')
        notice = (Builder(activity, channel).setSmallIcon(activity.getApplicationInfo().icon)
                  .setContentTitle(tr('queue.offer') + ' · UN6')
                  .setContentText(local('Abre Camino Ninja para aceptar o rechazar.'))
                  .setContentIntent(pending).setAutoCancel(True).setTimeoutAfter(timeout).build())
        manager.notify(self.notification_id, notice)
        self.manager = manager


class QueueDialog:
    def __init__(self, hub, search):
        self.hub, self.app, self.q = hub, hub.app, search
        self.alert = OfferAlert()
        self.phase = self.stop = None
        self.service_id = None
        self.service_reservation = None
        self.detail = ''
        self.session = self.app.account.session
        self.key = self.timer = None
        self.clicked = None
        self.automatic = True
        self.foreground = None
        self.service_warning = False
        body = BoxLayout(orientation='vertical', spacing=dp(6))
        self.message = dialog_message(self.app, body, '')
        self.row = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(6))
        body.add_widget(self.row)
        self.popup = Popup(title='UN6', content=body, auto_dismiss=False,
                           title_align='center', title_color=(1, .63, .32, 1),
                           separator_color=(1, .54, .21, 1), overlay_color=(0, 0, 0, .20),
                           background='atlas://data/images/defaulttheme/button',
                           background_color=(.09, .14, .22, 1),
                           size_hint=(.93, .95), size_hint_max_x=dp(580), size_hint_max_y=dp(304))
        self.popup.message_label = self.message
        self.popup.cancel_action = self.back

    def open(self):
        self.popup.open(animation=False)
        self.alert.prepare()
        self.timer = Clock.schedule_interval(self.update, .2)
        self.update()

    def close(self):
        if self.hub.queue_dialog is not self:
            return
        if self.q.season and not self.q.error and self.session == self.app.account.session:
            self.hub.home.set_count(self.q.searching)
        self.resume_search()
        self.stop_search_service()
        self.hub.queue_dialog = None
        self.timer.cancel()
        self.alert.clear()
        self.popup.dismiss(animation=False)
        if self.phase == 'preflight':
            self.app.preflight.cancel()
        if self.stop and self.phase in ('playing', 'confirm', 'stopping'):
            self.stop.touch()
        if self.q.ticket:
            self.q.cancel()
        if self.phase == 'result' and self.valid() and not self.app.busy:
            self.hub.refresh('ranked')
        self.app.navigation.sync()

    def back(self):
        if self.phase:
            self.series_back()
            self.update()
            return
        if self.q.state == 'reserved':
            self.answer(self.q.offer, False)
        elif self.q.expand_due and self.q.state == 'searching':
            self.q.expand(False)
        elif self.q.ticket and self.q.state not in ('ready', 'cancelling'):
            self.cancel()
        else:
            self.close()
            return
        self.update()

    def cancel(self):
        self.clicked = None
        self.q.cancel()

    def answer(self, offer, accept):
        if self.q.answer(offer, accept):
            self.clicked = 'Aceptaste' if accept else 'Rechazaste'

    def choices(self, actions, key):
        if key == self.key:
            return
        self.key = key
        self.row.clear_widgets()
        def run(action):
            if self.hub.queue_dialog is self and self.key is key and self.valid():
                action()
                self.update()
        for title, action in actions:
            button = self.app.button(self.row, title, lambda a=action: run(a))
            button.background_color = (.14, .20, .30, 1)
        self.app.navigation.sync()

    def valid(self):
        return (self.session == self.app.account.session and self.app.discord_verified
                and self.hub.tabs.current == 'ranked' and not self.app.closed)

    def join(self):
        self.clicked = None
        if not self.q.join(self.app.inputs['zt_address'].text, automatic=self.automatic):
            return
        if platform == 'android' and self.q.ticket:
            try:
                from jnius import autoclass
                context = autoclass('org.kivy.android.PythonActivity').mActivity.getApplicationContext()
                service = autoclass('org.un5.narutonetplay.RankedSearchService')
                service.begin(context, local('Buscando rival UN6…'))
                self.service_warning = False
                self.foreground = service, context
            except Exception:
                self.service_warning = True

    def stop_search_service(self):
        if self.foreground:
            service, context = self.foreground
            self.foreground = None
            with suppress(Exception):
                service.end(context)

    def pause_search(self):
        if not self.phase:
            self.q.pause(self.notify_search)

    def resume_search(self):
        if getattr(self.q, 'background', None):
            self.q.resume()

    def notify_search(self):
        q = self.q
        if q.state == 'reserved':
            self.alert.show(q.offer, q.deadline - q.now())
        else:
            self.alert.clear()
        if not q.ticket:
            self.stop_search_service()

    def toggle_route(self):
        if not self.q.ticket:
            self.automatic = not self.automatic
            self.update()
            self.app.navigation.mark(self.row.children[1])


    def begin_series(self):
        from host import prepare_files
        if self.app.busy or self.app.preflight.pending or self.app.active_mobile_session():
            self.end_series('Hay otra operación en curso.', error=True)
            return
        self.phase = 'files'
        self.detail = 'Comprobando el estado original de UN6…'
        self.offer = self.q.offer
        self.stop = Path(self.app.user_data_dir) / f'ft3-{uuid4().hex}.stop'

        def prepare():
            try:
                prepare_files(self.app.user_data_dir, 'un6')
                return True
            except Exception:
                return False

        def prepared(ok):
            if self.hub.queue_dialog is not self or self.phase != 'files':
                return
            if not self.valid():
                self.close()
                return
            slot = self.app.inputs['pine_slot'].text.strip()
            if not ok:
                self.phase = 'retry_files'
                self.detail = 'No se pudieron preparar los archivos de UN6.'
                self.update()
                return
            if not slot.isdecimal() or len(slot) > 5 or not 1 <= int(slot) <= 65535:
                self.end_series('Comprueba el puerto PINE y los archivos de UN6.', error=True)
                return
            self.phase = 'preflight'
            config = dict(directory=self.app.user_data_dir, stop_file=str(self.stop),
                          role='host' if self.q.series.get('role') == 'p1' else 'guest',
                          game='un6', pine_slot=int(slot), address=self.q.local,
                          overlay=self.app.overlay.active)
            if not self.app.preflight.start(config, completed=self.start_series,
                                             cancelled=self.cancel_preparation):
                self.cancel_preparation()
        self.app.run_job(prepare, prepared)

    def cancel_preparation(self):
        if self.hub.queue_dialog is self:
            self.end_series('Preparación cancelada.', error=True)

    def start_series(self, config, intent):
        if not self.valid() or self.q.offer != self.offer:
            self.close()
            return
        reservation = self.q.take_series()
        if not reservation:
            self.end_series('La oferta dejó de estar disponible.', error=True)
            return
        config['ranked'] = reservation
        self.phase = 'playing'
        self.detail = 'Preparando la serie FT3…'

        from ranked_series import session_id
        self.service_id = self.stop.stem
        self.service_reservation = reservation
        self.last_service = monotonic()
        config.update(ranked_id=self.service_id, ranked_owner=session_id(self.session))
        try:
            self.app._start_service(config, intent)
        except Exception:
            self.service_failed('No se pudo iniciar el servicio competitivo.')

    def service_failed(self, message):
        reservation = self.service_reservation
        self.service_reservation = self.service_id = None
        self.stop.touch()
        self.q.submit(lambda: self.cancel_ticket(reservation), lambda *_: None)
        self.end_series(message, error=True)

    def poll_service(self):
        from backend import load_preferences
        state = load_preferences(Path(self.app.user_data_dir) / 'host-status.json')
        now = monotonic()
        if state.get('ranked_id') == self.service_id:
            phase = state.get('phase')
            self.detail = state.get('message') or self.detail
            if phase in ('stopped', 'error'):
                self.service_reservation = self.service_id = None
                confirmed = phase == 'stopped' and state.get('ranked_confirmed') is True
                self.end_series(self.detail, error=not confirmed)
                return
            if phase != 'starting' and self.app.host_service_running():
                self.last_service = now
        if now - self.last_service > 20:
            self.service_failed('Se perdió el servicio competitivo. Serie sin confirmar.')

    def cancel_ticket(self, reservation):
        from ranked_protocol import request
        return request(self.q.api, self.session, 'cancel', reservation['ticket'])

    def end_series(self, message, *, error=False):
        self.phase = 'error' if error else 'result'
        self.detail = message
        if self.q.ticket:
            self.q.cancel()
        self.update()

    def series_back(self):
        if self.phase == 'playing':
            self.phase = 'confirm'
        elif self.phase == 'confirm':
            self.phase = 'playing'
        elif self.phase in ('files', 'retry_files'):
            self.cancel_preparation()
        elif self.phase == 'preflight':
            self.app.preflight.cancel()
        elif self.phase != 'stopping':
            self.close()

    def abandon(self):
        self.phase = 'stopping'
        self.detail = 'Cerrando la serie…'
        self.stop.touch()

    def draw_series(self):
        title = 'UN6 · Serie FT3'
        actions = [('Atrás', self.close)]
        text = self.detail
        if self.phase == 'preflight':
            text = 'Comprobando ARMSX2…'
            actions = [('Cancelar', self.series_back)]
        elif self.phase == 'files':
            actions = [('Cancelar', self.series_back)]
        elif self.phase == 'retry_files':
            actions = [('Cancelar', self.series_back), ('Reintentar', self.begin_series)]
        elif self.phase == 'playing':
            actions = [('Abandonar serie', self.series_back)]
        elif self.phase == 'confirm':
            text = '¿Quieres abandonar la serie FT3?'
            actions = [('Continuar', self.series_back), ('Abandonar', self.abandon)]
        elif self.phase == 'stopping':
            actions = []
        elif self.phase == 'result':
            title = 'UN6 · Resultado confirmado'
            if not (self.q.season or {}).get('official'):
                text = tr('queue.demo') + '\n' + text
        elif self.phase == 'error':
            title = 'UN6 · Serie sin confirmar'
        self.popup.title = local(title)
        self.message.text = local(text)
        self.choices(actions, ('ft3', self.phase))

    def update(self, *_):
        if self.hub.queue_dialog is not self:
            return
        if getattr(self.q, 'background', None):
            return
        if not self.valid():
            self.close()
            return
        q = self.q
        if self.phase:
            if self.service_id and not self.app.navigation.paused:
                self.poll_service()
            if q.state == 'cancelling':
                q.tick()
            if not self.app.navigation.paused:
                self.draw_series()
            return
        if self.app.navigation.paused and not q.ticket:
            return
        q.tick()
        state, offer = q.state, q.offer
        self.notify_search()
        if self.app.navigation.paused:
            return
        if state == 'ready' and isinstance(q.series, dict) and q.series.get('status') in ('preparing', 'playing'):
            self.stop_search_service()
            self.begin_series()
            if self.hub.queue_dialog is self:
                self.draw_series()
            return
        title = 'Camino Ninja · UN6'
        actions = [('Cancelar búsqueda', self.cancel)]
        message = ''
        if state == 'searching':
            self.clicked = None
        if state == 'idle':
            actions = [('Atrás', self.close)]
            if q.error:
                errors = {'cancel_timeout': 'queue.lost', 'season': 'season.changed',
                          'lineup': 'ft2.lineup', 'probe_offline': 'queue.no_probe',
                          'login': 'rank.expired', 'update': 'rank.update', 'expired': 'queue.expired',
                          'busy': 'queue.busy', 'unavailable': 'queue.busy'}
                message = tr(errors.get(q.error, 'rank.error'))
                actions.append(('Reintentar', self.retry))
            elif self.clicked:
                message = self.clicked
            elif q.season and q.season['state'] == 'active':
                title = tr('battle.search') + ' · UN6'
                rules = (tr('season.rules', win=q.season['winner'], loss=q.season['participant'])
                         if q.season.get('official') else tr('queue.explain').replace('PCSX2', 'ARMSX2'))
                message = (q.season['name'] + ' · ' + tr('queue.count', n=q.searching)
                           + '\n' + rules + '\n' + tr('board.note.world'))
                methods = route_methods(self.app.inputs['zt_address'].text, self.automatic)
                message += '\n' + ' → '.join(ROUTES[m] for m in methods)
                actions.append(('Auto' if self.automatic else 'Solo Netplay', self.toggle_route))
                actions.append(('Buscar', self.join))
            else:
                message = 'Sin temporada activa' if q.season else 'Consultando temporada…'
        elif state == 'searching':
            elapsed = max(0, int(q.now() - q.started))
            title = f"{tr('queue.searching')} · {elapsed//60:02}:{elapsed%60:02}"
            message = ' → '.join(ROUTES[m] for m in q.methods) + ' · ' + q.limits
            if self.service_warning:
                message += '\n' + local('Mantén la aplicación abierta para recibir ofertas.')
            if q.expand_due:
                message += '\n' + tr('queue.limit')
                actions = [(tr('queue.keep'), lambda: q.expand(False)),
                           (tr('queue.expand'), lambda: q.expand(True)), *actions]
        elif state == 'reserved':
            title = f"{tr('queue.offer')} · {ceil(q.deadline - q.now())} s"
            tier = q.opponent_tier
            rank = TITLES[tier] if type(tier) is int and 0 <= tier < len(TITLES) else tr('rank.new')
            quality = q.quality or {}
            message = tr('queue.rival', rival=rank)
            try:
                route = ROUTES[quality['method']]
                message += '\n' + (tr('queue.estimate', rtt=quality['rtt']) if route == 'Netplay'
                                   else tr('queue.metrics', route=route, loss=quality['lost']*5, **quality))
            except (KeyError, TypeError):
                message += '\n' + tr('rank.unavailable')
            actions = [(tr('social.reject'), lambda: self.answer(offer, False)),
                       (tr('controls.accept'), lambda: self.answer(offer, True))]
        elif state == 'ready':
            message = 'No se recibió una serie activa de Tourney.'
            actions = [('Atrás', self.close)]
        elif state == 'expired':
            message = 'La oferta venció. Consultando la cola…'
        elif state == 'rejecting':
            message = 'Rechazando oferta…'
        elif state == 'cancelling':
            message = tr('queue.cancelling')
            actions = [('Atrás', self.close)]
        else:
            message = tr('queue.' + state)
        message = local(message)
        if q.error == 'network' and q.ticket:
            message = tr('queue.retry') + '\n' + message
        self.popup.title = local(title)
        self.message.text = message
        self.choices(actions, (state, offer, tuple(a[0] for a in actions)))

    def retry(self):
        self.q.due = 0
