/** Every call to the Showpath API. The browser sends the sign-in cookie by itself. */

export const API_URL: string = (
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'
).replace(/\/$/, '');

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const isFile = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      credentials: 'include',
      // The server refuses changes without this header (protects against other websites).
      headers: {
        'X-Requested-With': 'showpath',
        ...(body !== undefined && !isFile ? { 'Content-Type': 'application/json' } : {}),
      },
      body: body === undefined ? undefined : isFile ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check your connection and try again.');
  }
  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, errorText(data));
  return data as T;
}

function errorText(data: unknown): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const first = detail[0] as { loc?: unknown[]; msg?: string } | undefined;
    return `${String(first?.loc?.at(-1) ?? 'Input')}: ${first?.msg ?? 'is not valid'}`;
  }
  return 'Something went wrong. Please try again.';
}

export function fileForm(file: File): FormData {
  const form = new FormData();
  form.append('file', file);
  return form;
}
