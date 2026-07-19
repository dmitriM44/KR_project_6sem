import { type ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { NotificationBell } from './NotificationBell'
import { ROLE_LABELS } from '../constants'

export function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth()
  const location = useLocation()

  const navItems = [
    { to: '/dashboard', label: 'Документы', roles: ['admin', 'operator', 'executor'] },
    { to: '/notifications', label: 'Уведомления', roles: ['admin', 'operator', 'executor'] },
  ]

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white border-b px-6 py-3 flex items-center justify-between">
        <Link to="/dashboard" className="text-xl font-bold text-blue-600">Документооборот</Link>
        <div className="flex items-center gap-4">
          <NotificationBell />
          <div className="text-sm text-right">
            <div className="font-medium text-gray-800">{user?.full_name}</div>
            <div className="text-gray-500 text-xs">{ROLE_LABELS[user?.role || '']}</div>
          </div>
          <button onClick={logout} className="text-sm text-red-600 hover:text-red-800">Выход</button>
        </div>
      </header>
      <div className="flex">
        <aside className="w-56 bg-white border-r min-h-[calc(100vh-57px)] p-4">
          <nav className="space-y-1">
            {navItems
              .filter((item) => user?.role && item.roles.includes(user.role))
              .map((item) => (
                <Link
                  key={item.to}
                  to={item.to}
                  className={`block px-3 py-2 rounded text-sm ${
                    location.pathname === item.to
                      ? 'bg-blue-50 text-blue-700 font-medium'
                      : 'text-gray-700 hover:bg-gray-100'
                  }`}
                >
                  {item.label}
                </Link>
              ))}
          </nav>
        </aside>
        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  )
}
