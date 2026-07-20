import { createContext, useContext, useState, useEffect, type ReactNode } from 'react'
import client from '../api/client'
import type { User } from '../types'

interface AuthState {
  user: User | null
  token: string | null
  login: (company_ogrn: string, username: string, password: string) => Promise<void>
  logout: () => void
  isAuthenticated: boolean
  isLoading: boolean
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('token'))
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    if (token) {
      client
        .get<User>('/auth/me')
        .then((res) => {
          setUser(res.data)
          localStorage.setItem('user', JSON.stringify(res.data))
        })
        .catch(() => {
          localStorage.removeItem('token')
          localStorage.removeItem('user')
          setToken(null)
          setUser(null)
        })
        .finally(() => setIsLoading(false))
    } else {
      setIsLoading(false)
    }
  }, [token])

  const login = async (company_ogrn: string, username: string, password: string) => {
    const res = await client.post<{ access_token: string }>('/auth/login', {
      company_ogrn,
      username,
      password,
    })
    const newToken = res.data.access_token
    localStorage.setItem('token', newToken)
    setToken(newToken)

    const meRes = await client.get<User>('/auth/me', {
      headers: { Authorization: `Bearer ${newToken}` },
    })
    setUser(meRes.data)
    localStorage.setItem('user', JSON.stringify(meRes.data))
  }

  const logout = () => {
    localStorage.removeItem('token')
    localStorage.removeItem('user')
    setToken(null)
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ user, token, login, logout, isAuthenticated: !!token && !!user, isLoading }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
