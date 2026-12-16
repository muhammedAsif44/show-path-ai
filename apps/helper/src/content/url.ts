/**
 * The page address we report. Query strings and hashes often hold tokens or personal data,
 * so they are dropped. The only exception is a hash that looks like a route ("#/invoices"),
 * because some apps keep their pages there.
 */
export function safeUrl(href: string): string {
  try {
    const url = new URL(href);
    const route = url.hash.startsWith('#/') ? url.hash.split('?')[0] : '';
    return `${url.origin}${url.pathname}${route ?? ''}`;
  } catch {
    return href.split(/[?#]/)[0] ?? href;
  }
}
