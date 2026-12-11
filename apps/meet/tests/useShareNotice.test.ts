import { act, renderHook } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { useShareNotice } from '@/hooks/useShareNotice';

describe('useShareNotice', () => {
  it('has no message at first', () => {
    const { result } = renderHook(() => useShareNotice());
    act(() => result.current.sync(false));
    expect(result.current.notice).toBeNull();
  });

  it('says "stopped" when sharing ends without our Stop button', () => {
    const { result } = renderHook(() => useShareNotice());
    act(() => result.current.sync(true));
    act(() => result.current.sync(false));
    expect(result.current.notice).toBe('stopped');
  });

  it('stays quiet when the customer pressed Stop themselves', () => {
    const { result } = renderHook(() => useShareNotice());
    act(() => result.current.sync(true));
    act(() => result.current.markUserStop());
    act(() => result.current.sync(false));
    expect(result.current.notice).toBeNull();
  });

  it('clears the message when sharing starts again', () => {
    const { result } = renderHook(() => useShareNotice());
    act(() => result.current.sync(true));
    act(() => result.current.sync(false));
    act(() => result.current.sync(true));
    expect(result.current.notice).toBeNull();
  });

  it('says "denied" when the browser refuses', () => {
    const { result } = renderHook(() => useShareNotice());
    act(() => result.current.markDenied());
    expect(result.current.notice).toBe('denied');
  });
});
