import { describe, it, expect, vi } from 'vitest'
import { api } from './client'

describe('api client', () => {
  it('login posts json and returns user', async () => {
    globalThis.fetch = vi.fn(async () => new Response(JSON.stringify({ ok: true, user: { id: 1, username: 'admin', role: 'admin' } }), { status: 200 })) as any
    const u = await api.login('admin', 'x')
    expect(u.username).toBe('admin')
  })
  it('throws on non-ok', async () => {
    globalThis.fetch = vi.fn(async () => new Response('nope', { status: 401 })) as any
    await expect(api.me()).rejects.toThrow()
  })
})
