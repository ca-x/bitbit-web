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


def guard():
    branch = public('/branches/main')
    release = ENV['MODE'] == 'publish'
    require(branch['commit']['sha'] == ENV['GITHUB_SHA'] and (not release or branch['protected'] is True))
    for name in (['source-read', 'release'] if release else ['source-read']):
        path = '/environments/' + name
        environment = public(path)
        policy = environment['deployment_branch_policy']
        require(environment['name'] == name and policy['custom_branch_policies'] is True
                and policy['protected_branches'] is False)
        policies = public(path + '/deployment-branch-policies')
        rule, = policies['branch_policies']
        require(policies['total_count'] == 1 and rule['name'] == 'main' and rule['type'] == 'branch')
        require(not any(r['type'] == 'required_reviewers' for r in environment['protection_rules']))
        if name == 'release':
            require(environment.get('can_admins_bypass') is False)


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
    expected = {'guard': 'success', 'build': 'success',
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
    token = json.loads(http('ghcr.io', '/token?service=ghcr.io&scope=repository:' + path + ':pull,push', 'Basic ' + auth))['token']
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
    print('Checking GHCR version availability')
    image_absent(request, auth)
    guard()
    # Atomic, create-only reservation. No force, deletion, clobber or automatic retry.
    print('Reserving the public version tag')
    public('/git/refs', status=201, post={'ref': 'refs/tags/' + tag, 'sha': ENV['GITHUB_SHA']})
    image_absent(request, auth)
    (directory / 'config.json').write_text(json.dumps({'auths': {'ghcr.io': {'auth': auth}}}))
    print('Pushing verified image to GHCR')
    run('docker', 'image', 'push', request.image)
    guard()
    ref = public('/git/ref/tags/' + tag)['object']
    require(ref['type'] == 'commit' and ref['sha'] == ENV['GITHUB_SHA'])
    print('Publishing the offline bundle and checksums')
    changes = """本版新增个人资料、SMTP、邮箱或验证器两步验证、懒猫账号绑定，以及「关于」页的授权管理与客户端下载说明。拥有站点品牌权益的管理员可自定义站点名及登录 Logo。

**从 0.1.0 升级**：停服，备份原数据库和完整数据卷，沿用原项目名和卷。首次启动后，务必把新生成的 `/data/security.key` 与数据库一起备份。不要用旧程序打开新库。启用两步验证前先更新客户端，并在启用时保存备用码。

""" if tag == 'v0.1.1' else ''
    if tag == 'v0.1.2':
        changes = """- 在「关于 → 如何下载客户端？」直接获取[官网](https://ca-x.github.io/bitbit-web/#download)最新的 Windows、macOS 和 Linux 安装包与校验文件。每个系统独立发版，区分 x64 和 ARM64。
- 新建远程挂载仍默认仅自己可见。持有相应授权的组织可另建团队挂载，分别指定读者和连接管理员。现有个人连接不改变归属。
- 支持在「关于」确认商店授权权益更新。升级程序不会自动增加付费功能。

**从 0.1.0 / 0.1.1 升级**：先停服，备份数据库、完整数据卷及已有的 `security.key`。沿用原卷和项目名，设置 `BITBIT_REQUIRE_EXISTING=1`，确认可建表及索引。升级后重新备份，不要混跑新旧版本。回滚时先恢复升级前的完整快照。

"""
    if tag == 'v0.1.3':
        changes = """- 侧栏只保留文件导航和存储空间。点击右上角头像打开个人设置、管理设置（仅管理员）、关于、语言、外观和退出登录。手机端也可在头像菜单查看存储用量。
- 点击头像旁的「?」查看 Windows、macOS、Linux 客户端下载、安装与连接说明。「关于」页保留同一入口。

升级前请停服，备份原数据库、完整数据卷和已有的 `security.key`，沿用原项目名及卷，设置 `BITBIT_REQUIRE_EXISTING=1`。已有 0.1.2 桌面客户端无需重装。

"""
    if tag == 'v0.1.4':
        changes = """- 管理员可在「头像 → 关于 → 购买、续期或迁移授权」查看本机设备码和套餐设备数。一机一码按服务端计数，不限制连接的客户端数量。商店开放兑换时，可前往兑换，下载授权文件后回到这里导入。
- 普通套餐和旧版未绑定授权无需额外配置。使用一机一码前，请按包内 `docs/OPERATIONS.md` 为容器只读挂载稳定的宿主机标识。换机前先确认可从本地登录。仅有效的绑定在线授权可释放本机，**释放后原码永久作废**，需联系卖家重新签发，不影响其他服务器。

升级前请停服，一并备份数据库和完整数据卷（含已有的 `security.key`、`device.key` 和 `license.json`）。沿用原项目名、域名和数据卷，设置 `BITBIT_REQUIRE_EXISTING=1`。随包桌面客户端仅对齐版本，无需重装。

"""
    if tag == 'v0.1.5':
        changes = """- 浏览与预览：按类型区分文件和文件夹，滚动时保留列标题，手机可查看排序方向。关闭自己的普通预览后回到原文件，减少目录重载。
- 上传与连接：显示正在上传的文件和已完成数量，支持取消剩余上传。点击右上角「?」可复制本站地址，供桌面客户端连接。
- 调整登录、分享、设置与深色外观，修复深色下导入授权按钮文字难以辨认的问题。同步更新原生客户端的任务进度、冲突提示和窄窗布局。其他平台请从[官网下载](https://ca-x.github.io/bitbit-web/#download)。

升级前请停服，一并备份数据库和完整数据卷（含已有的 `security.key`、`device.key` 和 `license.json`）。沿用原项目名、域名和数据卷，设置 `BITBIT_REQUIRE_EXISTING=1`。已绑定设备的实例请保留原宿主机标识挂载。

"""
    if tag in ('v0.1.6', 'v0.1.7'):
        changes = """- 普通在线授权：在新服务器用购买邮箱直接迁移，或在原机确认「释放本机授权」，再用购买邮箱导入。到期日不变，容器不需要设备码。
- 商店开放买赠套餐时，新购可选择套餐。其余份数和赠品可用同一购买邮箱在「授权管理与领取赠品」中领取。
- 一机一码仍需原机释放后联系商家换码。离线授权不支持远程释放。移除本机文件不会自动释放授权。

升级前请停服，备份数据库和完整数据卷（含已有的 `security.key`、`device.key` 和 `license.json`）。沿用原项目名、域名和数据卷，设置 `BITBIT_REQUIRE_EXISTING=1`。已绑定设备的实例请保留原宿主机标识挂载。

"""
    if tag == 'v0.1.7':
        changes = """**升级顺序：先更新所有桌面客户端和 CLI 至 0.1.7 或更高，再升级服务端。** 旧版登录和已有会话均会收到 HTTP 426。[下载 Windows、macOS、Linux 客户端](https://ca-x.github.io/bitbit-web/#download)。新客户端可先连接旧站点。

- 脚本登录、二次验证和每个 Bearer 请求须带 `X-Bitbit-Client: api/1`；代理需透传该头。Bitbit 互挂请先更新发起连接的站点。
- 在客户端「设置 → 插件选项」调整同步详情分页和下次登录的默认传输方向。三个签名工作区只包含 JS 模块，原生 Rust 能力随应用发布。
- 视频插件可按账号保存默认倍速。另一台设备先保存后，本机会提示重新载入，不会覆盖对方的选择。

""" + changes
    notes = f"""私屿网盘 · Linux x86_64

{changes}下载下方 `{package}` 和 `SHA256SUMS` 到同一个空目录。离线包内含服务端镜像、Compose 配置、桌面客户端、许可及运维手册。无需下载 Source code。

```sh
sha256sum --check --strict SHA256SUMS
tar xzf {package}
cd {request.base}
sha256sum --check --strict SHA256SUMS
docker load -i {request.base}.tar
```

按包内 `docs/OPERATIONS.md` 设置管理员账号并启动。客户端 `./bitbit-client` 适用于 Ubuntu 24.04 x86_64（GTK 4.14）。

- 容器镜像：`{request.image}`
- 归档 SHA-256：`{request.sha256}`
- [部署说明与版本区别](https://ca-x.github.io/bitbit-web/) · [English](https://ca-x.github.io/bitbit-web/en/)
"""
    run('gh', 'release', 'create', tag, '--repo', PUBLIC, '--verify-tag', '--latest',
        '--title', '私屿网盘 Bitbit ' + tag, '--notes', notes, package, 'SHA256SUMS')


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
    require(command == 'guard' or (command == 'publish' and ENV['MODE'] == 'publish'))
    guard()
    if ENV['MODE'] == 'publish':
        require(pending(tag, revision, retry=True))
    if command == 'publish':
        request = Request(tag[1:], ENV['GITHUB_RUN_ID'], revision, ENV['PACKAGE_SHA256'])
        publish(request, Path(ENV['RUNNER_TEMP']) / 'bitbit-release')


if __name__ == '__main__':
    try:
        main(sys.argv[1])
    except Exception:
        sys.exit('Release blocked. Check branch, environments, immutable tag and release targets privately.')
