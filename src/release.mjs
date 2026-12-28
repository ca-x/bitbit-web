export const releases = 'https://github.com/ca-x/bitbit-web/releases';
export const image = 'ghcr.io/ca-x/bitbit';
const semver = /^(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})$/;

export function delivery(version) {
  if (!version) return null;
  if (!semver.test(version)) throw Error('Invalid stable version');
  const base = `bitbit-${version}-linux-amd64`;
  const url = `${releases}/download/v${version}/`;
  return {
    version,
    base,
    archive: `${url}${base}.tar.gz`,
    sums: `${url}SHA256SUMS`,
    image: `${image}:${version}`,
  };
}

export function latest(list) {
  // A website rebuild must not turn a partial release into a working download.
  const versions = list.filter(
    (r) =>
      r.draft === false &&
      r.prerelease === false &&
      r.tag_name?.startsWith('v') &&
      semver.test(r.tag_name.slice(1)),
  );
  versions.sort((a, b) => b.tag_name.localeCompare(a.tag_name, 'en', { numeric: true }));
  if (!versions.length) return null;
  const r = versions[0];
  const pkg = delivery(r.tag_name.slice(1));
  return { pkg, archive: asset(r, pkg.base + '.tar.gz', 512 * 1024 * 1024), sums: asset(r, 'SHA256SUMS', 1024) };
}

function asset(r, name, maxBytes) {
  const matches = r.assets.filter((a) => a.name === name);
  const a = matches[0];
  if (
    matches.length !== 1 ||
    a.state !== 'uploaded' ||
    !Number.isSafeInteger(a.size) ||
    a.size <= 0 ||
    a.size > maxBytes ||
    !/^sha256:[a-f0-9]{64}$/.test(a.digest)
  )
    throw Error(`Missing or invalid release asset: ${name}`);
  return { size: a.size, hash: a.digest.slice(7) };
}

export const platforms = { windows: 'Windows', macos: 'macOS', linux: 'Linux' };

// Each OS has its own stable line. Neither a server tag nor a build artifact
// publishes a desktop download. Keep URLs on the fixed release origin.
export function desktopReleases(list) {
  const clients = [];
  for (const platform of Object.keys(platforms)) {
    const suffix = '-' + platform;
    const [r] = list
      .filter((r) => r.draft === false && r.prerelease === false && r.tag_name?.startsWith('v') &&
        r.tag_name.endsWith(suffix) && semver.test(r.tag_name.slice(1, -suffix.length)))
      .sort((a, b) => b.tag_name.localeCompare(a.tag_name, 'en', { numeric: true }));
    if (!r) continue;
    const version = r.tag_name.slice(1, -suffix.length);
    const base = `${releases}/download/${r.tag_name}/`;
    const ext = platform === 'linux' ? 'tar.gz' : 'zip';
    const packages = ['x64', 'arm64'].map((arch) => {
      const name = `bitbit-client-${version}-${platform}-${arch}.${ext}`;
      const { size, hash } = asset(r, name, 128 << 20);
      return { arch, url: base + name, size, sha256: hash };
    });
    clients.push({ platform, version, packages, sums: base + 'SHA256SUMS', checksum: asset(r, 'SHA256SUMS', 1024) });
  }
  return clients;
}
