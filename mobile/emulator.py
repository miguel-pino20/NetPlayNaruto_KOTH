"""Android document grants and the read-only ARMSX2 preflight."""
from contextlib import suppress

PACKAGES = ('come.nanodata.armsx2', 'com.armsx2', 'com.armsx2.nightly')
PICK_GAME = 5813
SAVE_BIOS = 5814
PICK_STATES = 5812


def probe(slot):
    """Return None if unreachable, '' if idle, otherwise the active game's CRC."""
    from pine import Pine, PineError
    client = Pine(slot=int(slot), timeout=1.5, transport='tcp')
    try:
        client.connect()
        status = client.status()
        if status == 2:
            return ''
        if status in (0, 1):
            return client.game_crc()
        return None
    except (OSError, PineError):
        return None
    finally:
        client.close()


def check_document(uri, name):
    if not isinstance(uri, str) or not uri.startswith('content://'):
        raise ValueError('El selector no devolvió un documento válido.')
    if not isinstance(name, str) or not name.lower().endswith(('.iso', '.chd')):
        raise ValueError('Selecciona un archivo ISO o CHD.')


class AndroidEmulator:
    picker = None

    @staticmethod
    def activity():
        from jnius import autoclass
        return autoclass('org.kivy.android.PythonActivity').mActivity

    def intent(self, uri=None):
        from jnius import autoclass
        manager = self.activity().getPackageManager()
        for package in PACKAGES:
            launcher = manager.getLaunchIntentForPackage(package)
            if launcher is None:
                continue
            if not uri:
                return launcher
            Intent = autoclass('android.content.Intent')
            data = autoclass('android.net.Uri').parse(uri)
            view = Intent(Intent.ACTION_VIEW, data)
            view.setClassName(package, 'com.armsx2.Main')
            view.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            if view.resolveActivityInfo(manager, 0) is not None:
                return view
            raise ValueError('Esta versión de ARMSX2 requiere abrir el juego manualmente.')
        raise ValueError('No se detectó ARMSX2. Comprueba su instalación.')

    def open(self, intent):
        self.activity().startActivity(intent)

    def overlay_allowed(self):
        from jnius import autoclass
        return autoclass('android.provider.Settings').canDrawOverlays(self.activity())

    def overlay_settings(self):
        from jnius import autoclass
        activity = self.activity()
        intent = autoclass('android.content.Intent')
        uri = autoclass('android.net.Uri').parse('package:' + activity.getPackageName())
        settings = autoclass('android.provider.Settings')
        activity.startActivity(intent(settings.ACTION_MANAGE_OVERLAY_PERMISSION, uri))

    def document(self, uri, *, persist=False):
        from jnius import autoclass
        resolver = self.activity().getContentResolver()
        parsed = autoclass('android.net.Uri').parse(uri)
        if parsed.getScheme() != 'content':
            raise ValueError('El archivo debe elegirse desde el selector de Android.')
        cursor = resolver.query(parsed, ['_display_name'], None, None, None)
        if cursor is None:
            raise ValueError('Archivo no disponible.')
        try:
            name = cursor.getString(0) if cursor.moveToFirst() else None
        finally:
            cursor.close()
        check_document(uri, name)
        handle = resolver.openFileDescriptor(parsed, 'r')
        if handle is None:
            raise ValueError('No se puede leer el juego.')
        handle.close()
        if persist:
            resolver.takePersistableUriPermission(parsed, 1)
        return name

    def release(self, uri):
        from jnius import autoclass
        parsed = autoclass('android.net.Uri').parse(uri)
        with suppress(Exception):
            self.activity().getContentResolver().releasePersistableUriPermission(parsed, 1)

    def cancel_picker(self):
        if self.picker:
            from android import activity
            activity.unbind(on_activity_result=self.picker)
            self.picker = None

    def pick(self, callback):
        from jnius import autoclass
        Intent = autoclass('android.content.Intent')
        intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.setType('*/*')
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION)
        self._select(intent, PICK_GAME, callback)

    def pick_states(self, callback):
        from jnius import autoclass
        Intent = autoclass('android.content.Intent')
        intent = Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
        self._select(intent, PICK_STATES, callback)

    def save_bios(self, filename, callback):
        from jnius import autoclass
        Intent = autoclass('android.content.Intent')
        intent = Intent(Intent.ACTION_CREATE_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.setType('application/octet-stream')
        intent.putExtra(Intent.EXTRA_TITLE, filename)
        self._select(intent, SAVE_BIOS, callback)

    def _select(self, intent, request_code, callback):
        from android import activity
        from kivy.clock import Clock
        if self.picker:
            raise ValueError('Ya hay un selector abierto.')

        def result(code, status, data):
            if code != request_code:
                return
            selected = data.getData() if status == -1 and data else None
            uri = selected.toString() if selected else None

            def finish(_):
                if self.picker is result:
                    self.cancel_picker()
                    callback(uri)
            Clock.schedule_once(finish)

        self.picker = result
        activity.bind(on_activity_result=result)
        try:
            self.activity().startActivityForResult(intent, request_code)
        except Exception:
            self.cancel_picker()
            raise
