import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import client from '../api/client'
import { useAuth } from '../contexts/AuthContext'
import { DOC_TYPE_LABELS, STATUS_LABELS, STATUS_COLORS } from '../constants'
import { ConfirmModal } from '../components/ConfirmModal'
import type { Document as DocType, UserListItem, DocumentHistoryEntry } from '../types'

export function DocumentPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { user } = useAuth()
  const queryClient = useQueryClient()

  const [showReassign, setShowReassign] = useState(false)
  const [showDeleteModal, setShowDeleteModal] = useState(false)
  const [selectedExecutor, setSelectedExecutor] = useState('')
  const [error, setError] = useState('')

  const { data: doc, isLoading } = useQuery<DocType>({
    queryKey: ['document', id],
    queryFn: async () => {
      const res = await client.get(`/documents/${id}`)
      return res.data
    },
    enabled: !!id,
  })

  const { data: executors = [] } = useQuery<UserListItem[]>({
    queryKey: ['users', 'executor'],
    queryFn: async () => {
      const res = await client.get('/users', { params: { role: 'executor' } })
      return res.data
    },
    enabled: showReassign,
  })

  const { data: history = [] } = useQuery<DocumentHistoryEntry[]>({
    queryKey: ['document-history', id],
    queryFn: async () => {
      const res = await client.get(`/documents/${id}/history`)
      return res.data
    },
    enabled: !!id,
  })

  const signMutation = useMutation({
    mutationFn: () => client.patch(`/documents/${id}/status`, { new_status: 'signed' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['document', id] })
      queryClient.invalidateQueries({ queryKey: ['documents'] })
    },
    onError: (err: Error) => setError(err.message),
  })

  const advanceMutation = useMutation({
    mutationFn: () => client.patch(`/documents/${id}/status`, { new_status: 'awaiting_signature' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['document', id] })
      queryClient.invalidateQueries({ queryKey: ['documents'] })
    },
    onError: (err: Error) => setError(err.message),
  })

  const deleteMutation = useMutation({
    mutationFn: () => client.delete(`/documents/${id}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] })
      navigate('/dashboard')
    },
    onError: (err: Error) => setError(err.message),
  })

  const reassignMutation = useMutation({
    mutationFn: (executorId: string) => client.patch(`/documents/${id}/reassign`, { new_executor_id: executorId }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['document', id] })
      queryClient.invalidateQueries({ queryKey: ['documents'] })
      setShowReassign(false)
      setSelectedExecutor('')
    },
    onError: (err: Error) => setError(err.message),
  })

  if (isLoading) return <div className="text-center py-8 text-gray-500">Загрузка...</div>
  if (!doc) return <div className="text-center py-8 text-gray-500">Документ не найден</div>

  const canSign = user?.role === 'executor' && doc.status === 'awaiting_signature' && doc.executor_id === user?.id
  const canAdvance = (user?.role === 'admin' || user?.role === 'operator') && doc.status === 'pending'
  const canReassign = user?.role === 'operator' && doc.status !== 'signed'
  const canDelete = user?.role === 'admin' && doc.status !== 'signed'

  const authToken = localStorage.getItem('token') || ''

  const handleDownload = async () => {
    try {
      const res = await fetch(`/api/documents/${id}/download?token=${encodeURIComponent(authToken)}`)
      if (!res.ok) {
        throw new Error(`Ошибка ${res.status}`)
      }
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = doc.original_filename
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
    } catch (err: any) {
      setError(err.message || 'Ошибка скачивания')
    }
  }

  return (
    <div>
      <div className="flex items-center gap-3 mb-6">
        <button onClick={() => navigate('/dashboard')} className="text-gray-500 hover:text-gray-700">← Назад</button>
        <h1 className="text-2xl font-bold">{doc.original_filename}</h1>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded mb-4 text-sm">{error}</div>
      )}

      <div className="grid grid-cols-2 gap-6">
        <div className="bg-white rounded-lg border p-5 space-y-3">
          <h2 className="font-semibold text-lg mb-3">Информация</h2>
          <div className="grid grid-cols-2 gap-2 text-sm">
            <span className="text-gray-500">Тип:</span>
            <span>{doc.doc_type ? DOC_TYPE_LABELS[doc.doc_type] || doc.doc_type : '—'}</span>

            <span className="text-gray-500">Статус:</span>
            <span>
              <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${STATUS_COLORS[doc.status] || ''}`}>
                {STATUS_LABELS[doc.status] || doc.status}
              </span>
            </span>

            <span className="text-gray-500">Исполнитель:</span>
            <span>{doc.executor_name ? `${doc.executor_position ? doc.executor_position + ' — ' : ''}${doc.executor_name}` : 'Не назначен'}</span>

            <span className="text-gray-500">Загрузил:</span>
            <span>{doc.uploader_name || '—'}</span>

            <span className="text-gray-500">Размер:</span>
            <span>{doc.file_size ? `${(doc.file_size / 1024).toFixed(1)} КБ` : '—'}</span>

            <span className="text-gray-500">MIME тип:</span>
            <span className="text-xs">{doc.mime_type || '—'}</span>

            <span className="text-gray-500">Дата загрузки:</span>
            <span>{new Date(doc.uploaded_at).toLocaleString()}</span>

            {doc.processed_at && (
              <>
                <span className="text-gray-500">Дата обработки:</span>
                <span>{new Date(doc.processed_at).toLocaleString()}</span>
              </>
            )}

            {doc.signed_at && (
              <>
                <span className="text-gray-500">Дата подписания:</span>
                <span>{new Date(doc.signed_at).toLocaleString()}</span>
              </>
            )}

            {doc.extracted_text && (
              <>
                <span className="text-gray-500">Извлечённый текст:</span>
                <span className="text-xs col-span-2 mt-1 bg-gray-50 p-2 rounded max-h-40 overflow-y-auto whitespace-pre-wrap">{doc.extracted_text}</span>
              </>
            )}

            {doc.keywords && (
              <>
                <span className="text-gray-500">Ключевые слова:</span>
                <span className="text-xs">{doc.keywords}</span>
              </>
            )}
          </div>
        </div>

        <div className="bg-white rounded-lg border p-5 space-y-3">
          <h2 className="font-semibold text-lg mb-3">Действия</h2>
          <div className="space-y-2">
            <a
              href="#"
              onClick={(e) => { e.preventDefault(); handleDownload() }}
              className="block w-full text-center bg-gray-100 text-gray-700 py-2 rounded text-sm hover:bg-gray-200"
            >
              Скачать файл
            </a>
            {canAdvance && (
              <button
                onClick={() => advanceMutation.mutate()}
                disabled={advanceMutation.isPending}
                className="w-full bg-blue-600 text-white py-2 rounded text-sm hover:bg-blue-700 disabled:opacity-50"
              >
                {advanceMutation.isPending ? 'Выполняется...' : 'На подпись'}
              </button>
            )}
            {canSign && (
              <button
                onClick={() => signMutation.mutate()}
                disabled={signMutation.isPending}
                className="w-full bg-green-600 text-white py-2 rounded text-sm hover:bg-green-700 disabled:opacity-50"
              >
                {signMutation.isPending ? 'Выполняется...' : 'Подписать'}
              </button>
            )}
            {canReassign && (
              <button
                onClick={() => setShowReassign(true)}
                className="w-full border border-blue-600 text-blue-600 py-2 rounded text-sm hover:bg-blue-50"
              >
                Переназначить
              </button>
            )}
            {canDelete && (
              <button
                onClick={() => setShowDeleteModal(true)}
                disabled={deleteMutation.isPending}
                className="w-full border border-red-600 text-red-600 py-2 rounded text-sm hover:bg-red-50 disabled:opacity-50"
              >
                {deleteMutation.isPending ? 'Удаление...' : 'Удалить'}
              </button>
            )}
          </div>
        </div>
      </div>

      {doc.mime_type?.startsWith('image/') && (
        <div className="mt-6 bg-white rounded-lg border p-5">
          <h2 className="font-semibold text-lg mb-3">Предпросмотр</h2>
          <img
            src={`/api/documents/${id}/download?token=${encodeURIComponent(authToken)}`}
            alt={doc.original_filename}
            className="max-h-96 rounded border"
          />
        </div>
      )}

      {doc.mime_type === 'application/pdf' && (
        <div className="mt-6 bg-white rounded-lg border p-5">
          <h2 className="font-semibold text-lg mb-3">Предпросмотр</h2>
          <iframe
            src={`/api/documents/${id}/download?token=${encodeURIComponent(authToken)}`}
            className="w-full h-[600px] rounded border"
            title={doc.original_filename}
          />
        </div>
      )}

      {history.length > 0 && (
        <div className="mt-6 bg-white rounded-lg border p-5">
          <h2 className="font-semibold text-lg mb-3">История изменений</h2>
          <div className="space-y-2">
            {history.map((entry) => (
              <div key={entry.id} className="flex items-start gap-3 text-sm border-b pb-2 last:border-0">
                <span className="text-gray-400 whitespace-nowrap">{new Date(entry.changed_at).toLocaleString()}</span>
                <div>
                  <span className="font-medium">{entry.changed_by_name}</span>
                  {entry.old_status === entry.new_status && entry.comment ? (
                    <span className="text-gray-500"> — {entry.comment}</span>
                  ) : (
                    <>
                      {entry.old_status && entry.old_status !== entry.new_status && (
                        <span className="text-gray-500">
                          {' '}перевёл из «{STATUS_LABELS[entry.old_status] || entry.old_status}»
                        </span>
                      )}
                      {entry.old_status !== entry.new_status && (
                        <span className="text-gray-500">
                          {' '}в «{STATUS_LABELS[entry.new_status] || entry.new_status}»
                        </span>
                      )}
                    </>
                  )}
                  {entry.old_status === entry.new_status && !entry.comment && (
                    <span className="text-gray-400"> — статус не изменён</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <ConfirmModal
        isOpen={showDeleteModal}
        onClose={() => setShowDeleteModal(false)}
        onConfirm={() => deleteMutation.mutate()}
        title="Удалить документ?"
        message={`Вы уверены, что хотите удалить файл «${doc.original_filename}»? Это действие нельзя отменить.`}
        confirmLabel="Удалить"
      />

      {showReassign && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg shadow-lg p-6 w-full max-w-md">
            <h2 className="text-lg font-semibold mb-4">Переназначить документ</h2>
            <select
              value={selectedExecutor}
              onChange={(e) => setSelectedExecutor(e.target.value)}
              className="w-full border rounded px-3 py-2 text-sm"
            >
              <option value="">Выберите исполнителя</option>
              {executors.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.position ? `${u.position} — ` : ''}{u.full_name}
                </option>
              ))}
            </select>
            <div className="flex justify-end gap-2 mt-4">
              <button onClick={() => { setShowReassign(false); setSelectedExecutor('') }} className="px-4 py-1.5 border rounded text-sm">Отмена</button>
              <button
                onClick={() => { if (selectedExecutor) reassignMutation.mutate(selectedExecutor) }}
                disabled={!selectedExecutor || reassignMutation.isPending}
                className="px-4 py-1.5 bg-blue-600 text-white rounded text-sm hover:bg-blue-700 disabled:opacity-50"
              >
                {reassignMutation.isPending ? 'Выполняется...' : 'Переназначить'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
