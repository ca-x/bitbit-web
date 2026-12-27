// Only read published metadata. No artifact from an Actions run is a release.
import { execFileSync, spawnSync } from 'node:child_process';
import { appendFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { latest } from '../src/release.mjs';

const metadata = execFileSync(
  'gh',
  ['api', '--paginate', '--slurp', 'repos/ca-x/bitbit-web/releases?per_page=100'],
  { maxBuffer: 32 << 20 },
);
const release = latest(JSON.parse(metadata).flat());
if (!release) {
  console.log('No stable release; keep download links hidden.');
} else {
  const { pkg, archive, sums } = release;
  for (const [url, expected] of [
    [pkg.sums, sums],
    [pkg.archive, archive],
  ]) {
    const response = await fetch(url, { signal: AbortSignal.timeout(120000) });
    if (!response.ok) throw Error('Public download unavailable');
    const digest = createHash('sha256');
    let bytes = 0;
    let manifest = '';
    for await (const chunk of response.body) {
      bytes += chunk.length;
      if (bytes > expected.size) throw Error('Unexpected attachment size');
      digest.update(chunk);
      if (url === pkg.sums) manifest += Buffer.from(chunk).toString();
    }
    if (bytes !== expected.size || digest.digest('hex') !== expected.hash) throw Error('Attachment mismatch');
    if (url === pkg.sums && manifest !== `${archive.hash}  ${pkg.base}.tar.gz\n`)
      throw Error('Unexpected checksum');
  }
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
