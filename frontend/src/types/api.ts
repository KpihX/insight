export interface CalendarPatch {
  should_render: boolean;
  patch_type?: 'meeting' | 'class' | 'reminder' | string;
  date?: string;
  start_time?: string;
  end_time?: string;
  title?: string;
  location?: string;
}

export interface EventAssist {
  calendar_patch: CalendarPatch;
}

export interface DashboardBrief {
  greeting: string;
  date_label: string;
  summary: string;
  stats: {
    urgent: number;
    important: number;
    deadlines: number;
  };
  focus: string[];
}

export interface DashboardFeedItem {
  id: string;
  category: string;
  urgent: boolean;
  important: boolean;
  action_required: boolean;
  title: string;
  summary: string;
  sender_label: string;
  time_label: string;
  status: string;
  primary_action?: string;
  secondary_action?: string;
  assist?: EventAssist;
}

export interface DashboardFeedResponse {
  items: DashboardFeedItem[];
}

export type UserRole = 'admin' | 'teacher' | 'student';

export interface UserProfile {
  login: string;
  role: UserRole;
  first_name: string;
  last_name: string;
  birth_date: string;
  google_email: string | null;
  google_connected: boolean;
  created_at: string | null;
}

export interface LoginResponse {
  token: string;
  user: UserProfile;
}

export interface WhatsAppStatus {
  login: string;
  status: 'connected' | 'qr_pending' | 'disconnected' | 'unavailable';
  phone: string;
  qr_ready: boolean;
  lastError: string;
}

export interface GoogleStatus {
  connected: boolean;
  email: string | null;
  configured: boolean;
}

export interface GoogleCalendarEvent {
  id: string;
  title: string;
  start: string;
  end: string;
  all_day: boolean;
  location: string;
  description: string;
  html_link: string;
  source: 'google';
}

export interface EventDetail {
  id: string;
  category: string;
  urgent: boolean;
  important: boolean;
  action_required: boolean;
  status: string;
  title: string;
  summary: string;
  sender: {
    name: string;
    group: string;
    contact: string;
  };
  receivers: string[];
  subject: string;
  content: string;
  timestamp: string;
  suggested_reply?: string;
  assist?: EventAssist;
  history: string[];
}
