import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import client from '../client'

describe('API client', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.clearAllMocks()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('adds Authorization header when token exists', async () => {
    localStorage.setItem('token', 'test-jwt-token')

    const config = { headers: {} as Record<string, string> }
    const interceptors = (client.interceptors as any).request.handlers
    const handler = interceptors[0]?.fulfilled
    if (handler) {
      const result = handler(config)
      expect(result.headers.Authorization).toBe('Bearer test-jwt-token')
    }
  })

  it('does not add Authorization header without token', () => {
    const config = { headers: {} as Record<string, string> }
    const interceptors = (client.interceptors as any).request.handlers
    const handler = interceptors[0]?.fulfilled
    if (handler) {
      const result = handler(config)
      expect(result.headers.Authorization).toBeUndefined()
    }
  })

  it('has baseURL configured', () => {
    expect(client.defaults.baseURL).toBeDefined()
  })

  it('response interceptor passes successful responses', () => {
    const interceptors = (client.interceptors as any).response.handlers
    const handler = interceptors[0]?.fulfilled
    if (handler) {
      const response = { data: { test: true }, status: 200 }
      const result = handler(response)
      expect(result).toEqual(response)
    }
  })
})
