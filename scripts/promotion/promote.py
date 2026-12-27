"""GitHub Actions entry points. Never include API, archive or subprocess text in logs."""

import base64
import http.client as client
import json
import os
from pathlib import Path
import subprocess
import sys

from source import validate
from verify import IMAGE, MIB, PUBLIC, Request, digest, require

ENV = os.environ
API = 'api.github.com'
REPO = '/repos/' + PUBLIC


def http(host, path, auth=None, *, status=200, limit=8 * MIB, post=None, accept='application/json'):
    # No automatic redirects, proxies, .netrc, diagnostic bodies or credentials in argv.
    headers = {'User-Agent': 'Bitbit-Release', 'Accept': accept}
    if host == API:
        headers['X-GitHub-Api-Version'] = '2022-11-28'
    if auth:
        headers['Authorization'] = auth
    if post:
        headers['Content-Type'] = 'application/json'
    connection = client.HTTPSConnection(host, timeout=90)
    try:
        connection.request('POST' if post else 'GET', path, json.dumps(post) if post else None, headers)
        response = connection.getresponse()
        require(response.status == status)
        if status == 302:
            return response.getheader('Location')
        data = response.read(limit + 1)
        require(len(data) <= limit)
        return data
    finally:
        connection.close()


def public(path, **kwargs):
    return json.loads(http(API, REPO + path, 'Bearer ' + ENV['GH_TOKEN'], **kwargs))


def guard(approved=False):
    branch = public('/branches/main')
    release = ENV['MODE'] == 'publish'
    require(branch['commit']['sha'] == ENV['GITHUB_SHA'] and (not release or branch['protected'] is True))
    require(not approved or release)
    for name in (['source-read', 'release'] if release else ['source-read']):
        path = '/environments/' + name
        environment = public(path)
        policy = environment['deployment_branch_policy']
        require(environment['name'] == name and policy['custom_branch_policies'] is True
                and policy['protected_branches'] is False)
        policies = public(path + '/deployment-branch-policies')
        rule, = policies['branch_policies']
        require(policies['total_count'] == 1 and rule['name'] == 'main' and rule['type'] == 'branch')
        if name != 'release':
            continue  # scheduled reads need a branch restriction, not human approval
        require(environment.get('can_admins_bypass') is False)
        review_rule, = [r for r in environment['protection_rules'] if r['type'] == 'required_reviewers']
        reviewers = review_rule['reviewers']
        require(review_rule['prevent_self_review'] is True and reviewers
                and all(r['type'] in ('User', 'Team') and type(r['reviewer']['id']) is int
                        and r['reviewer']['id'] > 0 for r in reviewers))
        if approved:
            reviews = public('/actions/runs/' + ENV['GITHUB_RUN_ID'] + '/approvals')
            applicable = [r for r in reviews if any(e['id'] == environment['id'] for e in r['environments'])]
            require(applicable and all(r['state'] == 'approved' and r['user']['type'] == 'User'
                                       and type(r['user']['id']) is int
                                       and r['user']['id'] > 0 and r['user']['id'] != int(ENV['GITHUB_ACTOR_ID'])
                                       for r in applicable))


def pages(path, key=None):
    for page in range(1, 101):
        response = public(f'{path}?per_page=100&page={page}')
        rows = response[key] if key else response
        require(isinstance(rows, list))
        yield from rows
        if len(rows) < 100:
            return
    raise ValueError('incomplete history')


def require_check(run):
    # A rerun with skipped jobs can be green without having built anything.
    require(run and run['run_attempt'] == 1 and run['status'] == 'completed' and run['conclusion'] == 'success')
    require(type(run['id']) is int and run['id'] > 0)
    jobs = list(pages(f"/actions/runs/{run['id']}/attempts/1/jobs", 'jobs'))
    expected = {'guard': 'success', 'build': 'success', 'approval': 'skipped',
                'recheck': 'skipped', 'publish': 'skipped'}
    require(len(jobs) == len(expected) and {job['name']: job['conclusion'] for job in jobs} == expected)


def pending(tag, revision, *, retry=False):
    validate('publish', tag, revision)
    if any(ref['name'] == tag for ref in pages('/tags')):
        return False
    seen = False
    check = None
    for run in pages('/actions/workflows/release.yml/runs', 'workflow_runs'):
        if run['event'] != 'workflow_dispatch' or run['head_branch'] != 'main':
            continue
        parts = run['display_title'].split()
        if len(parts) == 3 and parts[:2] == ['publish', tag]:
            require(parts[2] == revision)
            seen = True
        if (run['display_title'] == 'check main ' + revision and run['head_sha'] == ENV['GITHUB_SHA']
                and run['path'] == '.github/workflows/release.yml'
                and (not check or run['run_number'] > check['run_number'])):
            check = run
    if seen and not retry:  # A failed dispatch needs an explicit retry with the same pin.
        return False
    require_check(check)
    return True


def dispatch():
    (tag, revision), = json.loads(ENV['TAGS']).items()
    if pending(tag, revision):
        inputs = {'mode': 'publish', 'tag': tag, 'revision': revision}
        http(API, REPO + '/actions/workflows/release.yml/dispatches', 'Bearer ' + ENV['GH_TOKEN'],
             post={'ref': 'main', 'inputs': inputs, 'return_run_details': False}, status=204)


def image_absent(request, auth):
    path = IMAGE.removeprefix('ghcr.io/')
    token = json.loads(http('ghcr.io', '/token?service=ghcr.io&scope=repository:' + path + ':pull', 'Basic ' + auth))['token']
    require(token)
    types = ('application/vnd.oci.image.manifest.v1+json, application/vnd.oci.image.index.v1+json, '
             'application/vnd.docker.distribution.manifest.v2+json, application/vnd.docker.distribution.manifest.list.v2+json')
    result = http('ghcr.io', f'/v2/{path}/manifests/{request.version}', 'Bearer ' + token, status=404, accept=types)
    error, = json.loads(result)['errors']
    require(error['code'] in ('NAME_UNKNOWN', 'MANIFEST_UNKNOWN'))


def publish(request, directory):
    tag = 'v' + request.version
    package = request.base + '.tar.gz'
    require(digest((directory / package).read_bytes()) == request.sha256)
    require((directory / 'SHA256SUMS').read_text() == f'{request.sha256}  {package}\n')
    require(all(item['tag_name'] != tag for item in pages('/releases')))

    def run(*args):
        env = {key: ENV[key] for key in ('HOME', 'PATH', 'DOCKER_CONFIG') if key in ENV}
        if args[0] == 'gh':
            env['GH_TOKEN'] = ENV['GH_TOKEN']
        return subprocess.run(args, cwd=directory, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, check=True).stdout.decode().strip()

    # No registry credentials while loading; never create or run a container.
    ENV['DOCKER_CONFIG'] = str(directory)
    run('docker', 'image', 'load', '--input', 'image.tar')
    require(run('docker', 'image', 'inspect', '--format', '{{.Id}}', request.image) == (directory / 'id').read_text())
    auth = base64.b64encode(f"{ENV['GITHUB_ACTOR']}:{ENV['GH_TOKEN']}".encode()).decode()
    image_absent(request, auth)
    guard(approved=True)
    # Atomic, create-only reservation. No force, deletion, clobber or automatic retry.
    public('/git/refs', status=201, post={'ref': 'refs/tags/' + tag, 'sha': ENV['GITHUB_SHA']})
    image_absent(request, auth)
    (directory / 'config.json').write_text(json.dumps({'auths': {'ghcr.io': {'auth': auth}}}))
    run('docker', 'image', 'push', request.image)
    guard(approved=True)
    ref = public('/git/ref/tags/' + tag)['object']
    require(ref['type'] == 'commit' and ref['sha'] == ENV['GITHUB_SHA'])
    run('gh', 'release', 'create', tag, '--repo', PUBLIC, '--verify-tag', '--latest=false',
        '--title', 'Bitbit ' + tag, '--notes', f'Linux amd64 · {request.image} · SHA256: {request.sha256}',
        package, 'SHA256SUMS')


def main(command):
    os.umask(0o077)
    require(ENV['GITHUB_ACTIONS'] == 'true' and ENV['GITHUB_RUN_ATTEMPT'] == '1')
    require(ENV['GITHUB_REPOSITORY'] == PUBLIC and ENV['GITHUB_REF'] == 'refs/heads/main')
    require(ENV.get('RUNNER_DEBUG') != '1')
    if ENV['MODE'] == 'watch':
        require(ENV['GITHUB_EVENT_NAME'] in ('schedule', 'workflow_dispatch'))
        guard()
        if command == 'dispatch':
            dispatch()
        else:
            require(command == 'guard')
        return
    require(ENV['GITHUB_EVENT_NAME'] == 'workflow_dispatch')
    tag, revision = ENV['TAG'], ENV['REVISION']
    validate(ENV['MODE'], tag, revision)
    guard(approved=command != 'guard')
    if ENV['MODE'] == 'publish':
        require(pending(tag, revision, retry=True))
    if command == 'publish':
        request = Request(tag[1:], ENV['GITHUB_RUN_ID'], revision, ENV['PACKAGE_SHA256'])
        publish(request, Path(ENV['RUNNER_TEMP']) / 'bitbit-release')
    else:
        require(command in ('guard', 'approved'))


if __name__ == '__main__':
    try:
        main(sys.argv[1])
    except Exception:
        sys.exit('Release blocked. Check branch, environments, immutable tag, approvals and release targets privately.')
