/**
 * Session state: boot via HttpOnly refresh cookie (POST /auth/refresh), then
 * keep the access token in memory only (never localStorage). UI gating is UX
 * only — the API remains the authority (403 INSUFFICIENT_ROLE is surfaced).
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { ApiError, apiFetch, setAccessToken, UNAUTHORIZED_EVENT } from '../api/client'
import type { Role, TokenResponse, User } from '../api/types'

type AuthStatus = 'loading' | 'anonymous' | 'authenticated'

interface AuthContextValue {
  status: AuthStatus
  user: User | null
  login: (username: string, password: string) => Promise<User>
  logout: () => Promise<void>
  canMutate: boolean
}

const AuthContext = createContext<AuthContextValue | null>(null)

const MUTATOR_ROLES: Role[] = ['NETWORK_OPERATOR', 'ADMIN']

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [user, setUser] = useState<User | null>(null)

  const clearSession = useCallback(() => {
    setAccessToken(null)
    setUser(null)
    setStatus('anonymous')
  }, [])

  // Boot: try the refresh cookie; 401 here is the normal anonymous path.
  useEffect(() => {
    let cancelled = false
    apiFetch<TokenResponse>('/api/v1/auth/refresh', { method: 'POST' })
      .then((res) => {
        if (cancelled) return
        setAccessToken(res.access_token)
        setUser(res.user)
        setStatus('authenticated')
      })
      .catch(() => {
        if (!cancelled) clearSession()
      })
    return () => {
      cancelled = true
    }
  }, [clearSession])

  // Server said 401 → drop the session and let the router bounce to /login.
  useEffect(() => {
    const onUnauthorized = () => clearSession()
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [clearSession])

  const login = useCallback(async (username: string, password: string): Promise<User> => {
    const res = await apiFetch<TokenResponse>('/api/v1/auth/login', {
      method: 'POST',
      body: { username, password },
    })
    setAccessToken(res.access_token)
    setUser(res.user)
    setStatus('authenticated')
    return res.user
  }, [])

  const logout = useCallback(async (): Promise<void> => {
    try {
      await apiFetch<void>('/api/v1/auth/logout', { method: 'POST' })
    } catch (err) {
      // Logout is best-effort; the local session is cleared regardless.
      if (!(err instanceof ApiError)) throw err
    } finally {
      clearSession()
    }
  }, [clearSession])

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      login,
      logout,
      canMutate: user !== null && MUTATOR_ROLES.includes(user.role),
    }),
    [status, user, login, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
