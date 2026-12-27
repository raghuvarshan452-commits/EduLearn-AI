import { describe, it, expect, vi, beforeEach } from 'vitest';
import { api } from '../services/api';

function mockFetchResponse(opts: {
  ok?: boolean;
  status?: number;
  body?: any;
  rawText?: string;
}) {
  const { ok = true, status = 200, body = {}, rawText } = opts;
  const textPayload = rawText !== undefined ? rawText : JSON.stringify(body);
  return vi.fn().mockResolvedValue({
    ok,
    status,
    json: async () => JSON.parse(textPayload),
    text: async () => textPayload,
  });
}

describe('Central API Client (services/api.ts)', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it('uses /api/v1 base URL and attaches JWT Authorization header when token exists', async () => {
    localStorage.setItem('edufusion_token', 'jwt-test-token');
    const fetchMock = mockFetchResponse({ body: { id: 1, email: 's@test.edu' } });
    vi.stubGlobal('fetch', fetchMock);

    const res = await api.getMe();
    expect(res).toEqual({ id: 1, email: 's@test.edu' });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/auth/me');
    expect(init.headers).toMatchObject({ Authorization: 'Bearer jwt-test-token' });
  });

  it('omits Authorization header when no token is stored', async () => {
    const fetchMock = mockFetchResponse({ body: { access_token: 'tok', user: { id: 1 } } });
    vi.stubGlobal('fetch', fetchMock);

    await api.login({ email: 'a@b.com', password: 'pw' });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/auth/login');
    expect(init.method).toBe('POST');
    expect((init.headers as Record<string, string>).Authorization).toBeUndefined();
  });

  it('handles HTTP 204 No Content cleanly without JSON parsing', async () => {
    const fetchMock = mockFetchResponse({ ok: true, status: 204, rawText: '' });
    vi.stubGlobal('fetch', fetchMock);

    const res = await api.deleteQuestionBankItem(42);
    expect(res).toBeUndefined();
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/question-bank/42');
    expect(fetchMock.mock.calls[0][1].method).toBe('DELETE');
  });

  it.each([
    [400, 'Bad request payload'],
    [401, 'Could not validate credentials'],
    [403, 'Forbidden resource'],
    [404, 'Not found'],
    [429, 'Rate limit exceeded'],
    [500, 'Internal server error'],
  ])('throws error detail on HTTP %i response', async (status, detail) => {
    vi.stubGlobal('fetch', mockFetchResponse({ ok: false, status, body: { detail } }));
    await expect(api.listSubjects()).rejects.toThrow(detail);
  });

  it('propagates network failure errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    await expect(api.getDashboardSummary()).rejects.toThrow('Failed to fetch');
  });

  it('throws on invalid JSON payload for 200 OK responses', async () => {
    vi.stubGlobal('fetch', mockFetchResponse({ ok: true, status: 200, rawText: '{not-valid-json' }));
    await expect(api.getAnalyticsOverview()).rejects.toThrow();
  });

  it('builds Question Bank filter query parameters accurately', async () => {
    const fetchMock = mockFetchResponse({ body: [] });
    vi.stubGlobal('fetch', fetchMock);

    await api.listQuestionBank({
      subject_id: 3,
      topic_id: 9,
      mark_allocation: '2 Marks',
      source_classification: 'SOURCE_VERIFIED',
    });

    const calledUrl: string = fetchMock.mock.calls[0][0];
    expect(calledUrl).toContain('/api/v1/question-bank?');
    expect(calledUrl).toContain('subject_id=3');
    expect(calledUrl).toContain('topic_id=9');
    expect(calledUrl).toContain('mark_allocation=2+Marks');
    expect(calledUrl).toContain('source_classification=SOURCE_VERIFIED');
  });
});
