"""Add Astra's advertised Persistent effort to the pinned desktop composer."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from patch_app import Asar, digest, rewrite

SOURCE_SHA = '8b134f495f406732c14870888991317c06739df93534d17987a3dc7b5521901f'
PICKER = 'webview/assets/async/79584.10efd1859d.js'
SLIDER = 'webview/assets/async/18290.0bce0f21f6.js'
PINS = {
    PICKER: '1863a067848688f4aaee61cad5cb8b7a42030ce9808c3997f61ee69947a65b57',
    SLIDER: 'c32a195a10636d95723a438341c1854ab3d1177634484fb3651c4e05a864e6d8',
}

# Keep the host's filtering for other models, the user's enabled-effort
# preferences, and every existing lock or disabled state. The two callers
# independently resolve the selected effort for the composer and open menu.
ALLOW_ASTRA = (
    '((levels,models,id)=>{if(id!=="gpt-6.3-astra"||levels.some(x=>x.reasoningEffort==="persistent"))return levels;'
    'const level=models?.find(x=>x.model===id)?.supportedReasoningEfforts?.find(x=>x.reasoningEffort==="persistent");'
    'return level?[...levels,level]:levels})'
)
INSERT_POWER = (
    'if(nV==="gpt-6.3-astra"&&!nE&&!nI?.isAeon&&!tI&&tA.some(eU)&&tL.length&&'
    'tL.every(x=>x.model===nV&&x.reasoningEffort!=="persistent"))'
    'tL=[...tL,{id:nV+":persistent",model:nV,modelLabel:tL[0].modelLabel,reasoningEffort:"persistent",powerSettingIndex:tL.length}];'
)
PATCHES = {
    PICKER: [
        ('tk=(0,eT.uR)(nJ,nV)', 'tk=' + ALLOW_ASTRA + '((0,eT.uR)(nJ,nV),nJ,nV)'),
        ('e3=(0,m.uR)(em,eu)', 'e3=' + ALLOW_ASTRA + '((0,m.uR)(em,eu),em,eu)'),
        ('let tN=(0,eI.Pd)(tL,', INSERT_POWER + 'let tN=(0,eI.Pd)(tL,'),
        ('let e=(0,m.MW)(l,eZ.get(p.pN),ej);',
         'let e=l.model==="gpt-6.3-astra"&&l.model===eu&&ej==="persistent"&&e4===ej?ej:(0,m.MW)(l,eZ.get(p.pN),ej);'),
    ],
    SLIDER: [
        ('function ef(e){let{reasoningEffort:t}=e;return"persistent"!==t}',
         'function ef(e){return e.reasoningEffort!=="persistent"||e.model==="gpt-6.3-astra"}'),
    ],
}


def replace_reviewed(name: str, content: bytes) -> bytes:
    if digest(content) != PINS[name]:
        raise ValueError('Unreviewed composer source: ' + name)
    for before, after in PATCHES[name]:
        if content.count(before.encode()) != 1:
            raise ValueError('Unexpected composer insertion point in ' + name)
        content = content.replace(before.encode(), after.encode())
    return content


def file_hash(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def patch(source: Path, destination: Path, report: Path) -> dict:
    if destination.exists() or report.exists() or len({x.resolve() for x in (source, destination, report)}) != 3:
        raise ValueError('Select separate new renderer and audit output files')
    if file_hash(source) != SOURCE_SHA:
        raise ValueError('Unreviewed webview archive')
    original = Asar(source)
    changes = {n: replace_reviewed(n, original.read(n)) for n in PATCHES}
    rewrite(original, destination, changes, set())
    target = Asar(destination)
    if original.files.keys() != target.files.keys():
        raise ValueError('Renderer inventory changed')
    for name, entry in original.files.items():
        if entry.get('unpacked') or 'link' in entry:
            if entry != target.files[name]:
                raise ValueError('External renderer entry changed: ' + name)
            continue
        if target.read(name) != (changes[name] if name in changes else original.read(name)):
            raise ValueError('Renderer content mismatch: ' + name)
    result = {'version': '1.1.9', 'sourceSha256': SOURCE_SHA, 'outputSha256': file_hash(destination),
              'preservedEntries': len(original.files) - len(changes),
              'changed': {n: {'before': PINS[n], 'after': digest(b)} for n, b in changes.items()}}
    report.parent.mkdir(parents=True, exist_ok=True)
    with report.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(patch(args.source, args.output, args.report)))
