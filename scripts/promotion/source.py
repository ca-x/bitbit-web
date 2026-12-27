"""Read Git refs only through the pinned SSH host. No private URLs in logs or Git config."""

import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

from verify import TAG, require

ENV = os.environ
SHA = re.compile('[0-9a-f]{40}')
CANDIDATE = Path(__file__).with_name('candidate.txt')
# https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints
HOST = 'github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl\n'
MAIN = 'refs/remotes/source/main'


def candidate():
    # One canonical line in the same public commit as the release workflow.
    pin = re.fullmatch(fr'({TAG.pattern}) ({SHA.pattern})\n', CANDIDATE.read_bytes().decode('ascii'))
    require(pin)
    return pin.groups()


def validate(mode, tag, revision):
    require(mode in ('check', 'publish'))
    require((not tag and mode == 'check') or TAG.fullmatch(tag))
    require((not revision and mode == 'check') or SHA.fullmatch(revision))
    if mode == 'publish':
        require((tag, revision) == candidate())


def git(root, *args, ssh=None):
    env = {'PATH': '/usr/bin:/bin', 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1',
           'GIT_TERMINAL_PROMPT': '0', 'GIT_NO_LAZY_FETCH': '1'}
    if ssh:
        env['GIT_SSH_COMMAND'] = ssh
    return subprocess.check_output(['git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.logAllRefUpdates=false', *args], cwd=root, env=env,
                                   stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL).strip()


def resolve(root, tag, expected='', *, at_tip=False):
    ref = 'refs/tags/' + tag if tag else MAIN
    sha = git(root, 'rev-parse', '--verify', ref + '^{commit}').decode('ascii')
    require(SHA.fullmatch(sha) and (not expected or expected == sha))
    if at_tip:
        require(git(root, 'rev-parse', '--verify', MAIN).decode('ascii') == sha)
    else:
        git(root, 'merge-base', '--is-ancestor', sha, MAIN)
    return sha


def fetch(root, repository, key, *, scan=False, checkout=False, tag=''):
    require(re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+', repository))
    require(repository.split('/')[1] not in ('.', '..') and key.strip())
    root.mkdir(mode=0o700)
    git(root, 'init', '-q')
    args = ['fetch', '--quiet', '--no-recurse-submodules', '--no-tags', '--no-write-fetch-head']
    if not checkout:
        args.append('--filter=tree:0')  # no file contents needed for ancestry checks
    args.extend(['git@github.com:' + repository + '.git', 'refs/heads/main:' + MAIN])
    if scan or tag:
        ref = 'refs/tags/' + ('v*' if scan else tag)
        args.append(ref + ':' + ref)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        private = Path(tmp) / 'identity'
        known = Path(tmp) / 'known_hosts'
        private.write_text(key.strip() + '\n')
        known.write_text(HOST)
        ssh = shlex.join(['ssh', '-F', '/dev/null', '-oBatchMode=yes', '-oIdentitiesOnly=yes',
                          '-oStrictHostKeyChecking=yes', '-oGlobalKnownHostsFile=/dev/null',
                          '-oUserKnownHostsFile=' + str(known), '-i', str(private)])
        git(root, *args, ssh=ssh)
    # Key files are gone before checkout. There is no configured remote or FETCH_HEAD.


def discover(root):
    tag, expected = candidate()
    ref = 'refs/tags/' + tag
    refs = git(root, 'for-each-ref', '--format=%(refname)', ref).splitlines()
    if ref.encode('ascii') not in refs:
        return {}
    return {tag: resolve(root, tag, expected)}


def main(command):
    os.umask(0o077)
    require(command in ('scan', 'checkout', 'recheck'))
    scan = command == 'scan'
    tag, expected = ENV.get('TAG', ''), ENV.get('REVISION', '')
    if not scan:
        validate(ENV['MODE'], tag, expected)
    base = Path(ENV['RUNNER_TEMP'])
    # Apart from the checkout itself, keep even Git metadata out of the public workspace.
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        root = (base if command == 'checkout' else Path(tmp)) / 'producer'
        fetch(root, ENV.pop('SOURCE_REPOSITORY'), ENV.pop('SRC_DEPLOY_KEY'), scan=scan,
              checkout=command == 'checkout', tag=tag)
        if scan:
            output = 'tags=' + json.dumps(discover(root), separators=(',', ':'))
        else:
            revision = resolve(root, tag, expected, at_tip=ENV['MODE'] == 'publish')
            if command == 'checkout':
                git(root, 'checkout', '-q', '--detach', revision)
                require(git(root, 'rev-parse', 'HEAD').decode() == revision)
            output = 'revision=' + revision
        with open(ENV['GITHUB_OUTPUT'], 'a') as handle:
            print(output, file=handle)


if __name__ == '__main__':
    try:
        main(sys.argv[1])
    except Exception:
        sys.exit('Source access or validation failed. Check the read-only key, tag, commit and main ancestry privately.')
