"""Inspect the downloaded artifacts without launching them. Run before publication."""
import argparse
import hashlib
from pathlib import Path
import plistlib
import stat
import struct
import tarfile
import zipfile

from build import LEGAL, RUNNERS, VERSION, require


MAC = 'Bitbit.app/Contents/'
BINARY = {'windows': 'bitbit-client.exe', 'linux': 'bitbit-client', 'macos': MAC + 'MacOS/bitbit-client'}
MACHINE = {'linux': {'x64': 62, 'arm64': 183}, 'windows': {'x64': 0x8664, 'arm64': 0xaa64},
           'macos': {'x64': 0x1000007, 'arm64': 0x100000c}}
LIMIT = 128 << 20


def verify(path, system, arch):
    require(0 < path.stat().st_size <= LIMIT)
    binary = BINARY[system]
    expected = {*LEGAL, binary}
    if system == 'macos':
        expected.update(MAC + n for n in ['Info.plist', 'Resources/Bitbit.icns', '_CodeSignature/CodeResources'])
    if system == 'linux':
        with tarfile.open(path, 'r:gz') as archive:
            members = archive.getmembers()
            require(sorted(m.name for m in members) == sorted(expected))
            require(all(m.isfile() and 0 < m.size <= LIMIT for m in members))
            require(archive.getmember(binary).mode & 0o100)
            files = {m.name: archive.extractfile(m).read() for m in members}
    else:
        with zipfile.ZipFile(path) as archive:
            require(sorted(archive.namelist()) == sorted(expected))
            for m in archive.infolist():
                require(0 < m.file_size <= LIMIT and not m.is_dir())
                if m.create_system == 3:
                    require(stat.S_ISREG(m.external_attr >> 16))
            if system == 'macos':
                require((archive.getinfo(binary).external_attr >> 16) & 0o100)
            files = {name: archive.read(name) for name in expected}
    for name, digest in LEGAL.items():
        require(hashlib.sha256(files[name]).hexdigest() == digest)
    data = files[binary]
    machine = MACHINE[system][arch]
    if system == 'linux':
        require(data[:6] == b'\x7fELF\x02\x01' and struct.unpack_from('<H', data, 18)[0] == machine)
    elif system == 'windows':
        pe, = struct.unpack_from('<I', data, 60)
        require(data[:2] == b'MZ' and data[pe:pe+4] == b'PE\0\0')
        require(struct.unpack_from('<H', data, pe + 4)[0] == machine)
        require(struct.unpack_from('<H', data, pe + 24)[0] == 0x20b)  # PE32+
        require(struct.unpack_from('<H', data, pe + 24 + 68)[0] == 2)  # GUI subsystem
    else:
        require(struct.unpack_from('<II', data) == (0xfeedfacf, machine))
        info = plistlib.loads(files[MAC + 'Info.plist'])
        require(info['CFBundleVersion'] == info['CFBundleShortVersionString'] == VERSION)
        require(info['CFBundleExecutable'] == 'bitbit-client' and info['CFBundleIdentifier'] == 'space.heiyu.bitbit')
        require(info['CFBundleURLTypes'][0]['CFBundleURLSchemes'] == ['bitbit'])
        require(files[MAC + 'Resources/Bitbit.icns'].startswith(b'icns'))
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('platform', choices=RUNNERS)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    ext = 'tar.gz' if args.platform == 'linux' else 'zip'
    lines = []
    for cpu in sorted(RUNNERS[args.platform]):
        package = args.directory / f'bitbit-client-{VERSION}-{args.platform}-{cpu}.{ext}'
        lines.append(f'{verify(package, args.platform, cpu)}  {package.name}\n')
    (args.directory / 'SHA256SUMS').write_bytes(''.join(lines).encode('ascii'))
    print(''.join(lines), end='')
