"""Native desktop matrix. Never forward private build output to a public runner log."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile

HERE = Path(__file__).resolve().parent
VERSION, REVISION = (HERE / 'candidate.txt').read_text().split()
RUST = '1.100.1'
RUNNERS = {
    'windows': {'x64': 'windows-2025', 'arm64': 'windows-11-arm'},
    'linux': {'x64': 'ubuntu-24.04', 'arm64': 'ubuntu-24.04-arm'},
    'macos': {'x64': 'macos-26-intel', 'arm64': 'macos-26'},
}
LEGAL = {
    'LICENSE': 'df2232e5fc6ddb345accdfcff4e0c37176ee5624a66a09d408501392fa1836d0',
    'notices/Desktop.txt': 'dd75229630d90ffc018d1cdbf396245c0be0997e68959de658303ef687c110ce',
}


def require(condition):
    if not condition:
        raise ValueError('verification failed')


def select(platform):
    require(platform == 'all' or platform in RUNNERS)
    return {'include': [dict(os=system, arch=arch, runner=runner)
                        for system, pair in RUNNERS.items() if platform in ('all', system)
                        for arch, runner in pair.items()]}


def announce(step):
    print(step, flush=True)


def execute(*cmd, timeout=1200):
    result = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=timeout)
    output = result.stdout.decode('utf-8', 'replace')
    if result.returncode:
        codes = sorted(set(re.findall(r'error\[(E\d{4})\]', output)))
        announce(f'Command failed: exit={result.returncode}, diagnostics={codes}')
        for marker in ('linking with', 'failed to download', 'failed to get', 'failed to run custom build',
                       'could not find', 'unused import', 'dead_code', 'clippy::', 'panicked at', 'out of memory'):
            if marker in output:
                announce(marker)
        raise ValueError('command failed')
    return output


def mac_bundle(stage, binary):
    contents = stage / 'Bitbit.app/Contents'
    resources = contents / 'Resources'
    resources.mkdir(parents=True)
    (contents / 'MacOS').mkdir()
    app_binary = contents / 'MacOS' / binary.name
    shutil.copy2(binary, app_binary)
    icons = Path('Bitbit.iconset')
    icons.mkdir()
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            name = f'icon_{size}x{size}' + ('@2x.png' if scale == 2 else '.png')
            pixels = str(scale * size)
            execute('sips', '-z', pixels, pixels, '../web/public/bitbit.png', '--out', icons / name)
    execute('iconutil', '-c', 'icns', icons, '-o', resources / 'Bitbit.icns')
    with (contents / 'Info.plist').open('wb') as out:
        plistlib.dump(dict(CFBundleIdentifier='space.heiyu.bitbit', CFBundleName='Bitbit',
                          CFBundlePackageType='APPL', CFBundleExecutable=binary.name,
                          CFBundleIconFile='Bitbit.icns', CFBundleShortVersionString=VERSION,
                          CFBundleVersion=VERSION, NSHighResolutionCapable=True,
                          LSMultipleInstancesProhibited=True, LSMinimumSystemVersion='13.0',
                          CFBundleURLTypes=[dict(CFBundleURLName='space.heiyu.bitbit',
                                                 CFBundleURLSchemes=['bitbit'])]), out)
    execute('codesign', '--force', '--sign', '-', contents.parent)
    execute('codesign', '--verify', '--strict', contents.parent)
    return app_binary


def smoke(binary, system):
    announce('CLI and native process startup')
    version = execute(binary, '--version', timeout=30).strip()
    require(version == 'bitbit-client ' + VERSION)
    require('sync' in execute(binary, '--help', timeout=30))
    modules = execute(binary, '--extensions', timeout=30).strip().splitlines()
    require(len(modules) == 3)
    for name, line in zip(('sync', 'file', 'shared'), modules):
        require(line.startswith(f'space.heiyu.bitbit.{name} {VERSION} build=') and ' verified+mounted ' in line)
    display = None
    try:
        if system == 'linux':
            os.environ.update(DISPLAY=':99', GSK_RENDERER='cairo')
            display = subprocess.Popen(['Xvfb', ':99', '-screen', '0', '1280x960x24', '-nolisten', 'tcp'],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1)
            require(display.poll() is None)
        with subprocess.Popen([binary], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as app:
            time.sleep(6)
            require(app.poll() is None)
            app.kill()
    finally:
        if display:
            display.terminate()
            display.wait()
    announce(f'bitbit-client {VERSION} / 3 signed workspaces, CLI and 6s process smoke passed')


def package(system, arch, triple, temp):
    os.chdir(temp / 'client-src/desktop')
    announce('Verify platform, version and notice pins')
    require('host: ' + triple in execute('rustc', '-vV'))
    require(json.loads(Path('nsh.json').read_bytes())['version'] == VERSION)
    require(f'version = "{VERSION}"' in Path('Cargo.toml').read_text().splitlines())
    stage = temp / 'deliver'
    for name, pin in LEGAL.items():
        source = Path('..') / name
        require(hashlib.sha256(source.read_bytes()).hexdigest() == pin)
        (stage / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, stage / name)
    announce('Formatting')
    execute('cargo', 'fmt', '--check')
    announce('Native tests')
    results = execute('cargo', 'test', '--locked')
    passed = sum(map(int, re.findall(r'test result: ok\. (\d+) passed', results)))
    require(passed > 0)
    announce(f'{passed} tests passed; checking clippy')
    execute('cargo', 'clippy', '--locked', '--all-targets', '--all-features', '--', '-D', 'warnings')
    announce('Release build')
    args = ['cargo', 'rustc', '--locked', '--release', '--bin', 'bitbit-client']
    if system == 'windows':
        kits = Path(os.environ['ProgramFiles(x86)']) / 'Windows Kits/10/bin'
        rc = sorted(kits.glob('10.*/x64/rc.exe'))[-1]
        Path('bitbit.rc').write_text('1 ICON "bitbit.ico"\n')
        execute(rc, '/nologo', '/fo', 'bitbit.res', 'bitbit.rc')
        args += ['--', '-C', 'link-arg=' + str(Path('bitbit.res').resolve()), '-C', 'link-arg=/PDBALTPATH:%_PDB%']
    execute(*args, timeout=1800)
    binary = Path('target/release/bitbit-client' + ('.exe' if system == 'windows' else ''))
    if system == 'macos':
        target = mac_bundle(stage, binary)
    else:
        target = stage / binary.name
        shutil.copy2(binary, target)
    smoke(target, system)
    out = temp / 'packages'
    out.mkdir()
    base = f'bitbit-client-{VERSION}-{system}-{arch}'
    files = sorted(path for path in stage.rglob('*') if path.is_file())
    if system == 'linux':
        dest = out / (base + '.tar.gz')
        with tarfile.open(dest, 'w:gz') as archive:
            for path in files:
                archive.add(path, arcname=path.relative_to(stage), recursive=False)
    else:
        dest = out / (base + '.zip')
        with zipfile.ZipFile(dest, 'w', zipfile.ZIP_DEFLATED) as archive:
            for path in files:
                archive.write(path, arcname=path.relative_to(stage))
    announce(f'{hashlib.sha256(dest.read_bytes()).hexdigest()}  {dest.name}')


def main(command):
    require(re.fullmatch(r'\d+\.\d+\.\d+', VERSION) and re.fullmatch('[a-f0-9]{40}', REVISION))
    if command == 'select':
        print('matrix=' + json.dumps(select(os.environ['PLATFORM']), separators=(',', ':')))
        return
    system, arch = os.environ['CLIENT_OS'], os.environ['CLIENT_ARCH']
    require(arch in RUNNERS[system])
    temp = Path(os.environ['RUNNER_TEMP']).resolve()
    for key in list(os.environ):
        if key.startswith(('ACTIONS_', 'GITHUB_', 'INPUT_', 'RUNNER_', 'GH_')):
            del os.environ[key]
    triple = {'arm64': 'aarch64', 'x64': 'x86_64'}[arch] + {
        'windows': '-pc-windows-msvc', 'macos': '-apple-darwin', 'linux': '-unknown-linux-gnu'}[system]
    toolchain = RUST + '-' + triple
    if command == 'toolchain':
        subprocess.run(['rustup', 'toolchain', 'install', toolchain, '--profile', 'minimal',
                        '--component', 'clippy,rustfmt'], check=True)
        return
    require(command == 'package')
    os.environ.update(RUSTUP_TOOLCHAIN=toolchain, CARGO_PROFILE_DEV_DEBUG='0', CARGO_PROFILE_TEST_DEBUG='0',
                      CARGO_PROFILE_RELEASE_STRIP='symbols', CARGO_BUILD_JOBS='3', CARGO_INCREMENTAL='0',
                      CARGO_NET_RETRY='5', MACOSX_DEPLOYMENT_TARGET='13.0', TMPDIR=str(temp),
                      CARGO_ENCODED_RUSTFLAGS=f'--remap-path-prefix={temp}=build\x1f--remap-path-prefix={Path.home()}=home')
    package(system, arch, triple, temp)


if __name__ == '__main__':
    try:
        main(sys.argv[1])
    except Exception as error:
        announce('Stopped at ' + type(error).__name__)
        sys.exit(1)
