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
