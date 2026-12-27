"""Move a verified delivery across runners as age ciphertext, never as a public candidate."""

import io
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from urllib.parse import urlsplit
import zipfile

from promote import API, REPO, http
from source import validate
from verify import MAX_ZIP, MIB, Request, digest, require, unzip, verify

ENV = os.environ
CIPHER = 'delivery.age'
LIMIT = MAX_ZIP + MIB


def age(*args, data):
    return subprocess.run(['/usr/bin/age', *args], input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          env={'PATH': '/usr/bin:/bin'}, check=True).stdout


def pack(root):
    folder = root / 'producer' / 'publish'
    require(not folder.is_symlink() and not folder.parent.is_symlink())
    names = {p.name for p in folder.iterdir()}
    require(len(names) == 2 and 'SHA256SUMS' in names)
    package, = names - {'SHA256SUMS'}
    version = re.fullmatch(r'bitbit-([0-9.]+)-linux-amd64\.tar\.gz', package)[1]
    require(not ENV['TAG'] or ENV['TAG'] == 'v' + version)
    outer = io.BytesIO()
    with zipfile.ZipFile(outer, 'w', compression=zipfile.ZIP_STORED) as archive:
        for name in ('SHA256SUMS', package):
            path = folder / name
            meta = path.lstat()
            require(stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1)
            require(0 < meta.st_size <= (MAX_ZIP if name == package else 256))
            payload = path.read_bytes()
            archive.writestr(name, payload)
    request = Request(version, ENV['GITHUB_RUN_ID'], ENV['SOURCE_SHA'], digest(payload))
    require(not ENV['REVISION'] or ENV['REVISION'] == request.sha)
    require(ENV['SOURCE_REPOSITORY'])
    verify(outer.getvalue(), request, int(ENV['GITHUB_RUN_ATTEMPT']), ENV['SOURCE_REPOSITORY'])
    if ENV['MODE'] == 'check':
        return
    recipient = ENV['RELEASE_AGE_RECIPIENT']
    require(re.fullmatch('age1[0-9a-z]{58}', recipient))
    sealed = age('-r', recipient, data=outer.getvalue())
    require(sealed.startswith(b'age-encryption.org/v1\n') and len(sealed) <= LIMIT)
    with (root / CIPHER).open('xb') as output:
        output.write(sealed)
    with open(ENV['GITHUB_OUTPUT'], 'a') as output:
        print('package=' + request.sha256, file=output)
        print('sealed=' + digest(sealed), file=output)


def download(root):
    # Never follow a redirect with the GitHub token, or extract by member name.
    artifact = ENV['ARTIFACT_ID']
    require(re.fullmatch('[1-9][0-9]{0,18}', artifact))
    location = http(API, REPO + '/actions/artifacts/' + artifact + '/zip', 'Bearer ' + ENV['GH_TOKEN'], status=302)
    url = urlsplit(location)
    require(url.scheme == 'https' and url.port in (None, 443) and url.username is None and not url.fragment)
    require(url.hostname.endswith(('.blob.core.windows.net', '.githubusercontent.com')))
    data = http(url.hostname, url.path + '?' + url.query, limit=LIMIT + MIB, accept='application/octet-stream')
    require(digest(data) == ENV['ARTIFACT_DIGEST'].removeprefix('sha256:'))
    sealed = unzip(data, {CIPHER: LIMIT})[CIPHER]
    require(digest(sealed) == ENV['SEALED_SHA256'])
    with (root / CIPHER).open('xb') as output:
        output.write(sealed)


def unpack(root):
    request = Request(ENV['TAG'][1:], ENV['GITHUB_RUN_ID'], ENV['REVISION'], ENV['PACKAGE_SHA256'])
    identity = ENV.pop('RELEASE_AGE_KEY').strip()
    require(identity.startswith('AGE-SECRET-KEY-1') and '\n' not in identity)
    data = age('-d', '-i', '-', str(root / CIPHER), data=(identity + '\n').encode())
    outer, image, config_id = verify(data, request, int(ENV['GITHUB_RUN_ATTEMPT']), None)
    directory = root / 'bitbit-release'
    directory.mkdir(mode=0o700)
    for name, payload in outer.items():
        (directory / name).write_bytes(payload)
    (directory / 'image.tar').write_bytes(image)
    (directory / 'id').write_text(config_id)


if __name__ == '__main__':
    try:
        os.umask(0o077)
        validate(ENV['MODE'], ENV['TAG'], ENV['REVISION'])
        require(ENV['MODE'] == 'publish' or sys.argv[1] == 'pack')
        {'pack': pack, 'download': download, 'unpack': unpack}[sys.argv[1]](Path(ENV['RUNNER_TEMP']))
    except Exception:
        sys.exit('Delivery blocked. Check the approved package layout, pins and transfer configuration privately.')
