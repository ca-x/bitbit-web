"""Offline verification only. Nothing is extracted by archive-provided path."""

import hashlib
import io
import json
import re
import stat
import struct
import tarfile
import zipfile
import zlib
from dataclasses import dataclass

PUBLIC = 'ca-x/bitbit-web'
IMAGE = 'ghcr.io/ca-x/bitbit'
MIB = 1024**2
MAX_ZIP = 256 * MIB
NUMBER = r'(?:0|[1-9][0-9]{0,17})'
TAG = re.compile(fr'v{NUMBER}\.{NUMBER}\.{NUMBER}')
# Reviewed bytes, not values supplied by the producer or by SHA256SUMS.
# Keep insertion order in sync with the producer's delivery manifest.
LEGAL = {
    'LICENSE': (MIB, 'df2232e5fc6ddb345accdfcff4e0c37176ee5624a66a09d408501392fa1836d0'),
    'LICENSE-VouchKit': (MIB, 'c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4'),
    'notices/Rust.txt': (8 * MIB - 1, '367edec4fb7b60bf754ad662a399c3f5c50c32a9b6210fe7ac816e4e3bf6b1cb'),
    'notices/Web.txt': (5 * MIB, '5e79da65bc30bffc3c99a01158c587e6cbc80591d2716a7119cc3a43d0f4786a'),
    'notices/RUST.md': (65536, '0f37bbf2d042bf22192903b2b358184371ad61b0a99ac5178f111db4aed842e4'),
    'notices/WEB.md': (65536, '700ef9bce221cd9782d28ca75892799cb97e83eec5c9e3bbe15d03c73660a47c'),
    'notices/System.txt': (128 * 1024, '7922fccf440d7defcde0bc7da2fc2958b871d7d5602ff20f524d7bea7311d974'),
}
LICENSES = {name: pin for name, (_, pin) in LEGAL.items()}
LEGAL_LIMITS = {name: limit for name, (limit, _) in LEGAL.items()}
CA = 'etc/ssl/certs/ca-certificates.crt'
CA_SHA256 = 'e356a5219f234da64b8589947e3a6f1ed9fc0906358c8d354d804bf3c0ff2f12'
DOCS = ('DAV-S3', 'OPERATIONS', 'SMB-NFS', 'SYNC')


def require(condition):
    if not condition:
        raise ValueError('validation failed')


def digest(data):
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Request:
    version: str
    run_id: str
    sha: str
    sha256: str

    def __post_init__(self):
        require(TAG.fullmatch('v' + self.version))
        require(re.fullmatch('[1-9][0-9]{0,18}', self.run_id))
        require(re.fullmatch('[0-9a-f]{40}', self.sha))
        require(re.fullmatch('[0-9a-f]{64}', self.sha256))

    @property
    def base(self):
        return f'bitbit-{self.version}-linux-amd64'

    @property
    def image(self):
        return f'{IMAGE}:{self.version}'


def gunzip(data, limit):
    decoder = zlib.decompressobj(31)
    raw = decoder.decompress(data, limit + 1)
    require(decoder.eof and not decoder.unused_data and len(raw) <= limit)
    return raw


def untar(raw, limits, directories, executable=None, *, oci=False):
    """Only short, direct headers. No links, sparse files, path overrides or hidden second tar."""
    files, seen = {}, set()
    offset = 0
    require(len(raw) % 512 == 0)
    while raw[offset:offset + 512].strip(b'\0'):
        header = raw[offset:offset + 512]
        item = tarfile.TarInfo.frombuf(header, 'ascii', 'strict')
        offset += 512
        name = item.name
        require(name not in seen and not item.linkname and not (item.mode & 0o6000))
        # Do not allow a second interpretation via a prefix or NUL suffix.
        field = header[:100].rstrip(b'\0')
        require(field == name.encode() or (item.isdir() and field == (name + '/').encode()))
        seen.add(name)
        if oci:
            require(len(seen) <= 12)
            if re.fullmatch('blobs/sha256/[0-9a-f]{64}', name):
                limits[name] = 256 * MIB
            if name in ('repositories', 'oci-layout', 'index.json') or re.fullmatch(r'[0-9a-f]{64}\.json', name):
                limits[name] = MIB
            if re.fullmatch(r'[0-9a-f]{64}/(?:VERSION|json|layer\.tar)', name):
                limits[name] = (256 if name.endswith('.tar') else 1) * MIB
            if item.isdir() and re.fullmatch('[0-9a-f]{64}', name):
                directories.add(name)
        if item.isdir():
            require(name in directories and item.size == 0)
            if name == 'notices' or name.endswith('/notices'):
                require(item.mode == 0o755)
            continue
        require(item.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and name in limits)
        require(0 < item.size <= limits[name] and not (item.mode & 0o1000))
        if name == executable:
            require(item.mode & 0o100 and not (item.mode & 0o022))
        elif not oci:
            require(not (item.mode & 0o133))  # No executable data or group/world writes.
            if name == CA or name in LICENSES or name.partition('/')[2] in LICENSES:
                require(item.mode == 0o644)
        end = offset + item.size
        files[name] = raw[offset:end]
        offset = (end + 511) // 512 * 512
        require(not raw[end:offset].strip(b'\0'))
    require(len(raw) >= offset + 1024 and not raw[offset:].strip(b'\0'))
    require(files.keys() == limits.keys())
    return files


def elf(data):
    require(data[:7] == b'\x7fELF\x02\x01\x01' and data[7] in (0, 3))
    kind, arch, version, entry, phoff, _, _, size, stride, count = struct.unpack_from('<HHIQQQIHHH', data, 16)
    require(kind in (2, 3) and arch == 62 and version == 1 and size == 64 and stride == 56)
    require(phoff >= size and phoff + stride * count <= len(data))
    for i in range(count):
        typ, flags, off, addr, _, length = struct.unpack_from('<IIQQQQ', data, phoff + stride * i)
        if typ == 1 and flags & 1 and addr <= entry < addr + length and off + length <= len(data):
            return
    raise ValueError('missing executable segment')


def json_object(raw):
    def unique(pairs):
        value = dict(pairs)
        require(len(value) == len(pairs))
        return value
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique)


def no_private_reference(data, repo):
    # Only the designated registry path may coincide with a producer identifier.
    if repo is None:  # The writer has no source identifier; it rechecks the pinned bytes.
        return
    text = data.lower().replace(IMAGE.encode(), b'')
    require(not re.search(re.escape(repo.lower().encode()) + rb'(?:\.git)?(?![a-z0-9_.-])', text))


def legacy_config(blobs, name, config, request):
    # Docker save can add exactly one v1 compatibility JSON beside the OCI graph.
    # Its filename, v1 ID and the repositories layer reference are distinct hashes.
    data = blobs[name]
    require(len(data) <= MIB and name == 'blobs/sha256/' + digest(data) and 'repositories' in blobs)
    legacy = json_object(data)
    require(legacy.keys() == {'id', 'created', 'container_config', 'config', 'architecture', 'os'})
    require(legacy['os'] == config['os'] == 'linux' and legacy['architecture'] == config['architecture'] == 'amd64')
    require(legacy['created'] == config['created'])
    defaults = {'Hostname': '', 'Domainname': '', 'User': '', 'AttachStdin': False, 'AttachStdout': False,
                'AttachStderr': False, 'Tty': False, 'OpenStdin': False, 'StdinOnce': False, 'Env': None,
                'Cmd': None, 'Image': '', 'Volumes': None, 'WorkingDir': '', 'Entrypoint': None, 'Labels': None,
                'OnBuild': None}
    for field, expected in [('config', config['config']), ('container_config', config.get('container_config', {}))]:
        actual = legacy[field]
        require(expected.items() <= actual.items())
        require(all(k in defaults and actual[k] == defaults[k] for k in actual.keys() - expected.keys()))
    diff, = config['rootfs']['diff_ids']
    require(re.fullmatch('sha256:[0-9a-f]{64}', diff))
    # Moby v1.CreateID sorts the outer keys, retaining nested struct field order.
    identifier = legacy.pop('id')
    legacy['layer_id'] = diff
    encoded = json.dumps(dict(sorted(legacy.items())), separators=(',', ':'), ensure_ascii=False).encode()
    require(digest(encoded) == identifier)
    repos = json_object(blobs['repositories'])
    require(repos == {IMAGE: {request.version: diff[7:]}} or repos == {IMAGE: {request.version: identifier}})


def oci_image(blobs, docker, request):
    require(json_object(blobs['oci-layout']) == {'imageLayoutVersion': '1.0.0'})
    used = set()

    def resolve(desc, limit=MIB):
        require(re.fullmatch('sha256:[0-9a-f]{64}', desc['digest']) and 'urls' not in desc)
        name = 'blobs/' + desc['digest'].replace(':', '/')
        blob = blobs[name]
        require(len(blob) == desc['size'] <= limit and desc['digest'] == 'sha256:' + digest(blob))
        used.add(name)
        return name, blob

    manifest = json_object(blobs['index.json'])
    for _ in range(2):  # containerd can wrap a single-platform manifest in a nested index
        require(manifest['schemaVersion'] == 2)
        descriptor, = manifest['manifests']
        if 'platform' in descriptor:
            platform = descriptor['platform']
            require(platform['os'] == 'linux' and platform['architecture'] == 'amd64')
        annotations = descriptor.get('annotations', {})
        require(annotations.get('io.containerd.image.name', request.image) == request.image)
        require(annotations.get('org.opencontainers.image.ref.name', request.version) in (request.version, request.image))
        manifest = json_object(resolve(descriptor)[1])
        if 'manifests' not in manifest:
            break
    require(manifest['schemaVersion'] == 2 and 'manifests' not in manifest)
    config_name, config = resolve(manifest['config'])
    layer, = manifest['layers']
    layer_name, raw = resolve(layer, 256 * MIB)
    extra = blobs.keys() - used - {'manifest.json', 'oci-layout', 'index.json', 'repositories'}
    if extra:
        name, = extra
        legacy_config(blobs, name, json_object(config), request)
    require(docker['Config'] == config_name and docker['Layers'] == [layer_name])
    return config, raw


def classic_image(blobs, docker):
    # Older Docker exporters use a config JSON and one legacy layer directory.
    config_name = docker['Config']
    config = blobs[config_name]
    require(config_name == digest(config) + '.json')
    layer, = docker['Layers']
    require(re.fullmatch(r'[0-9a-f]{64}/layer\.tar', layer))
    prefix = layer.split('/')[0] + '/'
    require(blobs.keys() <= {'manifest.json', 'repositories', config_name, layer, prefix + 'json', prefix + 'VERSION'})
    return config, blobs[layer]


def check_image(data, request, files, repo):
    blobs = untar(data, {'manifest.json': MIB}, {'blobs', 'blobs/sha256'}, oci=True)
    if 'repositories' in blobs:
        repos = json_object(blobs['repositories'])
        require(list(repos) == [IMAGE] and list(repos[IMAGE]) == [request.version])
    docker, = json_object(blobs['manifest.json'])
    require(docker['RepoTags'] == [request.image])
    if 'index.json' in blobs or 'oci-layout' in blobs:
        config_data, raw = oci_image(blobs, docker, request)
    else:
        config_data, raw = classic_image(blobs, docker)
    config = json_object(config_data)
    require(config['os'] == 'linux' and config['architecture'] == 'amd64')
    runtime = config['config']
    require(runtime['User'] == '10001:10001' and runtime['Entrypoint'] == ['/bitbit'] and runtime['Cmd'] == ['serve'])
    labels = {'version': request.version, 'revision': request.sha, 'source': 'https://github.com/' + PUBLIC,
              'licenses': 'LicenseRef-Bitbit'}
    for key, value in labels.items():
        require(runtime['Labels']['org.opencontainers.image.' + key] == value)
    if raw.startswith(b'\x1f\x8b'):
        raw = gunzip(raw, 256 * MIB)
    no_private_reference(raw, repo)
    require(config['rootfs'] == {'type': 'layers', 'diff_ids': ['sha256:' + digest(raw)]})
    root = untar(raw, {'bitbit': 240 * MIB, CA: 2 * MIB, **LEGAL_LIMITS},
                 {'data', 'tmp', 'etc', 'etc/ssl', 'etc/ssl/certs', 'notices'}, 'bitbit')
    require(digest(root[CA]) == CA_SHA256)
    for name in LICENSES:
        require(root[name] == files[name])
    elf(root['bitbit'])
    return 'sha256:' + digest(config_data)


def unzip(zip_data, limits):
    outer = {}
    with zipfile.ZipFile(io.BytesIO(zip_data)) as archive:
        require(len(archive.infolist()) == len(limits) and archive.start_dir > 0)
        for item in archive.infolist():
            name = item.filename
            require(name == item.orig_filename and name not in outer and name in limits)
            require(not (item.external_attr & 16 or item.flag_bits & 1))
            require(stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG))
            require(item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED))
            require(0 < item.file_size <= limits[name])
            outer[name] = archive.read(item)
            require(len(outer[name]) == item.file_size)
    return outer


def verify(zip_data, request, attempt, repo):
    require(0 < len(zip_data) <= MAX_ZIP and type(attempt) is int and attempt > 0)
    base = request.base
    package, image = base + '.tar.gz', base + '.tar'
    outer = unzip(zip_data, {package: MAX_ZIP, 'SHA256SUMS': 256})
    require(digest(outer[package]) == request.sha256)
    require(outer['SHA256SUMS'] == f'{request.sha256}  {package}\n'.encode())
    limits = {image: 280 * MIB, 'bitbit-client': 128 * MIB, 'space.heiyu.bitbit.png': 4 * MIB,
              'compose.yaml': 65536, '.env.example': 65536, **LEGAL_LIMITS,
              **{f'docs/{doc}.md': MIB for doc in DOCS}, 'BUILD.txt': 1024, 'SHA256SUMS': 4096}
    raw = gunzip(outer[package], 420 * MIB)
    no_private_reference(raw, repo)
    entries = untar(raw, {f'{base}/{k}': v for k, v in limits.items()},
                    {base, base + '/docs', base + '/notices'}, base + '/bitbit-client')
    del raw
    files = {k: entries[f'{base}/{k}'] for k in limits}
    sums = ''.join(f'{digest(files[k])}  {k}\n' for k in limits if k != 'SHA256SUMS')
    require(files['SHA256SUMS'] == sums.encode())
    for name, expected in LICENSES.items():
        require(digest(files[name]) == expected and '\0' not in files[name].decode('utf-8'))
    require(files['space.heiyu.bitbit.png'].startswith(b'\x89PNG\r\n\x1a\n'))
    images = [line.strip() for line in files['compose.yaml'].decode().splitlines() if line.strip().startswith('image:')]
    require(images == ['image: ${BITBIT_IMAGE:-' + request.image + '}'])
    elf(files['bitbit-client'])
    config_id = check_image(files[image], request, files, repo)
    build = (f'version={request.version}\nsha={request.sha}\nrun={request.run_id}\nattempt={attempt}\n'
             f'image={request.image}\nid={config_id}\n')
    require(files['BUILD.txt'] == build.encode())
    return outer, files[image], config_id
