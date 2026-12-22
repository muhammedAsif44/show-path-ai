export type Role = 'owner' | 'admin' | 'editor' | 'support';
export interface Me {
  email: string;
  name: string;
  role: Role;
  company_name: string;
}
export interface Product {
  id: string;
  name: string;
  slug: string;
  domains: string[];
  has_logo: boolean;
  is_live: boolean;
}
export interface Doc {
  id: string;
  filename: string;
  status: 'uploaded' | 'processing' | 'ready' | 'failed';
  error: string | null;
  size_bytes: number;
}
export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}
export interface PageElement {
  name: string;
  role: string;
  purpose: string;
  box?: Box | null;
}
export interface PageBody {
  title: string;
  url_pattern: string;
  headings: string[];
  description: string;
  menu_path: string[];
  elements: PageElement[];
}
export interface PageCard extends PageBody {
  id: string;
  key: string;
  has_screenshot: boolean;
}
export interface Step {
  page_id: string;
  target: { text: string; role: string };
  narration: { en: string; ml?: string; hi?: string };
  optional: boolean;
}
export interface WorkflowBody {
  name: string;
  description: string;
  example_questions: string[];
  steps: Step[];
}
export interface Presenter {
  name: string;
  avatar: 'none' | 'simli' | 'anam';
  avatar_id: string;
  voice: string;
  languages: ('en' | 'ml' | 'hi')[];
  greeting: string;
  tone: 'friendly' | 'formal';
  arrow_color: string;
  booking_url: string;
}
export interface Member {
  user_id: string;
  email: string;
  name: string;
  role: Role;
}
export interface Meeting {
  id: string;
  customer_name: string;
  role: string | null;
  language: string;
  status: string;
  usage: Record<string, number> | null;
  created_at: string;
}

export const LANGUAGES = { en: 'English', ml: 'Malayalam', hi: 'Hindi' } as const;
export const canEditKnowledge = (role: Role): boolean => role !== 'support';
export const isManager = (role: Role): boolean => role === 'owner' || role === 'admin';

export interface TeachSession {
  meeting_id: string;
  expert: string;
  created_at: string;
  build_status: '' | 'building' | 'ready' | 'failed';
  build_error: string;
  events: number;
}
export interface DraftData {
  title?: string;
  url_pattern?: string;
  headings?: string[];
  description?: string;
  elements?: PageElement[];
  name?: string;
  example_questions?: string[];
  steps?: {
    page_url: string;
    target: { text: string; role: string };
    narration: { en: string };
    optional: boolean;
  }[];
}
export interface Draft {
  id: string;
  kind: 'page' | 'workflow';
  status: 'draft' | 'accepted';
  data: DraftData;
  note: string;
  has_screenshot: boolean;
}

export interface Question {
  id: string;
  question: string;
  workflow: string | null;
  facts: string[];
  not_sure: boolean;
}
export interface TestRun {
  id: string;
  status: 'queued' | 'running' | 'done' | 'failed';
  passed: boolean;
  scores: { name: string; passed: number; total: number; minimum: number; ok: boolean }[];
  failures: string[];
  error: string;
}

/** A type of customer of a product (for learning plans), e.g. "Accountant". */
export interface CustomerRole {
  id: string;
  key: string;
  name: string;
  items: number;
}
export interface PlanItem {
  id: string;
  workflow_id: string;
  workflow_key: string;
  title: string;
}

export const DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'] as const;
export type Day = (typeof DAYS)[number];
/** When customers can book: weekly hours in the company's time zone. */
export interface Availability {
  timezone: string;
  slot_minutes: number;
  weekly: Partial<Record<Day, [start: string, end: string][]>>;
  book_url: string; // the public booking page (set by the API)
}
/** A confirmed booking that has not ended yet. */
export interface Booking {
  id: string;
  name: string;
  email: string;
  starts_at: string;
  status: string;
}

/** A request for a person from the team (human join-in). */
export interface Handoff {
  id: string;
  reason: string;
  reason_text: string;
  summary: string;
  last_question: string;
  page_key: string | null;
  status: 'requested' | 'joined' | 'ended';
  staff_name: string | null;
  alert_error: string;
  created_at: string;
}

export interface LiveMeeting {
  id: string;
  customer_name: string;
  role: string | null;
  language: string;
  created_at: string;
  handoff: Handoff | null;
}

export type Speaker = 'customer' | 'presenter' | 'staff';

export interface TranscriptLine {
  id: string;
  speaker: Speaker;
  speaker_name: string;
  text: string;
  spoken_at: string;
}

export interface Transcript {
  meeting_id: string;
  customer_name: string;
  retention_days: number;
  lines: TranscriptLine[];
}

export interface Suggestion {
  id: string;
  meeting_id: string | null;
  question: string;
  answer: string;
  status: 'pending' | 'approved' | 'rejected';
  created_at: string;
}

// ---- Insights ----
export interface DayCount {
  day: string;
  meetings: number;
  questions: number;
}
export interface Overview {
  start: string;
  end: string;
  meetings: number;
  finished_meetings: number;
  avg_minutes: number | null;
  tasks_finished: number;
  practice_finished: number;
  handoffs: number;
  wrong_clicks: number;
  rating_avg: number | null;
  rating_count: number;
  human_hours_per_onboarding: number;
  hours_saved: number;
  cost_total: number | null;
  cost_per_meeting: number | null;
  days: DayCount[];
}
export interface QuestionTopic {
  id: string;
  name: string;
  count: number;
  unanswered: number;
  example: string;
  weeks: { week: string; count: number }[];
}
export interface TopQuestions {
  topics: QuestionTopic[];
  last_refresh: string | null;
}
export interface ConfusingPage {
  page_key: string;
  title: string;
  page_id: string | null;
  questions: number;
  wrong_clicks: number;
  hints: number;
  score: number;
}
export interface KnowledgeGap {
  id: string;
  name: string;
  count: number;
  examples: string[];
  last_seen: string;
}
export interface OutdatedStep {
  alert_id: string;
  workflow_id: string;
  workflow_name: string;
  step_number: number | null;
  step_text: string;
  reason: string;
  times: number;
  last_seen: string;
  page_id: string | null;
  page_title: string | null;
  has_screenshot: boolean;
}
export interface RoleProgress {
  role: string;
  customers: number;
  tasks: number;
  done: number;
  taught: number;
  percent_done: number;
}
