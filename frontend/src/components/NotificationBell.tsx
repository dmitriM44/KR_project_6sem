import { useState, useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import client from '../api/client'
import type { Notification } from '../types'

export function NotificationBell() {
  const [count, setCount] = useState(0)
  const [notifications, setNotifications] = useState<Notification[]>([])
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()

  const fetchCount = async () => {
    try {
      const res = await client.get<{ count: number }>('/notifications/unread/count')
      setCount(res.data.count)
    } catch { /* empty */ }
  }

  useEffect(() => {
    fetchCount()
    const interval = setInterval(fetchCount, 30000)
    return () => clearInterval(interval)
  }, [])

  useEffect(() => {
    if (!open) return
    client
      .get<{ items: Notification[] }>('/notifications?per_page=5')
      .then((res) => setNotifications(res.data.items))
      .catch(() => {})
  }, [open])

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  const handleClick = async (n: Notification) => {
    if (n.document_id) {
      await client.patch(`/notifications/${n.id}/read`).catch(() => {})
      setCount((c) => Math.max(0, c - 1))
      navigate(`/documents/${n.document_id}`)
    }
    setOpen(false)
  }

  return (
    <div ref={ref} className="relative">
      <button onClick={() => setOpen(!open)} className="relative text-gray-600 hover:text-gray-900 text-xl">
        🔔
        {count > 0 && (
          <span className="absolute -top-2 -right-2 bg-red-500 text-white text-xs rounded-full w-5 h-5 flex items-center justify-center">
            {count > 9 ? '9+' : count}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-80 bg-white border rounded-lg shadow-lg z-50">
          <div className="p-3 border-b font-semibold text-sm text-gray-700">Уведомления</div>
          {notifications.length === 0 ? (
            <div className="p-3 text-sm text-gray-500">Нет уведомлений</div>
          ) : (
            notifications.map((n) => (
              <div
                key={n.id}
                onClick={() => handleClick(n)}
                className={`p-3 border-b cursor-pointer hover:bg-gray-50 text-sm ${!n.is_read ? 'font-semibold' : 'text-gray-600'}`}
              >
                <div className="line-clamp-2">{n.message}</div>
                <div className="text-xs text-gray-400 mt-1">{new Date(n.created_at).toLocaleString()}</div>
              </div>
            ))
          )}
          <div
            onClick={() => { navigate('/notifications'); setOpen(false) }}
            className="p-2 text-center text-sm text-blue-600 cursor-pointer hover:bg-gray-50"
          >
            Все уведомления
          </div>
        </div>
      )}
    </div>
  )
}
