import { useAdminAuth } from '../lib/auth'
import { useLocation, useNavigate } from 'react-router-dom'

const ROUTE_TITLES: Array<[string, string]> = [
  ['/dashboard', 'Dashboard'],
  ['/feedback', 'User Feedback'],
  ['/users', 'Users'],
  ['/cases', 'Cases'],
  ['/templates', 'Templates'],
  ['/case-forms', 'Case Forms'],
  ['/catalog', 'Catalog'],
  ['/plans', 'Plans & Pricing'],
  ['/audit-logs', 'Audit Logs'],
  ['/settings', 'Settings'],
];

interface TopbarProps {
  onOpenDrawer: () => void;
  drawerOpen: boolean;
  canInstall: boolean;
  onInstallClick: () => void;
}

export default function Topbar({ onOpenDrawer, drawerOpen, canInstall, onInstallClick }: TopbarProps) {
  const { admin, logout } = useAdminAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();

  const pageTitle = ROUTE_TITLES.find(([prefix]) => pathname.startsWith(prefix))?.[1] || 'Admin Portal';

  const handleLogout = () => {
    logout();
    navigate('/login', { replace: true });
  };

  return (
    <header className="topbar">
      <div className="topbar-left">
        <button
          type="button"
          id="mobile-menu-trigger"
          className="mobile-menu-btn"
          aria-label="Open navigation menu"
          aria-expanded={drawerOpen}
          aria-controls="admin-mobile-drawer"
          onClick={onOpenDrawer}
        >
          <span aria-hidden="true">☰</span>
        </button>
        <img
          className="topbar-mobile-logo"
          src={`${import.meta.env.BASE_URL}nyaysetu-logo.png`}
          alt="NyaySetu Pro"
        />
        <div className="topbar-title-wrap">
          <h2 className="topbar-page-title">{pageTitle}</h2>
          <span className="topbar-mobile-sub">NyaySetu Pro Admin</span>
        </div>
      </div>
      <div className="topbar-right">
        {canInstall && (
          <button
            type="button"
            className="topbar-install-btn"
            onClick={onInstallClick}
            aria-label="Install Admin WebApp"
          >
            📲 Install App
          </button>
        )}
        {admin && (
          <div className="topbar-user">
            <div className="topbar-avatar" aria-hidden="true">
              {(admin.name || admin.email).charAt(0).toUpperCase()}
            </div>
            <div className="topbar-user-info">
              <div className="topbar-user-name">{admin.name || 'Admin'}</div>
              <div className="topbar-user-role">{admin.role === 'super_admin' ? 'Super Admin' : 'Admin'}</div>
            </div>
            <button type="button" className="topbar-logout-btn" onClick={handleLogout}>
              Logout
            </button>
          </div>
        )}
      </div>
    </header>
  )
}
