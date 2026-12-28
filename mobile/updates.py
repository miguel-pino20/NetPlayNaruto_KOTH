"""GitHub downloads share PC verification; installation belongs to Android."""
from pathlib import Path
import os
import tempfile
import threading
import time


if __package__:
    from .mobile_locale import tr
else:
    from mobile_locale import tr


def session_starting(state, now=None):
    updated = state.get('time')
    now = time.time() if now is None else now
    return state.get('phase') == 'starting' and isinstance(updated, (int, float)) and now - updated < 4


def session_blocks_install(state, service_running, *, now=None):
    """The launcher service owns matches. ARMSX2 can stay open independently."""
    phase = state.get('phase')
    if phase in ('stopped', 'error'):
        return False
    if service_running or session_starting(state, now):
        return True
    # Allow for a transient gap in Android's running-service list.
    updated = state.get('time')
    now = time.time() if now is None else now
    return (phase in ('preparing', 'waiting', 'playing', 'stopping')
            and isinstance(updated, (int, float)) and now - updated < 12)


def download_update(directory, release):
    from updater import download_release, asset_url_allowed, UpdateError
    from release_info import REPOSITORY, ASSET_NAMES
    if (release.asset_name != ASSET_NAMES['android'] or
            not asset_url_allowed(release.asset_url, REPOSITORY) or
            not asset_url_allowed(release.checksum_url, REPOSITORY)):
        raise UpdateError(tr('La actualización no corresponde al APK del repositorio configurado.'))
    folder = Path(directory) / 'updates'
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temporary:
        target = folder / 'latest.apk'
        payload, _ = download_release(release, Path(temporary), 'android', lambda *_: None,
                                      threading.Event(), cached=target)
        if payload != target:
            os.replace(payload, target)
    return target


def install_update(directory):
    from jnius import autoclass
    if not (Path(directory) / 'updates/latest.apk').is_file():
        raise ValueError(tr('Descarga primero la actualización.'))
    activity = autoclass('org.kivy.android.PythonActivity').mActivity
    Intent, Uri = autoclass('android.content.Intent'), autoclass('android.net.Uri')
    if not activity.getPackageManager().canRequestPackageInstalls():
        Settings = autoclass('android.provider.Settings')
        activity.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                      Uri.parse('package:' + activity.getPackageName())))
        return tr('Permite instalar desde Naruto Netplay, vuelve y pulsa Instalar actualización.')
    uri = Uri.parse('content://org.un5.narutonetplay.updates/update.apk')
    intent = Intent(Intent.ACTION_VIEW)
    intent.setDataAndType(uri, 'application/vnd.android.package-archive')
    intent.setClipData(autoclass('android.content.ClipData').newRawUri(tr('Actualización'), uri))
    intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    activity.startActivity(intent)
    return tr('Confirma la actualización en el instalador de Android.')
