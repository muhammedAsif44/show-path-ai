import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it } from 'vitest';

import { canShareScreen, isChromium, isPhone, level } from '@/lib/precheck';
import { CheckPage } from '@/routes/CheckPage';

const CHROME = 'Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/140.0 Safari/537.36';
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0) AppleWebKit/605.1.15 Mobile/15E148';

describe('pre-meeting checks', () => {
  it('knows a laptop Chrome from a phone', () => {
    expect([isChromium(CHROME), isPhone(CHROME)]).toEqual([true, false]);
    expect([isChromium(IPHONE), isPhone(IPHONE)]).toEqual([false, true]);
  });

  it('checks screen sharing and measures loudness', () => {
    expect(canShareScreen({ userAgent: CHROME, mediaDevices: {} })).toBe(false);
    expect(level(new Uint8Array([128, 128]))).toBe(0);
    expect(level(new Uint8Array([255, 1]))).toBe(1);
  });

  it('shows every check', () => {
    render(
      <MemoryRouter>
        <CheckPage />
      </MemoryRouter>,
    );
    for (const name of ['Browser', 'Screen sharing', 'Showpath Helper', 'Microphone', 'Speaker'])
      expect(screen.getByText(name)).toBeInTheDocument();
  });
});
