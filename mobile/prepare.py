"""Stage only mobile sources and their existing shared dependencies."""
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHARED = ('i18n.py', 'profile_summary.py', 'ranked_roster.py', 'ranked_protocol.py', 'un6_trial.py', 'un6_selection.py', 'launcher_probe.py', 'launcher_gamepad.py', 'pine.py', 'appdata.py', 'discord_auth.py', 'koth_client.py', 'hill.py', 'spectator.py',
          'updater.py', 'release_info.py', 'core_link.py', 'node.py', 'wire.py', 'pvp_restart.py', 'netplay.py', 'scoreboard.py', 'chars_un6.json', 'netlink.py', 'nat_check.py', 'nat_pmp.py', 'ipv6_link.py', 'statesync.py', 'rooms.py', 'zerotier_networks.py')
APPEARANCE = ('aldeas/symbols.json', 'naruto_mascot.png', 'characters/sasuke.png', 'characters/kakashi.png',
              'background/characters/naruto.jpg', 'background/characters/sasuke.jpg',
              'background/characters/kakashi.jpg', 'background/characters/shikamaru.jpg')


def prepare():
    import importlib.util
    spec = importlib.util.spec_from_file_location('shared_release', ROOT / 'release_info.py')
    release = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(release)
    import re
    config = HERE / 'buildozer.spec'
    config.write_text(re.sub(r'^android.numeric_version = .*$',
                            'android.numeric_version = ' + str(release.ANDROID_VERSION_CODE),
                            config.read_text(), flags=re.MULTILINE))
    target = HERE / 'build' / 'app'
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for name in SHARED:
        shutil.copy2(ROOT / name, target / name)
    for name in ('main.py', 'emulator.py', 'arms_setup.py', 'diagnostics.py', 'preflight.py', 'battle.py', 'room_table.py', 'community_art.py', 'home.py', 'navigation.py', 'profile_view.py', 'profile_editor.py', 'hub.py', 'lineup.py', 'standings.py', 'ranked_queue.py', 'ranked_series.py', 'queue_dialog.py', 'mobile_locale.py', 'backend.py', 'koth.py', 'koth_menu.py', 'tournament_menu.py', 'missions.py', 'host.py', 'host_service.py', 'presence.py', 'floating.py', 'downloads.py', 'updates.py'):
        shutil.copy2(HERE / name, target / name)
    shutil.copy2(ROOT / "appimage" / "un5-netplay.png", target / "un5-netplay.png")
    import subprocess
    import sys
    # Generate desktop lettering with the host Python (Pillow and Tk), never on Android.
    python = Path(sys.base_prefix) / 'bin/python3'
    subprocess.run([str(python), str(HERE / 'render_home.py')], check=True)
    shutil.copytree(HERE / 'build/home_art', target / 'home_art')
    shutil.copytree(ROOT / 'assets/ranks', target / 'assets/ranks')
    banners = ('menu1', 'competitivo_5_aldeas', 'monte_myoboku', 'torneo_1', 'misiones',
               'coleccion', 'tienda', 'inventario', 'juegos')
    for name in APPEARANCE + tuple('Banner_Menu/' + stem + '.png' for stem in banners):
        destination = target / 'assets' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / 'assets' / name, destination)
    # Manifest-only Android library merged by Gradle; Java comes from android.add_src.
    import io
    import zipfile
    jar = io.BytesIO()
    with zipfile.ZipFile(jar, 'w'):
        pass
    with zipfile.ZipFile(HERE / 'build' / 'update-provider.aar', 'w') as library:
        library.write(HERE / 'android_update_provider.xml', 'AndroidManifest.xml')
        library.writestr('classes.jar', jar.getvalue())
        library.writestr('R.txt', '')
    return target


if __name__ == '__main__':
    print(prepare())
