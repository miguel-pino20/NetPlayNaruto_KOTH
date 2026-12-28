"""UN6 search and measurement. Uses the same Tourney API and UDP probes as the PC launcher."""
from ipaddress import IPv4Address
from queue import Empty, SimpleQueue
from threading import Event, Thread
from time import monotonic
from uuid import uuid4

from ranked_protocol import request

if __package__:
    from .backend import validate_address
else:
    from backend import validate_address


def route_methods(local, automatic=True):
    if not automatic:
        return ['netplay']
    try:
        if not IPv4Address(validate_address(local)).is_private:
            return ['netplay', 'p2p']
    except ValueError:
        return ['netplay', 'p2p']
    return ['zerotier', 'netplay', 'p2p']


def live_search(app):
    from discord_auth import api_call
    from launcher_probe import measure
    from kivy.clock import Clock

    inbox = SimpleQueue()

    def drain(*_):
        while not app.closed:
            try:
                callback, value, error = inbox.get_nowait()
            except Empty:
                return
            callback(value, error)

    def submit(job, done):
        def completed(future):
            try:
                value, error = future.result(), None
            except Exception as exc:
                value, error = None, exc
            inbox.put((done, value, error))
            if not search.background:
                Clock.schedule_once(lambda _: drain() if not search.background else None)
        app.queue_worker.submit(job).add_done_callback(completed)

    search = Search(lambda: app.account.session if app.discord_verified else None, submit, api_call, measure)
    search.drain = drain
    return search


class Search:
    """One owner at a time. The paused activity hands polling to a worker."""

    background = None
    drain = None

    def pause(self, notify):
        if self.background or not self.ticket or not self.drain:
            return
        self.wake = Event()

        def run():
            while not self.wake.is_set():
                self.drain()
                if self.ticket:
                    self.tick()
                notify()
                if not self.ticket:
                    return
                self.wake.wait(.2)

        self.background = Thread(target=run, name='UN6-search', daemon=True)
        self.background.start()

    def resume(self):
        if self.background:
            self.wake.set()
            self.background.join()
            self.background = None
        if self.drain:
            self.drain()

    def __init__(self, session, submit, api, measure, now=monotonic):
        self.session, self.submit = session, submit
        self.api, self.measure, self.now = api, measure, now
        self.owner = None
        self.reset()

    def reset(self, error=None):
        self.stop_probe()
        self.ticket = self.pending = self.busy = None
        self.state, self.error = 'idle', error
        self.offer = self.deadline = self.quality = None
        self.decision = self.series = self.opponent_tier = None
        self.due = 0
        self.season = None
        self.searching = 0
        self.expand_due = self.expansion_answered = False
        self.limits = ''
        self.started = None

    def stop_probe(self):
        stop = getattr(self, 'stop', None)
        if stop:
            stop.set()
        self.stop = self.key = self.samples = None
        if getattr(self, 'pending', None) == 'report':
            self.pending = None

    def sync(self):
        current = self.session()
        if current == self.owner:
            return
        owner, ticket = self.owner, self.ticket
        self.reset()
        self.owner = current
        if ticket:
            self.submit(lambda: request(self.api, owner, 'cancel', ticket), lambda *_: None)

    def join(self, local='', *, automatic=True):
        self.sync()
        if (not self.owner or self.ticket or self.busy or self.error
                or not self.season or self.season['state'] != 'active'):
            return False
        self.methods = route_methods(local, automatic)
        self.local = local.strip() if 'zerotier' in self.methods else ''
        self.ticket = str(uuid4())
        self.state = 'joining'
        self.send('join')
        return True

    def send(self, action):
        self.pending, self.due = action, 0
        self.tick()

    def expand(self, allow):
        self.sync()
        if self.state != 'searching' or not self.expand_due:
            return
        self.expand_due = False
        self.expansion_answered = True
        if allow:
            self.send('expand')

    def answer(self, offer, accept):
        """Bind a single user decision to the offer displayed by the caller."""
        self.sync()
        if (self.state != 'reserved' or self.offer != offer or type(accept) is not bool
                or self.now() >= self.deadline):
            return False
        self.decision = 'accept' if accept else 'reject'
        self.state = 'waiting' if accept else 'rejecting'
        self.send(self.decision)
        return True

    def expire(self, now):
        if self.state in ('reserved', 'waiting', 'rejecting') and now >= self.deadline:
            self.state = 'expired'
            if self.pending in ('accept', 'reject'):
                self.pending = None
            self.due = 0

    def take_series(self):
        """Transfer the ticket once. The host service becomes responsible for cancellation."""
        self.sync()
        if (self.state != 'ready' or not self.ticket or not self.offer
                or not isinstance(self.series, dict)
                or self.series.get('status') not in ('preparing', 'playing')):
            return None
        reservation = dict(ticket=self.ticket, offer=self.offer, series=self.series)
        season = self.season
        self.reset()
        self.season = season
        self.state = 'transferred'
        return reservation

    def cancel(self):
        self.sync()
        if self.ticket and self.state != 'cancelling':
            self.stop_probe()
            self.state = 'cancelling'
            self.until = self.now() + 26
            self.send('cancel')

    def tick(self):
        self.sync()
        now = self.now()
        self.expire(now)
        if self.state == 'cancelling' and now >= self.until:
            self.reset('cancel_timeout')
            return
        if self.state == 'transferred' or not self.owner or self.busy or now < self.due:
            return
        action = self.pending or ('poll' if self.ticket else 'status')
        if action == 'report' and now >= self.deadline:
            self.stop_probe()
            action = 'poll'
        extra = None
        if action == 'join':
            extra = dict(methods=self.methods, mobile_priority=True, season_id=self.season['id'])
        elif action == 'report':
            extra = dict(nonce=self.key[1], samples=self.samples)
        args = self.owner, action, self.ticket, self.offer, extra
        token = self.busy = object()
        self.pending = None

        def done(data, error):
            self.sync()
            if self.busy is not token:
                return
            self.busy = None
            if self.pending == 'cancel':
                self.tick()
                return
            self.due = self.now() + (1 if self.ticket else 5)
            if error or not data:
                self.error = 'network'
                if action in ('accept', 'reject') and self.now() >= self.deadline:
                    self.expire(self.now())
                elif not self.pending:
                    self.pending = action
                return
            if isinstance(data, str):
                if data in ('stale_offer', 'already_accepted') and self.ticket and action != 'cancel':
                    self.stop_probe()
                    if self.offer:
                        self.state = 'waiting' if data == 'already_accepted' else 'expired'
                        self.decision = 'accept' if data == 'already_accepted' else None
                    if self.pending in ('accept', 'reject'):
                        self.pending = None
                    self.due = 0
                else:
                    self.reset(data)
                    self.due = self.now() + 6
                return
            self.error = None
            if action == 'cancel' and data['state'] != 'idle':
                self.pending = 'cancel'
                return
            if self.ticket and data['state'] != 'idle' and data.get('season') != self.season:
                self.cancel()
                return
            if data['state'] == 'idle':
                self.reset()
                self.due = self.now() + 5
            self.season = data.get('season')
            self.searching = data['counts']['searching']
            if self.ticket:
                self.receive(data, now)
                if self.pending in ('report', 'accept', 'reject', 'expand'):
                    self.due = 0
                    self.tick()

        def run():
            if action in ('accept', 'reject') and (
                    self.busy is not token or self.pending == 'cancel'
                    or self.now() >= self.deadline):
                return 'stale_offer'
            return request(self.api, *args)

        self.submit(run, done)

    def receive(self, data, sent):
        previous, old_deadline = self.state, self.deadline
        self.state = data['state']
        if self.state != 'reserved' or self.offer != data.get('offer'):
            self.decision = None
            if self.pending in ('accept', 'reject'):
                self.pending = None
            previous = None
        self.started = sent + data['joined']
        self.expand_due = (self.state == 'searching' and not self.expansion_answered
                           and -data['joined'] >= data.get('expand_after', 240))
        self.limits = (f"±{data['mmr_window']} MMR · ≤{data['limit']} ms"
                       if 'mmr_window' in data and 'limit' in data else '')
        if self.state != 'searching' and self.pending == 'expand':
            self.pending = None
        self.offer = data.get('offer')
        self.opponent_tier = data.get('opponent_tier')
        self.series = data.get('series') if self.state == 'ready' else None
        self.quality = data.get('quality')
        if self.state in ('reserved', 'ready'):
            # A single route is agreed by both players. Never switch it mid-series.
            for route in (self.quality, self.series):
                if isinstance(route, dict) and route.get('method') and route['method'] not in self.methods:
                    self.cancel()
                    return
        self.deadline = sent + data['deadline'] if 'deadline' in data else None
        if self.state == 'reserved':
            # A poll sent before the click may return after it. Never extend
            # that offer's deadline or forward the click to a replacement.
            if previous in ('reserved', 'waiting', 'rejecting', 'expired'):
                self.deadline = min(self.deadline, old_deadline)
            if data.get('accepted'):
                self.state = 'waiting'
                self.decision = 'accept'
                self.pending = None
            elif previous == 'expired':
                self.state = 'expired'
            elif self.decision:
                self.state = 'waiting' if self.decision == 'accept' else 'rejecting'
            self.expire(self.now())
        if self.state not in ('measuring', 'checking'):
            self.stop_probe()
            return
        key = self.offer, data.get('nonce')
        if not all(key) or self.deadline is None or type(data.get('reported')) is not bool:
            self.cancel()
            return
        if data['reported'] or self.now() >= self.deadline:
            self.stop_probe()
            return
        if self.key == key:
            return
        self.stop_probe()
        self.key = key
        stop = self.stop = Event()
        local = self.local
        info = dict(data, methods=[m for m in self.methods if m in data.get('methods', [])])

        def measured(samples, error):
            self.sync()
            if stop.is_set() or self.stop is not stop or self.now() >= self.deadline:
                return
            self.samples = {} if error else {k: v for k, v in (samples or {}).items()
                                             if k in info['methods']}
            self.send('report')

        self.submit(lambda: self.measure(info, local, stop), measured)
