import { useState } from 'react';
import { Check, FolderPlus, Sparkles, Users } from 'lucide-react';
import { api } from '../../api/client';
import type { Character, DiagnosticsResponse } from '../../types/api';

interface StudioOnboardingCardProps {
  characters: Character[];
  hasProjects: boolean;
  diagnostics: DiagnosticsResponse | null;
  onRefreshCharacters: () => Promise<void>;
  onRefreshProjects: () => Promise<void>;
  onSelectProject: (id: string) => void;
  onGoPresets: () => void;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function StudioOnboardingCard({
  characters,
  hasProjects,
  diagnostics,
  onRefreshCharacters,
  onRefreshProjects,
  onSelectProject,
  onGoPresets,
  onNotify,
}: StudioOnboardingCardProps) {
  const [projName, setProjName] = useState('初回テスト台本');
  const [includeSample, setIncludeSample] = useState(true);
  const [busy, setBusy] = useState(false);

  const hasChars = characters.length > 0;

  const handleBootstrap = async () => {
    setBusy(true);
    try {
      const res = await api.bootstrapLocalDefaults();
      await onRefreshCharacters();
      onNotify(
        `既存キャラクター資産を登録しました（新規: ${res.created.join(', ') || 'なし'}）。`,
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const handleCreateFirstProject = async () => {
    if (!projName.trim()) return;
    setBusy(true);
    try {
      const created = await api.createProject({
        name: projName.trim(),
        project_type: 'video_script',
      });
      if (includeSample && characters.length > 0) {
        const c0 = characters[0].id;
        const c1 = characters[1]?.id ?? c0;
        await api.createDialoguesBulk(created.id, [
          {
            text: 'こんにちは。GochamazeVox へようこそ。',
            category: '導入',
            character_ids: [c0],
          },
          {
            text: 'この画面からセリフをまとめて生成して、そのまま試聴とリテイクができます。',
            category: '解説',
            character_ids: [c1],
          },
          {
            text: '誤読があったら「読み修正」から辞書登録してすぐ再生成しましょう。',
            category: '解説',
            character_ids: [c0],
          },
        ]);
      }
      await onRefreshProjects();
      onSelectProject(created.id);
      onNotify(`プロジェクト「${created.name}」を作成しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="onboarding-wrap">
      <div className="onboarding-card">
        <div className="row" style={{ gap: 10, marginBottom: 6 }}>
          <span className="brand-mark" style={{ width: 32, height: 32 }}>
            <Sparkles size={17} />
          </span>
          <div>
            <h2 style={{ margin: 0, fontSize: 17 }}>GochamazeVox をはじめましょう</h2>
            <div className="muted" style={{ fontSize: 12 }}>
              2ステップですぐにキャラクター音声の一括生成・試聴・リテイクを始められます。
            </div>
          </div>
        </div>

        {/* Step 1: Characters */}
        <div className={`onboarding-step ${hasChars ? 'done' : ''}`}>
          <span className="onboarding-num">{hasChars ? <Check size={14} /> : '1'}</span>
          <div style={{ flex: 1 }}>
            <div style={{ fontWeight: 700, marginBottom: 3 }}>
              キャラクター・プリセットを準備する
              {hasChars && <span className="badge badge-ok" style={{ marginLeft: 8 }}>{characters.length}人 登録済み</span>}
            </div>
            <div className="muted" style={{ fontSize: 12, marginBottom: 8 }}>
              参照音声・Speaker Inversion・LoRA アダプターを紐づけたキャラクターを登録します。
            </div>
            <div className="row-wrap">
              {diagnostics?.local_defaults_available && !hasChars && (
                <button
                  type="button"
                  className="primary"
                  disabled={busy}
                  onClick={() => void handleBootstrap()}
                >
                  <Sparkles size={13} /> ローカル既定資産をワンクリック登録
                </button>
              )}
              <button type="button" onClick={onGoPresets}>
                <Users size={13} /> プリセット画面を開く
              </button>
            </div>
          </div>
        </div>

        {/* Step 2: Project */}
        <div className={`onboarding-step ${hasProjects ? 'done' : ''}`}>
          <span className="onboarding-num">{hasProjects ? <Check size={14} /> : '2'}</span>
          <div style={{ flex: 1 }}>
            <div style={{ fontWeight: 700, marginBottom: 3 }}>最初のプロジェクトを作成する</div>
            <div className="muted" style={{ fontSize: 12, marginBottom: 8 }}>
              動画台本やセリフ集の単位でプロジェクトを作成します。
            </div>
            <div className="row-wrap" style={{ marginBottom: 8 }}>
              <input
                type="text"
                style={{ flex: 1, minWidth: 200 }}
                placeholder="例：能舞台の解説動画 #01"
                value={projName}
                onChange={(e) => setProjName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && hasChars) void handleCreateFirstProject();
                }}
              />
              <button
                type="button"
                className="primary"
                disabled={busy || !hasChars || !projName.trim()}
                onClick={() => void handleCreateFirstProject()}
              >
                <FolderPlus size={13} /> 作成して始める
              </button>
            </div>
            <label className="row" style={{ fontSize: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={includeSample}
                onChange={(e) => setIncludeSample(e.target.checked)}
              />
              <span>動作確認用のサンプル3セリフを一緒に登録する</span>
            </label>
          </div>
        </div>
      </div>
    </div>
  );
}
