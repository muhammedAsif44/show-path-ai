/** Small checks that a web address belongs to the product domain or to an allowed meeting page. */
import { hostOf } from './domain';

/** True if the URL is on the product domain. If the domain has a port ("localhost:3000"), it must match too. */
export function urlMatchesDomain(url: string | undefined, domain: string): boolean {
  if (!url) return false;
  const host = hostOf(domain);
  if (host === null) return false;
  try {
    const parsed = new URL(url);
    if (parsed.hostname.toLowerCase() !== host) return false;
    const wantedPort = /:(\d+)$/.exec(domain)?.[1];
    return wantedPort === undefined || parsed.port === wantedPort;
  } catch {
    return false;
  }
}

/**
 * True if the sender URL matches one of the manifest's externally_connectable patterns.
 * Chrome already enforces this; we check again so a manifest mistake cannot open the door.
 */
export function isAllowedSender(url: string | undefined, patterns: readonly string[]): boolean {
  if (!url) return false;
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return false;
  }
  return patterns.some((pattern) => {
    const m = /^(https?):\/\/([^/:*]+)(?::(\d+))?\/\*$/.exec(pattern);
    if (!m) return false; // wildcards for the host are never accepted
    const [, scheme, host, port] = m;
    return (
      parsed.protocol === `${scheme}:` &&
      parsed.hostname === host &&
      (port === undefined || parsed.port === port)
    );
  });
}
