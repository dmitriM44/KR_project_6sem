import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { NotificationBell } from '../NotificationBell'

const mockNavigate = vi.fn()
vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom')
  return { ...actual, useNavigate: () => mockNavigate }
})

const mockClientGet = vi.fn()
const mockClientPatch = vi.fn()
vi.mock('../../api/client', () => ({
  default: {
    get: (...args: unknown[]) => mockClientGet(...args),
    patch: (...args: unknown[]) => mockClientPatch(...args),
  },
}))

function renderBell() {
  return render(
    <MemoryRouter>
      <NotificationBell />
    </MemoryRouter>
  )
}

describe('NotificationBell', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.useFakeTimers({ shouldAdvanceTime: true })
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('renders bell icon', async () => {
    mockClientGet.mockResolvedValue({ data: { count: 0 } })
    renderBell()
    await waitFor(() => {
      expect(screen.getByText('🔔')).toBeDefined()
    })
  })

  it('shows unread count badge', async () => {
    mockClientGet.mockResolvedValueOnce({ data: { count: 5 } })
    renderBell()

    await waitFor(() => {
      expect(screen.getByText('5')).toBeDefined()
    })
  })

  it('hides badge when count is 0', async () => {
    mockClientGet.mockResolvedValueOnce({ data: { count: 0 } })
    renderBell()

    await waitFor(() => {
      expect(screen.getByText('🔔')).toBeDefined()
    })
    expect(screen.queryByText('0')).toBeNull()
  })

  it('shows 9+ for count > 9', async () => {
    mockClientGet.mockResolvedValueOnce({ data: { count: 15 } })
    renderBell()

    await waitFor(() => {
      expect(screen.getByText('9+')).toBeDefined()
    })
  })

  it('opens dropdown on click', async () => {
    mockClientGet.mockResolvedValueOnce({ data: { count: 1 } })
    renderBell()

    await waitFor(() => {
      expect(screen.getByText('1')).toBeDefined()
    })

    mockClientGet.mockResolvedValueOnce({ data: { items: [] } })
    await userEvent.click(screen.getByText('🔔'))

    await waitFor(() => {
      expect(screen.getByText('Уведомления')).toBeDefined()
    })
  })

  it('shows notifications in dropdown', async () => {
    mockClientGet.mockResolvedValueOnce({ data: { count: 2 } })
    renderBell()

    await waitFor(() => {
      expect(screen.getByText('2')).toBeDefined()
    })

    const notifications = [
      { id: 'n1', message: 'Новый документ загружен', is_read: false, created_at: '2026-01-15T10:00:00Z' },
      { id: 'n2', message: 'Документ подписан', is_read: true, created_at: '2026-01-16T10:00:00Z' },
    ]
    mockClientGet.mockResolvedValueOnce({ data: { items: notifications } })
    await userEvent.click(screen.getByText('🔔'))

    await waitFor(() => {
      expect(screen.getByText('Новый документ загружен')).toBeDefined()
    })
    expect(screen.getByText('Документ подписан')).toBeDefined()
  })

  it('shows empty state when no notifications', async () => {
    mockClientGet.mockResolvedValueOnce({ data: { count: 0 } })
    renderBell()

    mockClientGet.mockResolvedValueOnce({ data: { items: [] } })
    await userEvent.click(screen.getByText('🔔'))

    await waitFor(() => {
      expect(screen.getByText('Нет уведомлений')).toBeDefined()
    })
  })

  it('shows "Все уведомления" link', async () => {
    mockClientGet.mockResolvedValueOnce({ data: { count: 0 } })
    renderBell()

    mockClientGet.mockResolvedValueOnce({ data: { items: [] } })
    await userEvent.click(screen.getByText('🔔'))

    await waitFor(() => {
      expect(screen.getByText('Все уведомления')).toBeDefined()
    })
  })
})
