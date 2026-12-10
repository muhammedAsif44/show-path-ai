import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach } from 'vitest';

// Vitest does not clean up between tests by itself here, so remove each test's page from the screen.
afterEach(() => cleanup());

// jsdom (the fake browser used in tests) lacks a few browser features that Radix UI needs.
class ResizeObserverStub {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}
globalThis.ResizeObserver ??= ResizeObserverStub;
