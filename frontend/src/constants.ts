export const DOC_TYPE_LABELS: Record<string, string> = {
  invoice: 'Счёт',
  contract: 'Договор',
  act: 'Акт',
  waybill: 'Накладная',
  order: 'Приказ',
}

export const STATUS_LABELS: Record<string, string> = {
  pending: 'Ожидает обработки',
  awaiting_signature: 'Ожидает подписи',
  signed: 'Подписан',
}

export const STATUS_COLORS: Record<string, string> = {
  pending: 'bg-yellow-100 text-yellow-800',
  awaiting_signature: 'bg-blue-100 text-blue-800',
  signed: 'bg-green-100 text-green-800',
}

export const ROLE_LABELS: Record<string, string> = {
  admin: 'Администратор',
  operator: 'Оператор',
  executor: 'Исполнитель',
}
