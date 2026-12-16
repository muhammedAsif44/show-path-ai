/** Settings that come from the build environment (see .env.example). Nothing secret goes here. */

/** Where the Showpath API runs. Set VITE_API_URL in apps/meet/.env. */
export const API_URL: string = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(
  /\/$/,
  '',
);

/** The LiveKit data-channel topic that carries Showpath protocol messages (see docs/PROTOCOL.md). */
export const PROTOCOL_TOPIC = 'showpath.v1';

/** Name of the AI presenter shown in the UI. */
export const PRESENTER_NAME = 'Maya';

/**
 * The Showpath Helper Chrome extension. Its id is printed by `pnpm --filter @showpath/helper build`.
 * Empty means the Helper is not set up and the "Connect Helper" button is hidden.
 */
export const HELPER_EXTENSION_ID: string = import.meta.env.VITE_HELPER_EXTENSION_ID ?? '';

/**
 * The website of the product the customer shares, for example "app.orvynpms.com" or "localhost:3000".
 * The Helper asks permission for this ONE site. (Later the API will send it with the meeting.)
 */
export const PRODUCT_DOMAIN: string = import.meta.env.VITE_PRODUCT_DOMAIN ?? '';

/** Where to get the extension, shown when it is not installed. Optional. */
export const HELPER_INSTALL_URL: string = import.meta.env.VITE_HELPER_INSTALL_URL ?? '';
