import { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  LayoutGrid,
  Inbox,
  CheckSquare,
  Calendar as CalendarIcon,
  Settings as SettingsIcon,
  LogOut,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import ThemeToggle from './ThemeToggle';
import SchedulePatchDialog from './SchedulePatchDialog';
import LiveEventToast from './LiveEventToast';
import LiveDebugPanel from './LiveDebugPanel';

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);

  const navItems = [
    { to: '/', icon: LayoutGrid, label: 'Home' },
    { to: '/inbox', icon: Inbox, label: 'Inbox' },
    { to: '/tasks', icon: CheckSquare, label: 'To-do' },
    { to: '/calendar', icon: CalendarIcon, label: 'Calendar' },
    { to: '/settings', icon: SettingsIcon, label: 'Settings' },
  ];

  const initials = user
    ? `${user.first_name?.[0] || user.login[0] || ''}${user.last_name?.[0] || ''}`.toUpperCase()
    : '';

  function handleLogout() {
    setMenuOpen(false);
    logout();
    navigate('/', { replace: true });
  }

  return (
    <div className="flex flex-col min-h-screen">
      <nav className="bg-surface border-b-[0.5px] border-border-strong flex items-center px-6 h-[52px] sticky top-0 z-10">
        <div className="flex items-center gap-3 mr-8 shrink-0">
          <img
            src="/sapient-ai-logo.png"
            alt="Sapient-AI"
            className="h-8 w-8 rounded-[10px] object-contain"
          />
          <span className="font-display text-[20px] text-text-main tracking-[-0.3px]">Sapient-AI</span>
        </div>

        <div className="flex gap-[2px] flex-1">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `px-[14px] py-[6px] rounded-lg text-[13px] font-medium flex items-center gap-[6px] transition-colors duration-150 ${
                  isActive
                    ? 'bg-bg text-text-main font-semibold'
                    : 'text-text-2 hover:bg-bg hover:text-text-main'
                }`
              }
            >
              <item.icon className="w-[15px] h-[15px] shrink-0" strokeWidth={1.5} />
              {item.label}
            </NavLink>
          ))}
        </div>

        <div className="flex items-center gap-[10px] ml-auto relative">
          <ThemeToggle />
          <span className="text-[11px] px-[9px] py-[3px] rounded-full bg-brand-teal-bg text-brand-teal-text font-medium capitalize">
            {user?.role || 'guest'}
          </span>
          <button
            type="button"
            onClick={() => setMenuOpen((open) => !open)}
            className="w-[30px] h-[30px] rounded-full bg-brand-purple-bg text-brand-purple-text text-[12px] font-semibold flex items-center justify-center cursor-pointer hover:opacity-80 transition-opacity"
            aria-label="User menu"
          >
            {initials}
          </button>
          {menuOpen && (
            <div className="absolute right-0 top-[38px] w-[230px] bg-surface border-[0.5px] border-border-strong rounded-xl shadow-card z-30 p-2">
              <div className="px-2 py-2 border-b-[0.5px] border-border-light mb-1">
                <div className="text-[13px] font-semibold text-text-main">
                  {user?.first_name || user?.login}
                  {user?.last_name ? ` ${user.last_name}` : ''}
                </div>
                <div className="text-[11px] text-text-3 truncate">{user?.login}</div>
                {user?.google_email && (
                  <div className="text-[11px] text-text-3 truncate mt-1">{user.google_email}</div>
                )}
              </div>
              <button
                type="button"
                onClick={() => {
                  setMenuOpen(false);
                  navigate('/settings');
                }}
                className="w-full text-left px-2 py-2 rounded-lg text-[12.5px] text-text-2 hover:bg-bg transition-colors"
              >
                Settings
              </button>
              <button
                type="button"
                onClick={handleLogout}
                className="w-full text-left px-2 py-2 rounded-lg text-[12.5px] text-brand-red-text hover:bg-brand-red-bg transition-colors flex items-center gap-2"
              >
                <LogOut className="w-3.5 h-3.5" strokeWidth={1.6} />
                Log out
              </button>
            </div>
          )}
        </div>
      </nav>

      <main className="flex-1 p-5 px-6 max-w-[1400px] mx-auto w-full">
        <Outlet />
      </main>
      <div className="pb-4 text-center text-[10.5px] uppercase tracking-[0.22em] text-text-3">
        lightweight by design
      </div>
      <LiveEventToast />
      <SchedulePatchDialog />
      <LiveDebugPanel />
    </div>
  );
}
