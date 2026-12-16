/**
 * Turns the product domain from the meeting page ("app.example.com" or "localhost:3000")
 * into the one Chrome "match pattern" the Helper may ask permission for.
 *
 * Chrome match patterns have a scheme, a host and a path. We never build a pattern with a wildcard
 * host, so the Helper can only ever ask for the single site of the product.
 */
import { ProductDomainSchema } from '@showpath/protocol';

/** Hosts that run on the customer's own computer (development only). They use http, not https. */
const LOCAL_HOSTS: ReadonlySet<string> = new Set(['localhost', '127.0.0.1']);

/** The host name without the port, lower case. Returns null if the domain is not valid. */
export function hostOf(domain: string): string | null {
  const checked = ProductDomainSchema.safeParse(domain);
  if (!checked.success) return null;
  return checked.data.toLowerCase().replace(/:\d+$/, '');
}

/** "https://app.example.com/*" (or "http://localhost/*"). Null if the domain is not valid. */
export function patternForDomain(domain: string): string | null {
  const host = hostOf(domain);
  if (host === null) return null;
  const scheme = LOCAL_HOSTS.has(host) ? 'http' : 'https';
  return `${scheme}://${host}/*`;
}
