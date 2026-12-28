"""Explicit export to shared Downloads. Does not alter the emulator."""
import hashlib
import os

if __package__:
    from .backend import state_slot
    from .mobile_locale import tr
else:
    from backend import state_slot
    from mobile_locale import tr


RELATIVE_PATH = 'Download/NarutoNetplay/'
STATE_NAMES = {'un5': 'UN5-Netplay.p2s', 'un6': 'UN6-Netplay-original.p2s'}


def stream_tag(stream):
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
        digest.update(chunk)
    return digest.hexdigest()


def publish_state(source, filename, *, create_only=False):
    """Return (shared directory, changed); no emulator permissions are required."""
    from jnius import autoclass
    Build = autoclass('android.os.Build$VERSION')
    if Build.SDK_INT < 29:
        raise RuntimeError(tr('Guardar en Descargas requiere Android 10 o posterior.'))
    Downloads = autoclass('android.provider.MediaStore$Downloads')
    Values = autoclass('android.content.ContentValues')
    String = autoclass('java.lang.String')
    ContentUris = autoclass('android.content.ContentUris')
    Environment = autoclass('android.os.Environment')
    Activity = autoclass('org.kivy.android.PythonActivity')
    Service = autoclass('org.kivy.android.PythonService')
    context = Service.mService or Activity.mActivity
    resolver = context.getContentResolver()
    collection = Downloads.EXTERNAL_CONTENT_URI
    cursor = resolver.query(collection, ['_id'], '_display_name=? AND relative_path=?',
                            [filename, RELATIVE_PATH], None)
    uri = None
    try:
        if cursor is not None and cursor.moveToFirst():
            uri = ContentUris.withAppendedId(collection, cursor.getLong(0))
    finally:
        if cursor is not None:
            cursor.close()
    with open(source, 'rb') as incoming:
        expected = stream_tag(incoming)

    def tag_uri(target):
        descriptor = resolver.openFileDescriptor(target, 'r')
        if descriptor is None:
            raise OSError(tr('No se pudo leer el estado compartido.'))
        try:
            fd = descriptor.detachFd()
            with os.fdopen(fd, 'rb') as exported:
                return stream_tag(exported)
        finally:
            descriptor.close()

    shared = str(Environment.getExternalStorageDirectory().getAbsolutePath()) + '/' + RELATIVE_PATH.rstrip('/')
    if uri is not None and tag_uri(uri) == expected:
        return shared, False
    if create_only and uri is not None:
        raise FileExistsError(filename)
    created = uri is None
    if created:
        values = Values()
        values.put('_display_name', String(filename))
        values.put('mime_type', String('application/zip' if filename.endswith('.zip') else 'application/octet-stream'))
        values.put('relative_path', String(RELATIVE_PATH))
        values.put('is_pending', autoclass('java.lang.Integer')(1))
        uri = resolver.insert(collection, values)
        if uri is None:
            raise OSError(tr('Android no permitió guardar el estado en Descargas.'))
    try:
        descriptor = resolver.openFileDescriptor(uri, 'rwt')
        if descriptor is None:
            raise OSError(tr('No se pudo abrir el destino del estado.'))
        try:
            with os.fdopen(descriptor.detachFd(), 'wb') as target, open(source, 'rb') as incoming:
                for chunk in iter(lambda: incoming.read(1024 * 1024), b''):
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
        finally:
            descriptor.close()
        if tag_uri(uri) != expected:
            raise OSError(tr('El estado guardado en Descargas no pasó la verificación.'))
        values = Values()
        values.put('is_pending', autoclass('java.lang.Integer')(0))
        if not resolver.update(uri, values, None, None):
            raise OSError('MediaStore')
        if create_only:
            cursor = resolver.query(uri, ['_display_name'], None, None, None)
            if cursor is None:
                raise OSError('MediaStore')
            try:
                if not cursor.moveToFirst() or cursor.getString(0) != filename:
                    raise FileExistsError(filename)
            finally:
                cursor.close()
    except BaseException:
        # Never leave a partial file that the emulator could mistake for a state.
        resolver.delete(uri, None, None)
        raise
    return shared, True


def download_state(directory, game, *, expected_state_tag=None):
    if __package__:
        from .host import prepare_files
    else:
        from host import prepare_files
    slot = state_slot(game)
    options = {'expected_state_tag': expected_state_tag} if expected_state_tag is not None else {}
    state, _ = prepare_files(directory, game, **options)
    name = STATE_NAMES[game]
    folder, changed = publish_state(state, name)
    message = tr('Estado guardado: {path}') if changed else tr('Estado existente verificado: {path}')
    instructions = tr('Instálalo en el slot {slot} de ARMSX2.', slot=slot)
    return tr(message, path=folder + '/' + name) + '\n' + instructions + ' ' + tr('La descarga no modifica el emulador.')


def catalog_url(game, kind):
    from koth_client import DEFAULT_URL, game_downloads
    from urllib.parse import urlsplit
    from i18n import tr as translate
    if game not in STATE_NAMES or kind not in ('rom_url', 'bios_url'):
        raise ValueError(translate('games.links_failed'))
    url = game_downloads(DEFAULT_URL).get(game, {}).get(kind)
    if not url:
        raise ValueError(translate('games.pending_links'))
    parts = urlsplit(url)
    if parts.scheme != 'https' or not parts.hostname or parts.username is not None:
        raise ValueError(translate('games.links_failed'))
    return url


def save_bios(game, data, document=None):
    """Create a new download, or write to a user-selected Android document."""
    from jnius import autoclass
    from i18n import tr as translate
    resolver = autoclass('org.kivy.android.PythonActivity').mActivity.getContentResolver()
    if document is not None:
        if not document.startswith('content://'):
            raise ValueError(translate('games.bios_invalid'))
        uri = autoclass('android.net.Uri').parse(document)
    else:
        if autoclass('android.os.Build$VERSION').SDK_INT < 29:
            raise RuntimeError(tr('Guardar en Descargas requiere Android 10 o posterior.'))
        values = autoclass('android.content.ContentValues')()
        string = autoclass('java.lang.String')
        integer = autoclass('java.lang.Integer')
        values.put('_display_name', string(game.upper() + '-BIOS.bin'))
        values.put('mime_type', string('application/octet-stream'))
        values.put('relative_path', string(RELATIVE_PATH))
        values.put('is_pending', integer(1))
        downloads = autoclass('android.provider.MediaStore$Downloads')
        uri = resolver.insert(downloads.EXTERNAL_CONTENT_URI, values)
        if uri is None:
            raise OSError('MediaStore')
    try:
        descriptor = resolver.openFileDescriptor(uri, 'w')
        if descriptor is None:
            raise OSError('Android')
        try:
            with os.fdopen(descriptor.detachFd(), 'wb') as output:
                output.write(data)
        finally:
            descriptor.close()
        if document is None:
            values.clear()
            values.put('is_pending', integer(0))
            if not resolver.update(uri, values, None, None):
                raise OSError('MediaStore')
    except Exception:
        if document is None:
            resolver.delete(uri, None, None)
        raise
    # MediaStore and the system picker can rename a duplicate automatically.
    from contextlib import suppress
    name = ''
    # Some providers allow writing the document but not querying metadata.
    # A successful write must not prompt a second download in that case.
    with suppress(Exception):
        cursor = resolver.query(uri, ['_display_name'], None, None, None)
        if cursor is not None:
            try:
                if cursor.moveToFirst():
                    name = cursor.getString(0) or ''
            finally:
                cursor.close()
    location = ('Descargas/NarutoNetplay/' + name) if document is None else (name or document)
    return translate('games.bios_saved', path=location)
