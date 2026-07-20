import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { renderHook, act, waitFor } from '@testing-library/react'
import { type ReactNode } from 'react'
import { AuthProvider, useAuth } from '../AuthContext'

const mockNavigate = vi.fn()
vi.mock('react-router-dom', () => ({
  useNavigate: () => mockNavigate,
}))

const mockGet = vi.fn()
const mockPost = vi.fn()
vi.mock('../../api/client', () => ({
  default: {
    get: (...args: unknown[]) => mockGet(...args),
    post: (...args: unknown[]) => mockPost(...args),
  },
}))

function createWrapper() {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <AuthProvider>{children}</AuthProvider>
  }
}

describe('AuthContext', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.clearAllMocks()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('initial state without token: user is null', () => {
    const wrapper = createWrapper()
    const { result } = renderHook(() => useAuth(), { wrapper })

    expect(result.current.user).toBeNull()
    expect(result.current.token).toBeNull()
    expect(result.current.isAuthenticated).toBe(false)
  })

  it('initial state with token: fetches user from /auth/me', async () => {
    const fakeUser = { id: '1', username: 'admin', full_name: 'Admin User', role: 'admin', position: '', company_ogrn: '1027700132195' }
    localStorage.setItem('token', 'fake-jwt-token')
    mockGet.mockResolvedValueOnce({ data: fakeUser })

    const wrapper = createWrapper()
    const { result } = renderHook(() => useAuth(), { wrapper })

    await waitFor(() => {
      expect(result.current.user).toEqual(fakeUser)
    })
    expect(result.current.isAuthenticated).toBe(true)
    expect(mockGet).toHaveBeenCalledWith('/auth/me')
  })

  it('initial state with invalid token: clears storage', async () => {
    localStorage.setItem('token', 'invalid-token')
    mockGet.mockRejectedValueOnce(new Error('401'))

    const wrapper = createWrapper()
    const { result } = renderHook(() => useAuth(), { wrapper })

    await waitFor(() => {
      expect(result.current.user).toBeNull()
    })
    expect(result.current.isAuthenticated).toBe(false)
    expect(localStorage.getItem('token')).toBeNull()
  })

  it('login: stores token and fetches user', async () => {
    const fakeUser = { id: '1', username: 'admin', full_name: 'Admin User', role: 'admin', position: '', company_ogrn: '1027700132195' }
    mockPost.mockResolvedValueOnce({ data: { access_token: 'new-token' } })
    mockGet.mockResolvedValue({ data: fakeUser })

    const wrapper = createWrapper()
    const { result } = renderHook(() => useAuth(), { wrapper })

    await act(async () => {
      await result.current.login('1027700132195', 'admin', 'admin123')
    })

    expect(mockPost).toHaveBeenCalledWith('/auth/login', {
      company_ogrn: '1027700132195',
      username: 'admin',
      password: 'admin123',
    })
    expect(localStorage.getItem('token')).toBe('new-token')
    expect(result.current.user).toEqual(fakeUser)
    expect(result.current.isAuthenticated).toBe(true)
  })

  it('login: throws on error', async () => {
    mockPost.mockRejectedValueOnce(new Error('401 Unauthorized'))

    const wrapper = createWrapper()
    const { result } = renderHook(() => useAuth(), { wrapper })

    await expect(
      act(async () => {
        await result.current.login('bad', 'bad', 'bad')
      })
    ).rejects.toThrow()

    expect(result.current.user).toBeNull()
    expect(result.current.isAuthenticated).toBe(false)
  })

  it('logout: clears token and user', async () => {
    const fakeUser = { id: '1', username: 'admin', full_name: 'Admin User', role: 'admin', position: '', company_ogrn: '1027700132195' }
    localStorage.setItem('token', 'existing-token')
    mockGet.mockResolvedValueOnce({ data: fakeUser })

    const wrapper = createWrapper()
    const { result } = renderHook(() => useAuth(), { wrapper })

    await waitFor(() => {
      expect(result.current.user).toEqual(fakeUser)
    })

    act(() => {
      result.current.logout()
    })

    expect(result.current.user).toBeNull()
    expect(result.current.token).toBeNull()
    expect(result.current.isAuthenticated).toBe(false)
    expect(localStorage.getItem('token')).toBeNull()
    expect(localStorage.getItem('user')).toBeNull()
  })
})
