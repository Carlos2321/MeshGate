"""Audit GLB 2.0 containers and create verified copies. Standard library only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile

MAX_SIZE = 256 * 1024 * 1024

class AuditError(ValueError):
    pass

def audit(path, max_size=MAX_SIZE):
    path = Path(path)
    if not path.is_file():
        raise AuditError('Not a regular file')
    with path.open('rb') as f:
        data = f.read(max_size + 1)
    if len(data) > max_size:
        raise AuditError('File exceeds configured limit')
    if len(data) < 20:
        raise AuditError('Truncated GLB')
    magic, version, declared = struct.unpack_from('<4sII', data)
    if magic != b'glTF' or version != 2 or declared != len(data):
        raise AuditError('Invalid GLB 2.0 header or declared length')
    pos, chunks = 12, []
    while pos < len(data):
        if pos + 8 > len(data):
            raise AuditError('Truncated chunk header')
        size, kind = struct.unpack_from('<I4s', data, pos)
        pos += 8
        if size % 4 or pos + size > len(data):
            raise AuditError('Misaligned or truncated chunk')
        chunks.append((kind, data[pos:pos+size]))
        pos += size
    if not chunks or chunks[0][0] != b'JSON' or sum(k == b'JSON' for k,_ in chunks) != 1:
        raise AuditError('GLB requires exactly one leading JSON chunk')
    if sum(k == b'BIN\x00' for k,_ in chunks) > 1:
        raise AuditError('Multiple BIN chunks')
    try:
        doc = json.loads(chunks[0][1].decode('utf-8'))
    except (UnicodeError, ValueError) as exc:
        raise AuditError('Invalid JSON chunk') from exc
    if not isinstance(doc, dict) or not isinstance(doc.get('asset'), dict) or doc['asset'].get('version') != '2.0':
        raise AuditError('Missing glTF 2.0 asset declaration')
    def array(key):
        x = doc.get(key, [])
        if not isinstance(x, list) or any(not isinstance(item, dict) for item in x):
            raise AuditError('Invalid array: ' + key)
        return x
    def uint(v):
        return type(v) is int and v >= 0
    buffers, views = array('buffers'), array('bufferViews')
    bins = [v for k,v in chunks if k == b'BIN\x00']
    warnings = []
    for i, b in enumerate(buffers):
        n = b.get('byteLength')
        if not uint(n):
            raise AuditError(f'Invalid buffer length: {i}')
        if 'uri' in b:
            warnings.append(f'Buffer {i} references an external or data URI; not fetched or decoded')
        elif i != 0 or not bins or not n <= len(bins[0]) <= n+3:
            raise AuditError(f'Embedded buffer length mismatch: {i}')
    for i, v in enumerate(views):
        b, start, size = v.get('buffer'), v.get('byteOffset',0), v.get('byteLength')
        if not all(uint(x) for x in (b,start,size)) or b >= len(buffers) or start+size > buffers[b]['byteLength']:
            raise AuditError(f'Buffer view {i} exceeds declared buffer')
    for i, im in enumerate(array('images')):
        if 'uri' in im:
            warnings.append(f'Image {i} references a URI; not fetched or decoded')
        if 'bufferView' in im and (not uint(im['bufferView']) or im['bufferView'] >= len(views)):
            raise AuditError(f'Invalid image buffer view: {i}')
    return {'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'meshes':len(array('meshes')),'nodes':len(array('nodes')),'materials':len(array('materials')),'images':len(array('images')),'warnings':warnings}

def stage(source, destination, expected_sha256):
    """Create a new verified copy; never overwrite an existing destination."""
    source, destination = Path(source), Path(destination)
    if destination.exists() or destination.is_symlink():
        raise AuditError('Destination already exists')
    report = audit(source)
    if report['sha256'] != expected_sha256.lower():
        raise AuditError('Source SHA-256 differs from expected')
    if report['warnings']:
        raise AuditError('Cannot stage GLB with unresolved URI references')
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent,delete=False) as f:
            temp = Path(f.name)
            with source.open('rb') as src:
                data = src.read(MAX_SIZE+1)
            if len(data)>MAX_SIZE or hashlib.sha256(data).hexdigest()!=report['sha256']:
                raise AuditError('Source changed during copy')
            f.write(data)
        if audit(temp)['sha256'] != report['sha256']:
            raise AuditError('Copy failed verification')
        # Hard link publishes the verified file without replacing an existing path.
        os.link(temp,destination)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return report

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    a=sub.add_parser('audit'); a.add_argument('file')
    s=sub.add_parser('stage'); s.add_argument('source'); s.add_argument('destination'); s.add_argument('--sha256',required=True)
    args=parser.parse_args(argv)
    try:
        result=audit(args.file) if args.command=='audit' else stage(args.source,args.destination,args.sha256)
    except (OSError, AuditError) as exc:
        print(json.dumps({'error':str(exc)}),file=sys.stderr)
        return 1
    print(json.dumps(result,indent=2)); return 0

if __name__=='__main__':
    raise SystemExit(main())
