import { useState, useCallback } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import client from '../api/client'
import { DOC_TYPE_LABELS, STATUS_LABELS, STATUS_COLORS } from '../constants'
import type { DocumentListItem, PaginatedResponse, DocType, DocumentStatus } from '../types'

const ALLOWED_TYPES = ['application/pdf', 'image/png', 'image/jpeg', 'text/plain', 'application/msword', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document']
const MAX_SIZE = 10 * 1024 * 1024

export function DashboardPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const [page, setPage] = useState(1)
  const [statusFilter, setStatusFilter] = useState<DocumentStatus | ''>('')
  const [docTypeFilter, setDocTypeFilter] = useState<DocType | ''>('')
  const [showUpload, setShowUpload] = useState(false)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [uploadError, setUploadError] = useState('')

  const perPage = 15

  const { data, isLoading } = useQuery<PaginatedResponse<DocumentListItem>>({
    queryKey: ['documents', page, statusFilter, docTypeFilter],
    queryFn: async () => {
      const params: Record<string, string | number> = { page, per_page: perPage }
      if (statusFilter) params.status = statusFilter
      if (docTypeFilter) params.doc_type = docTypeFilter
      const res = await client.get('/documents', { params })
      return res.data
    },
  })

  const uploadMutation = useMutation({
    mutationFn: async (file: File) => {
      const formData = new FormData()
      formData.append('file', file)
      const res = await client.post('/documents', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      return res.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] })
      setShowUpload(false)
      setSelectedFile(null)
      setUploadError('')
    },
    onError: (err: Error) => {
      setUploadError(err.message || 'Ошибка загрузки')
    },
  })

  const handleFileSelect = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploadError('')
    if (!ALLOWED_TYPES.includes(file.type)) {
      setUploadError('Недопустимый тип файла. Разрешены: PDF, PNG, JPG, TXT, DOC, DOCX')
      return
    }
    if (file.size > MAX_SIZE) {
      setUploadError('Файл слишком большой (макс. 10 МБ)')
      return
    }
    setSelectedFile(file)
  }, [])

  const handleUpload = () => {
    if (selectedFile) uploadMutation.mutate(selectedFile)
  }

  const items = data?.items || []
  const totalPages = data?.pages || 0

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold">Документы</h1>
        <button
          onClick={() => setShowUpload(true)}
          className="bg-blue-600 text-white px-4 py-2 rounded text-sm hover:bg-blue-700"
        >
          Загрузить документ
        </button>
      </div>

      <div className="flex gap-3 mb-4">
        <select
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value as DocumentStatus | ''); setPage(1) }}
          className="border rounded px-3 py-1.5 text-sm"
        >
          <option value="">Все статусы</option>
          <option value="pending">Ожидает</option>
          <option value="awaiting_signature">На подписи</option>
          <option value="signed">Подписан</option>
        </select>
        <select
          value={docTypeFilter}
          onChange={(e) => { setDocTypeFilter(e.target.value as DocType | ''); setPage(1) }}
          className="border rounded px-3 py-1.5 text-sm"
        >
          <option value="">Все типы</option>
          <option value="invoice">Счёт</option>
          <option value="contract">Договор</option>
          <option value="act">Акт</option>
          <option value="waybill">Накладная</option>
          <option value="order">Приказ</option>
        </select>
      </div>

      {isLoading ? (
        <div className="text-center py-8 text-gray-500">Загрузка...</div>
      ) : items.length === 0 ? (
        <div className="text-center py-8 text-gray-500">Документы не найдены</div>
      ) : (
        <div className="bg-white rounded-lg border overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 border-b">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Файл</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Тип</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Статус</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Исполнитель</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Дата загрузки</th>
              </tr>
            </thead>
            <tbody>
              {items.map((doc) => (
                <tr
                  key={doc.id}
                  onClick={() => navigate(`/documents/${doc.id}`)}
                  className="border-b cursor-pointer hover:bg-gray-50"
                >
                  <td className="px-4 py-3 font-medium">{doc.original_filename}</td>
                  <td className="px-4 py-3 text-gray-600">{doc.doc_type ? DOC_TYPE_LABELS[doc.doc_type] || doc.doc_type : '—'}</td>
                  <td className="px-4 py-3">
                    <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${STATUS_COLORS[doc.status] || ''}`}>
                      {STATUS_LABELS[doc.status] || doc.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-gray-600 text-sm">{doc.executor_name || 'Не назначен'}</td>
                  <td className="px-4 py-3 text-gray-500">{new Date(doc.uploaded_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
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
          <span className="text-sm text-gray-600">
            {page} / {totalPages}
          </span>
          <button
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            disabled={page >= totalPages}
            className="px-3 py-1 border rounded text-sm disabled:opacity-50"
          >
            Вперёд
          </button>
        </div>
      )}

      {showUpload && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg shadow-lg p-6 w-full max-w-md">
            <h2 className="text-lg font-semibold mb-4">Загрузить документ</h2>
            <input type="file" accept=".pdf,.png,.jpg,.jpeg,.txt,.doc,.docx" onChange={handleFileSelect} className="w-full text-sm" />
            {selectedFile && (
              <div className="mt-2 text-sm text-gray-600">
                {selectedFile.name} ({(selectedFile.size / 1024).toFixed(1)} КБ)
              </div>
            )}
            {uploadError && <div className="mt-2 text-red-600 text-sm">{uploadError}</div>}
            <div className="flex justify-end gap-2 mt-4">
              <button onClick={() => { setShowUpload(false); setSelectedFile(null); setUploadError('') }} className="px-4 py-1.5 border rounded text-sm">Отмена</button>
              <button
                onClick={handleUpload}
                disabled={!selectedFile || uploadMutation.isPending}
                className="px-4 py-1.5 bg-blue-600 text-white rounded text-sm hover:bg-blue-700 disabled:opacity-50"
              >
                {uploadMutation.isPending ? 'Загрузка...' : 'Загрузить'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
