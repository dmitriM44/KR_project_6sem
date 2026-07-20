import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { DocumentPage } from '../DocumentPage'

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom')
  return {
    ...actual,
    useParams: () => ({ id: 'doc-123' }),
    useNavigate: () => vi.fn(),
  }
})

const mockUseAuth = vi.fn()
vi.mock('../../contexts/AuthContext', async () => {
  const actual = await vi.importActual('../../contexts/AuthContext')
  return {
    ...actual,
    useAuth: () => mockUseAuth(),
  }
})

const mockClientGet = vi.fn()
const mockClientPatch = vi.fn()
const mockClientDelete = vi.fn()
vi.mock('../../api/client', () => ({
  default: {
    get: (...args: unknown[]) => mockClientGet(...args),
    patch: (...args: unknown[]) => mockClientPatch(...args),
    delete: (...args: unknown[]) => mockClientDelete(...args),
  },
}))

function createQueryWrapper() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  return function Wrapper({ children }: { children: React.ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  }
}

function renderDocumentPage() {
  return render(
    <MemoryRouter initialEntries={['/documents/doc-123']}>
      <DocumentPage />
    </MemoryRouter>,
    { wrapper: createQueryWrapper() }
  )
}

const fakeDoc = {
  id: 'doc-123',
  original_filename: 'invoice.pdf',
  doc_type: 'invoice',
  status: 'awaiting_signature',
  uploader_id: 'admin-1',
  uploader_name: 'Admin User',
  executor_id: 'exec-1',
  executor_name: 'Иванов И.И.',
  executor_position: 'Главный бухгалтер',
  uploaded_at: '2026-01-15T10:00:00Z',
  file_size: 102400,
  mime_type: 'application/pdf',
}

const fakeHistory = [
  { id: 'h1', old_status: 'pending', new_status: 'awaiting_signature', comment: null, changed_by: 'admin-1', changed_by_name: 'Admin User', changed_at: '2026-01-15T10:00:00Z' },
]

describe('DocumentPage', () => {
  beforeEach(() => {
    localStorage.setItem('token', 'fake-token')
    vi.clearAllMocks()
    mockUseAuth.mockReturnValue({
      user: { id: 'exec-1', username: 'executor', full_name: 'Executor User', role: 'executor', position: 'Главный бухгалтер', company_ogrn: '1027700132195' },
      token: 'fake-token',
      isAuthenticated: true,
    })
  })

  afterEach(() => {
    localStorage.clear()
    vi.restoreAllMocks()
  })

  it('renders document metadata', async () => {
    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: fakeDoc })
      if (url === '/documents/doc-123/history') return Promise.resolve({ data: fakeHistory })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText('invoice.pdf')).toBeDefined()
    })
    expect(screen.getByText('Счёт')).toBeDefined()
    expect(screen.getByText('Ожидает подписи')).toBeDefined()
  })

  it('shows sign button for executor with matching doc', async () => {
    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: fakeDoc })
      if (url === '/documents/doc-123/history') return Promise.resolve({ data: [] })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText('Подписать')).toBeDefined()
    })
  })

  it('hides sign button for admin role', async () => {
    mockUseAuth.mockReturnValue({
      user: { id: 'admin-1', username: 'admin', full_name: 'Admin User', role: 'admin', position: '', company_ogrn: '1027700132195' },
      token: 'fake-token',
      isAuthenticated: true,
    })

    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: fakeDoc })
      if (url === '/documents/doc-123/history') return Promise.resolve({ data: [] })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText('invoice.pdf')).toBeDefined()
    })
    expect(screen.queryByText('Подписать')).toBeNull()
  })

  it('shows reassign button for operator', async () => {
    mockUseAuth.mockReturnValue({
      user: { id: 'op-1', username: 'operator', full_name: 'Operator User', role: 'operator', position: '', company_ogrn: '1027700132195' },
      token: 'fake-token',
      isAuthenticated: true,
    })

    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: fakeDoc })
      if (url === '/documents/doc-123/history') return Promise.resolve({ data: [] })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText('Переназначить')).toBeDefined()
    })
  })

  it('shows delete button for admin on unsigned doc', async () => {
    mockUseAuth.mockReturnValue({
      user: { id: 'admin-1', username: 'admin', full_name: 'Admin User', role: 'admin', position: '', company_ogrn: '1027700132195' },
      token: 'fake-token',
      isAuthenticated: true,
    })

    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: fakeDoc })
      if (url === '/documents/doc-123/history') return Promise.resolve({ data: [] })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText('Удалить')).toBeDefined()
    })
  })

  it('hides delete button for signed doc', async () => {
    mockUseAuth.mockReturnValue({
      user: { id: 'admin-1', username: 'admin', full_name: 'Admin User', role: 'admin', position: '', company_ogrn: '1027700132195' },
      token: 'fake-token',
      isAuthenticated: true,
    })

    const signedDoc = { ...fakeDoc, status: 'signed' }
    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: signedDoc })
      if (url === '/documents/doc-123/history') return Promise.resolve({ data: [] })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText('invoice.pdf')).toBeDefined()
    })
    expect(screen.queryByText('Удалить')).toBeNull()
  })

  it('renders history entries', async () => {
    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: fakeDoc })
      if (url === '/documents/doc-123/history') return Promise.resolve({ data: fakeHistory })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText('История изменений')).toBeDefined()
    })
    expect(screen.getAllByText('Admin User').length).toBeGreaterThan(0)
  })

  it('shows document not found', async () => {
    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: null })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText('Документ не найден')).toBeDefined()
    })
  })

  it('displays file size', async () => {
    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: fakeDoc })
      if (url === '/documents/doc-123/history') return Promise.resolve({ data: [] })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText('100.0 КБ')).toBeDefined()
    })
  })

  it('shows download button', async () => {
    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: fakeDoc })
      if (url === '/documents/doc-123/history') return Promise.resolve({ data: [] })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText('Скачать файл')).toBeDefined()
    })
  })

  it('shows back button', async () => {
    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: fakeDoc })
      if (url === '/documents/doc-123/history') return Promise.resolve({ data: [] })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText('← Назад')).toBeDefined()
    })
  })

  it('displays executor info', async () => {
    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: fakeDoc })
      if (url === '/documents/doc-123/history') return Promise.resolve({ data: [] })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText(/Главный бухгалтер/)).toBeDefined()
    })
    expect(screen.getByText(/Иванов И.И./)).toBeDefined()
  })

  it('shows PDF preview for PDF documents', async () => {
    mockClientGet.mockImplementation((url: string) => {
      if (url === '/documents/doc-123') return Promise.resolve({ data: fakeDoc })
      if (url === '/documents/doc-123/history') return Promise.resolve({ data: [] })
      return Promise.resolve({ data: [] })
    })

    renderDocumentPage()

    await waitFor(() => {
      expect(screen.getByText('Предпросмотр')).toBeDefined()
    })
    const iframe = screen.getByTitle('invoice.pdf')
    expect(iframe).toBeDefined()
  })
})
