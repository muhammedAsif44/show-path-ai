/**
 * The pass a team member gets from the admin panel's "Join" button.
 *
 * The admin panel opens /staff#token=...&url=...&name=... The part after "#" is never sent to
 * any server (so it is not in server logs). We read it once, then remove it from the address
 * bar and the browser history, and keep it only in this tab's memory.
 */
import { z } from 'zod';

const Pass = z.object({
  token: z.string().min(20).max(4000),
  url: z.string().regex(/^wss?:\/\/\S+$/),
  name: z.string().max(200).default(''),
});

export type StaffPass = z.infer<typeof Pass>;

export function readStaffPass(hash: string): StaffPass | null {
  const params = new URLSearchParams(hash.startsWith('#') ? hash.slice(1) : hash);
  const parsed = Pass.safeParse({
    token: params.get('token') ?? '',
    url: params.get('url') ?? '',
    name: params.get('name') ?? '',
  });
  return parsed.success ? parsed.data : null;
}
