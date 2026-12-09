import { describe, expect, it } from 'vitest';

import { envelope, safeParseMessage } from '@showpath/protocol';

describe('@showpath/protocol in admin', () => {
  it('accepts a valid status message from the agent', () => {
    const result = safeParseMessage({ ...envelope(), type: 'status', state: 'thinking' });
    expect(result.success).toBe(true);
  });

  it('rejects a message with an unknown type', () => {
    const result = safeParseMessage({ ...envelope(), type: 'arrow.blink' });
    expect(result.success).toBe(false);
  });
});
