/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import Layout from './components/Layout';
import Login from './components/Login';
import Home from './pages/Home';
import Inbox from './pages/Inbox';
import Tasks from './pages/Tasks';
import Calendar from './pages/Calendar';
import Settings from './pages/Settings';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { ThemeProvider } from './contexts/ThemeContext';
import { GoogleCalendarProvider } from './contexts/GoogleCalendarContext';
import { TasksProvider } from './contexts/TasksContext';
import { SchedulePatchProvider } from './contexts/SchedulePatchContext';

function AuthenticatedApp() {
  return (
    <TasksProvider>
      <SchedulePatchProvider>
        <GoogleCalendarProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/" element={<Layout />}>
                <Route index element={<Home />} />
                <Route path="inbox" element={<Inbox />} />
                <Route path="tasks" element={<Tasks />} />
                <Route path="calendar" element={<Calendar />} />
                <Route path="settings" element={<Settings />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </GoogleCalendarProvider>
      </SchedulePatchProvider>
    </TasksProvider>
  );
}

function Gate() {
  const { user, loading, login } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-text-3 text-[13px]">
        Preparing your workspace…
      </div>
    );
  }
  if (!user) return <Login onLogin={login} />;
  return <AuthenticatedApp />;
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <Gate />
      </AuthProvider>
    </ThemeProvider>
  );
}
