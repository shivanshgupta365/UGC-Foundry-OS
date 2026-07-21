import {afterEach, describe, expect, it, vi} from 'vitest';
import {api} from './api';

afterEach(() => vi.restoreAllMocks());

describe('API client', () => {
  it('uses the same-origin desktop proxy and disables response caching', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({status: 'ok'}), {
        status: 200,
        headers: {'Content-Type': 'application/json'},
      }),
    );
    await expect(api<{status: string}>('/health')).resolves.toEqual({status: 'ok'});
    expect(fetchMock).toHaveBeenCalledWith('/api/health', expect.objectContaining({cache: 'no-store'}));
  });

  it('surfaces RFC-style problem details', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({detail: 'Project is not ready to render'}), {
        status: 409,
        headers: {'Content-Type': 'application/problem+json'},
      }),
    );
    await expect(api('/projects/example/render')).rejects.toThrow('Project is not ready to render');
  });
});
