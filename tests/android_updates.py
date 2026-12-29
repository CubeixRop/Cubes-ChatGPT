"""Exercise launch checks, verification and the Android package installer on a disposable AVD."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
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
        <string name="update_fallback" translatable="false">{BASE}/fallback</string>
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
            if self.path == '/releases' and mode == 'limited':
                self.send_error(403, 'Anonymous quota exceeded')
                return
            if self.path in ('/releases', '/fallback'):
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
        mode = 'limited'
        # Disabled launches must not hit the release feed. Enabling affects the next launch.
        off = settings(launch('Ask ChatGPT'))
        assert find(off, 'Automatic updates')['checked'] == 'false' and requests.count('/releases') == 2
        click(off, 'Automatic updates')
        on = screen('Automatic updates', 'Check for updates')
        assert find(on, 'Automatic updates')['checked'] == 'true'
        assert requests.count('/releases') == 2
        settings(launch('Ask ChatGPT'))
        ready = wait_for(lambda ns: find(ns, 'Install 1.2.4'), 'auto download on next launch')
        assert requests == ['/releases', PATH, '/releases', '/releases', '/fallback', PATH], requests
        print('PASS: GitHub rate limit recovered via fallback; verified the same APK identity')
        mode = 'good'
        screenshot('17-updates-verified')
        click(ready, 'Back')
        click(screen('Install 1.2.4', 'Later'), 'Later')
        nodes = launch('Ask ChatGPT')
        assert not find(nodes, 'Install 1.2.4')
        wait_for(lambda ns: requests.count('/releases') == 4 and find(ns, 'Model effort: Auto'),
                 'launch rechecks immediately after success, without re-downloading the cached APK')
        adb('shell', 'am', 'start', '-a', 'android.settings.SETTINGS')
        wait_for(lambda ns: any(n['package'] == 'com.android.settings' for n in ns), 'leave app')
        adb('shell', 'input', 'keyevent', 'BACK')
        nodes = screen('Open sidebar', 'Model effort: Auto')
        assert not find(nodes, 'Install 1.2.4') and requests.count('/releases') == 4
        print('PASS: launch-only checks, immediate cold relaunch, no cooldown or extra check on resume')
        click(nodes, 'Model effort: Auto')
        from android_mobile import set_effort
        set_effort(screen('Model effort slider'), .25, 'Medium')
        adb('shell', 'input', 'keyevent', 'BACK')
        nodes = settings(screen('Open sidebar', 'Model effort: Medium'))
        nodes = wait_for(lambda ns: find(ns, 'Install 1.2.4'), 'cached verified update')
        assert requests.count(PATH) == 2 and requests.count('/releases') == 4
        print('PASS: manual current check, opt-out, automatic download, signer verification, Later and cache reuse')
        # Exercise Android Settings instead of changing app-ops under a running process.
        # On Android 11 a permission change can restart the source app.
        def permission(ns):
            return find(ns, 'Allow from this source', 'com.android.settings')

        click(nodes, 'Install 1.2.4')
        prompt = wait_for(permission, 'install permission for Cube GPT')
        assert find(prompt, 'Cube GPT', 'com.android.settings')
        screenshot('17a-install-permission')
        adb('shell', 'input', 'keyevent', 'BACK')
        nodes = screen('Install 1.2.4', 'Check for updates')
        assert requests.count('/releases') == 4 and 'versionCode=10203 ' in adb('shell', 'dumpsys', 'package', APP)
        click(nodes, 'Install 1.2.4')
        prompt = wait_for(permission, 'second permission prompt after declining')
        before_grant = adb('shell', 'pidof', APP)
        tap(permission(prompt))
        wait_for(lambda ns: any(n['package'] == 'com.android.settings' and n['checked'] == 'true'
                                for n in ns), 'allow installs from Cube GPT')
        adb('shell', 'input', 'keyevent', 'BACK')
        print('PASS: declined and then granted per-source install permission in Android Settings')

        def installer(ns):
            return next((n for n in ns if 'packageinstaller' in n['package'] and
                         n['text'].lower() in ('install', 'update') and n['enabled'] == 'true'), None)
        install = wait_for(installer, 'Android install confirmation')
        assert requests.count(PATH) == 2 and requests.count('/releases') == 4, requests
        print('PASS: resumed the selected APK without a new check or download; process restarted:',
              before_grant != adb('shell', 'pidof', APP))
        screenshot('18-android-installer')
        tap(installer(install))
        def installed_open(ns):
            return next((n for n in ns if 'packageinstaller' in n['package'] and
                         n['text'] == 'Open' and n['enabled'] == 'true'), None)

        finished = wait_for(installed_open, 'Android installer success', 85)
        assert f'versionCode={CODE} ' in adb('shell', 'dumpsys', 'package', APP)
        tap(installed_open(finished))
        nodes = screen('Open sidebar', 'Model effort: Medium', 'Ask ChatGPT')
        assert not find(nodes, 'Install 1.2.4')
        settings(nodes)
        screen('Cube GPT 1.2.4', 'Check for updates')
        print('PASS: Android installer upgraded 10203 to 10204 in place and retained the original per-chat setting')
    except Exception:
        screenshot('update-failure')
        print('Update fixture requests:', requests)
        print(adb('logcat', '-b', 'crash', '-d', '-t', '45'))
        events = adb('logcat', '-d', '-s', 'ActivityManager:I', 'ActivityTaskManager:I',
                     'PackageInstaller:I', 'PackageInstallerSession:I', 'PackageManager:W')
        print('Installer events:', '\n'.join(line for line in events.splitlines() if any(
            s in line.lower() for s in (APP, 'packageinstaller', 'install_packages', 'unknown_app_sources')))[-4000:])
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
