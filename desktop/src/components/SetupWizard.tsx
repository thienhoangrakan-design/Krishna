import React, { useEffect, useState } from 'react';
import { Download, Sparkles, CheckCircle2, AlertCircle } from 'lucide-react';
import { AppSettings } from '../types';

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

interface SetupWizardProps {
  visible: boolean;
  settings: AppSettings;
  authFetch: (pathUrl: string, init?: RequestInit) => Promise<Response>;
  onSaveSettings: (patch: Partial<AppSettings>) => Promise<void>;
  onComplete: () => Promise<void>;
}

export const SetupWizard: React.FC<SetupWizardProps> = ({
  visible,
  settings,
  authFetch,
  onSaveSettings,
  onComplete,
}) => {
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [userName, setUserName] = useState(settings.user_name || 'Bạn');
  const [userPronoun, setUserPronoun] = useState(settings.user_pronoun || 'bạn');
  const [aiPronoun, setAiPronoun] = useState(settings.ai_pronoun || 'tôi');
  const [startingLlm, setStartingLlm] = useState(false);

  useEffect(() => {
    if (!visible) return;
    let alive = true;

    const poll = async () => {
      try {
        const r = await authFetch('/api/setup/status');
        if (!r.ok || !alive) return;
        const data: SetupStatus = await r.json();
        setStatus(data);
        if ((data.completed || data.has_model) && !startingLlm) {
          setStartingLlm(true);
          if (window.krishnaBridge?.startLlm) {
            await window.krishnaBridge.startLlm();
          }
          await onComplete();
        }
      } catch {}
    };

    void poll();
    const iv = setInterval(() => void poll(), 1200);
    return () => {
      alive = false;
      clearInterval(iv);
    };
  }, [visible, authFetch, onComplete, startingLlm]);

  if (!visible) return null;

  const handleDownload = async (modelKey: string) => {
    await onSaveSettings({
      user_name: userName.trim() || 'Bạn',
      user_pronoun: userPronoun.trim() || 'bạn',
      ai_pronoun: aiPronoun.trim() || 'tôi',
    });
    const r = await authFetch('/api/setup/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model_key: modelKey }),
    });
    if (r.ok) {
      setStatus(await r.json());
    }
  };

  return (
    <div className="wizard-backdrop">
      <div className="wizard-card">
        <div className="wizard-head">
          <Sparkles size={22} className="wizard-icon" />
          <div>
            <h2>Chào mừng đến với Krishna Offline!</h2>
            <p>Chỉ cần tải bộ não AI đúng 1 lần duy nhất — sau đó dùng 100% không cần mạng.</p>
          </div>
        </div>

        <div className="wizard-section">
          <label className="field-label">1. Giới thiệu nhanh về bạn</label>
          <div className="form-row">
            <div className="input-group">
              <span>Tên của bạn</span>
              <input value={userName} onChange={(e) => setUserName(e.target.value)} placeholder="VD: Minh, Lan..." />
            </div>
            <div className="input-group">
              <span>Krishna gọi bạn</span>
              <input value={userPronoun} onChange={(e) => setUserPronoun(e.target.value)} placeholder="bạn" />
            </div>
            <div className="input-group">
              <span>Krishna tự xưng</span>
              <input value={aiPronoun} onChange={(e) => setAiPronoun(e.target.value)} placeholder="tôi" />
            </div>
          </div>
        </div>

        <div className="wizard-section">
          <label className="field-label">2. Chọn bộ não AI phù hợp với máy tính của bạn</label>
          <div className="wizard-models">
            {(status?.catalog || [
              {
                key: 'qwen2.5-3b',
                title: 'Qwen2.5-3B (Nhanh & Nhẹ — ~1.96 GB)',
                desc: 'Phù hợp mọi máy tính / laptop văn phòng (RAM 8–16 GB, CPU hoặc GPU 4 GB).',
                filename: 'qwen2.5-3b-instruct-q4_k_m.gguf',
              },
              {
                key: 'qwen2.5-7b',
                title: 'Qwen2.5-7B (Cân bằng & Thông minh — ~4.36 GB)',
                desc: 'Kiến thức tốt, đa ngôn ngữ mượt (RAM 16 GB, GPU 4–8 GB VRAM).',
                filename: 'Qwen2.5-7B-Instruct-Q4_K_M.gguf',
              },
              {
                key: 'gemma-2-9b',
                title: 'Gemma-2-9B-It (Văn chương & Triết lý mượt — ~5.76 GB)',
                desc: 'Diễn đạt giàu cảm xúc, hợp trò chuyện văn học & triết lý (GPU 6–8 GB+).',
                filename: 'gemma-2-9b-it-Q4_K_M.gguf',
              },
              {
                key: 'qwen2.5-14b',
                title: 'Qwen2.5-14B (Rất thông minh — ~8.99 GB)',
                desc: 'Cho máy mạnh GPU 8–12 GB+ VRAM hoặc RAM 24–32 GB.',
                filename: 'Qwen2.5-14B-Instruct-Q4_K_M.gguf',
              },
              {
                key: 'qwen2.5-32b',
                title: 'Qwen2.5-32B (Đỉnh cao máy khủng — ~19.8 GB)',
                desc: 'Cho PC cấu hình khủng (GPU 16–24 GB VRAM hoặc RAM 32–64 GB).',
                filename: 'Qwen2.5-32B-Instruct-Q4_K_M.gguf',
              },
            ]).map((m) => (
              <div key={m.key} className="wizard-model-card">
                <div>
                  <strong>{m.title}</strong>
                  <p>{m.desc}</p>
                </div>
                <button
                  className="primary-btn"
                  disabled={Boolean(status?.downloading || startingLlm)}
                  onClick={() => void handleDownload(m.key)}
                >
                  <Download size={14} />{' '}
                  {status?.downloading && status.model_key === m.key ? 'Đang tải...' : 'Tải ngay'}
                </button>
              </div>
            ))}
          </div>
        </div>

        {status?.downloading && (
          <div className="wizard-progress-box">
            <div className="row-between">
              <span>{status.status_text}</span>
              <strong>{status.progress_pct}%</strong>
            </div>
            <div className="progress-track">
              <div className="progress-fill" style={{ width: `${status.progress_pct}%` }} />
            </div>
            <small className="hint-text">
              {status.downloaded_mb} MB / {status.total_mb} MB • Tốc độ: {status.speed_mbs} MB/s (hỗ trợ tải tiếp nếu rớt mạng)
            </small>
          </div>
        )}

        {startingLlm && (
          <div className="wizard-progress-box success">
            <CheckCircle2 size={16} /> Đã tải xong! Đang tự động nhận diện GPU/CPU và khởi động Krishna...
          </div>
        )}

        {status?.error && (
          <div className="wizard-progress-box error">
            <AlertCircle size={16} /> {status.error}
          </div>
        )}
      </div>
    </div>
  );
};
