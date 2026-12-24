import { describe, expect, it } from 'vitest'
import { loginSchema, registerSchema } from './schemas'

const valid = { full_name: 'Ravi Kumar', email: 'ravi@example.com', phone: '', password: 'longenough' }

describe('auth form validation mirrors the backend', () => {
  it('accepts a valid registration', () => {
    expect(registerSchema.safeParse(valid).success).toBe(true)
  })
  it.each([
    [{ full_name: 'R' }, 'validation.nameLength'],
    [{ email: 'not-an-email' }, 'validation.email'],
    [{ password: 'short' }, 'validation.passwordMin'],
    [{ password: ' '.repeat(10) }, 'validation.passwordBlank'],
    [{ password: 'x'.repeat(129) }, 'validation.passwordMax'],
    [{ phone: '987654321' }, 'validation.phone'],
    [{ phone: '+91987654321' }, 'validation.phone'],
    [{ phone: '98765432101' }, 'validation.phone'],
    [{ phone: '5876543210' }, 'validation.phone'],
    [{ phone: '+12025550123' }, 'validation.phone'],
  ])('rejects %o', (patch, message) => {
    const result = registerSchema.safeParse({ ...valid, ...patch })
    expect(result.success).toBe(false)
    expect(result.error?.issues[0].message).toBe(message)
  })
  it.each(['9876543210', '919876543210', '+91 98765-43210'])('accepts the mobile number %s', phone => {
    expect(registerSchema.safeParse({ ...valid, phone }).success).toBe(true)
  })
  it('requires both login fields', () => {
    expect(loginSchema.safeParse({ email: '', password: '' }).success).toBe(false)
  })
})
