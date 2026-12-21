export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}
export interface Evidence {
  text: string;
  article_ids: number[];
}
export interface Analysis {
  classification: {
    category: string;
    countries: string[];
    entities: { name: string; type: string; importance: number }[];
  };
  fact_check: Record<string, Evidence[] | string[]>;
  summary: {
    headline: string;
    what_happened: string;
    where: string;
    when: string;
    who: string[];
    why_it_matters: string;
    context: string;
    sources: number[];
  };
}
export interface NewsEvent {
  source_count: number;
  id: number;
  title: string;
  summary: string | null;
  country: string | null;
  category: string | null;
  region: string | null;
  status: string;
  confidence_score: number | null;
  importance_score: number | null;
  urgency_score: number | null;
  sensitive: boolean;
  breaking: boolean;
  first_seen_at: string;
  analysis: Analysis | null;
  articles?: Article[];
  merged_into_id: number | null;
}
export interface Article {
  id: number;
  source_id: number;
  title: string;
  url: string;
  published_at: string | null;
  collected_at: string;
  language: string;
  cleaned_content: string;
  status: string;
}
export interface Source {
  id: number;
  name: string;
  url: string;
  rss_url: string | null;
  country: string | null;
  language: string;
  source_type: string;
  reliability_score: number | null;
  active: boolean;
  independence_group: string | null;
}
export interface Script {
  id: number;
  event_id: number;
  hook: string;
  hooks: string[];
  full_script: string;
  title: string;
  caption: string;
  hashtags: string[];
  duration_target: number;
  language: string;
  version: number;
}
export interface Video {
  id: number;
  event_id: number;
  script_id: number;
  status: string;
  duration: number | null;
  created_at: string;
  error_code: string | null;
  script?: Script;
  event?: NewsEvent;
}
export interface Channel {
  id: number;
  name: string;
  platform: string;
  connected: boolean;
  language: string;
}
export interface Publication {
  id: number;
  video_id: number;
  channel_id: number;
  platform: string;
  status: string;
  publication_id: string | null;
  published_at: string | null;
  url: string | null;
  error_code: string | null;
}
export interface Notification {
  id: number;
  message: string;
  read: boolean;
  created_at: string;
  event_id: number | null;
}
export interface Metric {
  publication_id: number;
  views: number | null;
  likes: number | null;
  comments: number | null;
  shares: number | null;
  average_watch_seconds: number | null;
  completion_rate: number | null;
  hook?: string;
  duration?: number;
  category?: string;
  published_at?: string | null;
}
export interface User {
  environment?: string;
  id: number;
  email: string;
  role: string;
  organization_id: number;
}
export interface Editorial {
  semantic_threshold: number;
  confidence_verified: number;
  confidence_uncertain: number;
  sensitive_min_sources: number;
  tts_provider: string;
  categories: string[];
  countries: string[];
  prompts: Record<string, string>;
}
