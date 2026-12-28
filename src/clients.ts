export interface Client {
  platform: 'windows' | 'macos' | 'linux';
  version: string;
  sums: string;
  packages: { arch: 'x64' | 'arm64'; url: string; size: number; sha256: string }[];
}

// Static pages and self-hosted servers use the same verified snapshot.
export const clients: Client[] = JSON.parse(import.meta.env.BITBIT_CLIENTS || '[]');
