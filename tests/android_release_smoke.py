"""Smoke-test the actual release binary on a fresh CI emulator, without provider keys."""
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

APP = 'dev.cube.portable'


def adb(*args):
    return subprocess.check_output(['adb', *args], text=True, timeout=90).strip()


def ui():
    path = '/sdcard/cube-test.xml'
    adb('shell', 'rm', '-f', path)
    adb('shell', 'uiautomator', 'dump', path)
    root = ET.fromstring(adb('exec-out', 'cat', path))
    return [n.attrib for n in root.iter('node') if n.get('package') == APP]


def button(nodes, text):
    return next(n for n in nodes if n['class'] == 'android.widget.Button'
                and n['text'].casefold() == text.casefold())


def tap(node):
    x1, y1, x2, y2 = map(int, re.findall(r'[0-9]+', node['bounds']))
    adb('shell', 'input', 'tap', str((x1+x2)//2), str((y1+y2)//2))


def launch():
    adb('shell', 'am', 'force-stop', APP)
    result = adb('shell', 'am', 'start', '-n', APP + '/dev.cube.Chat')
    print(result)
    assert 'Error:' not in result
    # Validate the foreground UI itself; am start -W can hang after an in-place reinstall.
    nodes = []
    for _ in range(4):
        nodes = ui()
        if nodes:
            break
    assert nodes, 'No visible Cube window'
    keys = [n for n in nodes if n['password'] == 'true' and n['class'] == 'android.widget.EditText']
    assert len(keys) == 2, 'Expected two masked provider inputs'
    for field, label in zip(keys, ['JarvisAI API key', 'OmniAI API key']):
        assert field['text'] in ('', label), 'Provider input is not blank'
    assert button(nodes, 'Send')['enabled'] == 'false'
    assert button(nodes, 'Import MCP config (optional)')['enabled'] == 'true'
    assert button(nodes, 'Connect both providers')['enabled'] == 'true'
    print('PASS: app started; two blank masked key fields, MCP import and disconnected state')
    return nodes


def main(apk, version, code):
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1', 'Requires a disposable emulator'
    abis = adb('shell', 'getprop', 'ro.product.cpu.abilist')
    print('Emulator ABIs:', abis)
    assert 'arm64-v8a' in abis, 'Android image must support ARM64 translation'
    adb('shell', 'wm', 'dismiss-keyguard')
    adb('logcat', '-b', 'crash', '-c')
    assert 'Success' in adb('install', apk)
    info = adb('shell', 'dumpsys', 'package', APP)
    assert f'versionName={version}' in info and f'versionCode={code} ' in info
    assert 'primaryCpuAbi=arm64-v8a' in info
    print(f'PASS: fresh install {APP} {version} ({code}) arm64-v8a')
    nodes = launch()
    tap(button(nodes, 'Connect both providers'))
    assert any('Enter a different API key for each provider.' in n['text'] for n in ui())
    print('PASS: empty credentials rejected locally')
    adb('shell', 'am', 'force-stop', APP)
    launch()
    print('PASS: cold restart')
    assert 'Success' in adb('install', '-r', apk)
    launch()
    print('PASS: same-version reinstall and relaunch')
    assert APP not in adb('logcat', '-d', '-b', 'crash'), 'App crash detected'


if __name__ == '__main__':
    try:
        main(*sys.argv[1:])
    except Exception:
        print(adb('logcat', '-b', 'crash', '-d', '-t', '65'))
        raise
