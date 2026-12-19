import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from './AuthContext'

/** Blocks unauthenticated access; preserves the intended destination. */
export function ProtectedRoute() {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return (
      <p className="nv-loading" role="status">
        Restoring session…
      </p>
    )
  }
  if (status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  return <Outlet />
}

/** Redirects authenticated users away from /login. */
export function PublicOnlyRoute() {
  const { status } = useAuth()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from ?? '/dashboard'

  if (status === 'loading') {
    return (
      <p className="nv-loading" role="status">
        Restoring session…
      </p>
    )
  }
  if (status === 'authenticated') return <Navigate to={from} replace />
  return <Outlet />
}
