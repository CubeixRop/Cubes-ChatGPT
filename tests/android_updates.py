"""Exercise WorkManager, verification and the Android package installer on a disposable AVD."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import threading
from time import monotonic

from android_mobile import APP, adb, click, find, launch, screen, screenshot, sidebar, tap, ui

BASE = 'http://127.0.0.1:18763'
VERSION = '1.2.4'
CODE = 10204
NAME = f'Cube-GPT-{VERSION}-android-arm64.apk'
PATH = f'/download/v{VERSION}/{NAME}'


def prepare(project, signer):
    # Only the last, disposable debug build gets the lower version, local source and CI debug pin.
    # The standard debug APK and unsigned release have already been built and uploaded.
    import re
    assert re.fullmatch('[a-f0-9]{64}', signer)
    gradle = project / 'build.gradle.kts'
    content = gradle.read_text(encoding='utf8')
    assert f'versionCode = {CODE}' in content and f'versionName = "{VERSION}"' in content
    gradle.write_text(content.replace(f'versionCode = {CODE}', 'versionCode = 10203')
                      .replace(f'versionName = "{VERSION}"', 'versionName = "1.2.3"'), encoding='utf8')
    debug = project / 'src/debug'
    values = debug / 'res/values'
    values.mkdir(parents=True, exist_ok=True)
    (values / 'updates.xml').write_text(f'''<resources>
        <string name="update_feed" translatable="false">{BASE}/releases</string>
        <string name="update_assets" translatable="false">{BASE}/download</string>
        <string name="update_certificate" translatable="false">{signer}</string>
    </resources>''', encoding='utf8')
    (debug / 'AndroidManifest.xml').write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android"
        xmlns:tools="http://schemas.android.com/tools">
        <application android:usesCleartextTraffic="true" tools:replace="android:usesCleartextTraffic"/>
    </manifest>''', encoding='utf8')


def wait_for(predicate, description, seconds=55):
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        nodes = ui()
        if predicate(nodes):
            return nodes
    raise AssertionError(f'{description}: {[n["text"] for n in nodes if n["text"]][:20]}')


def settings(nodes):
    click(sidebar(nodes), 'Customize')
    return screen('Automatic updates', 'Check for updates', 'Back')


def test_update(previous, current):
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1'
    raw = current.read_bytes()
    requests = []
    mode = 'damaged'

    class Releases(BaseHTTPRequestHandler):
        def do_GET(self):
            assert not self.headers.get('Authorization') and not self.headers.get('Cookie')
            requests.append(self.path)
            if self.path == '/releases':
                asset = {'name': NAME, 'browser_download_url': BASE + PATH, 'size': len(raw),
                         'digest': 'sha256:' + hashlib.sha256(raw).hexdigest(), 'state': 'uploaded'}
                def release(v, **args):
                    data = {**asset, 'name': NAME.replace(VERSION, v),
                            'browser_download_url': BASE + PATH.replace(VERSION, v)}
                    return dict({'tag_name': 'v' + v, 'draft': False, 'prerelease': False,
                                 'assets': [data]}, **args)
                releases = [release('1.2.7', draft=True), release('1.2.8', prerelease=True),
                            release('1.3.0', assets=[{**asset, 'name': 'windows.exe'}]),
                            release('1.2.5', assets=[{**asset, 'name': NAME.replace(VERSION, '1.2.5'),
                                                      'browser_download_url': 'https://example.invalid/file.apk'}]),
                            release('1.2.3'), release('1.2.2')]
                if mode != 'current':
                    releases.append(release(VERSION))
                body = json.dumps(releases).encode()
            elif self.path == PATH:
                body = raw if mode != 'damaged' else raw[:-1] + bytes([raw[-1] ^ 1])
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(('127.0.0.1', 18763), Releases)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    adb('reverse', 'tcp:18763', 'tcp:18763')
    try:
        adb('shell', 'wm', 'dismiss-keyguard')
        assert 'Success' in adb('install', '-r', str(previous))
        assert 'versionCode=10203 ' in adb('shell', 'dumpsys', 'package', APP)
        settings(launch('Ask ChatGPT'))
        failed = wait_for(lambda ns: find(ns, 'Update check or verification failed. Try again.'), 'reject modified bytes')
        assert requests == ['/releases', PATH] and not find(failed, 'Install 1.2.4')
        assert not adb('shell', 'run-as', APP, 'ls', 'cache/updates')
        print('PASS: automatic startup discovery selects stable Android only; damaged APK rejected and deleted')
        mode = 'current'
        click(failed, 'Check for updates')
        current_page = wait_for(lambda ns: find(ns, 'You’re up to date.'), 'ignore older or non-Android releases')
        assert requests.count(PATH) == 1
        click(current_page, 'Automatic updates')
        off = screen('Automatic updates', 'Back')
        assert find(off, 'Automatic updates')['checked'] == 'false'
        mode = 'good'
        # Move the previous success outside the throttle window, then prove opt-out survives restart.
        adb('shell', 'am', 'force-stop', APP)
        adb('shell', 'run-as', APP, 'sed', '-i', "'s/checkedAt/expiredAt/g'", 'shared_prefs/android-updates.xml')
        off = settings(launch('Ask ChatGPT'))
        assert find(off, 'Automatic updates')['checked'] == 'false' and requests.count('/releases') == 2
        click(off, 'Automatic updates')
        ready = wait_for(lambda ns: find(ns, 'Install 1.2.4'), 'auto download when re-enabled')
        assert requests.count(PATH) == 2
        screenshot('17-updates-verified')
        click(ready, 'Back')
        click(screen('Install 1.2.4', 'Later'), 'Later')
        nodes = launch('Ask ChatGPT')
        assert not find(nodes, 'Install 1.2.4') and requests.count('/releases') == 3
        click(nodes, 'Model effort: Auto')
        from android_mobile import set_effort
        set_effort(screen('Model effort slider'), .25, 'Medium')
        adb('shell', 'input', 'keyevent', 'BACK')
        nodes = settings(screen('Open sidebar', 'Model effort: Medium'))
        assert find(nodes, 'Install 1.2.4') and requests.count(PATH) == 2
        print('PASS: manual current check, opt-out, automatic download, signer verification, Later and cache reuse')
        # The disposable AVD grants the per-source permission. The test still confirms Android's own installer.
        adb('shell', 'appops', 'set', APP, 'REQUEST_INSTALL_PACKAGES', 'allow')
        click(nodes, 'Install 1.2.4')
        def installer(ns):
            return next((n for n in ns if 'packageinstaller' in n['package'] and
                         n['text'].lower() in ('install', 'update') and n['enabled'] == 'true'), None)
        install = wait_for(installer, 'Android install confirmation')
        screenshot('18-android-installer')
        tap(installer(install))
        wait_for(lambda ns: 'versionCode=10204 ' in adb('shell', 'dumpsys', 'package', APP), 'system package replacement', 85)
        nodes = launch('Model effort: Medium', 'Ask ChatGPT')
        assert not find(nodes, 'Install 1.2.4')
        settings(nodes)
        screen('Cube GPT 1.2.4', 'Check for updates')
        print('PASS: Android installer upgraded 10203 to 10204 in place and retained the original per-chat setting')
    except Exception:
        screenshot('update-failure')
        print('Update fixture requests:', requests)
        print(adb('logcat', '-b', 'crash', '-d', '-t', '45'))
        raise
    finally:
        server.shutdown()
        server.server_close()
        adb('reverse', '--remove', 'tcp:18763')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare', 'verify'])
    parser.add_argument('first', type=Path)
    parser.add_argument('second')
    args = parser.parse_args()
    if args.action == 'prepare':
        prepare(args.first, args.second)
    else:
        test_update(args.first, Path(args.second))
