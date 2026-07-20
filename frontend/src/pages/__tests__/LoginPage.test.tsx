import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { LoginPage } from '../LoginPage'
import { AuthProvider } from '../../contexts/AuthContext'

const mockNavigate = vi.fn()
vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom')
  return { ...actual, useNavigate: () => mockNavigate }
})

const mockLogin = vi.fn()
vi.mock('../../contexts/AuthContext', async () => {
  const actual = await vi.importActual('../../contexts/AuthContext')
  return {
    ...actual,
    useAuth: () => ({
      login: mockLogin,
      user: null,
      token: null,
      isAuthenticated: false,
      logout: vi.fn(),
    }),
  }
})

function renderLoginPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/login']}>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>
  )
}

describe('LoginPage', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.clearAllMocks()
    mockNavigate.mockClear()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders form fields and submit button', () => {
    renderLoginPage()

    expect(screen.getByPlaceholderText('Введите ОГРН')).toBeDefined()
    expect(screen.getByPlaceholderText('Введите логин')).toBeDefined()
    expect(screen.getByPlaceholderText('Введите пароль')).toBeDefined()
    expect(screen.getByRole('button', { name: 'Войти' })).toBeDefined()
  })

  it('renders title', () => {
    renderLoginPage()
    expect(screen.getByText('Документооборот')).toBeDefined()
  })

  it('calls login and navigates on success', async () => {
    const user = userEvent.setup()
    mockLogin.mockResolvedValueOnce(undefined)

    renderLoginPage()

    await user.type(screen.getByPlaceholderText('Введите ОГРН'), '1027700132195')
    await user.type(screen.getByPlaceholderText('Введите логин'), 'admin')
    await user.type(screen.getByPlaceholderText('Введите пароль'), 'admin123')
    await user.click(screen.getByRole('button', { name: 'Войти' }))

    await waitFor(() => {
      expect(mockLogin).toHaveBeenCalledWith('1027700132195', 'admin', 'admin123')
    })
    expect(mockNavigate).toHaveBeenCalledWith('/dashboard')
  })

  it('shows error on login failure', async () => {
    const user = userEvent.setup()
    mockLogin.mockRejectedValueOnce(new Error('401'))

    renderLoginPage()

    await user.type(screen.getByPlaceholderText('Введите ОГРН'), '1027700132195')
    await user.type(screen.getByPlaceholderText('Введите логин'), 'admin')
    await user.type(screen.getByPlaceholderText('Введите пароль'), 'wrong')
    await user.click(screen.getByRole('button', { name: 'Войти' }))

    await waitFor(() => {
      expect(screen.getByText('Неверные данные для входа')).toBeDefined()
    })
    expect(mockNavigate).not.toHaveBeenCalled()
  })

  it('disables button during loading', async () => {
    const user = userEvent.setup()
    let resolveLogin: () => void
    mockLogin.mockReturnValueOnce(new Promise<void>((resolve) => { resolveLogin = resolve }))

    renderLoginPage()

    await user.type(screen.getByPlaceholderText('Введите ОГРН'), '1027700132195')
    await user.type(screen.getByPlaceholderText('Введите логин'), 'admin')
    await user.type(screen.getByPlaceholderText('Введите пароль'), 'admin123')
    await user.click(screen.getByRole('button', { name: 'Войти' }))

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Вход...' })).toBeDefined()
    })

    resolveLogin!()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Войти' })).toBeDefined()
    })
  })
})
