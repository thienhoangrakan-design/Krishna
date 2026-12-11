import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Box,
  Eye,
  EyeOff,
  Gamepad2,
  Globe,
  GripHorizontal,
  Maximize2,
  MessageSquarePlus,
  MessagesSquare,
  Mic,
  MicOff,
  Minus,
  PictureInPicture2,
  Pin,
  Send,
  Settings,
  ShieldAlert,
  Sparkles,
  Square,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import { VoicePlaybackQueue } from './audioQueue';
import { SettingsDrawer } from './components/SettingsDrawer';
import { SetupWizard } from './components/SetupWizard';
import { VRMStage } from './components/VRMStage';
import {
  AppSettings,
  BridgeConfig,
  ChatMessage,
  ConversationItem,
  DailyMood,
  EmotionTag,
  HealthInfo,
  KnowledgeDoc,
  LanguageItem,
  MemoryFact,
  PersonaItem,
  SafetyBanner,
  ScreenStatus,
  SlangItem,
  VrmModelInfo,
} from './types';

const DEFAULT_SETTINGS: AppSettings = {
  persona: 'cheerful',
  language: 'vi',
  custom_persona_prompt: '',
  custom_fandoms: '',
  flirt_enabled: true,
  idle_chatter_enabled: true,
  user_name: 'Arjuna',
  user_pronoun: 'bạn',
  ai_pronoun: 'tôi',
  llm_model: 'Qwen2.5-7B-Instruct-Q4_K_M.gguf',
  tts_enabled: true,
  tts_mode: 'v3nano',
  vrm_enabled: true,
  active_vrm: '',
  active_voice_ref: '',
  stt_enabled: true,
  web_search_enabled: false,
  screen_watch_enabled: false,
  ocr_enabled: false,
  game_commentary_enabled: false,
  privacy_blocklist: [],
};

const EMOTION_LABELS: Record<EmotionTag, string> = {
  happy: 'Vui vẻ',
  laugh: 'Hóm hỉnh',
  wink: 'Nháy mắt 😉',
  gentle: 'Dịu dàng',
  shy: 'Ngại ngùng',
  surprised: 'Ngạc nhiên',
  worried: 'Lo lắng',
  sad: 'Đồng cảm',
  firm: 'Nghiêm túc',
  neutral: 'Thư thái',
};

export const App: React.FC = () => {
  const [config, setConfig] = useState<BridgeConfig | null>(null);
  const [settings, setSettings] = useState<AppSettings>(DEFAULT_SETTINGS);
  const [personas, setPersonas] = useState<PersonaItem[]>([]);
  const [languages, setLanguages] = useState<LanguageItem[]>([]);
  const [slangItems, setSlangItems] = useState<SlangItem[]>([]);
  const [vrmModels, setVrmModels] = useState<VrmModelInfo[]>([]);
  const [voiceSamples, setVoiceSamples] = useState<string[]>([]);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [facts, setFacts] = useState<MemoryFact[]>([]);
  const [moods, setMoods] = useState<DailyMood[]>([]);
  const [knowledgeDocs, setKnowledgeDocs] = useState<KnowledgeDoc[]>([]);

  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string>('default');
  const [sidebarOpen, setSidebarOpen] = useState<boolean>(true);
  const [screenStatus, setScreenStatus] = useState<ScreenStatus | null>(null);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [emotion, setEmotion] = useState<EmotionTag>('gentle');
  const [safetyBanner, setSafetyBanner] = useState<SafetyBanner | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [mascotMode, setMascotMode] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const audioQueueRef = useRef<VoicePlaybackQueue | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const streamingMsgIdRef = useRef<string | null>(null);
  const activeSessionRef = useRef<string>(activeSessionId);
  const lastAutoCommentRef = useRef<{ label: string; at: number }>({ label: '', at: 0 });
  const isStreamingRef = useRef<boolean>(false);
  const speakingRef = useRef<boolean>(false);
  const recordingRef = useRef<boolean>(false);
  const lastActivityRef = useRef<number>(Date.now());
  const lastIdleNudgeRef = useRef<number>(Date.now());

  activeSessionRef.current = activeSessionId;
  isStreamingRef.current = isStreaming;
  speakingRef.current = speaking;
  recordingRef.current = recording;

  if (!audioQueueRef.current) {
    audioQueueRef.current = new VoicePlaybackQueue(setSpeaking);
  }

  useEffect(() => {
    document.body.classList.toggle('mascot-mode', mascotMode);
    document.documentElement.classList.toggle('mascot-mode', mascotMode);
  }, [mascotMode]);

  const authFetch = useCallback(
    async (pathUrl: string, init?: RequestInit) => {
      if (!config) throw new Error('Chưa sẵn sàng kết nối');
      const headers = new Headers(init?.headers || {});
      headers.set('X-Krishna-Token', config.token);
      return fetch(`${config.apiBase}${pathUrl}`, { ...init, headers });
    },
    [config]
  );

  useEffect(() => {
    const boot = async () => {
      if (window.krishnaBridge) {
        const cfg = await window.krishnaBridge.getConfig();
        setConfig(cfg);
      } else {
        const params = new URLSearchParams(window.location.search);
        setConfig({
          apiBase: 'http://127.0.0.1:8765',
          wsBase: 'ws://127.0.0.1:8765',
          token: params.get('token') || '',
        });
      }
    };
    void boot();
  }, []);

  const loadConversationHistory = useCallback(
    async (sid: string) => {
      if (!config) return;
      try {
        const histRes = await authFetch(
          `/api/chat/history?session_id=${encodeURIComponent(sid)}&limit=50`
        );
        if (histRes.ok) {
          const hist = await histRes.json();
          const loaded: ChatMessage[] = (hist.messages || []).map(
            (m: { role: 'user' | 'assistant'; content: string; emotion?: EmotionTag }, idx: number) => ({
              id: `${sid}-hist-${idx}`,
              role: m.role,
              content: m.content,
              emotion: m.emotion,
            })
          );
          if (loaded.length) {
            setMessages(loaded);
          } else {
            setMessages([
              {
                id: `${sid}-welcome`,
                role: 'assistant',
                emotion: 'happy',
                content:
                  'Chào Arjuna! Krishna đây, hôm nay của bạn thế nào rồi? Ngồi xuống kể tôi nghe chút chuyện hoặc rủ tôi xem bạn chơi game cho vui nhé!',
              },
            ]);
          }
        }
      } catch {}
    },
    [config, authFetch]
  );

  const refreshConversations = useCallback(async () => {
    if (!config) return;
    try {
      const r = await authFetch('/api/conversations');
      if (r.ok) {
        const list: ConversationItem[] = (await r.json()).conversations || [];
        setConversations(list);
        return list;
      }
    } catch {}
    return [];
  }, [config, authFetch]);

  const refreshState = useCallback(async () => {
    if (!config) return;
    try {
      const [hRes, sRes, pRes, lRes, slRes, vRes, vsRes, mRes, kRes, cRes] = await Promise.all([
        authFetch('/api/health'),
        authFetch('/api/settings'),
        authFetch('/api/personas'),
        authFetch('/api/languages'),
        authFetch('/api/slang'),
        authFetch('/api/vrm/list'),
        authFetch('/api/voice/samples'),
        authFetch('/api/memories'),
        authFetch('/api/knowledge'),
        authFetch('/api/conversations'),
      ]);

      if (hRes.ok) setHealth(await hRes.json());
      if (sRes.ok) setSettings(await sRes.json());
      if (pRes.ok) setPersonas(await pRes.json());
      if (lRes.ok) setLanguages(await lRes.json());
      if (slRes.ok) setSlangItems((await slRes.json()).items || []);
      if (vRes.ok) setVrmModels((await vRes.json()).models || []);
      if (vsRes.ok) setVoiceSamples((await vsRes.json()).samples || []);
      if (mRes.ok) {
        const memData = await mRes.json();
        setFacts(memData.facts || []);
        setMoods(memData.moods || []);
      }
      if (kRes.ok) setKnowledgeDocs((await kRes.json()).docs || []);
      if (cRes.ok) {
        const convList: ConversationItem[] = (await cRes.json()).conversations || [];
        setConversations(convList);
        const targetSid =
          convList.some((c) => c.id === activeSessionRef.current)
            ? activeSessionRef.current
            : convList[0]?.id || 'default';
        setActiveSessionId(targetSid);
        await loadConversationHistory(targetSid);
      }
    } catch {}
  }, [config, authFetch, loadConversationHistory]);

  useEffect(() => {
    if (!config) return;
    void refreshState();
    const timer = setInterval(() => {
      void (async () => {
        try {
          const r = await authFetch('/api/health');
          if (r.ok) setHealth(await r.json());
        } catch {}
      })();
    }, 10000);
    return () => clearInterval(timer);
  }, [config, refreshState, authFetch]);

  // Poll Level-1 Screen Awareness + Proactive Game Companion Commentary when enabled
  useEffect(() => {
    if (!config || !settings.screen_watch_enabled) {
      setScreenStatus(null);
      return;
    }

    const pollScreen = async () => {
      try {
        const r = await authFetch('/api/screen/status');
        if (!r.ok) return;
        const st: ScreenStatus = await r.json();
        setScreenStatus(st);

        // Proactive VTuber commentary when playing a game or watching media
        if (
          settings.game_commentary_enabled &&
          st.enabled &&
          !st.is_blocked &&
          (st.is_game || st.category === 'media') &&
          st.display_label &&
          !isStreamingRef.current &&
          wsRef.current?.readyState === WebSocket.OPEN
        ) {
          const now = Date.now();
          const changedGame = st.display_label !== lastAutoCommentRef.current.label;
          const elapsedSec = (now - lastAutoCommentRef.current.at) / 1000;
          // Comment on new game after 20s cooldown, or periodic cheer every 150s (2.5 min)
          if ((changedGame && elapsedSec >= 20) || elapsedSec >= 150) {
            lastAutoCommentRef.current = { label: st.display_label, at: now };
            wsRef.current.send(
              JSON.stringify({
                type: 'screen_comment',
                session_id: activeSessionRef.current,
                manual: false,
              })
            );
          }
        }
      } catch {}
    };

    void pollScreen();
    const iv = setInterval(() => void pollScreen(), 6000);
    return () => clearInterval(iv);
  }, [config, authFetch, settings.screen_watch_enabled, settings.game_commentary_enabled]);

  // Proactive Idle Wink / Tease / Joke ONLY when user has been quiet for ~90s+
  useEffect(() => {
    if (!settings.idle_chatter_enabled || !wsConnected) return;
    const iv = setInterval(() => {
      const now = Date.now();
      const idleSec = (now - lastActivityRef.current) / 1000;
      const sinceLastNudgeSec = (now - lastIdleNudgeRef.current) / 1000;
      if (
        idleSec >= 90 &&
        sinceLastNudgeSec >= 180 &&
        !isStreamingRef.current &&
        !speakingRef.current &&
        !recordingRef.current &&
        !safetyBanner &&
        !drawerOpen &&
        wsRef.current?.readyState === WebSocket.OPEN
      ) {
        lastIdleNudgeRef.current = now;
        lastActivityRef.current = now;
        wsRef.current.send(
          JSON.stringify({
            type: 'idle_nudge',
            session_id: activeSessionRef.current,
          })
        );
      }
    }, 15000);
    return () => clearInterval(iv);
  }, [settings.idle_chatter_enabled, wsConnected, safetyBanner, drawerOpen]);

  useEffect(() => {
    if (!config) return;
    let alive = true;
    let retryTimer: number | null = null;

    const connect = () => {
      if (!alive) return;
      const ws = new WebSocket(`${config.wsBase}/ws/chat?token=${encodeURIComponent(config.token)}`);
      wsRef.current = ws;

      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => {
        setWsConnected(false);
        if (alive) retryTimer = window.setTimeout(connect, 2500);
      };

      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          if (data.type === 'proactive_start') {
            const aiMsgId = `p-${Date.now()}`;
            streamingMsgIdRef.current = aiMsgId;
            setIsStreaming(true);
            setMessages((prev) => [
              ...prev,
              { id: aiMsgId, role: 'assistant', content: '', emotion: 'happy', streaming: true, proactive: true },
            ]);
          } else if (data.type === 'safety') {
            setSafetyBanner(data.banner || null);
          } else if (data.type === 'web_sources') {
            const targetId = streamingMsgIdRef.current;
            if (targetId && Array.isArray(data.sources)) {
              setMessages((prev) =>
                prev.map((m) => (m.id === targetId ? { ...m, webSources: data.sources } : m))
              );
            }
          } else if (data.type === 'emotion') {
            setEmotion((data.emotion as EmotionTag) || 'neutral');
          } else if (data.type === 'text_delta') {
            const targetId = streamingMsgIdRef.current;
            if (!targetId) return;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === targetId ? { ...m, content: m.content + String(data.delta || '') } : m
              )
            );
          } else if (data.type === 'audio_chunk') {
            if (data.audio_b64) {
              audioQueueRef.current?.enqueueBase64Wav(data.audio_b64);
            }
          } else if (data.type === 'done') {
            const targetId = streamingMsgIdRef.current;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === targetId
                  ? {
                      ...m,
                      content: data.full_text || m.content,
                      emotion: (data.emotion as EmotionTag) || m.emotion,
                      streaming: false,
                    }
                  : m
              )
            );
            streamingMsgIdRef.current = null;
            setIsStreaming(false);
            lastActivityRef.current = Date.now();
            void refreshConversations();
            void (async () => {
              try {
                const [mr, slr] = await Promise.all([
                  authFetch('/api/memories'),
                  authFetch('/api/slang'),
                ]);
                if (mr.ok) {
                  const md = await mr.json();
                  setFacts(md.facts || []);
                  setMoods(md.moods || []);
                }
                if (slr.ok) {
                  setSlangItems((await slr.json()).items || []);
                }
              } catch {}
            })();
          } else if (data.type === 'error') {
            const targetId = streamingMsgIdRef.current;
            if (targetId) {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === targetId
                    ? { ...m, content: `(${data.message || 'Lỗi kết nối LLM cục bộ'})`, streaming: false }
                    : m
                )
              );
            } else {
              setMessages((prev) => [
                ...prev,
                { id: `err-${Date.now()}`, role: 'assistant', content: `(${data.message})`, emotion: 'neutral' },
              ]);
            }
            streamingMsgIdRef.current = null;
            setIsStreaming(false);
          }
        } catch {}
      };
    };

    connect();
    return () => {
      alive = false;
      if (retryTimer) clearTimeout(retryTimer);
      wsRef.current?.close();
    };
  }, [config, authFetch, refreshConversations]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, safetyBanner]);

  const sendMessage = useCallback(
    (overrideText?: string) => {
      const text = (overrideText ?? input).trim();
      if (!text || isStreaming) return;
      if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;

      audioQueueRef.current?.stop();
      lastActivityRef.current = Date.now();
      const userMsg: ChatMessage = {
        id: `u-${Date.now()}`,
        role: 'user',
        content: text,
      };
      const aiMsgId = `a-${Date.now() + 1}`;
      streamingMsgIdRef.current = aiMsgId;

      setMessages((prev) => [
        ...prev,
        userMsg,
        { id: aiMsgId, role: 'assistant', content: '', emotion, streaming: true },
      ]);
      if (overrideText === undefined) setInput('');
      setIsStreaming(true);

      wsRef.current.send(JSON.stringify({ type: 'chat', text, session_id: activeSessionRef.current }));
    },
    [input, isStreaming, emotion]
  );

  const triggerScreenComment = useCallback(() => {
    if (isStreaming || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    audioQueueRef.current?.stop();
    wsRef.current.send(
      JSON.stringify({
        type: 'screen_comment',
        session_id: activeSessionRef.current,
        manual: true,
      })
    );
  }, [isStreaming]);

  const handleSelectConversation = async (sid: string) => {
    if (sid === activeSessionId || isStreaming) return;
    setActiveSessionId(sid);
    setSafetyBanner(null);
    await loadConversationHistory(sid);
  };

  const handleNewConversation = async () => {
    if (isStreaming) return;
    const res = await authFetch('/api/conversations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: 'Cuộc trò chuyện mới' }),
    });
    if (res.ok) {
      const created: ConversationItem = await res.json();
      await refreshConversations();
      setActiveSessionId(created.id);
      setSafetyBanner(null);
      await loadConversationHistory(created.id);
    }
  };

  const handleDeleteConversation = async (sid: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (isStreaming) return;
    const res = await authFetch(`/api/conversations/${encodeURIComponent(sid)}`, { method: 'DELETE' });
    if (res.ok) {
      const data = await res.json();
      const list: ConversationItem[] = data.conversations || [];
      setConversations(list);
      if (sid === activeSessionId) {
        const nextId = list[0]?.id || 'default';
        setActiveSessionId(nextId);
        setSafetyBanner(null);
        await loadConversationHistory(nextId);
      }
    }
  };

  const toggleRecording = async () => {
    lastActivityRef.current = Date.now();
    if (recording) {
      recorderRef.current?.stop();
      setRecording(false);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      audioChunksRef.current = [];
      const mr = new MediaRecorder(stream, { mimeType: 'audio/webm' });
      recorderRef.current = mr;

      mr.ondataavailable = (ev) => {
        if (ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };
      mr.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(audioChunksRef.current, { type: 'audio/webm' });
        if (blob.size < 1000) return;

        setTranscribing(true);
        try {
          const fd = new FormData();
          fd.append('audio', blob, 'speech.webm');
          const res = await authFetch('/api/stt', { method: 'POST', body: fd });
          if (res.ok) {
            const data = await res.json();
            if (data.text && data.text.trim()) {
              sendMessage(data.text.trim());
            }
          }
        } finally {
          setTranscribing(false);
        }
      };

      mr.start();
      setRecording(true);
    } catch {
      alert('Không thể mở micro. Hãy kiểm tra quyền micro của Windows nhé.');
    }
  };

  const handleSaveSettings = async (patch: Partial<AppSettings>) => {
    const res = await authFetch('/api/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    });
    if (res.ok) {
      setSettings(await res.json());
    }
  };

  const handleUploadVrm = async () => {
    if (!window.krishnaBridge) return;
    const picked = await window.krishnaBridge.pickVrmFile();
    if (!picked) return;
    const fd = new FormData();
    fd.append('file', new Blob([new Uint8Array(picked.bytes)], { type: 'model/gltf-binary' }), picked.name);
    const res = await authFetch('/api/vrm/upload', { method: 'POST', body: fd });
    if (res.ok) {
      const created = await res.json();
      await refreshState();
      setSettings((s) => ({ ...s, active_vrm: created.name }));
    }
  };

  const handleUploadKnowledge = async () => {
    if (!window.krishnaBridge) return;
    const picked = await window.krishnaBridge.pickKnowledgeFile();
    if (!picked) return;
    const fd = new FormData();
    fd.append('file', new Blob([new Uint8Array(picked.bytes)], { type: 'text/plain' }), picked.name);
    const res = await authFetch('/api/knowledge/upload', { method: 'POST', body: fd });
    if (res.ok) {
      const kr = await authFetch('/api/knowledge');
      if (kr.ok) setKnowledgeDocs((await kr.json()).docs || []);
    }
  };

  const handleDeleteKnowledge = async (id: number) => {
    await authFetch(`/api/knowledge/${id}`, { method: 'DELETE' });
    setKnowledgeDocs((prev) => prev.filter((d) => d.id !== id));
  };

  const handleAddFact = async (category: string, content: string) => {
    await authFetch('/api/memories', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ category, content }),
    });
    const mr = await authFetch('/api/memories');
    if (mr.ok) {
      const md = await mr.json();
      setFacts(md.facts || []);
    }
  };

  const handleDeleteFact = async (id: number) => {
    await authFetch(`/api/memories/${id}`, { method: 'DELETE' });
    setFacts((prev) => prev.filter((f) => f.id !== id));
  };

  const handleAddSlang = async (term: string, meaning: string, example = '') => {
    await authFetch('/api/slang', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ term, meaning, example }),
    });
    const slr = await authFetch('/api/slang');
    if (slr.ok) setSlangItems((await slr.json()).items || []);
  };

  const handleDeleteSlang = async (id: number) => {
    await authFetch(`/api/slang/${id}`, { method: 'DELETE' });
    setSlangItems((prev) => prev.filter((s) => s.id !== id));
  };

  const handleCalmReset = async () => {
    await authFetch('/api/chat/reset_escalation', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: activeSessionId }),
    });
    setSafetyBanner(null);
    setEmotion('gentle');
  };

  const toggleMascotMode = async () => {
    const next = !mascotMode;
    if (next && !settings.vrm_enabled) {
      await handleSaveSettings({ vrm_enabled: true });
    }
    if (window.krishnaBridge) {
      const active = await window.krishnaBridge.setMascotMode(next);
      setMascotMode(active);
      setPinned(active);
    } else {
      setMascotMode(next);
    }
  };

  const vrmUrl = useMemo(() => {
    if (!config || !settings.vrm_enabled || !settings.active_vrm) return null;
    return `${config.apiBase}/api/vrm/file/${encodeURIComponent(settings.active_vrm)}?token=${encodeURIComponent(
      config.token
    )}`;
  }, [config, settings.vrm_enabled, settings.active_vrm]);

  const activePersonaName =
    personas.find((p) => p.id === settings.persona)?.name || 'Vui vẻ & Hóm hỉnh';
  const activeLanguageLabel =
    languages.find((l) => l.code === settings.language)?.label || '';

  const latestAssistantMsg = useMemo(() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === 'assistant') return messages[i];
    }
    return null;
  }, [messages]);

  // --- CORNER MASCOT & GAMING COMPANION OVERLAY MODE ---
  if (mascotMode) {
    return (
      <div className="mascot-shell">
        <div className="mascot-topbar">
          <div className="mascot-drag-pill" title="Giữ để kéo di chuyển Krishna">
            <GripHorizontal size={15} />
            <span>Krishna</span>
          </div>
          <div className="mascot-mini-actions">
            <button
              className={`mini-icon-btn ${settings.game_commentary_enabled ? 'active' : ''}`}
              onClick={() =>
                void handleSaveSettings({ game_commentary_enabled: !settings.game_commentary_enabled })
              }
              title={
                settings.game_commentary_enabled
                  ? 'Tắt chế độ xem chơi game chủ động'
                  : 'Bật chế độ xem bạn chơi game & bình luận'
              }
            >
              <Gamepad2 size={14} />
            </button>
            {settings.screen_watch_enabled && (
              <button
                className="mini-icon-btn"
                onClick={triggerScreenComment}
                disabled={isStreaming}
                title="Kêu Krishna bình luận ngay về game/màn hình hiện tại"
              >
                <Sparkles size={14} />
              </button>
            )}
            <button
              className="mini-icon-btn"
              onClick={() => void toggleMascotMode()}
              title="Mở rộng giao diện đầy đủ"
            >
              <Maximize2 size={14} />
            </button>
            <button
              className="mini-icon-btn"
              onClick={() => void window.krishnaBridge?.windowControl('close')}
              title="Đóng Krishna"
            >
              <X size={14} />
            </button>
          </div>
        </div>

        <div className="mascot-vrm-host">
          <VRMStage
            vrmUrl={vrmUrl}
            emotion={emotion}
            getMouthLevel={() => audioQueueRef.current?.getMouthLevel() ?? 0}
            speaking={speaking}
            mascotMode={true}
          />
        </div>

        {settings.screen_watch_enabled && screenStatus?.display_label && (
          <div className={`mascot-screen-tag ${screenStatus.is_game ? 'game' : ''}`}>
            {screenStatus.is_game ? '🎮 ' : '👁️ '}
            {screenStatus.display_label}
          </div>
        )}

        {safetyBanner && (
          <div className={`mascot-safety level-${safetyBanner.level}`}>
            <strong>{safetyBanner.title}</strong>
            <p>{safetyBanner.message}</p>
          </div>
        )}

        {latestAssistantMsg && (
          <div className="mascot-bubble">
            {latestAssistantMsg.content || (latestAssistantMsg.streaming ? '...' : '')}
          </div>
        )}

        <div className="mascot-dock">
          <button
            className={`mic-btn small ${recording ? 'recording' : ''}`}
            onClick={() => void toggleRecording()}
            disabled={isStreaming || transcribing}
            title={recording ? 'Dừng nói để gửi' : 'Nói chuyện với Krishna'}
          >
            {recording ? <MicOff size={16} /> : <Mic size={16} />}
          </button>
          <input
            type="text"
            value={input}
            onChange={(e) => {
              lastActivityRef.current = Date.now();
              setInput(e.target.value);
            }}
            placeholder={recording ? 'Đang nghe...' : transcribing ? 'Đang xử lý...' : 'Nói chuyện với Krishna...'}
            disabled={isStreaming || recording || transcribing}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                sendMessage();
              }
            }}
          />
          <button
            className="send-btn small"
            onClick={() => sendMessage()}
            disabled={!input.trim() || isStreaming}
          >
            <Send size={15} />
          </button>
        </div>
      </div>
    );
  }

  // --- FULL COMPANION STUDIO MODE ---
  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand drag-region">
          <div className={`status-dot ${wsConnected && health?.ollama_online ? 'online' : 'warn'}`} />
          <div>
            <h1>Krishna</h1>
            <span>
              {activePersonaName} • {settings.user_name} ({settings.user_pronoun} – {settings.ai_pronoun})
              {settings.language && settings.language !== 'vi' && activeLanguageLabel
                ? ` • ${activeLanguageLabel}`
                : ''}
            </span>
          </div>
        </div>

        <div className="topbar-actions">
          <span className={`emotion-pill emotion-${emotion}`}>
            <Sparkles size={13} /> {EMOTION_LABELS[emotion]}
          </span>
          <button
            className={`icon-btn ${sidebarOpen ? 'active' : ''}`}
            onClick={() => setSidebarOpen((v) => !v)}
            title="Danh sách nhiều khung trò chuyện"
          >
            <MessagesSquare size={16} />
          </button>
          <button
            className={`icon-btn ${settings.web_search_enabled ? 'active-cool' : ''}`}
            onClick={() =>
              void handleSaveSettings({ web_search_enabled: !settings.web_search_enabled })
            }
            title={
              settings.web_search_enabled
                ? 'Tra cứu Web an toàn ĐANG BẬT (nhấn để tắt)'
                : 'Bật Tra cứu Web an toàn khi có Wi-Fi'
            }
          >
            <Globe size={16} />
          </button>
          <button
            className={`icon-btn ${settings.screen_watch_enabled ? 'active-green' : ''}`}
            onClick={() =>
              void handleSaveSettings({ screen_watch_enabled: !settings.screen_watch_enabled })
            }
            title={
              settings.screen_watch_enabled
                ? 'Đọc tiêu đề màn hình ĐANG BẬT (nhấn để tắt)'
                : 'Bật Đọc tiêu đề cửa sổ/game đang mở (Cấp 1 — 0 MB VRAM)'
            }
          >
            {settings.screen_watch_enabled ? <Eye size={16} /> : <EyeOff size={16} />}
          </button>
          <button
            className={`icon-btn ${settings.game_commentary_enabled ? 'active' : ''}`}
            onClick={() =>
              void handleSaveSettings({
                game_commentary_enabled: !settings.game_commentary_enabled,
              })
            }
            title={
              settings.game_commentary_enabled
                ? 'Chế độ Xem chơi game & Bình luận ĐANG BẬT'
                : 'Bật chế độ Krishna xem bạn chơi game và bình luận chủ động'
            }
          >
            <Gamepad2 size={16} />
          </button>
          <button
            className="icon-btn"
            onClick={() => void toggleMascotMode()}
            title="Chế độ Góc màn hình (chỉ hiện model 3D trong suốt để xem chơi game & trò chuyện)"
          >
            <PictureInPicture2 size={16} />
          </button>
          <button
            className={`icon-btn ${settings.vrm_enabled ? 'active' : ''}`}
            onClick={() => void handleSaveSettings({ vrm_enabled: !settings.vrm_enabled })}
            title={settings.vrm_enabled ? 'Tắt model 3D' : 'Bật model 3D'}
          >
            <Box size={16} />
          </button>
          <button
            className={`icon-btn ${settings.tts_enabled ? 'active' : ''}`}
            onClick={() => {
              audioQueueRef.current?.stop();
              void handleSaveSettings({ tts_enabled: !settings.tts_enabled });
            }}
            title={settings.tts_enabled ? 'Tắt giọng nói' : 'Bật giọng nói'}
          >
            {settings.tts_enabled ? <Volume2 size={16} /> : <VolumeX size={16} />}
          </button>
          <button
            className={`icon-btn ${pinned ? 'active' : ''}`}
            onClick={async () => {
              if (window.krishnaBridge) {
                setPinned(await window.krishnaBridge.toggleAlwaysOnTop());
              }
            }}
            title="Ghim cửa sổ nổi"
          >
            <Pin size={16} />
          </button>
          <button className="icon-btn" onClick={() => setDrawerOpen(true)} title="Cài đặt, Ký ức & Tri thức">
            <Settings size={16} />
          </button>

          <div className="win-sep" />
          <button
            className="icon-btn subtle"
            onClick={() => void window.krishnaBridge?.windowControl('minimize')}
            title="Thu nhỏ"
          >
            <Minus size={14} />
          </button>
          <button
            className="icon-btn subtle"
            onClick={() => void window.krishnaBridge?.windowControl('maximize')}
            title="Phóng to / Khôi phục"
          >
            <Square size={12} />
          </button>
          <button
            className="icon-btn danger subtle"
            onClick={() => void window.krishnaBridge?.windowControl('close')}
            title="Đóng"
          >
            <X size={14} />
          </button>
        </div>
      </header>

      <main
        className={`workspace ${settings.vrm_enabled ? 'with-stage' : 'chat-only'} ${
          sidebarOpen ? 'with-sidebar' : ''
        }`}
      >
        {sidebarOpen && (
          <aside className="conv-sidebar">
            <div className="conv-header">
              <span>Khung trò chuyện</span>
              <button className="icon-btn small-btn" onClick={() => void handleNewConversation()} title="Tạo khung chat mới">
                <MessageSquarePlus size={15} />
              </button>
            </div>
            <div className="conv-list">
              {conversations.map((c) => (
                <div
                  key={c.id}
                  className={`conv-item ${c.id === activeSessionId ? 'active' : ''}`}
                  onClick={() => void handleSelectConversation(c.id)}
                >
                  <div className="conv-title-wrap">
                    <span className="conv-title">{c.title}</span>
                    <small>{c.message_count} tin</small>
                  </div>
                  <button
                    className="conv-del"
                    onClick={(e) => void handleDeleteConversation(c.id, e)}
                    title="Xóa khung trò chuyện này"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
            </div>
          </aside>
        )}

        {settings.vrm_enabled ? (
          <section className="stage-pane">
            <VRMStage
              vrmUrl={vrmUrl}
              emotion={emotion}
              getMouthLevel={() => audioQueueRef.current?.getMouthLevel() ?? 0}
              speaking={speaking}
            />
            <div className="stage-footer">
              <span>Kéo chuột xoay • Cuộn thu phóng</span>
              <span>{settings.active_vrm || 'Chưa có VRM'}</span>
            </div>
          </section>
        ) : (
          <section className="orb-pane">
            <div className={`krishna-orb emotion-${emotion} ${speaking ? 'speaking' : ''}`}>
              <div className="orb-core" />
            </div>
            <p className="orb-caption">
              {speaking ? 'Krishna đang nói...' : 'Chế độ nhẹ (3D đang tắt)'}
            </p>
          </section>
        )}

        <section className="chat-pane">
          {settings.screen_watch_enabled && screenStatus && (
            <div className={`screen-bar ${screenStatus.is_game ? 'is-game' : ''}`}>
              <span>
                {screenStatus.is_game ? '🎮 ' : screenStatus.is_blocked ? '🛡️ ' : '👁️ '}
                {screenStatus.display_label}
              </span>
              {!screenStatus.is_blocked && (
                <button className="mini-pill-btn" onClick={triggerScreenComment} disabled={isStreaming}>
                  ✨ Bình luận ngay
                </button>
              )}
            </div>
          )}

          {!health?.ollama_online && (
            <div className="system-notice">
              Bộ não LLM cục bộ đang khởi động hoặc chưa tìm thấy model ({settings.llm_model}) tại D:\Krishna\models\gguf.
            </div>
          )}

          {safetyBanner && (
            <div className={`safety-card level-${safetyBanner.level}`}>
              <div className="safety-head">
                <ShieldAlert size={18} />
                <strong>{safetyBanner.title}</strong>
              </div>
              <p>{safetyBanner.message}</p>
              {safetyBanner.tips?.length > 0 && (
                <ul>
                  {safetyBanner.tips.map((t, i) => (
                    <li key={i}>{t}</li>
                  ))}
                </ul>
              )}
              {safetyBanner.show_calm_button && (
                <button className="calm-btn" onClick={() => void handleCalmReset()}>
                  Mình đã nghỉ một chút và bình tĩnh hơn rồi
                </button>
              )}
            </div>
          )}

          <div className="chat-scroll">
            {messages.map((m) => (
              <div key={m.id} className={`msg-row ${m.role}`}>
                <div className="msg-bubble">
                  <div className="msg-meta">
                    {m.role === 'user' ? settings.user_name : m.proactive ? 'Krishna • Chủ động' : 'Krishna'}
                  </div>
                  {m.webSources && m.webSources.length > 0 && (
                    <div className="web-source-tag" title={m.webSources.join('\n')}>
                      🌐 Đã tra cứu nhanh: {m.webSources[0]}
                    </div>
                  )}
                  <div className="msg-text">{m.content || (m.streaming ? '...' : '')}</div>
                </div>
              </div>
            ))}
            <div ref={chatEndRef} />
          </div>

          <div className="composer">
            <button
              className={`mic-btn ${recording ? 'recording' : ''}`}
              onClick={() => void toggleRecording()}
              disabled={isStreaming || transcribing}
              title={recording ? 'Nhấn để dừng nói và gửi' : 'Nhấn để nói chuyện tiếng Việt'}
            >
              {recording ? <MicOff size={18} /> : <Mic size={18} />}
            </button>
            <input
              type="text"
              value={input}
              onChange={(e) => {
                lastActivityRef.current = Date.now();
                setInput(e.target.value);
              }}
              placeholder={
                recording
                  ? 'Đang nghe bạn nói... (nhấn nút micro lần nữa để gửi)'
                  : transcribing
                  ? 'Đang nghe hiểu tiếng Việt offline...'
                  : `Nhắn gì đó cho Krishna đi ${settings.user_name}...`
              }
              disabled={isStreaming || recording || transcribing}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  sendMessage();
                }
              }}
            />
            <button
              className="send-btn"
              onClick={() => sendMessage()}
              disabled={!input.trim() || isStreaming}
              title="Gửi"
            >
              <Send size={17} />
            </button>
          </div>
        </section>
      </main>

      <SettingsDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        settings={settings}
        personas={personas}
        languages={languages}
        slangItems={slangItems}
        vrmModels={vrmModels}
        voiceSamples={voiceSamples}
        health={health}
        facts={facts}
        moods={moods}
        knowledgeDocs={knowledgeDocs}
        authFetch={authFetch}
        onSaveSettings={handleSaveSettings}
        onUploadVrm={handleUploadVrm}
        onUploadKnowledge={handleUploadKnowledge}
        onDeleteKnowledge={handleDeleteKnowledge}
        onAddFact={handleAddFact}
        onDeleteFact={handleDeleteFact}
        onAddSlang={handleAddSlang}
        onDeleteSlang={handleDeleteSlang}
        onModelDownloaded={refreshState}
      />

      <SetupWizard
        visible={Boolean(health && !health.ollama_online && health.ollama_models.length === 0)}
        settings={settings}
        authFetch={authFetch}
        onSaveSettings={handleSaveSettings}
        onComplete={refreshState}
      />
    </div>
  );
};
