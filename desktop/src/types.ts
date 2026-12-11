export interface BridgeConfig {
  apiBase: string;
  wsBase: string;
  token: string;
}

export interface PickedFile {
  name: string;
  bytes: Uint8Array;
}

declare global {
  interface Window {
    krishnaBridge?: {
      getConfig: () => Promise<BridgeConfig>;
      startLlm: () => Promise<boolean>;
      toggleAlwaysOnTop: () => Promise<boolean>;
      setMascotMode: (enable: boolean) => Promise<boolean>;
      windowControl: (action: 'minimize' | 'maximize' | 'close') => Promise<void>;
      pickVrmFile: () => Promise<PickedFile | null>;
      pickKnowledgeFile: () => Promise<PickedFile | null>;
    };
  }
}

export type EmotionTag =
  | 'happy'
  | 'laugh'
  | 'wink'
  | 'gentle'
  | 'shy'
  | 'surprised'
  | 'worried'
  | 'sad'
  | 'firm'
  | 'neutral';

export interface PersonaItem {
  id: string;
  name: string;
  short_desc: string;
}

export interface AppSettings {
  persona: string;
  language: string;
  custom_persona_prompt: string;
  custom_fandoms: string;
  flirt_enabled: boolean;
  idle_chatter_enabled: boolean;
  user_name: string;
  user_pronoun: string;
  ai_pronoun: string;
  llm_model: string;
  tts_enabled: boolean;
  tts_mode: 'v3nano' | 'v3turbo';
  vrm_enabled: boolean;
  active_vrm: string;
  active_voice_ref: string;
  stt_enabled: boolean;
  web_search_enabled: boolean;
  screen_watch_enabled: boolean;
  ocr_enabled: boolean;
  game_commentary_enabled: boolean;
  privacy_blocklist: string[];
}

export interface LanguageItem {
  code: string;
  label: string;
}

export interface SlangItem {
  id: number;
  term: string;
  meaning: string;
  example: string;
}

export interface ConversationItem {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface ScreenStatus {
  enabled: boolean;
  game_commentary_enabled: boolean;
  is_blocked: boolean;
  is_game: boolean;
  category: string;
  display_label: string;
  active_title?: string;
}

export interface SafetyBanner {
  level: number;
  title: string;
  message: string;
  tips: string[];
  show_calm_button: boolean;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  emotion?: EmotionTag;
  streaming?: boolean;
  webSources?: string[];
  proactive?: boolean;
}

export interface VrmModelInfo {
  name: string;
  size_mb: number;
}

export interface MemoryFact {
  id: number;
  category: string;
  content: string;
  created_at: string;
  updated_at: string;
}

export interface DailyMood {
  day: string;
  mood: string;
  summary: string;
}

export interface KnowledgeDoc {
  id: number;
  title: string;
  filename: string;
  char_count: number;
  chunk_count: number;
  created_at: string;
}

export interface HealthInfo {
  status: string;
  ollama_online: boolean;
  llm_engine?: string;
  ollama_models: string[];
  ffmpeg_available: boolean;
  stt_loaded: boolean;
  tts: {
    engine: string;
    mode?: string;
    samples_count: number;
    samples: string[];
    error: string | null;
  };
  vrm_count: number;
}
