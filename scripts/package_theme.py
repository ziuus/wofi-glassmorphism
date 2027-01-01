"""Reproduce the exact reviewed Wofi fixed-source candidate, locally only.

Usage: python3 scripts/package_theme.py --output-dir /absolute/new-directory
The six reviewed source files must still match; review/update the fixed source
identity for a future version. No build, installation, network or release.
"""
import argparse
import gzip
import hashlib
import io
import os
from pathlib import Path
import stat
import tarfile

COMMIT = 'fcbe54c06061111a57b4d08bfd7d308ab33f9980'
TOP = 'wofi-glassmorphism-fcbe54c'
ARCHIVE = TOP + '-private-candidate.tar.gz'
FILES = {
    'LICENSE': '08113ad3ae63c1024ec247c59d69f2ee2f6bab73',
    'README.md': 'dc2c19989045ae412100958d6220055f998c1c35',
    'config': '2c523f96790b36acf97f13e6949c3447e4618ff0',
    'install.sh': 'c20ae1d58dec46b2676ddbf10ffb41fbc24dee2c',
    'styles/style.css': 'bfd92aed4ce01f3eb1cc937e9ef74e23fa9eac47',
    'tests/test_theme.py': 'e89fc38ba6cb18e299f84c584185a6a3c034c071',
}
NOTES = '''# Private fixed-source release candidate

Exact reviewed source: `ziuus/wofi-glassmorphism` commit `fcbe54c06061111a57b4d08bfd7d308ab33f9980` (not the published v1.0.0 tag). This is a local candidate archive, not an official version or published release. The original config, stylesheet, installer, README, license and native test have unchanged bytes and source file modes. The optional illustrative `preview.png` referenced by the original README is not bundled; it remains available in the source repository. It is not required for installation or local tests.

Extract into a new directory, then run `sha256sum -c SHA256SUMS` from the extracted bundle directory. Follow the unchanged README (`bash install.sh --dry-run`, then `bash install.sh` if you intend to install in your own user configuration). The archive does not install system dependencies, change compositor settings, or launch Wofi. GTK3 CSS parsing and isolated install/rollback tests do not certify a real Wayland render.
'''.encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def real_path(path, directory=False):
    path = Path(path)
    if path.anchor != '/' or path == Path('/') or '..' in path.parts:
        raise ValueError('Use an explicit absolute non-root path without aliases')
    current = Path('/')
    for part in path.parts[1:]:
        current /= part
        if current.is_symlink():
            raise ValueError(f'Refusing symlink: {current}')
    if path.resolve() != path or (directory and not path.is_dir()):
        raise ValueError(f'Expected a real local path: {path}')
    return path


def exact_file(path, expected):
    path = real_path(path)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or stat.S_IMODE(before.st_mode) != 0o644 or not 0 < before.st_size <= 1024 * 1024:
        raise ValueError(f'Expected reviewed regular mode-0644 source: {path}')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as handle:
        info = os.fstat(handle.fileno())
        if (info.st_dev,info.st_ino,info.st_mode,info.st_nlink) != (before.st_dev,before.st_ino,before.st_mode,before.st_nlink):
            raise ValueError(f'Source changed before reading: {path}')
        data = handle.read(1024*1024 + 1)
    if len(data) != before.st_size or git_blob(data) != expected:
        raise ValueError(f'Reviewed source bytes changed: {path}; do not label this archive as {COMMIT}')
    return data


def package_bytes(source):
    source = real_path(source, directory=True)
    files = {'ARCHIVE-NOTES.md': NOTES}
    for name,expected in FILES.items():
        files[name] = exact_file(source/name,expected)
    files['SHA256SUMS'] = ''.join(f'{digest(data)}  {name}\n' for name,data in files.items()).encode()
    buffer=io.BytesIO()
    with gzip.GzipFile(filename='',fileobj=buffer,mode='wb',mtime=0,compresslevel=9) as gz:
        with tarfile.open(fileobj=gz,mode='w',format=tarfile.USTAR_FORMAT) as archive:
            for name in [TOP,TOP+'/styles',TOP+'/tests']:
                item=tarfile.TarInfo(name);item.type=tarfile.DIRTYPE;item.mode=0o755;item.mtime=0
                archive.addfile(item)
            for name,data in sorted(files.items()):
                item=tarfile.TarInfo(TOP+'/'+name);item.mode=0o644;item.size=len(data);item.mtime=0
                archive.addfile(item,io.BytesIO(data))
    return buffer.getvalue()


def write_pair(out,data):
    out=real_path(out,directory=True)
    archive=out/ARCHIVE; checksum=out/(ARCHIVE+'.sha256')
    if any(p.exists() or p.is_symlink() for p in (archive,checksum)):
        raise FileExistsError('Candidate archive/checksum already exists; use a new output directory')
    created=[]
    try:
        for path,body in [(archive,data),(checksum,f'{digest(data)}  {ARCHIVE}\n'.encode())]:
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644)
            with os.fdopen(fd,'wb') as handle:
                info=os.fstat(handle.fileno());created.append((path,info.st_dev,info.st_ino,body))
                handle.write(body);handle.flush();os.fchmod(handle.fileno(),0o644)
    except BaseException:
        for path,dev,ino,body in reversed(created):
            try:
                info=path.lstat()
                if stat.S_ISREG(info.st_mode) and (info.st_dev,info.st_ino)==(dev,ino) and body.startswith(path.read_bytes()):
                    path.unlink()
            except OSError:
                pass
        raise
    return archive


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output-dir',type=Path,required=True,help='existing local directory for a new candidate archive and checksum')
    args=parser.parse_args()
    try:
        data=package_bytes(args.source_root); path=write_pair(args.output_dir,data)
        print(f'Local candidate only ({COMMIT}): {path}\nSHA256: {digest(data)}')
        return 0
    except (OSError,ValueError) as error:
        parser.exit(1,f'Wofi packaging held: {error}\n')


if __name__=='__main__':raise SystemExit(main())
