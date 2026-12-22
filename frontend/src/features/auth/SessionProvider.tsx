import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import type { LoginRequest, RegisterRequest, UserResponse } from '../../types/contracts'
import {
  clearTokens,
  currentRefreshToken,
  hasStoredSession,
  onSessionExpired,
  refreshSession,
  storeTokens,
} from '../../services/api/client'
import { authApi } from '../../services/api/endpoints'
import { toApiError, type ApiError } from '../../services/api/errors'

export type SessionStatus = 'restoring' | 'anonymous' | 'authenticated'

interface SessionValue {
  status: SessionStatus
  user: UserResponse | null
  /** Set when the session ended without the user asking (expiry, revocation). */
  endedReason: 'expired' | null
  /** Set when a stored session could not be checked (backend unreachable). */
  restoreError: ApiError | null
  login(body: LoginRequest): Promise<UserResponse>
  register(body: RegisterRequest): Promise<UserResponse>
  logout(): Promise<{ serverConfirmed: boolean }>
  logoutAll(): Promise<void>
  retryRestore(): void
  /** Update the cached account after PATCH /users/me. */
  replaceUser(user: UserResponse): void
}

const SessionContext = createContext<SessionValue | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [status, setStatus] = useState<SessionStatus>(() => (hasStoredSession() ? 'restoring' : 'anonymous'))
  const [user, setUser] = useState<UserResponse | null>(null)
  const [endedReason, setEndedReason] = useState<'expired' | null>(null)
  const [restoreError, setRestoreError] = useState<ApiError | null>(null)
  const [restoreAttempt, setRestoreAttempt] = useState(0)
  const endLocally = useCallback(() => {
    clearTokens()
    setUser(null)
    setStatus('anonymous')
    // Never leave one user's cached data visible to the next.
    queryClient.clear()
  }, [queryClient])

  // Restore a session kept in this tab (page reload). Refresh is single-flight,
  // so React StrictMode's double effect cannot rotate the token twice.
  useEffect(() => {
    if (!hasStoredSession()) return
    let cancelled = false
    refreshSession()
      .then(() => authApi.me())
      .then(me => {
        if (cancelled) return
        setUser(me)
        setStatus('authenticated')
      })
      .catch((error: unknown) => {
        if (cancelled) return
        const apiError = toApiError(error)
        if (hasStoredSession()) {
          // Backend unreachable: keep the token, offer a retry.
          setRestoreError(apiError)
        } else {
          setStatus('anonymous')
        }
      })
    return () => {
      cancelled = true
    }
  }, [restoreAttempt])

  useEffect(
    () =>
      onSessionExpired(() => {
        setEndedReason('expired')
        setUser(null)
        setStatus('anonymous')
        queryClient.clear()
      }),
    [queryClient],
  )

  const login = useCallback(
    async (body: LoginRequest) => {
      const result = await authApi.login(body)
      queryClient.clear()
      storeTokens(result)
      setUser(result.user)
      setEndedReason(null)
      setRestoreError(null)
      setStatus('authenticated')
      return result.user
    },
    [queryClient],
  )

  const register = useCallback(
    async (body: RegisterRequest) => {
      const result = await authApi.register(body)
      queryClient.clear()
      storeTokens(result)
      setUser(result.user)
      setEndedReason(null)
      setStatus('authenticated')
      return result.user
    },
    [queryClient],
  )

  const logout = useCallback(async () => {
    const token = currentRefreshToken()
    let serverConfirmed = true
    try {
      if (token) await authApi.logout(token)
    } catch {
      serverConfirmed = false
    } finally {
      setEndedReason(null)
      endLocally()
    }
    return { serverConfirmed }
  }, [endLocally])

  const logoutAll = useCallback(async () => {
    // Requires a valid bearer token; failures surface to the caller and the
    // local session stays so the user can retry.
    await authApi.logoutAll()
    setEndedReason(null)
    endLocally()
  }, [endLocally])

  const retryRestore = useCallback(() => {
    setRestoreError(null)
    setRestoreAttempt(n => n + 1)
  }, [])

  const replaceUser = useCallback((next: UserResponse) => {
    setUser(current => (current && current.id === next.id ? next : current))
  }, [])

  const value = useMemo<SessionValue>(
    () => ({ status, user, endedReason, restoreError, login, register, logout, logoutAll, retryRestore, replaceUser }),
    [status, user, endedReason, restoreError, login, register, logout, logoutAll, retryRestore, replaceUser],
  )
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

// eslint-disable-next-line react/only-export-components
export function useSession(): SessionValue {
  const value = useContext(SessionContext)
  if (!value) throw new Error('useSession must be used inside SessionProvider')
  return value
}
