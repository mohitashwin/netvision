import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { SyntheticBadge } from './SyntheticBadge'

const ROLE_LABEL: Record<string, string> = {
  VIEWER: 'Viewer',
  NETWORK_OPERATOR: 'Operator',
  ADMIN: 'Admin',
}

export function Layout() {
  const { user, logout, canMutate } = useAuth()
  const navigate = useNavigate()

  const onLogout = async () => {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="nv-shell">
      <header className="nv-header">
        <div className="nv-brand">
          <span className="nv-brand__mark" aria-hidden="true">
            ◆
          </span>
          NetVision
          <SyntheticBadge small />
        </div>
        <nav className="nv-nav" aria-label="Primary">
          <NavLink to="/dashboard">Dashboard</NavLink>
          <NavLink to="/topology">Topology</NavLink>
          <NavLink to="/inventory">Inventory</NavLink>
          <NavLink to="/alerts">Alerts</NavLink>
          <NavLink to="/analytics">Analytics</NavLink>
          {canMutate && <NavLink to="/simulation">Simulation</NavLink>}
        </nav>
        <div className="nv-user">
          <span className="nv-user__name">
            {user?.username}{' '}
            <span className="nv-user__role" data-role={user?.role}>
              {user ? ROLE_LABEL[user.role] ?? user.role : ''}
            </span>
          </span>
          <button type="button" className="btn btn--ghost" onClick={onLogout}>
            Log out
          </button>
        </div>
      </header>
      <main className="nv-main-content">
        <Outlet />
      </main>
      <footer className="nv-footer">
        NetVision · synthetic telemetry lab · no real devices are contacted
      </footer>
    </div>
  )
}
