import { describe, it, expect } from 'vitest'
import {
  DOC_TYPE_LABELS,
  STATUS_LABELS,
  STATUS_COLORS,
  ROLE_LABELS,
} from '../constants'

describe('constants', () => {
  describe('DOC_TYPE_LABELS', () => {
    it('has labels for all document types', () => {
      expect(DOC_TYPE_LABELS.invoice).toBe('Счёт')
      expect(DOC_TYPE_LABELS.contract).toBe('Договор')
      expect(DOC_TYPE_LABELS.act).toBe('Акт')
      expect(DOC_TYPE_LABELS.waybill).toBe('Накладная')
      expect(DOC_TYPE_LABELS.order).toBe('Приказ')
    })

    it('has 5 document types', () => {
      expect(Object.keys(DOC_TYPE_LABELS)).toHaveLength(5)
    })
  })

  describe('STATUS_LABELS', () => {
    it('has labels for all statuses', () => {
      expect(STATUS_LABELS.pending).toBe('Ожидает обработки')
      expect(STATUS_LABELS.awaiting_signature).toBe('Ожидает подписи')
      expect(STATUS_LABELS.signed).toBe('Подписан')
    })

    it('has 3 statuses', () => {
      expect(Object.keys(STATUS_LABELS)).toHaveLength(3)
    })
  })

  describe('STATUS_COLORS', () => {
    it('has colors for all statuses', () => {
      expect(STATUS_COLORS.pending).toContain('yellow')
      expect(STATUS_COLORS.awaiting_signature).toContain('blue')
      expect(STATUS_COLORS.signed).toContain('green')
    })

    it('all colors contain tailwind classes', () => {
      for (const color of Object.values(STATUS_COLORS)) {
        expect(color).toMatch(/^bg-\w+-\d+ text-\w+-\d+$/)
      }
    })
  })

  describe('ROLE_LABELS', () => {
    it('has labels for all roles', () => {
      expect(ROLE_LABELS.admin).toBe('Администратор')
      expect(ROLE_LABELS.operator).toBe('Оператор')
      expect(ROLE_LABELS.executor).toBe('Исполнитель')
    })

    it('has 3 roles', () => {
      expect(Object.keys(ROLE_LABELS)).toHaveLength(3)
    })
  })

  describe('label-color consistency', () => {
    it('every STATUS_LABELS key has a STATUS_COLORS entry', () => {
      for (const key of Object.keys(STATUS_LABELS)) {
        expect(STATUS_COLORS).toHaveProperty(key)
      }
    })

    it('every STATUS_COLORS key has a STATUS_LABELS entry', () => {
      for (const key of Object.keys(STATUS_COLORS)) {
        expect(STATUS_LABELS).toHaveProperty(key)
      }
    })
  })
})
