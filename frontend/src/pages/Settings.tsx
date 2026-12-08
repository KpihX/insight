import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { Check, ShieldCheck, Smartphone, Users, CalendarDays, Database, KeyRound } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { useGoogleCalendar } from '../contexts/GoogleCalendarContext';
import {
  changePassword,
  connectWhatsapp,
  createGoogleEvent as createGoogleCalendarEvent,
  createMember,
  deleteMember,
  disconnectGoogle,
  disconnectWhatsapp,
  getGoogleAuthUrl,
  getGoogleStatus,
  getWhatsappQr,
  getWhatsappStatus,
  listMembers,
  resetDemo,
  seedDemo,
  updateProfile,
} from '../services/api';
import { GoogleStatus, UserProfile, WhatsAppStatus } from '../types/api';

function Card({
  icon,
  title,
  subtitle,
  children,
}: {
  icon: ReactNode;
  title: string;
  subtitle?: string;
  children: ReactNode;
}) {
  return (
    <section className="bg-surface rounded-xl border-[0.5px] border-border-light p-4 px-[18px] shadow-card">
      <div className="flex items-start gap-3 mb-4">
        <div className="w-8 h-8 rounded-lg bg-bg border-[0.5px] border-border-light flex items-center justify-center text-text-2 shrink-0">
          {icon}
        </div>
        <div>
          <h2 className="font-display text-[18px] leading-[1.2] text-text-main">{title}</h2>
          {subtitle && <p className="text-[12px] text-text-3 mt-1 leading-[1.4]">{subtitle}</p>}
        </div>
      </div>
      {children}
    </section>
  );
}

const inputClass =
  'w-full bg-bg border-[0.5px] border-border-strong rounded-lg px-3 py-2 text-[13px] text-text-main focus:outline-none focus:border-brand-teal disabled:opacity-60';
const primaryButton =
  'px-4 py-2 rounded-lg text-[13px] font-semibold text-on-brand bg-brand-teal hover:bg-brand-teal-hover transition-colors disabled:opacity-50';
const secondaryButton =
  'px-4 py-2 rounded-lg text-[13px] font-semibold text-text-main border-[0.5px] border-border-strong hover:bg-surface2 transition-colors disabled:opacity-50';

function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-text-3">{label}</span>
      {children}
    </label>
  );
}

export default function Settings() {
  const { user, refresh } = useAuth();
  const { refresh: refreshCalendar } = useGoogleCalendar();
  const [profile, setProfile] = useState({
    first_name: user?.first_name || '',
    last_name: user?.last_name || '',
    birth_date: user?.birth_date || '',
  });
  const [passwords, setPasswords] = useState({ current: '', next: '' });
  const [waStatus, setWaStatus] = useState<WhatsAppStatus | null>(null);
  const [waQr, setWaQr] = useState<string | null>(null);
  const [googleStatus, setGoogleStatus] = useState<GoogleStatus | null>(null);
  const [members, setMembers] = useState<UserProfile[]>([]);
  const [newMember, setNewMember] = useState({ login: '', password: '', role: 'teacher' });
  const [notice, setNotice] = useState<{ text: string; error?: boolean } | null>(null);
  const [busy, setBusy] = useState(false);

  const show = useCallback((text: string, error = false) => {
    setNotice({ text, error });
    window.setTimeout(() => setNotice(null), 4000);
  }, []);

  const loadMembers = useCallback(async () => {
    if (user?.role !== 'admin') return;
    try {
      setMembers(await listMembers());
    } catch (error) {
      show(error instanceof Error ? error.message : 'Could not load members', true);
    }
  }, [user?.role, show]);

  useEffect(() => {
    const load = async () => {
      try {
        setGoogleStatus(await getGoogleStatus());
      } catch {
        /* Settings still renders without the Google status. */
      }
      await loadMembers();
    };
    void load();
    if (window.location.search.includes('google=connected')) {
      void refresh();
      void load();
      window.history.replaceState({}, '', window.location.pathname);
    }
  }, [loadMembers, refresh]);

  useEffect(() => {
    const poll = async () => {
      try {
        setWaStatus(await getWhatsappStatus());
      } catch {
        setWaStatus({ login: user?.login || '', status: 'unavailable', phone: '', qr_ready: false, lastError: '' });
      }
    };
    void poll();
    const interval = window.setInterval(() => void poll(), 4000);
    return () => window.clearInterval(interval);
  }, [user?.login]);

  const qrPending = waStatus?.status === 'qr_pending' || waStatus?.qr_ready;
  useEffect(() => {
    if (!qrPending) {
      setWaQr(null);
      return;
    }
    let cancelled = false;
    const poll = async () => {
      try {
        const result = await getWhatsappQr();
        if (!cancelled) setWaQr(result.qr);
      } catch {
        /* The bridge may be restarting; the next poll will retry. */
      }
    };
    void poll();
    const interval = window.setInterval(() => void poll(), 1500);
    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, [qrPending]);

  async function handleProfile(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      const updated = await updateProfile(profile);
      setProfile({
        first_name: updated.first_name,
        last_name: updated.last_name,
        birth_date: updated.birth_date,
      });
      await refresh();
      show('Profile saved.');
    } catch (error) {
      show(error instanceof Error ? error.message : 'Could not save profile', true);
    } finally {
      setBusy(false);
    }
  }

  async function handlePassword(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await changePassword(passwords.current, passwords.next);
      setPasswords({ current: '', next: '' });
      show('Password updated.');
    } catch (error) {
      show(error instanceof Error ? error.message : 'Could not update password', true);
    } finally {
      setBusy(false);
    }
  }

  async function handleWaConnect() {
    try {
      setWaStatus(await connectWhatsapp());
      show('Scan the QR code with WhatsApp to link this account.');
    } catch (error) {
      show(error instanceof Error ? error.message : 'Could not connect WhatsApp', true);
    }
  }

  async function handleWaDisconnect() {
    try {
      setWaStatus(await disconnectWhatsapp());
      setWaQr(null);
      show('WhatsApp session disconnected.');
    } catch (error) {
      show(error instanceof Error ? error.message : 'Could not disconnect WhatsApp', true);
    }
  }

  async function handleGoogleConnect() {
    try {
      const { url } = await getGoogleAuthUrl();
      window.location.assign(url);
    } catch (error) {
      show(error instanceof Error ? error.message : 'Google OAuth is not configured', true);
    }
  }

  async function handleGoogleDisconnect() {
    try {
      await disconnectGoogle();
      setGoogleStatus({ connected: false, email: null, configured: googleStatus?.configured || false });
      await refresh();
      await refreshCalendar();
      show('Google Workspace disconnected.');
    } catch (error) {
      show(error instanceof Error ? error.message : 'Could not disconnect Google', true);
    }
  }

  async function handleMemberCreate(event: FormEvent) {
    event.preventDefault();
    try {
      await createMember(newMember);
      setNewMember({ login: '', password: '', role: 'teacher' });
      await loadMembers();
      show('Member created.');
    } catch (error) {
      show(error instanceof Error ? error.message : 'Could not create member', true);
    }
  }

  async function handleMemberDelete(login: string) {
    try {
      await deleteMember(login);
      await loadMembers();
      show(`Member ${login} removed.`);
    } catch (error) {
      show(error instanceof Error ? error.message : 'Could not remove member', true);
    }
  }

  async function handleDemo(seed: boolean) {
    try {
      const result = seed ? await seedDemo() : await resetDemo();
      show(`${result.action === 'seed' ? 'Demo data loaded' : 'Demo data reset'} (${result.events} events).`);
      await refreshCalendar();
    } catch (error) {
      show(error instanceof Error ? error.message : 'Could not update demo data', true);
    }
  }

  // Validate a suggested meeting on Google Calendar directly from Settings too
  // (the HITL dialog calls the same endpoint when validating a suggestion).
  async function handleCalendarCheck() {
    try {
      const result = await createGoogleCalendarEvent({
        title: 'Sapient-AI check-in',
        date: new Date().toISOString().slice(0, 10),
        start_time: '16:00',
        end_time: '16:30',
      });
      if (result.skipped) show('Connect Google Workspace first.');
      else {
        show(`Created ${result.title} in Google Calendar.`);
        await refreshCalendar();
      }
    } catch (error) {
      show(error instanceof Error ? error.message : 'Could not create Google event', true);
    }
  }

  const waStatusLabel = waStatus?.status || 'checking';
  const waPillClass =
    waStatusLabel === 'connected'
      ? 'bg-brand-teal-bg text-brand-teal-text'
      : waStatusLabel === 'qr_pending'
        ? 'bg-brand-amber-bg text-brand-amber-text'
        : 'bg-surface2 text-text-3';

  return (
    <div className="flex flex-col gap-4 max-w-[980px] mx-auto">
      <div>
        <h1 className="font-display text-[28px] text-text-main leading-[1.1]">Settings</h1>
        <p className="text-[13px] text-text-2 mt-1">
          Your profile, integrations and workspace members — scoped to your account.
        </p>
      </div>

      {notice && (
        <div
          className={`rounded-lg border-[0.5px] px-4 py-2.5 text-[13px] ${
            notice.error
              ? 'bg-brand-red-bg border-[rgba(226,75,74,0.2)] text-brand-red-text'
              : 'bg-brand-teal-bg border-[rgba(15,110,86,0.2)] text-brand-teal-text'
          }`}
        >
          {notice.text}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Card icon={<UserRoundIcon />} title="Profile" subtitle="Your personal details. Your login is fixed.">
          <form onSubmit={handleProfile} className="flex flex-col gap-3">
            <Field label="Login">
              <input className={inputClass} value={user?.login || ''} disabled readOnly />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="First name">
                <input
                  className={inputClass}
                  value={profile.first_name}
                  onChange={(e) => setProfile({ ...profile, first_name: e.target.value })}
                />
              </Field>
              <Field label="Last name">
                <input
                  className={inputClass}
                  value={profile.last_name}
                  onChange={(e) => setProfile({ ...profile, last_name: e.target.value })}
                />
              </Field>
            </div>
            <Field label="Birth date">
              <input
                type="date"
                className={inputClass}
                value={profile.birth_date}
                onChange={(e) => setProfile({ ...profile, birth_date: e.target.value })}
              />
            </Field>
            <div>
              <button type="submit" className={primaryButton} disabled={busy}>
                Save profile
              </button>
            </div>
          </form>
        </Card>

        <Card icon={<KeyRound className="w-4 h-4" />} title="Security" subtitle="Keep your account private.">
          <form onSubmit={handlePassword} className="flex flex-col gap-3">
            <Field label="Current password">
              <input
                type="password"
                className={inputClass}
                value={passwords.current}
                onChange={(e) => setPasswords({ ...passwords, current: e.target.value })}
                required
              />
            </Field>
            <Field label="New password">
              <input
                type="password"
                className={inputClass}
                value={passwords.next}
                onChange={(e) => setPasswords({ ...passwords, next: e.target.value })}
                required
              />
            </Field>
            <div>
              <button type="submit" className={primaryButton} disabled={busy}>
                Change password
              </button>
            </div>
          </form>
        </Card>

        <Card icon={<Smartphone className="w-4 h-4" />} title="WhatsApp" subtitle="A private session, just for your login.">
          <div className="flex items-center gap-3 mb-3">
            <span className={`text-[11px] px-[9px] py-[3px] rounded-full font-medium ${waPillClass}`}>
              {waStatusLabel}
            </span>
            {waStatus?.phone && <span className="text-[12px] text-text-3">{waStatus.phone}</span>}
          </div>
          {waQr && (
            <div className="inline-block p-3 bg-white border-[0.5px] border-border-strong rounded-xl mb-3">
              <img src={waQr} alt="WhatsApp pairing QR code" className="w-[200px] h-[200px]" />
            </div>
          )}
          {waStatus?.lastError && (
            <p className="text-[11.5px] text-brand-red-text mb-3">{waStatus.lastError}</p>
          )}
          <div className="flex gap-2">
            <button type="button" className={primaryButton} onClick={handleWaConnect}>
              Connect / refresh QR
            </button>
            <button type="button" className={secondaryButton} onClick={handleWaDisconnect}>
              Disconnect
            </button>
          </div>
        </Card>

        <Card icon={<CalendarDays className="w-4 h-4" />} title="Google Workspace" subtitle="Read Gmail events and sync your Calendar.">
          {googleStatus?.connected ? (
            <div className="flex flex-col gap-3">
              <div className="flex items-center gap-2 text-[13px] text-brand-teal-text">
                <Check className="w-4 h-4" strokeWidth={2} />
                <span className="truncate">{googleStatus.email || 'Google account connected'}</span>
              </div>
              <div className="flex gap-2">
                <button type="button" className={secondaryButton} onClick={handleCalendarCheck}>
                  Create test calendar event
                </button>
                <button type="button" className={secondaryButton} onClick={handleGoogleDisconnect}>
                  Disconnect
                </button>
              </div>
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              <p className="text-[12.5px] text-text-3">
                {googleStatus?.configured === false
                  ? 'Google OAuth is not configured on this deployment.'
                  : 'Connect Gmail and Google Calendar for real events and emails.'}
              </p>
              <div>
                <button
                  type="button"
                  className={primaryButton}
                  onClick={handleGoogleConnect}
                  disabled={googleStatus?.configured === false}
                >
                  Connect Google
                </button>
              </div>
            </div>
          )}
        </Card>

        <Card icon={<Database className="w-4 h-4" />} title="Demo data" subtitle="Your own event feed, independent of other users.">
          <div className="flex gap-2">
            <button type="button" className={primaryButton} onClick={() => void handleDemo(true)}>
              Load demo data
            </button>
            <button type="button" className={secondaryButton} onClick={() => void handleDemo(false)}>
              Reset demo
            </button>
          </div>
        </Card>

        <Card icon={<ShieldCheck className="w-4 h-4" />} title="Access" subtitle="Signed in as">
          <div className="text-[13px] text-text-main">{user?.login}</div>
          <div className="text-[11.5px] text-text-3 capitalize mt-1">Role: {user?.role}</div>
        </Card>
      </div>

      {user?.role === 'admin' && (
        <Card icon={<Users className="w-4 h-4" />} title="Members" subtitle="Create and manage accounts for teachers and students.">
          <form onSubmit={handleMemberCreate} className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end mb-5">
            <Field label="Login">
              <input
                className={inputClass}
                value={newMember.login}
                onChange={(e) => setNewMember({ ...newMember, login: e.target.value })}
                required
              />
            </Field>
            <Field label="Password">
              <input
                type="password"
                className={inputClass}
                value={newMember.password}
                onChange={(e) => setNewMember({ ...newMember, password: e.target.value })}
                required
              />
            </Field>
            <Field label="Role">
              <select
                className={inputClass}
                value={newMember.role}
                onChange={(e) => setNewMember({ ...newMember, role: e.target.value })}
              >
                <option value="teacher">Teacher</option>
                <option value="student">Student</option>
                <option value="admin">Admin</option>
              </select>
            </Field>
            <button type="submit" className={primaryButton}>
              Add member
            </button>
          </form>

          <div className="overflow-x-auto">
            <table className="w-full text-[12.5px] border-collapse">
              <thead>
                <tr className="text-left text-[10px] uppercase tracking-[0.08em] text-text-3 border-b-[0.5px] border-border-light">
                  <th className="py-2">Login</th>
                  <th className="py-2">Name</th>
                  <th className="py-2">Role</th>
                  <th className="py-2">Google</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {members.map((member) => (
                  <tr key={member.login} className="border-b-[0.5px] border-border-light">
                    <td className="py-2 font-medium text-text-main">{member.login}</td>
                    <td className="py-2 text-text-2">
                      {[member.first_name, member.last_name].filter(Boolean).join(' ') || '—'}
                    </td>
                    <td className="py-2 text-text-2 capitalize">{member.role}</td>
                    <td className="py-2 text-text-2">{member.google_connected ? member.google_email : '—'}</td>
                    <td className="py-2 text-right">
                      <button
                        type="button"
                        onClick={() => void handleMemberDelete(member.login)}
                        disabled={member.login === 'admin' || member.login === user?.login}
                        className="text-[12px] text-brand-red-text hover:underline disabled:opacity-40 disabled:no-underline"
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}

function UserRoundIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6">
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c0-4 4-6 8-6s8 2 8 6" strokeLinecap="round" />
    </svg>
  );
}

