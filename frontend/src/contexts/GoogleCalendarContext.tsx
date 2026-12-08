import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { getGoogleCalendar } from '../services/api';
import { GoogleCalendarEvent } from '../types/api';

interface GoogleCalendarContextType {
  events: GoogleCalendarEvent[];
  connected: boolean;
  refresh: () => Promise<void>;
}

const GoogleCalendarContext = createContext<GoogleCalendarContextType | undefined>(undefined);

export function GoogleCalendarProvider({ children }: { children: React.ReactNode }) {
  const [events, setEvents] = useState<GoogleCalendarEvent[]>([]);
  const [connected, setConnected] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const result = await getGoogleCalendar();
      setConnected(result.connected);
      setEvents(result.items || []);
    } catch {
      setEvents([]);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const interval = window.setInterval(() => void refresh(), 5 * 60 * 1000);
    return () => window.clearInterval(interval);
  }, [refresh]);

  const value = useMemo<GoogleCalendarContextType>(
    () => ({ events, connected, refresh }),
    [events, connected, refresh]
  );

  return <GoogleCalendarContext.Provider value={value}>{children}</GoogleCalendarContext.Provider>;
}

export function useGoogleCalendar(): GoogleCalendarContextType {
  const context = useContext(GoogleCalendarContext);
  if (!context) throw new Error('useGoogleCalendar must be used within GoogleCalendarProvider');
  return context;
}
