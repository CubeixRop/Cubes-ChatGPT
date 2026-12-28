"""Pixel 3a API 30 acceptance for the 1.2.2 mobile UI. Never supplies a real key."""
import argparse
import re
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from android_release_smoke import APP, adb, tap

SHOTS = Path('emulator-shots')


def screenshot(name):
    SHOTS.mkdir(exist_ok=True)
    png = subprocess.check_output(['adb', 'exec-out', 'screencap', '-p'], timeout=30)
    assert png.startswith(b'\x89PNG') and len(png) > 5000
    (SHOTS / (name + '.png')).write_bytes(png)


def ui():
    path = '/sdcard/cube-mobile.xml'
    adb('shell', 'rm', '-f', path)
    if 'dumped' not in adb('shell', 'uiautomator', 'dump', path).lower():
        return []
    root = ET.fromstring(adb('exec-out', 'cat', path))
    return [n.attrib for n in root.iter('node')]


def find(nodes, text, package=APP):
    return next((n for n in nodes if (not package or n['package'] == package)
                 and text.strip() in (n['text'].strip(), n['content-desc'].strip())), None)


def screen(*expected, package=APP):
    for _ in range(5):
        nodes = ui()
        if all(find(nodes, name, package) for name in expected):
            return nodes
    labels = [n['content-desc'] or n['text'] for n in nodes if n['password'] != 'true']
    raise AssertionError(f'Missing {expected} in {list(filter(bool, labels))[:38]}')


def click(nodes, label, package=APP):
    target = find(nodes, label, package)
    assert target and target['enabled'] == 'true', f'No enabled control: {label}'
    tap(target)


def hide_ime():
    # A hardware keyboard or an AVD with no soft keyboard must not navigate back.
    status = adb('shell', 'dumpsys', 'input_method')
    if 'mInputShown=true' in status or 'mIsInputViewShown=true' in status:
        adb('shell', 'input', 'keyevent', 'BACK')


def launch(*expected):
    adb('shell', 'am', 'force-stop', APP)
    output = adb('shell', 'am', 'start', '-n', APP + '/dev.cube.Chat')
    assert 'Error:' not in output, output
    return screen('Open sidebar', *expected)


def workspace(nodes, current, target, capture=None):
    click(nodes, 'Switch workspace: ' + current)
    selected = 'ChatGPT Work' if current == 'ChatGPT' else 'Codex'
    popup = screen('ChatGPT Work', 'Create, learn, and explore', 'Codex', 'Build, debug, and ship', 'Selected: ' + selected)
    if capture:
        screenshot(capture)
    click(popup, 'ChatGPT Work' if target == 'ChatGPT' else 'Codex')
    return screen('Switch workspace: ' + target)


def sidebar(nodes):
    click(nodes, 'Open sidebar')
    return screen('Search chats', 'Images', 'Library', 'Customize', 'Projects', 'Remote', 'Explore', 'Start new chat', 'Connect')


def check_connect(nodes, invalid=False):
    click(sidebar(nodes), 'Connect')
    nodes = screen('Connect both providers', 'Import MCP config (optional)')
    keys = [n for n in nodes if n['password'] == 'true' and n['class'] == 'android.widget.EditText']
    assert len(keys) == 2 and all(n['text'] in ('', 'JarvisAI API key', 'OmniAI API key') for n in keys)
    if invalid:
        screenshot('04-connect')
        click(nodes, 'Connect both providers')
        nodes = screen('Enter a different API key for each provider.')
        print('PASS: blank masked provider inputs, MCP and local rejection')
    click(nodes, 'Back')
    return screen('Open sidebar')


def source(nodes):
    with tempfile.TemporaryDirectory() as work:
        file = Path(work, 'Example.py')
        file.write_text('def cube(n): return n ** 3\n', encoding='utf-8')
        adb('push', str(file), '/sdcard/Download/Example.py')
    adb('shell', 'am', 'broadcast', '-a', 'android.intent.action.MEDIA_SCANNER_SCAN_FILE', '-d',
        'file:///sdcard/Download/Example.py')
    click(nodes, 'Add project files')
    click(screen('Choose source file'), 'Choose source file')
    picker = ui()
    if not find(picker, 'Example.py', None):
        roots = next((n for n in picker if n['content-desc'] in ('Show roots', 'Open navigation drawer', 'Navigate up')), None)
        if roots:
            tap(roots)
            picker = ui()
        if find(picker, 'Downloads', None):
            click(picker, 'Downloads', None)
    # DocumentsUI's grid title isn't the file action. Choose the actual row in list mode.
    picker = screen('Example.py', package=None)
    switch = find(picker, 'List view', None)
    if switch:
        tap(switch)
        picker = screen('Example.py', 'Grid view', package=None)
    # On some API 30 emulator images the first tap only highlights a file.
    # Exercise full touch gestures and keyboard activation, checking the foreground each time.
    for action in ('touch', 'double tap', 'center', 'select', 'open'):
        name = find(picker, 'Example.py', None)
        if not name or name['package'] == APP:
            break
        x1, y1, x2, y2 = map(int, re.findall(r'[0-9]+', name['bounds']))
        x, y = str((x1 + x2) // 2), str((y1 + y2) // 2)
        print('DocumentsUI:', action, name['bounds'], name['enabled'])
        if action == 'touch':
            adb('shell', 'input', 'touchscreen', 'swipe', x, y, x, y, '120')
        elif action == 'double tap':
            # Issue both taps on the emulator, without a host UI dump in between.
            adb('shell', 'input', 'touchscreen', 'tap', x, y)
            adb('shell', 'input', 'touchscreen', 'tap', x, y)
        elif action == 'center':
            adb('shell', 'input', 'keyevent', 'KEYCODE_DPAD_CENTER')
        elif action == 'select':
            adb('shell', 'input', 'touchscreen', 'swipe', x, y, x, y, '850')
        else:
            adb('shell', 'input', 'keyevent', 'KEYCODE_ENTER')
        picker = ui()
        if find(picker, 'Review these files'):
            break
        confirm = next((n for n in picker if n['package'] == name['package'] and
                        n['text'].casefold() in ('open', 'select') and n['enabled'] == 'true'), None)
        if confirm:
            tap(confirm)
            break
    try:
        nodes = screen('Remove Example.py', 'Review these files')
    except AssertionError:
        print(adb('logcat', '-d', '-t', '200', '-s', 'DocumentsUI', 'DocumentsActivity', 'Files', 'ActivityTaskManager', 'AndroidRuntime')[-3000:])
        raise
    screenshot('06-codex-source')
    click(nodes, 'Back')
    print('PASS: Android document picker imported a real Python source file')
    return screen('Project files (1)')


def fixture_history():
    # Only a disposable debuggable APK accepts run-as. Exercise the actual offline SQLite/UniFFI path.
    adb('shell', 'am', 'force-stop', APP)
    with tempfile.TemporaryDirectory() as work:
        path = Path(work, 'sample.db')
        db = sqlite3.connect(path)
        db.execute('CREATE TABLE turns(id INTEGER PRIMARY KEY,chat TEXT,user TEXT,answer TEXT,events TEXT DEFAULT "[]")')
        db.executemany('INSERT INTO turns(chat,user,answer) VALUES(?,?,?)', [
            ('default', 'Plan a weekend hike', 'Pack water, a map and a light jacket.'),
            ('chat-b', 'Write a thank-you note', 'Thank you for the trail guide!'),
            ('codex-default', 'Implement cube', 'Here is the function.\n```kotlin\nfun cube(n: Int) = n * n * n\n```'),
        ])
        db.commit()
        db.close()
        subprocess.run(['adb', 'shell', '-T', 'run-as', APP, 'tee', 'files/chat.db'], input=path.read_bytes(),
                       stdout=subprocess.DEVNULL, timeout=30, check=True)
        assert subprocess.check_output(['adb', 'exec-out', 'run-as', APP, 'cat', 'files/chat.db'], timeout=30) == path.read_bytes()
    nodes = launch('Plan a weekend hike', 'Save to Library')
    screenshot('11-transcript')
    click(nodes, 'Save to Library')
    drawer = sidebar(screen('Open sidebar'))
    assert find(drawer, 'Write a thank-you note') and not find(drawer, 'Implement cube')
    screenshot('12-history')
    click(drawer, 'Search chats')
    adb('shell', 'input', 'text', 'thank')
    hide_ime()
    hits = screen('Write a thank-you note')
    assert not find(hits, 'Plan a weekend hike')
    click(hits, 'Write a thank-you note')
    chat = screen('Thank you for the trail guide!')
    workspace(chat, 'ChatGPT', 'Codex')
    code = screen('Copy code', 'fun cube(n: Int) = n * n * n')
    assert not find(code, 'Plan a weekend hike')
    screenshot('13-code')
    click(code, 'Copy code')
    drawer = sidebar(screen('Open sidebar'))
    assert find(drawer, 'Implement cube') and not find(drawer, 'Write a thank-you note')
    click(drawer, 'Library')
    screen('Pack water, a map and a light jacket.')
    print('PASS: offline history, search, saved replies, code presentation and per-mode isolation')


def main(apk, debug_fixture=False):
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1', 'Requires a disposable emulator'
    assert 'arm64-v8a' in adb('shell', 'getprop', 'ro.product.cpu.abilist')
    adb('shell', 'wm', 'dismiss-keyguard')
    adb('logcat', '-b', 'crash', '-c')
    assert 'Success' in adb('install', '-r', apk)
    info = adb('shell', 'dumpsys', 'package', APP)
    assert 'versionName=1.2.2' in info and 'versionCode=10202 ' in info and 'primaryCpuAbi=arm64-v8a' in info
    print('PASS: installed ARM64 1.2.2 (10202)')
    nodes = launch('Ask ChatGPT', 'Learn something', 'Write or edit', 'Voice chat', 'Dictate', 'More options')
    assert not any(n['password'] == 'true' for n in nodes)
    screenshot('01-home')
    menu = sidebar(nodes)
    screenshot('02-drawer')
    click(menu, 'Images')
    click(screen('Stickers', 'Diagram', 'Generate image'), 'Diagram')
    screen('A clear hand-drawn educational diagram explaining ')
    hide_ime()
    nodes = screen('Back', 'Generate image')
    screenshot('03-images')
    click(nodes, 'Back')
    nodes = check_connect(screen('Open sidebar'), True)
    for label, expected in [('Library', 'Add photo'), ('Projects', 'New project'), ('Customize', 'Show prompt suggestions'),
                            ('Remote', 'Set up Remote'), ('Explore', 'Plugins')]:
        click(sidebar(nodes), label)
        page = screen('Back', expected)
        screenshot('page-' + label)
        if label == 'Explore':
            click(page, 'Plugins')
            page = screen('Search plugins', 'Web search', 'Import MCP config')
            screenshot('page-Plugins')
            click(page, 'Back')
            page = screen('Back', 'Explore')
        click(page, 'Back')
        nodes = screen('Open sidebar')
    print('PASS: reference drawer destinations, Images template, Projects and Plugins')
    click(nodes, 'Learn something')
    nodes = screen('Teach me about ', 'Send')
    screenshot('keyboard')
    hide_ime()
    nodes = workspace(screen('Open sidebar'), 'ChatGPT', 'Codex', '05-workspace')
    assert find(nodes, 'Ask Codex') and not find(nodes, 'Teach me about ')
    screenshot('codex')
    nodes = source(nodes)
    nodes = workspace(nodes, 'Codex', 'ChatGPT')
    assert find(nodes, 'Teach me about ') and not find(nodes, 'Example.py')
    click(nodes, 'Send')
    click(screen('Connect both providers', 'Back'), 'Back')
    nodes = screen('Teach me about ')
    print('PASS: independent drafts, disconnected send and workspace switching')
    nodes = workspace(nodes, 'ChatGPT', 'Codex')
    click(nodes, 'New chat')
    nodes = screen('Add project files')
    assert not find(nodes, 'Example.py')
    click(sidebar(nodes), 'Projects')
    click(screen('Example.py'), 'Example.py')
    nodes = screen('Project files (1)')
    adb('shell', 'cmd', 'uimode', 'night', 'yes')
    nodes = launch('Project files (1)')
    screenshot('07-night')
    workspace(nodes, 'Codex', 'ChatGPT', '08-night-menu')
    adb('shell', 'settings', 'put', 'system', 'font_scale', '1.30')
    nodes = launch('Ask ChatGPT', 'Open sidebar')
    screenshot('09-large-text')
    sidebar(nodes)
    screenshot('10-large-drawer')
    adb('shell', 'settings', 'put', 'system', 'font_scale', '1.0')
    adb('shell', 'cmd', 'uimode', 'night', 'no')
    nodes = launch('Ask ChatGPT')
    check_connect(nodes)
    print('PASS: isolated projects, cold restart, night mode and large text')
    assert 'Success' in adb('install', '-r', apk)
    nodes = launch('Ask ChatGPT')
    nodes = workspace(nodes, 'ChatGPT', 'Codex')
    click(nodes, 'Project files (1)')
    click(screen('Remove Example.py'), 'Remove Example.py')
    nodes = screen('Choose source file')
    assert not find(nodes, 'Remove Example.py')
    click(nodes, 'Back')
    workspace(screen('Add project files'), 'Codex', 'ChatGPT')
    print('PASS: reinstall kept the project, removed its private file copy')
    if debug_fixture:
        fixture_history()
    assert APP not in adb('logcat', '-d', '-b', 'crash'), 'App crashed'


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('apk')
    parser.add_argument('--debug-fixture', action='store_true')
    try:
        main(**vars(parser.parse_args()))
    except Exception:
        screenshot('failure')
        print(adb('logcat', '-b', 'crash', '-d', '-t', '65'))
        raise
