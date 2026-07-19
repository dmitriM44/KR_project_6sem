import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import client from '../api/client'
import type { Notification, PaginatedResponse } from '../types'

const TYPE_LABELS: Record<string, string> = {
  assigned: 'Назначен',
  signed: 'Подписан',
  reassigned: 'Переназначен',
  uploaded: 'Загружен',
}

export function NotificationsPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [filter, setFilter] = useState<'all' | 'read' | 'unread'>('all')

  const { data, isLoading } = useQuery<PaginatedResponse<Notification>>({
    queryKey: ['notifications', page, filter],
    queryFn: async () => {
      const params: Record<string, string | number> = { page, per_page: 20 }
      if (filter === 'read') params.is_read = 'true'
      if (filter === 'unread') params.is_read = 'false'
      const res = await client.get('/notifications', { params })
      return res.data
    },
  })

  const markReadMutation = useMutation({
    mutationFn: (id: string) => client.patch(`/notifications/${id}/read`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notifications'] })
    },
  })

  const items = data?.items || []
  const totalPages = data?.pages || 0

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">Уведомления</h1>

      <div className="flex gap-2 mb-4">
        {(['all', 'unread', 'read'] as const).map((f) => (
          <button
            key={f}
            onClick={() => { setFilter(f); setPage(1) }}
            className={`px-3 py-1.5 rounded text-sm border ${filter === f ? 'bg-blue-600 text-white border-blue-600' : 'border-gray-300 text-gray-600 hover:bg-gray-100'}`}
          >
            {f === 'all' ? 'Все' : f === 'unread' ? 'Непрочитанные' : 'Прочитанные'}
          </button>
        ))}
      </div>

      {isLoading ? (
        <div className="text-center py-8 text-gray-500">Загрузка...</div>
      ) : items.length === 0 ? (
        <div className="text-center py-8 text-gray-500">Нет уведомлений</div>
      ) : (
        <div className="bg-white rounded-lg border overflow-hidden">
          {items.map((n) => (
            <div
              key={n.id}
              onClick={() => {
                if (!n.is_read) markReadMutation.mutate(n.id)
                if (n.document_id) navigate(`/documents/${n.document_id}`)
              }}
              className={`flex items-center justify-between px-4 py-3 border-b cursor-pointer hover:bg-gray-50 ${!n.is_read ? 'bg-blue-50' : ''}`}
            >
              <div className="flex-1">
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-xs font-medium text-gray-500">{TYPE_LABELS[n.type] || n.type}</span>
                  {!n.is_read && <span className="w-2 h-2 bg-blue-500 rounded-full inline-block" />}
                </div>
                <div className="text-sm">{n.message}</div>
                <div className="text-xs text-gray-400 mt-1">{new Date(n.created_at).toLocaleString()}</div>
              </div>
            </div>
          ))}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-2 mt-4">
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page <= 1}
            className="px-3 py-1 border rounded text-sm disabled:opacity-50"
          >
            Назад
          </button>
          <span className="text-sm text-gray-600">{page} / {totalPages}</span>
          <button
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            disabled={page >= totalPages}
            className="px-3 py-1 border rounded text-sm disabled:opacity-50"
          >
            Вперёд
          </button>
        </div>
      )}
    </div>
  )
}
