export type UserRole = 'admin' | 'operator' | 'executor'
export type DocType = 'invoice' | 'contract' | 'act' | 'waybill' | 'order'
export type DocumentStatus = 'pending' | 'awaiting_signature' | 'signed'
export type NotificationType = 'assigned' | 'signed' | 'reassigned' | 'uploaded'

export interface User {
  id: string
  username: string
  full_name: string
  role: UserRole
  position: string
  company_ogrn: string
}

export interface Document {
  id: string
  original_filename: string
  doc_type: DocType | null
  status: DocumentStatus
  uploader_id: string
  uploader_name: string | null
  executor_id: string | null
  executor_name: string | null
  executor_position: string | null
  uploaded_at: string
  file_size?: number
  mime_type?: string
  file_path?: string
  extracted_text?: string | null
  keywords?: string | null
  confidence?: number | null
  processed_at?: string | null
  signed_at?: string | null
  signed_by?: string | null
}

export interface DocumentListItem {
  id: string
  original_filename: string
  doc_type: DocType | null
  status: DocumentStatus
  executor_id: string | null
  executor_name: string | null
  uploader_name: string | null
  uploaded_at: string
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  per_page: number
  pages: number
}

export interface Notification {
  id: string
  document_id: string | null
  type: NotificationType
  message: string
  is_read: boolean
  created_at: string
}

export interface UserListItem {
  id: string
  username: string
  full_name: string
  role: UserRole
  position: string
}

export interface DocumentHistoryEntry {
  id: string
  old_status: string | null
  new_status: string
  comment: string | null
  changed_by: string
  changed_by_name: string
  changed_at: string
}
