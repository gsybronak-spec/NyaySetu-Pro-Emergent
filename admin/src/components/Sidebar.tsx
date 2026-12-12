import { NavLink } from 'react-router-dom'

export const ADMIN_NAV_ITEMS = [
  { label: 'Dashboard', path: '/dashboard', icon: '📊' },
  { label: 'Feedback', path: '/feedback', icon: '💬' },
  { label: 'Users', path: '/users', icon: '👥' },
  { label: 'Cases', path: '/cases', icon: '📋' },
  { label: 'Templates', path: '/templates', icon: '📄' },
  { label: 'Case Forms', path: '/case-forms', icon: '📝' },
  { label: 'Catalog', path: '/catalog', icon: '📚' },
  { label: 'Plans', path: '/plans', icon: '💳' },
  { label: 'Audit Logs', path: '/audit-logs', icon: '🛡️' },
  { label: 'Settings', path: '/settings', icon: '⚙️' },
];

export default function Sidebar() {
  const logoSrc = `${import.meta.env.BASE_URL}nyaysetu-logo.png`;
  return (
    <aside className="sidebar" aria-label="Sidebar Navigation">
      <div className="sidebar-brand">
        <img className="sidebar-logo" src={logoSrc} alt="NyaySetu Pro" />
        <div>
          <div className="sidebar-title">NyaySetu Pro</div>
          <div className="sidebar-subtitle">Admin Portal</div>
        </div>
      </div>
      <nav className="sidebar-nav" aria-label="Primary Admin Navigation">
        {ADMIN_NAV_ITEMS.map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
          >
            <span className="sidebar-icon" aria-hidden="true">{item.icon}</span>
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>
      <div className="sidebar-footer">
        <div className="sidebar-version">v1.0.1 · WebApp</div>
      </div>
    </aside>
  )
}
