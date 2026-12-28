// Only read published metadata. No artifact from an Actions run is a release.
import { execFileSync, spawnSync } from 'node:child_process';
import { appendFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { desktopReleases, latest } from '../src/release.mjs';

async function verify(url, expected, text = false) {
  const response = await fetch(url, { signal: AbortSignal.timeout(120000) });
  if (!response.ok) throw Error(`Public download unavailable: ${url}`);
  const digest = createHash('sha256');
  let bytes = 0;
  let manifest = '';
  for await (const chunk of response.body) {
    bytes += chunk.length;
    if (bytes > expected.size) throw Error('Unexpected attachment size');
    digest.update(chunk);
    if (text) manifest += Buffer.from(chunk).toString();
  }
  if (bytes !== expected.size || digest.digest('hex') !== expected.hash) throw Error('Attachment mismatch');
  return manifest;
}

const metadata = execFileSync(
  'gh',
  ['api', '--paginate', '--slurp', 'repos/ca-x/bitbit-web/releases?per_page=100'],
  { maxBuffer: 32 << 20 },
);
const list = JSON.parse(metadata).flat();
const clients = [];
for (const { checksum, ...client } of desktopReleases(list)) {
  const sums = await verify(client.sums, checksum, true);
  const lines = [...client.packages]
    .sort((a, b) => a.url.localeCompare(b.url))
    .map(({ sha256, url }) => `${sha256}  ${url.split('/').at(-1)}\n`)
    .join('');
  if (sums !== lines)
    throw Error('Unexpected desktop checksum');
  await Promise.all(client.packages.map(({ url, size, sha256 }) => verify(url, { size, hash: sha256 })));
  clients.push(client);
  console.log(`Verified ${client.platform} ${client.version}: x64 and ARM64`);
}
appendFileSync(process.env.GITHUB_ENV, `BITBIT_CLIENTS=${JSON.stringify(clients)}\n`);
const release = latest(list);
if (!release) {
  console.log('No stable server release; keep server links hidden.');
} else {
  const { pkg, archive, sums } = release;
  if ((await verify(pkg.sums, sums, true)) !== `${archive.hash}  ${pkg.base}.tar.gz\n`)
    throw Error('Unexpected checksum');
  await verify(pkg.archive, archive);
  // The image is also inside the verified offline bundle. Only advertise
  // the separate registry command if the exact tag is anonymously accessible.
  const pull = spawnSync('docker', ['pull', '--platform=linux/amd64', pkg.image], {
    stdio: 'inherit',
    timeout: 120000,
  });
  if (pull.status === 0) appendFileSync(process.env.GITHUB_ENV, `BITBIT_PUBLIC_IMAGE=${pkg.image}\n`);
  else console.warn('::warning::GHCR pull unavailable. Offering the verified offline archive only.');
  appendFileSync(process.env.GITHUB_ENV, `BITBIT_RELEASE=${pkg.version}\n`);
}
