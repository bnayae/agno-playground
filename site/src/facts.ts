import { readFileSync } from 'node:fs';
import { join } from 'node:path';

/**
 * The version in the `"agno==<version>"` pin. The quote before the name skips packages
 * whose name ends in `agno`, and a `#` before the pin means it is a comment.
 */
const AGNO_PIN = /^[^#\n]*"agno==(\d[\w.+!-]*)"/m;

export function parseAgnoVersion(pyproject: string): string {
  const version = AGNO_PIN.exec(pyproject)?.[1];
  if (version === undefined) {
    throw new Error('agno==<version> not found in pyproject.toml');
  }
  return version;
}

/** The working directory is `site/`: npm scripts and the Astro build both run there. */
export const agnoVersion = parseAgnoVersion(readFileSync(join(process.cwd(), '..', 'pyproject.toml'), 'utf8'));
