"""Pixel 3a API 30 acceptance for the 1.2.4 mobile UI. Never supplies a real key."""
import argparse
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from android_release_smoke import APP, adb, button, tap

SHOTS = Path('emulator-shots')


def screenshot(name):
    SHOTS.mkdir(exist_ok=True)
    png = subprocess.check_output(['adb', 'exec-out', 'screencap', '-p'], timeout=30)
    assert png.startswith(b'\x89PNG') and len(png) > 5000
    (SHOTS / (name + '.png')).write_bytes(png)


def ui():
    # Keep the UI dump outside the volume being observed by DocumentsUI. Its file observer
    # refreshes and invalidates the current selection on every write to shared storage.
    path = '/data/local/tmp/cube-mobile.xml'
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
    nodes = screen('API keys', 'Choose a provider', 'Add API key', 'Import MCP config (optional)')
    keys = [n for n in nodes if n['password'] == 'true' and n['class'] == 'android.widget.EditText']
    assert button(nodes, 'Load models')['enabled'] == 'true'
    assert any('One is enough' in node['text'] for node in nodes)
    assert len([n for n in nodes if n['class'] == 'android.widget.EditText']) == 2, 'Model IDs must come from discovery'
    assert len(keys) == 2 and all(n['text'] in ('', 'JarvisAI API key', 'OmniAI API key') for n in keys)
    assert button(nodes, 'Add API key')['enabled'] == 'true'
    if invalid:
        screenshot('04-connect')
        tap(button(nodes, 'Load models'))
        nodes = screen('Enter a JarvisAI or OmniAI API key.')
        for i in range(2):
            fields = [n for n in nodes if n['password'] == 'true' and n['class'] == 'android.widget.EditText']
            tap(fields[i])
            adb('shell', 'input', 'text', 'duplicatefixture')
            hide_ime()
            nodes = screen('Load models')
        tap(button(nodes, 'Load models'))
        nodes = screen('Use a different API key for each provider.')
        print('PASS: either-key setup, no free-text model, blank masked fields, MCP, blank and duplicate rejection')
    click(nodes, 'Back')
    return screen('Open sidebar')


def source(nodes):
    # Use the primary volume directly. No subfolder navigation or media index is required.
    with tempfile.TemporaryDirectory() as work:
        file = Path(work, 'Example.py')
        file.write_bytes(b'def cube(n): return n ** 3\n')
        adb('push', str(file), '/sdcard/Example.py')
        assert adb('shell', 'cat', '/sdcard/Example.py') == 'def cube(n): return n ** 3'
    click(nodes, 'Add project files')
    click(screen('Choose source file'), 'Choose source file')
    picker = screen('Show roots', package=None)
    click(picker, 'Show roots', None)
    model = adb('shell', 'getprop', 'ro.product.model')
    roots = screen(model, package=None)
    print('DocumentsUI primary storage:', model)
    click(roots, model, None)
    picker = screen('Alarms', package=None)
    # In grid view Android can expose a filename underneath the navigation bar.
    # Use a list row and scroll it into the middle of the usable display before tapping.
    if find(picker, 'List view', None):
        click(picker, 'List view', None)
        picker = screen('Grid view', package=None)
    width, height = map(int, re.findall(r'(\d+)x(\d+)', adb('shell', 'wm', 'size'))[-1])
    for _ in range(5):
        row = find(picker, 'Example.py', None)
        if row:
            print('DocumentsUI file bounds:', row['bounds'], 'display:', width, height)
            _, y1, _, y2 = map(int, re.findall(r'\d+', row['bounds']))
            if 0 < y1 < y2 < height * 0.92:
                break
        x = str(width // 2)
        adb('shell', 'input', 'swipe', x, str(int(height * 0.81)), x, str(int(height * 0.39)), '400')
        picker = ui()
    else:
        raise AssertionError('Could not bring Example.py above the Android navigation bar')
    screenshot('document-picker')
    # DocumentsUI handles real touch gestures and keyboard activation separately.
    # Some API 30 images ignore the instantaneous down/up from `input tap` on file rows.
    # In this isolated volume Example.py is the last row. Focus it with End, then use Enter.
    def selected_file(nodes):
        file = find(nodes, 'Example.py', None)
        if not file:
            return False
        left, top, right, bottom = map(int, re.findall(r'\d+', file['bounds']))
        for node in nodes:
            if node['focused'] != 'true' or node['package'] != file['package']:
                continue
            x1, y1, x2, y2 = map(int, re.findall(r'\d+', node['bounds']))
            if x1 <= left and y1 <= top and right <= x2 and bottom <= y2 and y2 - y1 < height // 4:
                return True
        return False

    def activate(nodes):
        confirm = next((n for n in nodes if n['text'].casefold() in ('open', 'select')
                        and n['package'] != APP and n['enabled'] == 'true'), None)
        if confirm:
            tap(confirm)
            return ui()
        return nodes

    adb('shell', 'input', 'keyevent', 'KEYCODE_DPAD_DOWN', 'KEYCODE_MOVE_END')
    picker = ui()
    for _ in range(18):
        if selected_file(picker):
            print('DocumentsUI: activating focused Example.py with Enter')
            adb('shell', 'input', 'keyevent', 'KEYCODE_ENTER')
            picker = activate(ui())
            break
        focus = next((n for n in picker if n['focused'] == 'true'), None)
        if focus:
            print('DocumentsUI focus:', focus['resource-id'], focus['bounds'])
        adb('shell', 'input', 'keyevent', 'KEYCODE_DPAD_DOWN')
        picker = ui()
    for duration in (120, 750):
        if find(picker, 'Choose source file'):
            break
        row = find(picker, 'Example.py', None)
        if row:
            a, b, c, d = map(int, re.findall(r'\d+', row['bounds']))
            x, y = str((a + c) // 2), str((b + d) // 2)
            print('DocumentsUI: selecting Example.py with a timed press', x, y, duration)
            adb('shell', 'input', 'touchscreen', 'swipe', x, y, x, y, str(duration))
            picker = activate(ui())
        else:
            picker = ui()
    nodes = screen('Remove Example.py', 'Review these files')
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
            ('chat-c', 'Plan a picnic', 'Bring sandwiches.'),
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
    assert find(drawer, 'Write a thank-you note') and find(drawer, 'Plan a picnic')
    assert not find(drawer, 'Implement cube')
    screenshot('12-history')
    click(drawer, 'Search chats')
    adb('shell', 'input', 'text', 'thank')
    hide_ime()
    hits = screen('Write a thank-you note', 'thank')
    # UIAutomator can see the open transcript behind the drawer. Only the matching
    # history row should remain here; the picnic chat is never in the transcript.
    assert not find(hits, 'Plan a picnic')
    search = next(n for n in hits if n['class'] == 'android.widget.EditText' and n['text'] == 'thank')
    right = int(re.findall(r'\d+', search['bounds'])[2])
    results = [n for n in hits if int(re.findall(r'\d+', n['bounds'])[2]) <= right
               and n['text'] in ('Write a thank-you note', 'Plan a weekend hike', 'Plan a picnic')]
    assert [n['text'] for n in results] == ['Write a thank-you note']
    click(results, 'Write a thank-you note')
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


def effort_sheet(nodes, initial='Auto'):
    click(nodes, 'Model effort: ' + initial)
    return screen('Model effort slider', 'Reset effort to Auto', 'Persistent effort', initial)


def set_effort(nodes, fraction, name, start=None):
    bar = find(nodes, 'Model effort slider')
    left, top, right, bottom = map(int, re.findall(r'\d+', bar['bounds']))
    def point(f):
        return str(round(left + f * (right - left))), str((top + bottom) // 2)
    if start is None:
        adb('shell', 'input', 'tap', *point(fraction))
    else:
        adb('shell', 'input', 'swipe', *point(start), *point(fraction), '400')
    return screen('Model effort slider', name)


def check_effort(nodes):
    sheet = effort_sheet(nodes)
    sheet = set_effort(sheet, .25, 'Medium')
    screenshot('14-effort-medium')
    sheet = set_effort(sheet, .97, 'Ultra', start=.25)
    sheet = set_effort(sheet, .58, 'Extra High')
    sheet = set_effort(sheet, .76, 'Max')
    sheet = set_effort(sheet, .41, 'High')
    sheet = set_effort(sheet, .04, 'Low')
    click(sheet, 'Persistent effort')
    sheet = screen('Persistent', 'Model effort slider')
    screenshot('15-effort-persistent')
    click(sheet, 'Persistent effort')
    click(screen('Low', 'Reset effort to Auto'), 'Reset effort to Auto')
    sheet = set_effort(screen('Auto', 'Model effort slider'), .25, 'Medium')
    click(sheet, 'Choose model')
    click(screen('Choose a provider', 'Back'), 'Back')
    screen('Model effort: Medium', 'Open sidebar')
    nodes = launch('Model effort: Medium', 'Ask ChatGPT')
    print('PASS: six effort stops, drag, Persistent toggle, Auto reset, provider link and cold restart')
    return nodes


def main(apk, debug_fixture=False, baseline_122=False):
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1', 'Requires a disposable emulator'
    assert 'arm64-v8a' in adb('shell', 'getprop', 'ro.product.cpu.abilist')
    adb('shell', 'wm', 'dismiss-keyguard')
    adb('logcat', '-b', 'crash', '-c')
    assert 'Success' in adb('install', '-r', apk)
    info = adb('shell', 'dumpsys', 'package', APP)
    name, code = ('1.2.2', 10202) if baseline_122 else ('1.2.4', 10204)
    assert f'versionName={name}' in info and f'versionCode={code} ' in info and 'primaryCpuAbi=arm64-v8a' in info
    print(f'PASS: installed ARM64 {name} ({code})')
    nodes = launch('Ask ChatGPT', 'Learn something', 'Write or edit', 'Voice chat', 'Dictate', 'More options')
    assert not any(n['password'] == 'true' for n in nodes)
    screenshot('01-home')
    if not baseline_122:
        nodes = check_effort(nodes)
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
    if not baseline_122:
        assert find(nodes, 'Model effort: Auto'), 'Effort leaked from ChatGPT into Codex'
    nodes = source(nodes)
    nodes = workspace(nodes, 'Codex', 'ChatGPT')
    assert find(nodes, 'Teach me about ') and not find(nodes, 'Example.py')
    if not baseline_122:
        assert find(nodes, 'Model effort: Medium')
    click(nodes, 'Send')
    click(screen('Choose a provider', 'Back'), 'Back')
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
    nodes = workspace(nodes, 'Codex', 'ChatGPT', '08-night-menu')
    if not baseline_122:
        effort_sheet(nodes, 'Medium')
        screenshot('16-effort-night')
        adb('shell', 'input', 'keyevent', 'BACK')
        screen('Model effort: Medium', 'Open sidebar')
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
    if not baseline_122:
        click(nodes, 'More options')
        click(screen('Model effort'), 'Model effort')
        click(screen('Medium', 'Reset effort to Auto'), 'Reset effort to Auto')
        screen('Auto', 'Model effort slider')
        adb('shell', 'input', 'keyevent', 'BACK')
        nodes = screen('Model effort: Auto', 'Open sidebar')
        print('PASS: effort scoped to chat, retained through reinstall and reset through composer menu')
    nodes = workspace(nodes, 'ChatGPT', 'Codex')
    click(nodes, 'Project files (1)')
    click(screen('Remove Example.py'), 'Remove Example.py')
    nodes = screen('Choose source file')
    assert not find(nodes, 'Remove Example.py')
    click(nodes, 'Back')
    workspace(screen('Add project files'), 'Codex', 'ChatGPT')
    assert adb('shell', 'cat', '/sdcard/Example.py') == 'def cube(n): return n ** 3'
    print('PASS: reinstall kept the project, removed only its private file copy')
    if debug_fixture:
        fixture_history()
    assert APP not in adb('logcat', '-d', '-b', 'crash'), 'App crashed'


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('apk')
    parser.add_argument('--debug-fixture', action='store_true')
    parser.add_argument('--baseline-122', action='store_true', help='Exercise the previous signed 1.2.2 build')
    try:
        main(**vars(parser.parse_args()))
    except Exception:
        screenshot('failure')
        print(adb('logcat', '-b', 'crash', '-d', '-t', '65'))
        raise
