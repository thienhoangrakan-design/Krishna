import React, { useEffect, useState } from 'react';
import { X, Upload, Trash2, Plus, Sparkles, Brain, Volume2, Box, BookOpen, Download, CheckCircle2, Globe2 } from 'lucide-react';
import {
  AppSettings,
  DailyMood,
  HealthInfo,
  KnowledgeDoc,
  LanguageItem,
  MemoryFact,
  PersonaItem,
  SlangItem,
  VrmModelInfo,
} from '../types';

interface ModelCatalogItem {
  key: string;
  title: string;
  desc: string;
  filename: string;
}

interface SetupStatus {
  has_model: boolean;
  installed_models: string[];
  catalog: ModelCatalogItem[];
  downloading: boolean;
  model_key: string;
  filename: string;
  progress_pct: number;
  downloaded_mb: number;
  total_mb: number;
  speed_mbs: number;
  status_text: string;
  error: string | null;
  completed: boolean;
}

interface SettingsDrawerProps {
  open: boolean;
  onClose: () => void;
  settings: AppSettings;
  personas: PersonaItem[];
  languages: LanguageItem[];
  slangItems: SlangItem[];
  vrmModels: VrmModelInfo[];
  voiceSamples: string[];
  health: HealthInfo | null;
  facts: MemoryFact[];
  moods: DailyMood[];
  knowledgeDocs: KnowledgeDoc[];
  authFetch: (pathUrl: string, init?: RequestInit) => Promise<Response>;
  onSaveSettings: (patch: Partial<AppSettings>) => Promise<void>;
  onUploadVrm: () => Promise<void>;
  onUploadKnowledge: () => Promise<void>;
  onDeleteKnowledge: (id: number) => Promise<void>;
  onAddFact: (category: string, content: string) => Promise<void>;
  onDeleteFact: (id: number) => Promise<void>;
  onAddSlang: (term: string, meaning: string, example?: string) => Promise<void>;
  onDeleteSlang: (id: number) => Promise<void>;
  onModelDownloaded: () => Promise<void>;
}

export const SettingsDrawer: React.FC<SettingsDrawerProps> = ({
  open,
  onClose,
  settings,
  personas,
  languages,
  slangItems,
  vrmModels,
  voiceSamples,
  health,
  facts,
  moods,
  knowledgeDocs,
  authFetch,
  onSaveSettings,
  onUploadVrm,
  onUploadKnowledge,
  onDeleteKnowledge,
  onAddFact,
  onDeleteFact,
  onAddSlang,
  onDeleteSlang,
  onModelDownloaded,
}) => {
  const [tab, setTab] = useState<'persona' | 'avatar' | 'voice' | 'memory' | 'knowledge'>('persona');
  const [userName, setUserName] = useState(settings.user_name);
  const [userPronoun, setUserPronoun] = useState(settings.user_pronoun);
  const [aiPronoun, setAiPronoun] = useState(settings.ai_pronoun);
  const [customPersona, setCustomPersona] = useState(settings.custom_persona_prompt || '');
  const [customFandoms, setCustomFandoms] = useState(settings.custom_fandoms || '');
  const [blocklistText, setBlocklistText] = useState((settings.privacy_blocklist || []).join(', '));
  const [newFact, setNewFact] = useState('');
  const [newCategory, setNewCategory] = useState('hobby');
  const [newSlangTerm, setNewSlangTerm] = useState('');
  const [newSlangMeaning, setNewSlangMeaning] = useState('');
  const [uploading, setUploading] = useState(false);
  const [setupStatus, setSetupStatus] = useState<SetupStatus | null>(null);
  const [wasDownloading, setWasDownloading] = useState(false);

  useEffect(() => {
    setUserName(settings.user_name);
    setUserPronoun(settings.user_pronoun);
    setAiPronoun(settings.ai_pronoun);
    setCustomPersona(settings.custom_persona_prompt || '');
    setCustomFandoms(settings.custom_fandoms || '');
    setBlocklistText((settings.privacy_blocklist || []).join(', '));
  }, [
    settings.user_name,
    settings.user_pronoun,
    settings.ai_pronoun,
    settings.custom_persona_prompt,
    settings.custom_fandoms,
    settings.privacy_blocklist,
    open,
  ]);

  useEffect(() => {
    if (!open || tab !== 'voice') return;
    let alive = true;
    const poll = async () => {
      try {
        const r = await authFetch('/api/setup/status');
        if (!r.ok || !alive) return;
        const data: SetupStatus = await r.json();
        setSetupStatus(data);
        if (data.downloading) {
          setWasDownloading(true);
        } else if (wasDownloading && data.completed) {
          setWasDownloading(false);
          await onModelDownloaded();
        }
      } catch {}
    };
    void poll();
    const iv = setInterval(() => void poll(), 1800);
    return () => {
      alive = false;
      clearInterval(iv);
    };
  }, [open, tab, authFetch, wasDownloading, onModelDownloaded]);

  if (!open) return null;

  const handleDownloadModel = async (modelKey: string) => {
    try {
      const r = await authFetch('/api/setup/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model_key: modelKey }),
      });
      if (r.ok) {
        setWasDownloading(true);
        setSetupStatus(await r.json());
      }
    } catch {}
  };

  const handleCreateSlang = async () => {
    if (!newSlangTerm.trim() || !newSlangMeaning.trim()) return;
    await onAddSlang(newSlangTerm.trim(), newSlangMeaning.trim());
    setNewSlangTerm('');
    setNewSlangMeaning('');
  };

  const handleApplyIdentity = async () => {
    await onSaveSettings({
      user_name: userName.trim() || 'Arjuna',
      user_pronoun: userPronoun.trim() || 'bạn',
      ai_pronoun: aiPronoun.trim() || 'tôi',
      custom_persona_prompt: customPersona.trim(),
      custom_fandoms: customFandoms.trim(),
    });
  };

  const handleSaveBlocklist = async () => {
    const items = blocklistText
      .split(',')
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    await onSaveSettings({ privacy_blocklist: items });
  };

  const handleVrmImport = async () => {
    setUploading(true);
    try {
      await onUploadVrm();
    } finally {
      setUploading(false);
    }
  };

  const handleKnowledgeImport = async () => {
    setUploading(true);
    try {
      await onUploadKnowledge();
    } finally {
      setUploading(false);
    }
  };

  const handleCreateFact = async () => {
    if (!newFact.trim()) return;
    await onAddFact(newCategory, newFact.trim());
    setNewFact('');
  };

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside className="drawer-panel" onClick={(e) => e.stopPropagation()}>
        <div className="drawer-header">
          <div>
            <h2>Cài đặt Krishna</h2>
            <p>Offline-first • Bảo vệ riêng tư tại D:\Krishna</p>
          </div>
          <button className="icon-btn" onClick={onClose} title="Đóng">
            <X size={18} />
          </button>
        </div>

        <div className="drawer-tabs five-tabs">
          <button className={tab === 'persona' ? 'active' : ''} onClick={() => setTab('persona')}>
            <Sparkles size={14} /> Tính cách
          </button>
          <button className={tab === 'avatar' ? 'active' : ''} onClick={() => setTab('avatar')}>
            <Box size={14} /> 3D
          </button>
          <button className={tab === 'voice' ? 'active' : ''} onClick={() => setTab('voice')}>
            <Volume2 size={14} /> AI & Quyền
          </button>
          <button className={tab === 'memory' ? 'active' : ''} onClick={() => setTab('memory')}>
            <Brain size={14} /> Ký ức
          </button>
          <button className={tab === 'knowledge' ? 'active' : ''} onClick={() => setTab('knowledge')}>
            <BookOpen size={14} /> Tri thức
          </button>
        </div>

        <div className="drawer-body">
          {tab === 'persona' && (
            <div className="settings-section">
              <label className="field-label">Chọn tính cách của Krishna</label>
              <div className="persona-grid">
                {personas.map((p) => (
                  <button
                    key={p.id}
                    className={`persona-card ${settings.persona === p.id ? 'selected' : ''}`}
                    onClick={() => void onSaveSettings({ persona: p.id })}
                  >
                    <strong>{p.name}</strong>
                    <span>{p.short_desc}</span>
                  </button>
                ))}
              </div>

              <div className="input-group">
                <span>
                  <Globe2 size={12} style={{ verticalAlign: '-2px', marginRight: 4 }} />
                  Ngôn ngữ trò chuyện của Krishna
                </span>
                <select
                  value={settings.language || 'vi'}
                  onChange={(e) => void onSaveSettings({ language: e.target.value })}
                >
                  {(languages.length
                    ? languages
                    : [
                        { code: 'vi', label: 'Tiếng Việt (Mặc định)' },
                        { code: 'en-GB', label: 'British English' },
                        { code: 'fr', label: 'Français (Tiếng Pháp)' },
                        { code: 'ja', label: '日本語 (Tiếng Nhật)' },
                        { code: 'ko', label: '한국어 (Tiếng Hàn)' },
                        { code: 'zh', label: '中文 (Tiếng Trung)' },
                        { code: 'es', label: 'Español (Tiếng Tây Ban Nha)' },
                        { code: 'it', label: 'Italiano (Tiếng Ý)' },
                      ]
                  ).map((lang) => (
                    <option key={lang.code} value={lang.code}>
                      {lang.label}
                    </option>
                  ))}
                </select>
                <small className="hint-text">
                  Tiếng Việt dùng giọng Bắc nữ VieNeu-TTS; các ngôn ngữ khác dùng giọng Windows TTS cục bộ theo ngôn ngữ tương ứng (nếu Windows đã cài gói giọng).
                </small>
              </div>

              <div className="toggle-row">
                <div>
                  <strong>Tương tác thả thính / tán tỉnh duyên dáng 😉</strong>
                  <p>Cho phép Krishna thỉnh thoảng buông câu trêu đùa hoặc tán tỉnh tinh tế (không nháy mắt lúc đang nói).</p>
                </div>
                <input
                  type="checkbox"
                  checked={settings.flirt_enabled}
                  onChange={(e) => void onSaveSettings({ flirt_enabled: e.target.checked })}
                />
              </div>

              <div className="toggle-row">
                <div>
                  <strong>Chủ động nháy mắt / đùa khi bạn im lặng một lúc</strong>
                  <p>Sau ~90 giây bạn chưa nhắn hoặc nói gì, Krishna sẽ tự nháy mắt nhẹ và chủ động gợi chuyện / đùa một câu ngắn.</p>
                </div>
                <input
                  type="checkbox"
                  checked={settings.idle_chatter_enabled ?? true}
                  onChange={(e) => void onSaveSettings({ idle_chatter_enabled: e.target.checked })}
                />
              </div>

              {settings.persona === 'custom' && (
                <div className="input-group">
                  <span>Mô tả tính cách tùy chỉnh của riêng bạn</span>
                  <textarea
                    rows={3}
                    value={customPersona}
                    onChange={(e) => setCustomPersona(e.target.value)}
                    placeholder="VD: Hơi lầy lội, hay cà khịa bóng đá, nói năng phóng khoáng như bạn thân đại học..."
                  />
                </div>
              )}

              <div className="input-group">
                <span>Sở thích & Fandom mặc định của Krishna (MU, Ferrari, Lakers, T1, One Piece...)</span>
                <textarea
                  rows={4}
                  value={customFandoms}
                  onChange={(e) => setCustomFandoms(e.target.value)}
                />
              </div>

              <div className="divider" />

              <label className="field-label">Tên gọi & Xưng hô (Mặc định: Bạn – Tôi)</label>
              <div className="form-row">
                <div className="input-group">
                  <span>Tên bạn</span>
                  <input value={userName} onChange={(e) => setUserName(e.target.value)} placeholder="Arjuna" />
                </div>
                <div className="input-group">
                  <span>Krishna gọi bạn là</span>
                  <input value={userPronoun} onChange={(e) => setUserPronoun(e.target.value)} placeholder="bạn" />
                </div>
                <div className="input-group">
                  <span>Krishna tự xưng là</span>
                  <input value={aiPronoun} onChange={(e) => setAiPronoun(e.target.value)} placeholder="tôi" />
                </div>
              </div>
              <div className="preset-chips">
                <button onClick={() => { setUserPronoun('bạn'); setAiPronoun('tôi'); }}>Bạn – Tôi</button>
                <button onClick={() => { setUserPronoun('cậu'); setAiPronoun('tớ'); }}>Cậu – Tớ</button>
                <button onClick={() => { setUserPronoun('anh'); setAiPronoun('em'); }}>Anh – Em</button>
              </div>
              <button className="primary-btn" onClick={() => void handleApplyIdentity()}>
                Lưu tính cách, fandom & xưng hô
              </button>
            </div>
          )}

          {tab === 'avatar' && (
            <div className="settings-section">
              <div className="toggle-row">
                <div>
                  <strong>Hiển thị nhân vật 3D VRM</strong>
                  <p>Tắt đi để dùng giao diện sóng âm siêu nhẹ (tiết kiệm VRAM)</p>
                </div>
                <input
                  type="checkbox"
                  checked={settings.vrm_enabled}
                  onChange={(e) => void onSaveSettings({ vrm_enabled: e.target.checked })}
                />
              </div>

              <div className="divider" />

              <div className="row-between">
                <label className="field-label">Danh sách model 3D ({vrmModels.length})</label>
                <button className="secondary-btn" onClick={() => void handleVrmImport()} disabled={uploading}>
                  <Upload size={14} /> {uploading ? 'Đang nạp...' : 'Nhập .vrm / .glb'}
                </button>
              </div>
              <small className="hint-text">
                Hỗ trợ chuẩn .vrm (full nhép môi + chớp mắt + nháy mắt wink) và .glb. Nháy đúp vào nhân vật 3D để tương tác!
              </small>

              <div className="vrm-list">
                {vrmModels.map((m) => (
                  <button
                    key={m.name}
                    className={`vrm-item ${settings.active_vrm === m.name ? 'selected' : ''}`}
                    onClick={() => void onSaveSettings({ active_vrm: m.name })}
                  >
                    <span>{m.name}</span>
                    <small>{m.size_mb} MB</small>
                  </button>
                ))}
              </div>
            </div>
          )}

          {tab === 'voice' && (
            <div className="settings-section">
              <label className="field-label">Quyền mở rộng (Mặc định TẮT để bảo vệ riêng tư)</label>

              <div className="toggle-row">
                <div>
                  <strong>Tra cứu Web an toàn khi có Wi-Fi</strong>
                  <p>Chỉ gửi từ khóa kiến thức ngắn (Wikipedia/DuckDuckGo), không gửi ký ức hay lịch sử chat.</p>
                </div>
                <input
                  type="checkbox"
                  checked={settings.web_search_enabled}
                  onChange={(e) => void onSaveSettings({ web_search_enabled: e.target.checked })}
                />
              </div>

              <div className="toggle-row">
                <div>
                  <strong>Đọc tiêu đề cửa sổ đang mở (Cấp 1 — 0 MB VRAM)</strong>
                  <p>Chỉ đọc tên ứng dụng/game đang mở (không chụp ảnh), tự ẩn trên ngân hàng/mật khẩu/ẩn danh.</p>
                </div>
                <input
                  type="checkbox"
                  checked={settings.screen_watch_enabled}
                  onChange={(e) => void onSaveSettings({ screen_watch_enabled: e.target.checked })}
                />
              </div>

              <div className="toggle-row">
                <div>
                  <strong>Đọc chữ trong game bằng OCR cục bộ (Cấp 1.5 — 0 MB VRAM)</strong>
                  <p>Đọc tên đội, cầu thủ, tỉ số ngay trên màn hình game (FM27, Valorant, LoL...) hoàn toàn trong RAM bằng Windows OCR. Tự ẩn trên cửa sổ riêng tư.</p>
                </div>
                <input
                  type="checkbox"
                  checked={settings.ocr_enabled}
                  onChange={(e) => void onSaveSettings({ ocr_enabled: e.target.checked })}
                />
              </div>

              <div className="toggle-row">
                <div>
                  <strong>Chế độ Xem chơi game & Bình luận chủ động</strong>
                  <p>Krishna chủ động cổ vũ/bình luận khi bạn mở game indie hoặc xem giải trí (cực hợp chế độ Góc màn hình).</p>
                </div>
                <input
                  type="checkbox"
                  checked={settings.game_commentary_enabled}
                  onChange={(e) => void onSaveSettings({ game_commentary_enabled: e.target.checked })}
                />
              </div>

              <div className="input-group">
                <span>Danh sách từ khóa bảo vệ riêng tư (tự dừng đọc màn hình)</span>
                <textarea
                  rows={3}
                  value={blocklistText}
                  onChange={(e) => setBlocklistText(e.target.value)}
                />
                <button className="secondary-btn" onClick={() => void handleSaveBlocklist()}>
                  Lưu danh sách bảo vệ
                </button>
              </div>

              <div className="divider" />

              <div className="toggle-row">
                <div>
                  <strong>Đọc câu trả lời bằng giọng nói (TTS Offline)</strong>
                  <p>Engine: {health?.tts?.engine || 'sẵn sàng'}</p>
                </div>
                <input
                  type="checkbox"
                  checked={settings.tts_enabled}
                  onChange={(e) => void onSaveSettings({ tts_enabled: e.target.checked })}
                />
              </div>

              <div className="input-group">
                <span>Chế độ tốc độ giọng nói VieNeu-TTS</span>
                <select
                  value={settings.tts_mode || 'v3nano'}
                  onChange={(e) =>
                    void onSaveSettings({ tts_mode: e.target.value as 'v3nano' | 'v3turbo' })
                  }
                >
                  <option value="v3nano">Nhanh (v3 Nano 24kHz — Khuyên dùng, ~3-5s)</option>
                  <option value="v3turbo">Studio (v3 Turbo 48kHz — Đẹp hơn nhưng chậm ~15s)</option>
                </select>
              </div>

              <div className="input-group">
                <span>File giọng mẫu Bắc nữ (Voice Cloning)</span>
                <select
                  value={settings.active_voice_ref}
                  onChange={(e) => void onSaveSettings({ active_voice_ref: e.target.value })}
                >
                  {voiceSamples.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
              </div>

              <div className="input-group">
                <span>Model LLM Offline (tại D:\Krishna\models\gguf)</span>
                <select
                  value={settings.llm_model}
                  onChange={(e) => void onSaveSettings({ llm_model: e.target.value })}
                >
                  {(health?.ollama_models?.length
                    ? health.ollama_models
                    : [settings.llm_model]
                  )
                    .filter((v, i, a) => a.indexOf(v) === i)
                    .map((m) => (
                      <option key={m} value={m}>{m}</option>
                    ))}
                </select>
                <small className="hint-text">
                  Chọn model đã tải về ở trên rồi mở lại app để áp dụng. Krishna tự động tính toán số lớp GPU phù hợp VRAM từng máy.
                </small>
              </div>

              <div className="divider" />

              <label className="field-label">Tải thêm bộ não LLM (tùy chọn cho máy cấu hình mạnh hơn)</label>
              <small className="hint-text">
                Máy hiện tại cứ giữ nguyên 3B/7B là đẹp. Mục này giúp bạn (hoặc người nhận bản Portable có GPU 8–24 GB VRAM) tải thêm model thông minh hơn ngay trong app.
              </small>
              {setupStatus?.downloading && (
                <div className="wizard-progress-box">
                  <div className="row-between">
                    <span>{setupStatus.status_text}</span>
                    <strong>{setupStatus.progress_pct}%</strong>
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${setupStatus.progress_pct}%` }} />
                  </div>
                  <small className="hint-text">
                    {setupStatus.downloaded_mb} / {setupStatus.total_mb} MB • {setupStatus.speed_mbs} MB/s
                  </small>
                </div>
              )}
              <div className="vrm-list">
                {(setupStatus?.catalog || []).map((m) => {
                  const installed = (setupStatus?.installed_models || []).includes(m.filename);
                  const isDownloadingThis = setupStatus?.downloading && setupStatus.model_key === m.key;
                  return (
                    <div key={m.key} className="compact-model-card">
                      <div>
                        <strong>{m.title}</strong>
                        <p>{m.desc}</p>
                      </div>
                      {installed ? (
                        <span className="installed-pill">
                          <CheckCircle2 size={13} /> Đã có
                        </span>
                      ) : (
                        <button
                          className="secondary-btn"
                          disabled={Boolean(setupStatus?.downloading)}
                          onClick={() => void handleDownloadModel(m.key)}
                        >
                          <Download size={13} /> {isDownloadingThis ? 'Đang tải...' : 'Tải thêm'}
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {tab === 'memory' && (
            <div className="settings-section">
              <label className="field-label">Thông tin Krishna đã nhớ về bạn (dùng chung mọi khung chat)</label>
              <div className="memory-add-row">
                <select value={newCategory} onChange={(e) => setNewCategory(e.target.value)}>
                  <option value="hobby">Sở thích</option>
                  <option value="preference">Thói quen</option>
                  <option value="life">Đời sống</option>
                  <option value="name">Tên gọi</option>
                </select>
                <input
                  value={newFact}
                  onChange={(e) => setNewFact(e.target.value)}
                  placeholder="Thêm ký ức mới..."
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') void handleCreateFact();
                  }}
                />
                <button className="icon-btn primary" onClick={() => void handleCreateFact()} title="Thêm">
                  <Plus size={16} />
                </button>
              </div>

              <div className="memory-list">
                {facts.length === 0 && <p className="muted">Chưa có ký ức nào — trò chuyện vài câu để Krishna tự ghi nhớ nhé.</p>}
                {facts.map((f) => (
                  <div key={f.id} className="memory-item">
                    <div>
                      <span className="mem-cat">{f.category}</span>
                      <p>{f.content}</p>
                    </div>
                    <button className="icon-btn danger" onClick={() => void onDeleteFact(f.id)} title="Xóa ký ức này">
                      <Trash2 size={14} />
                    </button>
                  </div>
                ))}
              </div>

              <div className="divider" />

              <label className="field-label">Từ điển Slang & Từ đặc biệt ({slangItems.length})</label>
              <small className="hint-text">
                Krishna tự học thêm từ lóng khi bạn giải thích trong lúc chat, hoặc bạn có thể thêm nhanh tại đây (VD: "bá khí", "aura farming", "khê", "tuất").
              </small>
              <div className="slang-add-row">
                <input
                  value={newSlangTerm}
                  onChange={(e) => setNewSlangTerm(e.target.value)}
                  placeholder="Từ lóng (VD: bá khí)"
                />
                <input
                  value={newSlangMeaning}
                  onChange={(e) => setNewSlangMeaning(e.target.value)}
                  placeholder="Nghĩa (VD: cực ngầu)"
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') void handleCreateSlang();
                  }}
                />
                <button className="icon-btn primary" onClick={() => void handleCreateSlang()} title="Thêm từ lóng">
                  <Plus size={16} />
                </button>
              </div>
              <div className="memory-list">
                {slangItems.map((s) => (
                  <div key={s.id} className="memory-item">
                    <div>
                      <span className="mem-cat">{s.term}</span>
                      <p>{s.meaning}</p>
                    </div>
                    <button className="icon-btn danger" onClick={() => void onDeleteSlang(s.id)} title="Xóa từ lóng này">
                      <Trash2 size={14} />
                    </button>
                  </div>
                ))}
              </div>

              <div className="divider" />

              <label className="field-label">Nhật ký tâm trạng các ngày gần đây</label>
              <div className="mood-list">
                {moods.length === 0 && <p className="muted">Chưa có nhật ký tâm trạng.</p>}
                {moods.map((m) => (
                  <div key={m.day} className="mood-item">
                    <strong>{m.day}</strong>
                    <span className="mood-badge">{m.mood}</span>
                    <p>{m.summary}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === 'knowledge' && (
            <div className="settings-section">
              <div className="row-between">
                <label className="field-label">Kho tri thức offline ({knowledgeDocs.length} tài liệu)</label>
                <button className="secondary-btn" onClick={() => void handleKnowledgeImport()} disabled={uploading}>
                  <Upload size={14} /> {uploading ? 'Đang nạp...' : 'Nhập file (.txt/.md)'}
                </button>
              </div>
              <p className="hint-text">
                Nhập wiki truyện/game, ghi chú cá nhân hoặc thông tin nhân vật (.txt, .md, .json, .csv). Krishna sẽ tự tra cứu offline khi trò chuyện cùng bạn!
              </p>

              <div className="memory-list">
                {knowledgeDocs.length === 0 && <p className="muted">Chưa có tài liệu nào được nhập.</p>}
                {knowledgeDocs.map((doc) => (
                  <div key={doc.id} className="memory-item">
                    <div>
                      <span className="mem-cat">{doc.chunk_count} đoạn</span>
                      <p><strong>{doc.title}</strong> ({doc.filename})</p>
                    </div>
                    <button className="icon-btn danger" onClick={() => void onDeleteKnowledge(doc.id)} title="Xóa tài liệu">
                      <Trash2 size={14} />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </aside>
    </div>
  );
};
