import React, { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import Sidebar, { ADMIN_NAV_ITEMS } from '../components/Sidebar'
import Topbar from '../components/Topbar'
import { useAdminAuth } from '../lib/auth'

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

const MOBILE_TAB_ITEMS = [
  { label: 'Home', path: '/dashboard', icon: '📊' },
  { label: 'Users', path: '/users', icon: '👥' },
  { label: 'Cases', path: '/cases', icon: '📋' },
  { label: 'Feedback', path: '/feedback', icon: '💬' },
];

export default function AdminLayout() {
  const { admin, logout } = useAdminAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();

  const drawerRef = useRef<HTMLDialogElement>(null);
  const sheetRef = useRef<HTMLElement>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [installEvent, setInstallEvent] = useState<BeforeInstallPromptEvent | null>(null);
  const [installedStandalone, setInstalledStandalone] = useState(false);

  useEffect(() => {
    const standalone =
      window.matchMedia('(display-mode: standalone)').matches ||
      (window.navigator as any).standalone === true;
    setInstalledStandalone(standalone);

    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setInstallEvent(e as BeforeInstallPromptEvent);
    };
    const onInstalled = () => {
      setInstallEvent(null);
      setInstalledStandalone(true);
    };
    window.addEventListener('beforeinstallprompt', onBeforeInstall);
    window.addEventListener('appinstalled', onInstalled);
    return () => {
      window.removeEventListener('beforeinstallprompt', onBeforeInstall);
      window.removeEventListener('appinstalled', onInstalled);
    };
  }, []);

  const openDrawer = () => {
    const dlg = drawerRef.current;
    if (!dlg || dlg.open) return;
    dlg.showModal();
    setDrawerOpen(true);
  };

  const closeDrawer = () => {
    const dlg = drawerRef.current;
    if (dlg?.open) dlg.close();
    setDrawerOpen(false);
  };

  useEffect(() => {
    closeDrawer();
  }, [pathname]);

  const handleInstallClick = async () => {
    if (!installEvent) return;
    try {
      await installEvent.prompt();
      await installEvent.userChoice;
    } catch {
      // Ignore user cancellation
    } finally {
      setInstallEvent(null);
    }
  };

  const handleLogout = () => {
    closeDrawer();
    logout();
    navigate('/login', { replace: true });
  };

  const isDrawerRouteActive = !MOBILE_TAB_ITEMS.some((t) => pathname.startsWith(t.path));

  return (
    <div className="admin-layout">
      <Sidebar />
      <div className="admin-main">
        <Topbar
          onOpenDrawer={openDrawer}
          drawerOpen={drawerOpen}
          canInstall={!installedStandalone && installEvent !== null}
          onInstallClick={handleInstallClick}
        />
        <main className="admin-content">
          <Outlet />
        </main>
      </div>

      {/* Fixed Bottom Navigation for Mobile Admin App */}
      <nav className="mobile-bottom-nav" aria-label="Mobile Admin Tabs">
        {MOBILE_TAB_ITEMS.map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            className={({ isActive }) => `mobile-tab-item ${isActive ? 'active' : ''}`}
          >
            <span className="mobile-tab-icon" aria-hidden="true">{item.icon}</span>
            <span className="mobile-tab-label">{item.label}</span>
          </NavLink>
        ))}
        <button
          type="button"
          className={`mobile-tab-item ${drawerOpen || isDrawerRouteActive ? 'active' : ''}`}
          onClick={openDrawer}
          aria-expanded={drawerOpen}
          aria-controls="admin-mobile-drawer"
        >
          <span className="mobile-tab-icon" aria-hidden="true">☰</span>
          <span className="mobile-tab-label">More</span>
        </button>
      </nav>

      {/* Native top-layer Navigation Drawer for Mobile (<dialog>) */}
      <dialog
        ref={drawerRef}
        id="admin-mobile-drawer"
        className="Drawer"
        aria-label="Admin Navigation Drawer"
        onClose={() => setDrawerOpen(false)}
        onClick={(e) => {
          if (sheetRef.current && !sheetRef.current.contains(e.target as Node)) {
            closeDrawer();
          }
        }}
      >
        <div className="Drawer-scroller">
          <nav ref={sheetRef} className="Drawer-sheet" aria-label="All Admin Sections">
            <div className="Drawer-header">
              <div className="Drawer-brand">
                <img
                  className="sidebar-logo"
                  src={`${import.meta.env.BASE_URL}nyaysetu-logo.png`}
                  alt="NyaySetu Pro"
                />
                <div>
                  <div className="sidebar-title">NyaySetu Pro</div>
                  <div className="sidebar-subtitle">Admin Mobile App</div>
                </div>
              </div>
              <button
                type="button"
                id="drawer-close"
                className="Drawer-close-btn"
                aria-label="Close menu"
                autoFocus
                onClick={closeDrawer}
              >
                ✕
              </button>
            </div>

            {admin && (
              <div className="Drawer-user-card">
                <div className="topbar-avatar" aria-hidden="true">
                  {(admin.name || admin.email).charAt(0).toUpperCase()}
                </div>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 700, fontSize: 14, color: '#fff' }}>{admin.name || 'Admin'}</div>
                  <div style={{ fontSize: 12, color: '#C5A059', overflowWrap: 'anywhere' }}>{admin.email}</div>
                </div>
              </div>
            )}

            <ul className="Drawer-links">
              {ADMIN_NAV_ITEMS.map((item) => (
                <li key={item.path}>
                  <NavLink
                    to={item.path}
                    onClick={closeDrawer}
                    className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
                  >
                    <span className="sidebar-icon" aria-hidden="true">{item.icon}</span>
                    <span>{item.label}</span>
                  </NavLink>
                </li>
              ))}
            </ul>

            <div className="Drawer-footer">
              {!installedStandalone && (
                installEvent ? (
                  <button type="button" className="Drawer-install-btn" onClick={handleInstallClick}>
                    📲 Install Admin WebApp
                  </button>
                ) : (
                  <p className="Drawer-install-hint">
                    Tip: Use browser menu → <strong>Add to Home Screen</strong> to install NyaySetu Admin on your phone.
                  </p>
                )
              )}
              <button type="button" className="Drawer-logout-btn" onClick={handleLogout}>
                Sign Out
              </button>
            </div>
          </nav>
        </div>
      </dialog>
    </div>
  )
}
