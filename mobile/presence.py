"""Keep a signed-in Android player busy while ARMSX2 owns the foreground."""
import threading


def announce_playing(stop):
    from appdata import load_session
    from discord_auth import AccountError, api_call
    from koth_client import DEFAULT_URL

    session, _ = load_session()
    while session and not stop.is_set():
        try:
            api_call(DEFAULT_URL, 'POST', '/api/netplay/social/', {'action': 'poll', 'playing': True},
                     extra_headers={'X-Netplay-Session': session}, follow_redirects=False, timeout=4)
        except AccountError as error:
            if error.code in (401, 403):
                return
        if stop.wait(6) or load_session()[0] != session:
            return


def start_presence():
    stop = threading.Event()
    threading.Thread(target=announce_playing, args=(stop,), daemon=True, name='community-presence').start()
    return stop
