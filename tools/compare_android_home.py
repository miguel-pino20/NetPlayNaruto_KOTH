"""Run from the project root on Linux with the desktop display available."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist' / 'comparacion-inicio'
STYLES = ('accordion', 'storm')
BATTLE = ('community', 'connection', 'game', 'actions', 'rooms')


PROFILE = ('profile', 'editor', 'history', 'visitor', 'player', 'game', 'invite')


def export_popup(app, path):
    from kivy.base import EventLoop
    from kivy.core.window import Window
    from kivy.uix.popup import Popup
    from kivy.uix.floatlayout import FloatLayout
    for _ in range(12):
        EventLoop.idle()
    app.navigation.sync()
    popup = next(w for w in Window.children if isinstance(w, Popup))
    # Kivy popups live outside the app root. Export both layers together.
    surface = FloatLayout(size_hint=(None, None), size=(2436, 1080))
    root = app.sections.parent
    while root.parent is not Window:
        root = root.parent
    Window.remove_widget(root)
    Window.remove_widget(popup)
    surface.add_widget(root)
    surface.add_widget(popup)
    surface.do_layout()
    for _ in range(4):
        EventLoop.idle()
    popup.center = surface.center
    surface.export_to_png(str(path))
    surface.clear_widgets()
    Window.add_widget(root)
    Window.add_widget(popup)
    return popup

RANKED = ('ranked', 'board', 'lineup', 'join', 'offer', 'result')


OPTIONS = ('options', 'account', 'help', 'setup', 'nat', 'prepare', 'play', 'watch')


def options(side, app, save):
    def path(key):
        return OUT / f'options-{OPTIONS.index(key)}-{side}.png'

    if side == 'pc':
        from launcher_menu import OptionsMenu
        from tkinter import Toplevel
        from PIL import Image
        app.ranked_queue.pump = lambda: None
        app.players_panel.poll = lambda: None
        app.backend.poll_rooms = lambda *args: None

        def dialog(key, window):
            # Tk top-level windows are not part of the launcher bitmap.
            window.update_idletasks()
            save(path(key))
            data = subprocess.check_output(['import', '-window', str(window.winfo_id()), 'png:-'])
            from io import BytesIO
            with Image.open(path(key)) as base, Image.open(BytesIO(data)) as popup:
                base.paste(popup, ((base.width-popup.width)//2, (base.height-popup.height)//2))
                base.save(path(key))

        menu = app._options = OptionsMenu(app)
        save(path('options'))
        menu.help_menu()
        save(path('help'))
        menu.guide('setup')
        save(path('setup'))
        menu.navigate('back')
        menu.pcsx2()
        save(path('prepare'))
        menu.close()
        app.open_account()
        dialog('account', app.dialog)
        app.dialog.close()
        app._nat_dialog()
        nat = app.grab_current()
        assert isinstance(nat, Toplevel)
        dialog('nat', nat)
        nat.destroy()
        app._open_play('casual')
        app._toggle_transport('p2p')
        app._choose_game('UN6')
        save(path('play'))

        def invitation():
            window = app.grab_current()
            if isinstance(window, Toplevel):
                try:
                    dialog('watch', window)
                finally:
                    window.cancel()
            else:
                app.after(50, invitation)
        app.after(100, invitation)
        app.watch_pvp_invitation()
    else:
        from mobile_locale import HELP_GUIDES
        app.hub.timer.cancel()
        app.hub.go('settings')
        save(path('options'))
        app.focus_setting(app.login_button)
        save(path('account'))
        app.focus_setting(app.nat_button)
        save(path('nat'))
        app.focus_setting(app.preflight.buttons['un6'])
        save(path('prepare'))
        app.hub.go('help')
        save(path('help'))
        app.open_guide(*HELP_GUIDES[0])
        export_popup(app, path('setup')).dismiss(animation=False)
        app.hub.go('play')
        save(path('play'))
        app.match_roles.current = 'watch'
        save(path('watch'))


COLLECTION = ('missions', 'games', 'store', 'confirm', 'inventory')


def collection(side, app, save):
    from unittest.mock import patch
    from i18n import tr
    account = dict(nick='Shinobi', id=5)
    stats = dict(total=2, wins=1)
    items = [dict(id=i, name=name, price=4, owned=i == 1, image_version='a'*64)
             for i, name in enumerate(('Juegos', 'Misiones', 'Colección'), 1)]
    catalog = dict(balance=10, items=items)

    def preview(item):
        return ROOT / 'assets/Banner_Menu' / ('juegos.png', 'misiones.png', 'coleccion.png')[item['id']-1]

    def path(key):
        return OUT / f'collection-{COLLECTION.index(key)}-{side}.png'

    if side == 'pc':
        from PIL import Image
        app.backend.account, app.backend.session = account, 'demo'
        app._account_text('Shinobi', tr('acct.profile'))
        app.acct_av.set(None, 'S')
        app.ranked_queue.pump = lambda: None
        app.profile_cache.load = lambda owner, done, force: done(stats, None)
        app.open_missions()
        save(path('missions'))
        app._close_play()
        app._window_task = lambda win, work, done: done({}, None)
        app.open_games()
        save(path('games'))
        app._close_play()

        def local(win, work, done):
            done(catalog if not win.items else work(), None)
        app._window_task = local
        app.store_thumbnail = lambda item, *_: Image.open(preview(item)).resize((150, 85))
        app._open_store()
        save(path('store'))
        tab, _ = app.store_view.panels[app.store_view.select()]
        tab.winfo_children()[0].select(items[1])
        save(path('confirm'))
        app._options.destroy()
        app._options = None
        app._destroy_store()
        app._open_store(owned=True)
        save(path('inventory'))
    else:
        hub = app.hub
        hub.timer.cancel()
        app.account.session, app.account.account = 'demo', account
        app.discord_verified = True
        app.run_job = lambda job, done: done(job())
        hub.missions.request = lambda *args: dict(stats=stats)
        hub.go('missions')
        save(path('missions'))
        hub.go('games')
        save(path('games'))
        with patch('main.appearance_store', lambda session, preference: catalog), \
                patch('main.cache_appearance', lambda directory, owner, preference, item, session: preview(item)):
            app.open_store()
            save(path('store'))
            app.show_store_item('background', items[1], app.store_data[1])
            export_popup(app, path('confirm')).dismiss(animation=False)
            hub.go('collection')
            app.open_store(owned=True)
            save(path('inventory'))


EVENTS = ('hill', 'turns', 'tournaments', 'bracket')


def events(side, app, save):
    from unittest.mock import patch
    from i18n import tr
    account = dict(nick='Shinobi', id=5)
    names = ['Rin', 'Ana', 'Shinobi', 'Ken']
    hill = dict(id=2, name='Monte del Sapo', match_state='un6', casual=True, status='running',
                queue=[dict(name=name, points=4-i) for i, name in enumerate(names)],
                current_match=dict(id=5), target_points=5, max_participants=8, version=1)
    hill['current_match'].update(player1=hill['queue'][0], player2=hill['queue'][1])
    hill['next_player'] = hill['queue'][2]
    cup = dict(id=7, name='Copa del Fuego', format='single_elimination', match_state='un6',
               casual=False, enrolled=4, max_participants=8, event_date='2026-12-23', status='running')
    bracket = dict(status='running', fixtures=[
        dict(stage='winners', round_number=1, number=i+1, player1__name=names[2*i],
             player2__name=names[2*i+1], p1_wins=2, p2_wins=i, status='finished') for i in range(2)])

    def path(key):
        return OUT / f'events-{EVENTS.index(key)}-{side}.png'

    if side == 'pc':
        app.backend.account, app.backend.session = account, 'demo'
        app._account_text('Shinobi', tr('acct.profile'))
        app.acct_av.set(None, 'S')
        app.ranked_queue.pump = lambda: None
        panel, tour = app.koth_panel, app.tournaments
        panel._poll_management_access = panel.tick = panel.refresh = tour.refresh = lambda *a, **kw: None
        app._open_play('koth')
        panel.events = {'2': hill}
        for key in ('casual', 'un6', 'search'):
            app.koth_menu.choose(key)
        panel.render_events()
        save(path('hill'))
        with patch.object(panel, '_connected', return_value=True), patch.object(app, 'koth_live_event', hill):
            app._sync_mode()
            panel.display(hill)
            save(path('turns'))
        panel.display()
        app._open_play('tournaments')
        tour.category.set('official')
        tour.run = lambda work, done: done(bracket, None)
        tour.events = {'7': cup}
        tour.render_events()
        save(path('tournaments'))
        for group in tour.bracket.get_children():
            tour.bracket.item(group, open=True)
        save(path('bracket'))
    else:
        app.hub.timer.cancel()
        app.account.session, app.account.account = 'demo', account
        app.discord_verified = True
        app.run_job = lambda job, done: done(job())
        app.active_mobile_session = lambda: False
        app.koth_default_game = 'un6'
        with patch('koth_client.list_events', return_value=[hill]), \
                patch('koth_client.management_access', return_value={}), \
                patch('koth_client.scheduled_tournaments', return_value=[cup]), \
                patch('koth_client.tournament_bracket', return_value=bracket):
            app.hub.go('koth')
            app.list_events()
            app.select_koth_event(2)
            save(path('hill'))
            app.show_hill_board()
            export_popup(app, path('turns')).dismiss(animation=False)
            app.hub.go('tournaments')
            app.open_tournaments()
            save(path('tournaments'))
            app.open_bracket(cup)
            export_popup(app, path('bracket'))


def ranked(side, app, save):
    import json
    from types import SimpleNamespace
    from unittest.mock import patch
    from i18n import tr
    from ranked_roster import parse_roster
    account = dict(nick='Shinobi', id=5)
    rating = dict(game='UN6', placed=True, season=1, placement_count=5, placement_total=5,
                  rank=dict(tier=1, name='Genin', division='II', progress=25, remaining=75),
                  pc=425, peak_pc=458, wins=8, losses=2, win_rate=80, streak=3, best_streak=5)
    board = dict(kind='world', page=1, pages=1, code='', codes=[], icons={}, labels={},
                 rows=[dict(position=i, name=name, mine=i==2, country='EC', village='K',
                            badge=rating['rank'], pc=445-i*10)
                       for i, name in enumerate(('Rin', 'Shinobi', 'Rival'), 1)])
    catalog = json.loads((ROOT/'chars_un6.json').read_text())['characters']
    roster = dict(lineup=[1,2,3,4,5], characters=[dict(id=i, **catalog[str(i)]) for i in list(map(int, catalog))[:10]])
    quality = dict(method='p2p', rtt=30, jitter=2, lost=1, delay=3)

    def path(key):
        return OUT / f'ranked-{RANKED.index(key)}-{side}.png'

    if side == 'pc':
        from launcher_ranked import RankedPanel, Standings, CharacterPicker
        from launcher_queue import QueuePrompt, ROUTES
        queue = app.ranked_queue
        queue.pump = lambda: None
        app.backend.account, app.backend.session = account, 'demo'
        app._account_text('Shinobi', tr('acct.profile'))
        app.acct_av.set(None, 'S')
        def local(win, work, done):
            if isinstance(win, RankedPanel):
                done((rating, None), None)
            elif isinstance(win, Standings):
                done(board, None)
            elif isinstance(win, CharacterPicker):
                if not win.rows:
                    done(parse_roster(roster), None)
        app._window_task = local
        app.open_ranked()
        panel = app.extra_view
        save(path('ranked'))
        panel.open_board()
        save(path('board'))
        panel.close_board()
        panel.open_picker()
        save(path('lineup'))
        panel.close_board()
        panel.select(0)
        def prompt(key, title, message, actions, default=0):
            dialog = QueuePrompt(queue, key, tr(title), message, [(tr(a), lambda: None) for a in actions], default)
            save(path(key))
            dialog.grab_release()
            dialog.destroy()
        prompt('join', 'battle.search', 'Prueba\n\n'+tr('queue.explain')+'\n\n'+tr('board.note.world'),
               ['controls.accept', 'controls.back'])
        prompt('offer', 'queue.offer', tr('queue.rival', rival='Genin')+'\n\n'+tr(
            'queue.metrics', route=ROUTES['p2p'], loss=5, **quality), ['controls.accept', 'social.reject'], 1)
        prompt('result', 'menu.ranked', tr('ft2.result', p1=3, p2=0, role='P1', pc=12, coins=6), ['controls.back'])
    else:
        hub = app.hub
        hub.timer.cancel()
        app.account.session, app.account.account = 'demo', account
        app.discord_verified = True
        app.run_job = lambda job, done: done(job())
        q = SimpleNamespace(state='idle', error=None, ticket=None, offer=None, searching=2,
                            season=dict(name='Prueba', state='active', official=False),
                            tick=lambda: None, now=lambda: 0, quality=quality, opponent_tier=1, deadline=10)
        hub.queue_factory = lambda: q
        def local(session, endpoint, body=None):
            assert body is None
            return {'me': rating, 'characters': roster, 'board': board}[endpoint.split('/')[2]]
        with patch('hub.request', side_effect=local), patch('queue_dialog.OfferAlert.prepare'), \
                patch('queue_dialog.OfferAlert.show'):
            for screen in ('ranked', 'board', 'lineup'):
                hub.go(screen)
                save(path(screen))
            hub.go('ranked')
            hub.open_queue()
            dialog = hub.queue_dialog
            export_popup(app, path('join'))
            q.state, q.offer = 'reserved', 'local'
            dialog.update()
            export_popup(app, path('offer'))
            dialog.end_series('UN6 FT3 · P1 · 3–0 · 12 PC · 6 monedas')
            export_popup(app, path('result'))
            dialog.close()


def profiles(side, app, save):
    from unittest.mock import patch
    from contextlib import ExitStack
    from i18n import tr
    names = ('Kakashi', 'Sasuke', 'Gaara', 'Haku', 'Hinata')
    stats = dict(total=40, wins=20, losses=20, rate=50, favorites=[
        dict(name=name, uses=10-i, wins=6-i, rate=(6-i)*100/(10-i)) for i, name in enumerate(names)])
    history = dict(page=1, pages=1, fights=[
        dict(date='2026-12-22T16:30:00+00:00', outcome='Victoria', rival=f'Rival {i}',
             event='UN6', players=[dict(name='Shinobi', character=name),
                                   dict(name=f'Rival {i}', character='Gaara')],
             score=dict(p1=2, p2=1, draws=0)) for i, name in enumerate(names[:3])])
    account = dict(nick='Shinobi', id=5, username='Shinobi')
    player = dict(name='Rival', status='active', id=19, avatar_url='')
    visitor = dict(player, nick='Rival', layout={}, private=False, stats=stats)
    invite = dict(id=7, name='Rival', game='UN6')

    def shot(key):
        save(OUT / f'profile-{PROFILE.index(key)}-{side}.png')

    with ExitStack() as stack:
        if side == 'pc':
            from launcher_social import PlayerMenu
            app.backend.account, app.backend.session = account, 'demo'
            app.players_panel.poll = lambda: None
            app.players_panel.load_visible = lambda: None
            app.players_panel.load_origins = lambda *_: None
            app.social_session = 'demo'
            app.players_panel.sync()
            app.players_panel.render([player])
            app._account_text(account['nick'], tr('acct.profile'))
            app.acct_av.set(None, account['nick'][0])
            app.ranked_queue.pump = lambda: None
            from launcher_account import FightHistory
            def local_task(win, work, done):
                if isinstance(win, FightHistory):
                    done(work(), None)
            app._window_task = local_task
            stack.enter_context(patch('launcher_account.api_call', return_value=history))
            for method in ('settings', 'load_stats', 'load_portraits', 'update_artwork'):
                stack.enter_context(patch('launcher_profile.ProfileView.'+method))
            app.open_account()
            view = app.profile_view
            view.stats, view.private = stats, False
            view.schedule()
            shot('profile')
            view.start_edit()
            shot('editor')
            view.edit = None
            app._open_history()
            shot('history')
            app._close_profile()
            app.open_account(visitor)
            shot('visitor')
            app._close_profile()
            menu = PlayerMenu(app.players_panel, player)
            shot('player')
            menu.games()
            shot('game')
            menu.close()
            menu = PlayerMenu(app.players_panel, incoming=invite)
            shot('invite')
            menu.close()
        else:
            from kivy.base import EventLoop
            from kivy.core.window import Window
            from kivy.uix.popup import Popup
            from kivy.uix.floatlayout import FloatLayout
            from navigation import controls
            hub = app.hub
            hub.timer.cancel()
            app.backdrop.source = str(hub.assets / 'menu1.png')
            app.character_art.source = ''
            app.account.session, app.account.account = 'demo', account
            app.discord_verified = True
            app.run_job = lambda job, done: done(job())
            def response(session, endpoint, body=None):
                if endpoint.startswith('history'):
                    return dict(stats=stats)
                if endpoint.startswith('ninja'):
                    return {}
                return dict(private=False, layout={}, players=[player])
            stack.enter_context(patch('hub.request', side_effect=response))
            stack.enter_context(patch('backend.history_portraits', return_value={}))
            stack.enter_context(patch('backend.visitor_art', return_value={}))
            stack.enter_context(patch('discord_auth.api_call', return_value=history))
            hub.home.device = 'keyboard'
            hub.home.battle.update_players(dict(players=[player]))
            for screen in ('profile', 'editor', 'history'):
                hub.go(screen)
                shot(screen)
            hub.visitor(player, visitor)
            shot('visitor')
            hub.go('home')
            hub.home.battle.view_player(player)

            def modal(key):
                return export_popup(app, OUT / f'profile-{PROFILE.index(key)}-android.png')

            dialog = modal('player')
            next(w for w in controls(dialog) if w.text == tr('social.challenge')).trigger_action(0)
            modal('game').dismiss(animation=False)
            hub.show_invite(invite)
            modal('invite').dismiss(animation=False)


def capture(side, directory):
    sys.path.insert(0, str(ROOT))
    os.environ.update(XDG_CONFIG_HOME=directory, XDG_DATA_HOME=directory, KIVY_HOME=directory)
    import socket
    from unittest.mock import patch
    with patch.object(socket.socket, 'connect', side_effect=OSError('offline')):
        if side == 'pc':
            import launcher
            launcher.launcher_gamepad.open_controller = lambda: None
            launcher.core.save_config = lambda *_: None
            app = launcher.Launcher()
            app.attributes('-zoomed', False)
            app.geometry('1920x852+0+0')

            def select(style):
                app.v['menu_style'].set(style)
                app._change_menu()

            def move(action):
                app._home_nav.navigate(action)

            def save(path):
                for _ in range(8):
                    app.update()
                    time.sleep(.04)
                subprocess.run(['import', '-window', str(app.winfo_id()), str(path)], check=True)
        else:
            os.environ.update(SDL_VIDEODRIVER='offscreen', KCFG_GRAPHICS_WIDTH='2436', KCFG_GRAPHICS_HEIGHT='1080')
            sys.path.insert(0, str(ROOT / 'mobile'))
            from kivy.base import EventLoop
            from kivy.core.window import Window
            from main import MobileApp
            app = MobileApp()
            app._user_data_dir = directory
            app.watch_host = lambda: None
            app.poll_p2p_rooms = lambda *_: False
            Window.size = (2436, 1080)
            root = app.build()
            Window.add_widget(root)
            root.size_hint = (None, None)
            root.size = (2436, 1080)

            def select(style):
                app.hub.style.text = 'Storm' if style == 'storm' else 'Acordeón'
                app.hub.home.device = 'keyboard'
                app.hub.home.show()

            def move(action):
                app.hub.home.navigate(action, 'keyboard')

            def save(path):
                for _ in range(8):
                    EventLoop.idle()
                assert tuple(root.size) == (2436, 1080), root.size
                root.export_to_png(str(path))

        if os.environ.get('CAPTURE_GROUP') in ('profile', 'ranked', 'events', 'collection', 'options'):
            capture_group = dict(ranked=ranked, profile=profiles, events=events, collection=collection, options=options)[os.environ['CAPTURE_GROUP']]
            capture_group(side, app, save)
            if side == 'pc':
                app.destroy()
            else:
                app.navigation.close()
            return
        if not os.environ.get('BATTLE_ONLY'):
            for style in STYLES:
                select(style)
                for index in range(9):
                    if index:
                        move('right' if index == 6 else 'down')
                    save(OUT / f'{style}-{index}-{side}.png')
        players = [dict(id=i, name=f'Ninja {i:02}', status=status, avatar_url='')
                   for i, status in enumerate(('active', 'playing', 'offline'), 1)]
        rooms = [dict(id=str(i), nick='P2P-S-Ninja', game='un6', ping=35, elapsed=135,
                      status='waiting' if i == 1 else 'playing', phase='fight',
                      players=dict(host=dict(nick=f'Ninja {i:02}'),
                                   guest=dict(nick='Rival') if i > 1 else {}))
                 for i in range(1, 6)]
        select('accordion')
        if side == 'pc':
            if not os.environ.get('BATTLE_ONLY'):
                app.update()
                move('down')
                move('left')
            app.players_panel.poll = lambda: None
            app.backend.session = app.social_session = 'sim'
            app.players_panel.load_origins = lambda *_: None
            app.players_panel.load_visible = lambda: None
            app.players_panel.sync()
            app.players_panel.render(players)
            app.backend.poll_rooms = lambda *args: None

            def change(screen):
                if screen == 'connection':
                    app._open_play('casual')
                elif screen == 'game':
                    app._toggle_transport('p2p')
                elif screen == 'actions':
                    app._choose_game('UN6')
                elif screen == 'rooms':
                    app.backend.online_rooms = rooms
                    app._find_match()
        else:
            app.hub.timer.cancel()
            app.account.session = 'sim'
            app.discord_verified = True
            battle = app.hub.home.battle
            battle.update_players(dict(players=players))

            def change(screen):
                if screen == 'connection':
                    battle.open()
                elif screen == 'game':
                    battle.choose('connection', 1)
                elif screen == 'actions':
                    battle.choose('game', 1)
                elif screen == 'rooms':
                    battle.step = 'rooms'
                    battle.action = 1
                    battle.rooms = rooms
                    battle.home.refresh()
        for index, screen in enumerate(BATTLE):
            change(screen)
            save(OUT / f'battle-{index}-{side}.png')
        if side == 'pc':
            app.destroy()
        else:
            app.navigation.close()


def compare():
    from PIL import Image
    OUT.mkdir(exist_ok=True, parents=True)
    sizes = dict(accordion=9, storm=9, battle=len(BATTLE), profile=len(PROFILE), ranked=len(RANKED), events=len(EVENTS), collection=len(COLLECTION), options=len(OPTIONS))
    groups = [key for key in sizes if os.environ.get(key.upper()+'_ONLY')] or list(sizes)
    for group in dict.fromkeys(key if key in ('ranked','profile','events','collection','options') else 'home' for key in groups):
        for side, python in [('pc', sys.executable), ('android', ROOT / 'mobile/.venv/bin/python')]:
            subprocess.run([python, __file__, side], check=True, cwd=ROOT, env=dict(os.environ, CAPTURE_GROUP=group))
    for style in groups:
        rows = sizes[style]
        sheet = Image.new('RGB', (1604, rows * 360), '#536075')
        for index in range(rows):
            for x, side in [(0, 'pc'), (804, 'android')]:
                with Image.open(OUT / f'{style}-{index}-{side}.png') as frame:
                    expected = (1920, 852) if side == 'pc' else (2436, 1080)
                    if frame.size != expected:
                        raise ValueError(f'{frame.filename}: {frame.size}, expected {expected}')
                    frame.thumbnail((800, 356), Image.Resampling.LANCZOS)
                    sheet.paste(frame, (x, index * 360))
        sheet.save(OUT / f'{style}.jpg', quality=94)
    if all((OUT / f'{style}.jpg').exists() for style in sizes):
        shutil.copyfile(Path(__file__).with_suffix('.html'), OUT / 'index.html')


if __name__ == '__main__':
    if len(sys.argv) == 1:
        compare()
    else:
        with tempfile.TemporaryDirectory() as directory:
            capture(sys.argv[1], directory)
