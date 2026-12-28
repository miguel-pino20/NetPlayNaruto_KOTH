"""Prepare one original ARMSX2 slot, with no access to the emulator's private data."""
import hashlib
import os
import shutil
import tempfile
import zipfile
from contextlib import suppress
from pathlib import Path

if __package__:
    from .backend import state_slot
    from .host import GAMES, prepare_files
    from .downloads import publish_state
else:
    from backend import state_slot
    from host import GAMES, prepare_files
    from downloads import publish_state

SERIAL = {'un5': 'SLES-55605', 'un6': 'SLUS-55606'}


def state_name(game):
    slot = state_slot(game) - 1
    return f'{SERIAL[game]} ({GAMES[game]}).{slot:02d}.p2s'


def digest(stream):
    result = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
        result.update(chunk)
    return result.hexdigest()


def restore_archive(source, game):
    """ARMSX2 BackupManager schema 1. Include no preferences or memory cards."""
    entry = 'files/sstates/' + state_name(game)
    with tempfile.TemporaryDirectory(dir=source.parent) as folder:
        path = Path(folder) / 'restore.zip'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr(zipfile.ZipInfo('armsx2-backup.json'), b'{"schemaVersion":1}')
            with source.open('rb') as incoming, archive.open(zipfile.ZipInfo(entry), 'w') as output:
                shutil.copyfileobj(incoming, output, 1024 * 1024)
        with zipfile.ZipFile(path) as archive, source.open('rb') as original, archive.open(entry) as saved:
            if digest(saved) != digest(original):
                raise OSError('ZIP')
        with path.open('rb') as stream:
            name = f'ARMSX2-{game.upper()}-{digest(stream)[:16]}.zip'
        publish_state(path, name, create_only=True)
        return name


class StateTree:
    """Short-lived access to a folder selected via Android's document picker."""
    def __init__(self, tree_uri):
        from jnius import autoclass
        if not tree_uri.startswith('content://'):
            raise ValueError('URI')
        self.resolver = autoclass('org.kivy.android.PythonActivity').mActivity.getContentResolver()
        self.docs = autoclass('android.provider.DocumentsContract')
        self.tree = autoclass('android.net.Uri').parse(tree_uri)
        self.root_id = self.docs.getTreeDocumentId(self.tree)
        self.root = self.docs.buildDocumentUriUsingTree(self.tree, self.root_id)
        if self.name(self.root) != 'sstates':
            raise ValueError('sstates')

    def name(self, uri):
        cursor = self.resolver.query(uri, ['_display_name'], None, None, None)
        if cursor is None:
            raise OSError('query')
        try:
            return cursor.getString(0) if cursor.moveToFirst() else None
        finally:
            cursor.close()

    def find(self, filename):
        children = self.docs.buildChildDocumentsUriUsingTree(self.tree, self.root_id)
        cursor = self.resolver.query(children, ['document_id', '_display_name'], None, None, None)
        if cursor is None:
            raise OSError('query')
        try:
            while cursor.moveToNext():
                if cursor.getString(1) == filename:
                    return self.docs.buildDocumentUriUsingTree(self.tree, cursor.getString(0))
        finally:
            cursor.close()

    def open(self, uri, mode):
        handle = self.resolver.openFileDescriptor(uri, mode)
        if handle is None:
            raise OSError('open')
        try:
            return os.fdopen(handle.detachFd(), mode+'b')
        finally:
            handle.close()

    def create(self, name):
        uri = self.docs.createDocument(self.resolver, self.root, 'application/octet-stream', name)
        if uri is None:
            raise OSError('create')
        return uri

    def delete(self, uri):
        self.docs.deleteDocument(self.resolver, uri)


def install(tree, source, game):
    """Verify an existing slot or create a new one. Never open an existing slot for writing."""
    name = state_name(game)
    with source.open('rb') as stream:
        expected = digest(stream)
    existing = tree.find(name)
    if existing is not None:
        with tree.open(existing, 'r') as stream:
            return 'verified' if digest(stream) == expected else 'occupied'
    created = tree.create(name)
    try:
        if tree.name(created) != name:
            raise OSError('rename')
        with tree.open(created, 'w') as output, source.open('rb') as incoming:
            shutil.copyfileobj(incoming, output, 1024 * 1024)
        with tree.open(created, 'r') as stream:
            if digest(stream) != expected:
                raise OSError('verify')
    except Exception:
        with suppress(Exception):
            tree.delete(created)
        raise
    return 'installed'


def prepare_slot(directory, game, uri, *, cancelled=None):
    tree = StateTree(uri) if uri else None
    source, _ = prepare_files(directory, game)
    if cancelled and cancelled():
        return None
    return install(tree, source, game) if tree else restore_archive(source, game)
