import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { DashboardPage } from '../DashboardPage'

const mockNavigate = vi.fn()
vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom')
  return { ...actual, useNavigate: () => mockNavigate }
})

vi.mock('../../contexts/AuthContext', async () => {
  const actual = await vi.importActual('../../contexts/AuthContext')
  return {
    ...actual,
    useAuth: () => ({
      user: { id: '1', username: 'admin', full_name: 'Admin User', role: 'admin', position: '', company_ogrn: '1027700132195' },
      token: 'fake-token',
      isAuthenticated: true,
      login: vi.fn(),
      logout: vi.fn(),
    }),
  }
})

const mockClientGet = vi.fn()
vi.mock('../../api/client', () => ({
  default: {
    get: (...args: unknown[]) => mockClientGet(...args),
    post: () => Promise.resolve({ data: {} }),
  },
}))

function createQueryWrapper() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  return function Wrapper({ children }: { children: React.ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  }
}

function renderDashboard() {
  return render(
    <MemoryRouter initialEntries={['/dashboard']}>
      <DashboardPage />
    </MemoryRouter>,
    { wrapper: createQueryWrapper() }
  )
}

const fakeDocs = {
  items: [
    { id: 'doc-1', original_filename: 'invoice.pdf', doc_type: 'invoice', status: 'pending', executor_id: null, executor_name: null, uploader_name: 'Admin', uploaded_at: '2026-01-15T10:00:00Z' },
    { id: 'doc-2', original_filename: 'contract.docx', doc_type: 'contract', status: 'signed', executor_id: 'exec-1', executor_name: 'Иванов И.И.', uploader_name: 'Admin', uploaded_at: '2026-01-16T12:00:00Z' },
  ],
  total: 2,
  page: 1,
  per_page: 15,
  pages: 1,
}

describe('DashboardPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockNavigate.mockClear()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders table with documents', async () => {
    mockClientGet.mockResolvedValueOnce({ data: fakeDocs })
    renderDashboard()

    await waitFor(() => {
      expect(screen.getByText('invoice.pdf')).toBeDefined()
    })
    expect(screen.getByText('contract.docx')).toBeDefined()
    expect(screen.getByText('Документы')).toBeDefined()
  })

  it('shows empty state when no documents', async () => {
    mockClientGet.mockResolvedValueOnce({ data: { items: [], total: 0, page: 1, per_page: 15, pages: 0 } })
    renderDashboard()

    await waitFor(() => {
      expect(screen.getByText('Документы не найдены')).toBeDefined()
    })
  })

  it('shows loading state', () => {
    mockClientGet.mockReturnValueOnce(new Promise(() => {}))
    renderDashboard()
    expect(screen.getByText('Загрузка...')).toBeDefined()
  })

  it('renders upload button', async () => {
    mockClientGet.mockResolvedValueOnce({ data: fakeDocs })
    renderDashboard()

    await waitFor(() => {
      expect(screen.getByText('Загрузить документ')).toBeDefined()
    })
  })

  it('shows pagination when multiple pages', async () => {
    const multiPageData = { ...fakeDocs, pages: 3, total: 45 }
    mockClientGet.mockResolvedValueOnce({ data: multiPageData })
    renderDashboard()

    await waitFor(() => {
      expect(screen.getByText('1 / 3')).toBeDefined()
    })
    expect(screen.getByText('Назад')).toBeDefined()
    expect(screen.getByText('Вперёд')).toBeDefined()
  })

  it('navigates to document on row click', async () => {
    mockClientGet.mockResolvedValueOnce({ data: fakeDocs })
    renderDashboard()

    await waitFor(() => {
      expect(screen.getByText('invoice.pdf')).toBeDefined()
    })

    await userEvent.click(screen.getByText('invoice.pdf'))
    expect(mockNavigate).toHaveBeenCalledWith('/documents/doc-1')
  })

  it('renders filter dropdowns', async () => {
    mockClientGet.mockResolvedValueOnce({ data: fakeDocs })
    renderDashboard()

    await waitFor(() => {
      expect(screen.getByText('Все статусы')).toBeDefined()
    })
    expect(screen.getByText('Все типы')).toBeDefined()
  })

  it('opens upload modal on button click', async () => {
    mockClientGet.mockResolvedValueOnce({ data: fakeDocs })
    renderDashboard()

    await waitFor(() => {
      expect(screen.getByText('Загрузить документ')).toBeDefined()
    })

    await userEvent.click(screen.getByText('Загрузить документ'))
    expect(screen.getByText('Отмена')).toBeDefined()
    expect(screen.getByText('Загрузить')).toBeDefined()
  })

  it('displays document status labels', async () => {
    mockClientGet.mockResolvedValueOnce({ data: fakeDocs })
    renderDashboard()

    await waitFor(() => {
      expect(screen.getByText('Ожидает обработки')).toBeDefined()
    })
    expect(screen.getAllByText('Подписан').length).toBeGreaterThan(0)
  })

  it('displays document type labels', async () => {
    mockClientGet.mockResolvedValueOnce({ data: fakeDocs })
    renderDashboard()

    await waitFor(() => {
      expect(screen.getByText('Счёт')).toBeDefined()
    })
    expect(screen.getByText('Договор')).toBeDefined()
  })
})
