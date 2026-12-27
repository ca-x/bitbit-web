"""Synthetic data and mocked APIs only; no Docker, network, accounts or real builds."""

import gzip
import io
import json
from pathlib import Path
import struct
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import delivery
import promote
import source
from verify import CA, LEGAL_LIMITS, LICENSES, MIB, Request, digest, gunzip, untar, verify


SHA = 'a' * 40
REQUEST = Request('1.2.3', '123', SHA, '0' * 64)
TERMS = {name: name.encode() for name in (
    'LICENSE', 'LICENSE-VouchKit', 'notices/Rust.txt', 'notices/Web.txt',
    'notices/RUST.md', 'notices/WEB.md', 'notices/System.txt',
)}
ELF = (b'\x7fELF\x02\x01\x01'.ljust(16, b'\0') + struct.pack('<HHIQQQIHHHHHH', 3, 62, 1, 120, 64, 0, 0, 64, 56, 1, 0, 0, 0)
       + struct.pack('<IIQQQQQQ', 1, 5, 120, 120, 0, 1, 1, 1) + b'\0')


def tar(files, *, extra=None, modes=None):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w', format=tarfile.GNU_FORMAT) as archive:
        for name, data in files.items():
            member = tarfile.TarInfo(name)
            if data is None:
                member.type = tarfile.DIRTYPE
                member.mode = (modes or {}).get(name, 0o755)
                archive.addfile(member)
                continue
            member.size = len(data)
            member.mode = (modes or {}).get(name, 0o755 if name.endswith(('bitbit', 'bitbit-client')) else 0o644)
            archive.addfile(member, io.BytesIO(data))
        if extra:
            archive.addfile(extra)
    return buffer.getvalue()


def encode(obj):
    return json.dumps(obj).encode()


def fixture(fault='', *, terms=TERMS, layer_terms=None, ca=b'cert', modes=None, layer_modes=None):
    base, image = REQUEST.base, REQUEST.image
    layer = tar({'bitbit': ELF if fault != 'server' else b'bad', CA: ca, 'notices': None,
                 **(terms if layer_terms is None else layer_terms)}, modes=layer_modes)
    labels = {'version': REQUEST.version, 'revision': SHA, 'licenses': 'LicenseRef-Bitbit',
              'source': 'https://github.com/ca-x/bitbit-web'}
    if fault in labels:
        labels[fault] = 'wrong'
    config = {'architecture': 'amd64' if fault != 'platform' else 'arm64', 'os': 'linux',
              'config': {'User': '10001:10001', 'Entrypoint': ['/bitbit'], 'Cmd': ['serve'],
                         'Labels': {'org.opencontainers.image.' + k: v for k, v in labels.items()}},
              'rootfs': {'type': 'layers', 'diff_ids': ['sha256:' + digest(layer)]}}
    oci = {'oci-layout': encode({'imageLayoutVersion': '1.0.0'})}

    def blob(data):
        name = 'blobs/sha256/' + digest(data)
        oci[name] = data
        return name, {'size': len(data), 'digest': 'sha256:' + digest(data)}

    if fault.startswith('legacy'):
        config['created'] = '2026-01-01T00:00:00Z'
        legacy = {'created': config['created'], 'os': 'linux', 'architecture': 'amd64',
                  'config': {**config['config'], 'Hostname': ''}, 'container_config': {'Cmd': None}}
        if fault == 'legacy-platform':
            legacy['os'] = 'windows'
        if fault == 'legacy-override':
            legacy['config']['Entrypoint'] = ['/other']
        if fault == 'legacy-unknown':
            legacy['other'] = True
        v1 = dict(sorted({**legacy, 'layer_id': 'sha256:' + digest(layer)}.items()))
        legacy['id'] = '0' * 64 if fault == 'legacy-id' else digest(json.dumps(v1, separators=(',', ':')).encode())
        name, _ = blob(encode(legacy))
        if fault == 'legacy-digest':
            oci[name] += b' '
        if fault == 'legacy-extra':
            blob(b'{}')
        repo = image.split(':')[0]
        oci['repositories'] = encode({repo: {REQUEST.version: 'a' * 64 if fault == 'legacy-ref' else digest(layer)}})
    cfg, desc = blob(encode(config))
    path, ref = blob(layer if fault == 'raw' else gzip.compress(layer))
    _, manifest = blob(encode({'schemaVersion': 2, 'config': desc, 'layers': [ref]}))
    if fault == 'nested':
        _, manifest = blob(encode({'schemaVersion': 2, 'manifests': [manifest]}))
    if fault == 'orphan':
        blob(b'unreferenced')
    oci['index.json'] = encode({'schemaVersion': 2, 'manifests': [manifest]})
    oci['manifest.json'] = encode([{'Config': cfg, 'RepoTags': [image], 'Layers': [path]}])
    if fault == 'classic':
        directory = digest(layer) + '/'
        cfg = digest(encode(config)) + '.json'
        oci = {cfg: encode(config), directory + 'layer.tar': layer, directory + 'VERSION': b'1.0',
               directory + 'json': b'{}', 'manifest.json': encode([{'Config': cfg, 'RepoTags': [image],
                                                                  'Layers': [directory + 'layer.tar']}])}
    if fault == 'layout':
        oci['oci-layout'] = b'{}'
    if fault == 'blob':
        oci[path] += b'!'
    fields = (f'version=1.2.3\nsha={SHA}\nrun=123\nattempt=2\nimage={image}\nid={desc["digest"]}\n')
    files = {base + '.tar': tar(oci), 'bitbit-client': ELF if fault != 'client' else b'bad',
             'space.heiyu.bitbit.png': b'\x89PNG\r\n\x1a\n', 'compose.yaml': ('image: ${BITBIT_IMAGE:-' + image + '}').encode(),
             '.env.example': b'#', **terms, **{'docs/' + d + '.md': b'doc' for d in ('DAV-S3','OPERATIONS','SMB-NFS','SYNC')},
             'BUILD.txt': fields.encode()}
    if fault == 'private':
        files['docs/SYNC.md'] = b'github.com/example/project/secret'
    if fault == 'terms':
        files['LICENSE'] += b'!'
    if fault == 'extra':
        files['docs/RELEASE.md'] = b'!'
    files['SHA256SUMS'] = ''.join(f'{digest(v)}  {k}\n' for k, v in files.items()).encode()
    if fault == 'sums':
        files['SHA256SUMS'] += b'!'
    raw = tar({base + '/notices': None, **{base + '/' + k: v for k, v in files.items()}},
              extra=tarfile.TarInfo('../escape') if fault == 'path' else None, modes=modes)
    package = gzip.compress(raw + (raw if fault == 'hidden' else b''))
    name = base + '.tar.gz'
    outer = f'{digest(package)}  {name}\n'.encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=0) as archive:
        archive.writestr(name, package)
        info = zipfile.ZipInfo('../SHA256SUMS' if fault == 'zip-path' else 'SHA256SUMS')
        if fault == 'zip-link':
            info.external_attr = 0o120777 << 16
        archive.writestr(info, outer if fault != 'outer' else b'bad')
    return buffer.getvalue(), Request('1.2.3', '123', SHA, digest(package))


class Offline(unittest.TestCase):
    def setUp(self):
        self.pin = self.enterContext(patch.object(source, 'CANDIDATE'))
        self.pin.read_bytes.return_value = f'v1.2.3 {SHA}\n'.encode()
        self.enterContext(patch.dict(LICENSES, {k: digest(v) for k, v in TERMS.items()}))
        self.enterContext(patch('verify.CA_SHA256', digest(b'cert')))
        self.enterContext(patch.dict(promote.ENV, {}, clear=True))
        self.enterContext(patch('http.client.HTTPSConnection', side_effect=AssertionError))
        self.enterContext(patch('subprocess.run', side_effect=AssertionError))

    def test_dispatch_inputs(self):
        args = ['1.2.3', '123', SHA, 'b' * 64]
        for i, bad in ((0, 'v1.2.3'), (0, '1.02.3'), (0, '1.2.3/..'), (1, '123\n'), (1, '-2'),
                       (2, SHA.upper()), (2, SHA[:-1]), (3, '0' * 63), (3, 'g' * 64)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Request(*args[:i], bad, *args[i + 1:])

    def test_deliveries(self):
        for mode in ('raw', 'gzip', 'nested', 'classic', 'legacy'):
            outer, _, _ = verify(*fixture(mode), 2, 'example/project')
            self.assertEqual(set(outer), {REQUEST.base + '.tar.gz', 'SHA256SUMS'})

    def test_notice_contract(self):
        self.assertEqual(tuple(LICENSES), tuple(TERMS))
        self.assertEqual(tuple(LEGAL_LIMITS), tuple(TERMS))
        self.assertEqual(tuple(LEGAL_LIMITS.values()), (MIB, MIB, 8 * MIB - 1, 5 * MIB, 65536, 65536, 131072))
        self.assertEqual(CA, 'etc/ssl/certs/ca-certificates.crt')
        for name in TERMS:
            missing = {k: v for k, v in TERMS.items() if k != name}
            changed = {**TERMS, name: b'replaced'}
            # Individually test package membership, layer membership, byte parity
            # and independent pins even if *all* producer hashes were regenerated.
            for i, kwargs in enumerate((dict(terms=missing, layer_terms=TERMS), dict(layer_terms=missing),
                                        dict(layer_terms=changed), dict(terms=changed))):
                with self.subTest(name=name, case=i), self.assertRaises(ValueError):
                    verify(*fixture(**kwargs), 2, None)

    def test_no_extra_notice_files_or_custom_roots(self):
        for kwargs in (dict(ca=b'custom'), dict(terms={**TERMS, 'notices/src.rs': b'other'}),
                       dict(layer_terms={**TERMS, 'notices/extra.txt': b'other'}),
                       dict(layer_terms={**TERMS, 'notices/../other': b'other'}),
                       dict(terms=dict(reversed(TERMS.items()))),
                       dict(modes={REQUEST.base + '/notices': 0o777}),
                       dict(modes={REQUEST.base + '/notices/Web.txt': 0o755}),
                       dict(layer_modes={'notices': 0o700}),
                       dict(layer_modes={'notices/Rust.txt': 0o666}), dict(layer_modes={CA: 0o600})):
            with self.subTest(case=kwargs), self.assertRaises(ValueError):
                verify(*fixture(**kwargs), 2, 'example/project')

    def test_notice_bounds_even_if_pinned(self):
        name = 'notices/Rust.txt'
        data = b'a' * (MIB + 1)
        with patch.dict(LICENSES, {name: digest(data)}):
            verify(*fixture(terms={**TERMS, name: data}), 2, 'example/project')
        for name, limit in LEGAL_LIMITS.items():
            data = b'a' * (limit + 1)
            with self.subTest(name=name), patch.dict(LICENSES, {name: digest(data)}), self.assertRaises(ValueError):
                verify(*fixture(terms={**TERMS, name: data}), 2, None)

    def test_notice_content_even_if_pinned(self):
        name = 'notices/System.txt'
        for data in (b'\0', b'\xff', b'github.com/example/project/internal'):
            with self.subTest(data=data), patch.dict(LICENSES, {name: digest(data)}), self.assertRaises(ValueError):
                verify(*fixture(terms={**TERMS, name: data}), 2, 'example/project')

    def test_reject_corruption_even_with_recomputed_package_hash(self):
        for fault in ('zip-link', 'zip-path', 'outer', 'path', 'extra', 'hidden', 'sums', 'client', 'terms', 'blob',
                      'legacy-id', 'legacy-ref', 'legacy-digest', 'legacy-platform', 'legacy-extra', 'legacy-override',
                      'legacy-unknown', 'orphan', 'layout', 'private', 'platform', 'source', 'version', 'revision', 'licenses', 'server'):
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                verify(*fixture(fault), 2, 'example/project')
        data, request = fixture()
        with self.assertRaises(ValueError):
            verify(data, request, 1, 'example/project')
        with self.assertRaises(ValueError):
            verify(data, REQUEST, 2, 'example/project')

    def test_tar_restrictions(self):
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.CHRTYPE, tarfile.XHDTYPE):
            item = tarfile.TarInfo('b')
            item.type = kind
            with self.assertRaises(ValueError):
                untar(tar({'a': b'1'}, extra=item), {'a': 1, 'b': 1}, set())
        for data in (tar({'a': b'12'}), tar({'a': b'1'}, extra=tarfile.TarInfo('a'))):
            with self.assertRaises(ValueError):
                untar(data, {'a': 1}, set())

    def test_archive_boundaries(self):
        name = 'notices/Web.txt'
        raw = tar({name: b'a'})
        # Python's TarInfo alone truncates names at NUL; no hidden suffix or
        # nonzero padding may survive the raw header checks.
        for data in (tar({name + '\0other': b'a'}), raw[:513] + b'x' + raw[514:], raw + raw):
            with self.assertRaises(ValueError):
                untar(data, {name: 1}, {'notices'})
        gz = gzip.compress(raw)
        self.assertEqual(gunzip(gz, len(raw)), raw)
        for data, limit in ((gz, len(raw) - 1), (gz + gz, len(raw) * 2), (gz + b'!', len(raw))):
            with self.assertRaises(ValueError):
                gunzip(data, limit)

    def test_check_without_release_or_branch_protection(self):
        promote.ENV.update(GITHUB_SHA=SHA, MODE='check', GITHUB_RUN_ATTEMPT='1', GITHUB_ACTIONS='true',
                           GITHUB_REF='refs/heads/main', GITHUB_REPOSITORY='ca-x/bitbit-web',
                           GITHUB_EVENT_NAME='workflow_dispatch', TAG='', REVISION='')
        policy = {'custom_branch_policies': True, 'protected_branches': False}
        branch = {'protected': False, 'commit': {'sha': SHA}}
        rule = {'name': 'main', 'type': 'branch'}
        endpoints = {'/branches/main': branch, '/environments/source-read': {'name': 'source-read',
                     'deployment_branch_policy': policy}, '/environments/source-read/deployment-branch-policies':
                     {'total_count': 1, 'branch_policies': [rule]}}
        self.enterContext(patch.object(promote, 'public', side_effect=endpoints.__getitem__))
        promote.main('guard')
        with self.assertRaises(ValueError):
            promote.main('publish')
        for obj, key, bad in ((branch['commit'], 'sha', 'moved'), (rule, 'type', 'tag'), (rule, 'name', '*'),
                              (policy, 'custom_branch_policies', False), (promote.ENV, 'GITHUB_RUN_ATTEMPT', '2')):
            with patch.dict(obj, {key: bad}), self.subTest(key=key), self.assertRaises(ValueError):
                promote.main('guard')
        with patch.dict(promote.ENV, MODE='publish', TAG='v1.2.3', REVISION=SHA), self.assertRaises(ValueError):
            promote.main('guard')

    def history(self):
        promote.ENV.update(TAGS=json.dumps({'v1.2.3': SHA}), GH_TOKEN='fixture', GITHUB_SHA='b' * 40)
        runs = [{'id': 7, 'run_number': 3, 'run_attempt': 1, 'event': 'workflow_dispatch', 'head_branch': 'main',
                 'path': '.github/workflows/release.yml', 'status': 'completed', 'conclusion': 'success',
                 'display_title': 'check main ' + SHA, 'head_sha': promote.ENV['GITHUB_SHA']}]
        jobs = [{'name': name, 'conclusion': 'success' if name in ('guard', 'build') else 'skipped'}
                for name in ('guard', 'build', 'approval', 'recheck', 'publish')]
        tags = [{'name': 'v1.0.0'}]
        paths = {'/tags': tags, '/actions/workflows/release.yml/runs': runs, '/actions/runs/7/attempts/1/jobs': jobs}
        self.enterContext(patch.object(promote, 'pages', side_effect=lambda path, *args: paths[path]))
        return tags, runs, jobs

    def test_dispatch_pins_and_deduplication(self):
        tags, runs, _ = self.history()
        with patch.object(promote, 'http') as http:
            promote.dispatch()
            self.assertEqual(http.call_args.kwargs['post'], {'ref': 'main', 'return_run_details': False, 'inputs': {
                'mode': 'publish', 'tag': 'v1.2.3', 'revision': SHA}})
            runs.append(dict(runs[0], conclusion='failure', display_title='publish v1.2.3 ' + SHA))
            promote.dispatch()
            http.assert_called_once()
        self.assertTrue(promote.pending('v1.2.3', SHA, retry=True))
        with patch.dict(runs[-1], display_title='publish v1.2.3 ' + 'c' * 40), self.assertRaises(ValueError):
            promote.pending('v1.2.3', SHA, retry=True)
        tags.append({'name': 'v1.2.3'})
        self.assertFalse(promote.pending('v1.2.3', SHA, retry=True))

    def test_publish_requires_latest_matching_check_and_actual_build(self):
        _, runs, jobs = self.history()
        for bad in (dict(head_sha=SHA), dict(display_title='check main'), dict(path='other.yml'),
                    dict(head_branch='other'), dict(event='push'), dict(run_attempt=2), dict(conclusion='failure')):
            with self.subTest(bad=bad), patch.dict(runs[0], bad), self.assertRaises(ValueError):
                promote.pending('v1.2.3', SHA, retry=True)
        for job in jobs:
            bad = 'skipped' if job['conclusion'] == 'success' else 'success'
            with patch.dict(job, conclusion=bad), self.assertRaises(ValueError):
                promote.pending('v1.2.3', SHA)
        runs.append(dict(runs[0], run_number=4, status='in_progress', conclusion=None))
        with self.assertRaises(ValueError):
            promote.pending('v1.2.3', SHA, retry=True)

    def test_manual_and_watch_cannot_select_another_pair(self):
        for tag, sha in [('v1.2.4', SHA), ('v1.2.3', 'b' * 40)]:
            with self.assertRaises(ValueError):
                source.validate('publish', tag, sha)
            with patch.dict(promote.ENV, TAGS=json.dumps({tag: sha})), self.assertRaises(ValueError):
                promote.dispatch()
        line = self.pin.read_bytes.return_value
        for invalid in (line.rstrip(), line + line, line.upper(), line[:20] + b'\n', b'v01.2.3' + line[6:]):
            self.pin.read_bytes.return_value = invalid
            with self.assertRaises(ValueError):
                source.candidate()

    def test_mode_validation(self):
        source.validate('check', '', '')
        source.validate('publish', 'v1.2.3', SHA)
        for args in [('publish', '', SHA), ('publish', 'v1.2.3', ''), ('check', 'v01.2.3', ''),
                     ('publish', 'v1.2.3-rc', SHA), ('check', '../main', ''), ('other', '', '')]:
            with self.assertRaises(ValueError):
                source.validate(*args)

    def test_delivery_check_no_transfer_and_sealed_publish(self):
        data, request = fixture()
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        folder = root / 'producer' / 'publish'
        folder.mkdir(parents=True)
        for name, payload in verify(data, request, 2, 'example/project')[0].items():
            (folder / name).write_bytes(payload)
        promote.ENV.update(SOURCE_SHA=SHA, SOURCE_REPOSITORY='example/project', MODE='check', TAG='', REVISION='',
                           GITHUB_RUN_ATTEMPT='2', GITHUB_RUN_ID='123')
        delivery.pack(root)
        self.assertEqual(list(root.iterdir()), [folder.parent])
        out = root / 'outputs'
        promote.ENV.update(MODE='publish', TAG='v1.2.3', REVISION=SHA, GITHUB_OUTPUT=str(out),
                           RELEASE_AGE_RECIPIENT='age1' + 'a' * 58)
        sealed = b'age-encryption.org/v1\nfixture'
        with patch.object(delivery, 'age', return_value=sealed) as encryption:
            delivery.pack(root)
            payload = encryption.call_args.kwargs['data']
        self.assertEqual((root / delivery.CIPHER).read_bytes(), sealed)
        self.assertEqual(out.read_text(), f'package={request.sha256}\nsealed={digest(sealed)}\n')
        with patch.object(delivery, 'age', return_value=payload), patch.dict(promote.ENV,
                RELEASE_AGE_KEY='AGE-SECRET-KEY-1fixture', PACKAGE_SHA256='0' * 64), self.assertRaises(ValueError):
            delivery.unpack(root)
        self.assertFalse((root / 'bitbit-release').exists())
        with patch.object(delivery, 'age', return_value=payload), patch.dict(promote.ENV,
                RELEASE_AGE_KEY='AGE-SECRET-KEY-1fixture', PACKAGE_SHA256=request.sha256):
            delivery.unpack(root)
        self.assertEqual((root / 'bitbit-release' / 'SHA256SUMS').read_bytes(), (folder / 'SHA256SUMS').read_bytes())

    def test_download_pins_and_redirect(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as archive:
            archive.writestr(delivery.CIPHER, b'ciphertext')
        promote.ENV.update(ARTIFACT_ID='10', ARTIFACT_DIGEST=digest(buf.getvalue()), GH_TOKEN='fixture',
                           SEALED_SHA256=digest(b'ciphertext'))
        url = 'https://fixture.blob.core.windows.net/download?token=unused'
        for key in ('ARTIFACT_DIGEST', 'SEALED_SHA256'):
            with patch.dict(promote.ENV, {key: '0' * 64}), patch.object(delivery, 'http', side_effect=[
                    url, buf.getvalue()]), self.assertRaises(ValueError):
                delivery.download(root)
        with patch.object(delivery, 'http', return_value='https://example.org/'), self.assertRaises(ValueError):
            delivery.download(root)
        with patch.object(delivery, 'http', side_effect=[url, buf.getvalue()]) as http:
            delivery.download(root)
            self.assertEqual(http.call_args.args, ('fixture.blob.core.windows.net', '/download?token=unused'))
        self.assertEqual((root / delivery.CIPHER).read_bytes(), b'ciphertext')

    def test_api_rejects_unknown_status(self):
        promote.ENV['GH_TOKEN'] = 'fixture'
        with patch('http.client.HTTPSConnection') as connection:
            response = connection.return_value.getresponse.return_value
            response.status, response.read.return_value = 200, b'{}'
            self.assertEqual(promote.public('/test'), {})
            response.status = 403
            with self.assertRaises(ValueError):
                promote.public('/test')

    def test_publish_create_only(self):
        data, request = fixture()
        outer, image, config_id = verify(data, request, 2, 'example/project')
        promote.ENV.update(GITHUB_SHA=SHA, GITHUB_ACTOR='fixture', GH_TOKEN='fixture')
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        for key, value in {**outer, 'image.tar': image, 'id': config_id.encode()}.items():
            (root / key).write_bytes(value)
        public = self.enterContext(patch.object(promote, 'public'))
        public.return_value = [{'tag_name': 'v1.2.3', 'draft': True}]
        with self.assertRaises(ValueError):
            promote.publish(request, root)
        commands = self.enterContext(patch('subprocess.run'))
        commands.return_value.stdout = config_id.encode()
        public.return_value = []
        registry = self.enterContext(patch.object(promote, 'http'))
        registry.side_effect = [encode({'token': 'fixture'}), encode({'errors': [{'code': 'DENIED'}]})]
        with self.assertRaises(ValueError):
            promote.publish(request, root)
        self.assertEqual(registry.call_args.kwargs['status'], 404)
        self.assertFalse(any('post' in call.kwargs for call in public.call_args_list))
        self.assertFalse(any('push' in call.args[0] for call in commands.call_args_list))
        self.enterContext(patch.object(promote, 'guard'))
        registry.side_effect = [encode({'token': 'fixture'}), encode({'errors': [{'code': 'MANIFEST_UNKNOWN'}]})] * 2
        public.side_effect = [[], {}, {'object': {'type': 'commit', 'sha': SHA}}]
        promote.publish(request, root)
        self.assertEqual(public.call_args_list[-2].kwargs['post'], {'ref': 'refs/tags/v1.2.3', 'sha': SHA})
        self.assertEqual(commands.call_args_list[-2].args[0], ('docker', 'image', 'push', request.image))
        self.assertEqual(commands.call_args.args[0][-2:], (request.base + '.tar.gz', 'SHA256SUMS'))

    def test_approval(self):
        promote.ENV.update(GITHUB_SHA=SHA, MODE='publish', GITHUB_ACTOR_ID='10', GITHUB_RUN_ID='7')
        protection = {'type': 'required_reviewers', 'prevent_self_review': True, 'reviewers': [
            {'type': 'User', 'reviewer': {'id': 11}}]}
        policy = {'type': 'branch', 'name': 'main'}
        review = {'user': {'id': 11, 'type': 'User'}, 'state': 'approved', 'environments': [{'id': 2}]}

        reviews = [review]

        env = {'can_admins_bypass': False}

        def public(path):
            if path.endswith('approvals'):
                return reviews
            if path.endswith('policies'):
                return {'total_count': 1, 'branch_policies': [policy]}
            if path.endswith('main'):
                return {'protected': True, 'commit': {'sha': SHA}}
            return {**env, 'name': path.split('/')[-1], 'id': 2, 'protection_rules': [protection],
                    'deployment_branch_policy': {'custom_branch_policies': True, 'protected_branches': False}}

        self.enterContext(patch.object(promote, 'public', side_effect=public))
        promote.guard(approved=True)
        with patch.dict(env, clear=True), self.assertRaises(ValueError):
            promote.guard(approved=True)
        for history in ([], [review, {**review, 'state': 'rejected'}]):
            reviews[:] = history
            with self.assertRaises(ValueError):
                promote.guard(approved=True)
        reviews[:] = [review]
        for obj, key, bad in ((env, 'can_admins_bypass', True), (protection, 'prevent_self_review', False),
                              (protection, 'reviewers', []),
                              (policy, 'type', 'tag'), (policy, 'name', '*'), (review['user'], 'id', 10),
                              (review['user'], 'type', 'Bot'), (review, 'state', 'rejected'), (review, 'environments', [])):
            with patch.dict(obj, {key: bad}), self.subTest(key=key), self.assertRaises(ValueError):
                promote.guard(approved=True)


class LocalOnly(unittest.TestCase):
    def test_main_tag_ancestry_and_pin(self):
        # Disposable, local-only object store. No remote and no checkout of real code.
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))

        def git(*args):
            return source.git(root, '-c', 'user.name=Fixture', '-c', 'user.email=test@example.org', *args).decode()

        git('init', '-q')
        tree = git('mktree')
        base = git('commit-tree', tree, '-m', 'base')
        main = git('commit-tree', tree, '-p', base, '-m', 'head')
        git('update-ref', source.MAIN, main)
        self.assertEqual(source.resolve(root, ''), main)
        pin = self.enterContext(patch.object(source, 'CANDIDATE'))
        pin.read_bytes.return_value = f'v1.2.3 {base}\n'.encode()
        self.assertEqual(source.discover(root), {})
        git('tag', 'v1.3.0', main)
        git('tag', 'v1.3.1-rc1', main)
        self.assertEqual(source.discover(root), {})
        git('tag', '-a', 'v1.2.3', base, '-m', 'fixture')
        self.assertEqual(source.discover(root), {'v1.2.3': base})
        with self.assertRaises(ValueError):
            source.resolve(root, 'v1.2.3', base, at_tip=True)
        self.assertEqual(source.resolve(root, 'v1.3.0', main, at_tip=True), main)
        pin.read_bytes.return_value = f'v1.2.3 {main}\n'.encode()
        with self.assertRaises(ValueError):
            source.discover(root)
        with self.assertRaises(ValueError):
            source.resolve(root, 'v1.2.3', main)
        git('update-ref', source.MAIN, base)
        with self.assertRaises(subprocess.CalledProcessError):
            source.resolve(root, 'v1.3.0', main)

    def test_source_commands_receive_no_log_or_secret_channels(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        (root / 'producer').mkdir()
        for tool, body in [('git', 'echo "$SOURCE_SHA"'), ('python3', 'echo 1.2.3'),
                           ('cargo', 'echo private; echo private >&2; test ! -e /proc/self/fd/3 && '
                                     'test -z "$SRC_DEPLOY_KEY$GH_TOKEN$GITHUB_OUTPUT"')]:
            path = root / tool
            path.write_text('#!/bin/bash\n' + body + '\n')
            path.chmod(0o700)
        result = subprocess.run(['bash', '-c', 'exec 3>&1; bash scripts/promotion/build.sh server'],
                                cwd=Path(__file__).resolve().parents[2], capture_output=True, check=True,
                                env=dict(PATH=str(root) + ':/usr/bin', RUNNER_TEMP=str(root), HOME=str(root),
                                         GITHUB_WORKSPACE=str(Path(__file__).resolve().parents[2]), GITHUB_RUN_ID='1',
                                         GITHUB_RUN_ATTEMPT='1', SOURCE_SHA=SHA, TAG='v1.2.3', GH_TOKEN='test',
                                         SRC_DEPLOY_KEY='test', GITHUB_OUTPUT='test'))
        self.assertEqual(result.stdout + result.stderr, b'')


if __name__ == '__main__':
    unittest.main()
