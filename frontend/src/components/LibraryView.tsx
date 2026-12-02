import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  AudioLines,
  CheckCircle2,
  FolderOpen,
  FolderPlus,
  Library,
  Link2,
  Pause,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Star,
  Trash2,
} from 'lucide-react';
import { api, audioAssetUrl, audioStreamUrl } from '../api/client';
import type {
  AudioAsset,
  AudioAssetVerifyResponse,
  Character,
  LibraryAudioItem,
  Project,
} from '../types/api';
import { REVIEW_STATUS_META, formatDurationMs } from '../utils/format';
import { ModalDialog } from './ui/ModalDialog';
import { RubyText } from './ui/RubyText';

interface LibraryViewProps {
  projects: Project[];
  characters: Character[];
  onRefreshCharacters: () => Promise<void>;
  onNotify: (msg: string, isError?: boolean, action?: { label: string; onClick: () => void }) => void;
}

const ASSET_TYPE_LABELS: Record<string, string> = {
  reference: '参照音声',
  external_voice: '外部音声素材',
  sfx: '効果音 / SE',
  other: 'その他',
};

export function LibraryView({
  projects,
  characters,
  onRefreshCharacters,
  onNotify,
}: LibraryViewProps) {
  const [subTab, setSubTab] = useState<'generated' | 'assets'>('generated');

  // Inline single-audio preview player
  const audioElRef = useRef<HTMLAudioElement | null>(null);
  const [playingKey, setPlayingKey] = useState<string | null>(null);
  const [playingUrl, setPlayingUrl] = useState<string>('');

  const stopAudio = useCallback(() => {
    const el = audioElRef.current;
    if (el) {
      el.pause();
      el.currentTime = 0;
    }
    setPlayingKey(null);
  }, []);

  const togglePlay = useCallback(
    (key: string, url: string) => {
      const el = audioElRef.current;
      if (!el) return;
      if (playingKey === key && !el.paused) {
        el.pause();
        setPlayingKey(null);
        return;
      }
      setPlayingUrl(url);
      setPlayingKey(key);
      window.setTimeout(() => {
        if (audioElRef.current) {
          audioElRef.current.currentTime = 0;
          void audioElRef.current.play().catch(() => {
            setPlayingKey(null);
          });
        }
      }, 15);
    },
    [playingKey],
  );

  // ---------------- Sub-tab 1: Cross-Project Generated Audio Library ----------------
  const [libQuery, setLibQuery] = useState('');
  const [libCharId, setLibCharId] = useState('');
  const [libProjectId, setLibProjectId] = useState('');
  const [libCategory, setLibCategory] = useState('');
  const [libAudioKind, setLibAudioKind] = useState<'all' | 'take' | 'variant'>('all');
  const [libReviewStatus, setLibReviewStatus] = useState('');
  const [libAdoptedOnly, setLibAdoptedOnly] = useState(true);
  const [libMinSec, setLibMinSec] = useState('');
  const [libMaxSec, setLibMaxSec] = useState('');
  const [libLoading, setLibLoading] = useState(false);
  const [libTotal, setLibTotal] = useState(0);
  const [libCategories, setLibCategories] = useState<string[]>([]);
  const [libItems, setLibItems] = useState<LibraryAudioItem[]>([]);

  // Promote generated Take/Variant to Reference Asset modal
  const [promoteTarget, setPromoteTarget] = useState<LibraryAudioItem | null>(null);
  const [promoteStorageMode, setPromoteStorageMode] = useState<'managed' | 'reference'>('managed');
  const [promotePresetId, setPromotePresetId] = useState<string>('');
  const [promoteNotes, setPromoteNotes] = useState('');
  const [promoting, setPromoting] = useState(false);

  const loadLibrary = useCallback(async () => {
    setLibLoading(true);
    try {
      const minMs = libMinSec.trim() ? Math.max(0, Math.round(Number(libMinSec) * 1000)) : null;
      const maxMs = libMaxSec.trim() ? Math.max(0, Math.round(Number(libMaxSec) * 1000)) : null;
      const res = await api.searchLibraryAudio({
        q: libQuery.trim() || undefined,
        character_id: libCharId || null,
        project_id: libProjectId || null,
        category: libCategory || null,
        audio_kind: libAudioKind,
        review_status: libReviewStatus || null,
        adopted_only: libAdoptedOnly,
        min_duration_ms: Number.isFinite(minMs as number) ? minMs : null,
        max_duration_ms: Number.isFinite(maxMs as number) ? maxMs : null,
        limit: 200,
      });
      setLibTotal(res.total);
      setLibCategories(res.categories);
      setLibItems(res.items);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setLibLoading(false);
    }
  }, [
    libQuery,
    libCharId,
    libProjectId,
    libCategory,
    libAudioKind,
    libReviewStatus,
    libAdoptedOnly,
    libMinSec,
    libMaxSec,
    onNotify,
  ]);

  useEffect(() => {
    if (subTab === 'generated') {
      void loadLibrary();
    }
  }, [subTab, loadLibrary]);

  const openPromoteModal = (item: LibraryAudioItem) => {
    setPromoteTarget(item);
    setPromoteStorageMode('managed');
    const char = characters.find((c) => c.id === item.character_id);
    const defPreset = char?.presets.find((p) => p.is_default) ?? char?.presets[0] ?? null;
    setPromotePresetId(defPreset?.id ?? '');
    setPromoteNotes('');
  };

  const handleConfirmPromote = async () => {
    if (!promoteTarget) return;
    setPromoting(true);
    try {
      const res = await api.promoteToReferenceAsset({
        source_type: promoteTarget.audio_type,
        source_id: promoteTarget.audio_id,
        storage_mode: promoteStorageMode,
        apply_to_preset_id: promotePresetId || null,
        notes: promoteNotes.trim(),
      });
      if (res.updated_preset) {
        await onRefreshCharacters();
      }
      setPromoteTarget(null);
      onNotify(
        res.updated_preset
          ? `参照音声として登録し、プリセット「${res.updated_preset.name}」に追加しました。`
          : `参照音声アセット「${res.asset.filename}」として登録しました。`,
      );
      if (subTab === 'assets') {
        void loadAssets();
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setPromoting(false);
    }
  };

  // ---------------- Sub-tab 2: External & Reference Audio Assets Ledger ----------------
  const [assetQuery, setAssetQuery] = useState('');
  const [assetCharId, setAssetCharId] = useState('');
  const [assetTypeFilter, setAssetTypeFilter] = useState('');
  const [assetMissingOnly, setAssetMissingOnly] = useState(false);
  const [assetsLoading, setAssetsLoading] = useState(false);
  const [assets, setAssets] = useState<AudioAsset[]>([]);
  const [verifyResult, setVerifyResult] = useState<AudioAssetVerifyResponse | null>(null);
  const [verifying, setVerifying] = useState(false);

  // Register single asset modal
  const [showRegisterModal, setShowRegisterModal] = useState(false);
  const [regFilePath, setRegFilePath] = useState('');
  const [regCharId, setRegCharId] = useState('');
  const [regAssetType, setRegAssetType] = useState('reference');
  const [regStorageMode, setRegStorageMode] = useState<'reference' | 'managed'>('reference');
  const [regContentText, setRegContentText] = useState('');
  const [regCategory, setRegCategory] = useState('');
  const [regNotes, setRegNotes] = useState('');
  const [registering, setRegistering] = useState(false);

  // Scan folder modal
  const [showScanModal, setShowScanModal] = useState(false);
  const [scanFolderPath, setScanFolderPath] = useState('');
  const [scanCharId, setScanCharId] = useState('');
  const [scanAssetType, setScanAssetType] = useState('reference');
  const [scanStorageMode, setScanStorageMode] = useState<'reference' | 'managed'>('reference');
  const [scanCategory, setScanCategory] = useState('');
  const [scanRecursive, setScanRecursive] = useState(false);
  const [scanSkipDup, setScanSkipDup] = useState(true);
  const [scanning, setScanning] = useState(false);

  // Edit asset modal
  const [editAsset, setEditAsset] = useState<AudioAsset | null>(null);
  const [editCharId, setEditCharId] = useState('');
  const [editAssetType, setEditAssetType] = useState('reference');
  const [editFilePath, setEditFilePath] = useState('');
  const [editContentText, setEditContentText] = useState('');
  const [editCategory, setEditCategory] = useState('');
  const [editEmotion, setEditEmotion] = useState('');
  const [editNotes, setEditNotes] = useState('');
  const [savingAsset, setSavingAsset] = useState(false);

  const loadAssets = useCallback(async () => {
    setAssetsLoading(true);
    try {
      const list = await api.listAudioAssets({
        q: assetQuery.trim() || undefined,
        character_id: assetCharId || null,
        asset_type: assetTypeFilter || null,
        missing_only: assetMissingOnly,
      });
      setAssets(list);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setAssetsLoading(false);
    }
  }, [assetQuery, assetCharId, assetTypeFilter, assetMissingOnly, onNotify]);

  useEffect(() => {
    if (subTab === 'assets') {
      void loadAssets();
    }
  }, [subTab, loadAssets]);

  const handlePickSingleFile = async () => {
    try {
      const res = await api.nativePick('audio', null, '登録する音声ファイルを選択');
      if (!res.cancelled && res.path) {
        setRegFilePath(res.path);
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleRegisterAsset = async () => {
    if (!regFilePath.trim()) {
      onNotify('音声ファイルパスを指定してください。', true);
      return;
    }
    setRegistering(true);
    try {
      const res = await api.registerAudioAsset({
        file_path: regFilePath.trim(),
        character_id: regCharId || null,
        asset_type: regAssetType,
        storage_mode: regStorageMode,
        content_text: regContentText.trim(),
        category: regCategory.trim(),
        notes: regNotes.trim(),
      });
      setShowRegisterModal(false);
      setRegFilePath('');
      setRegContentText('');
      setRegNotes('');
      await loadAssets();
      const dupNote =
        res.duplicate_existing.length > 0
          ? `（※同一SHA-256の登録済み素材が ${res.duplicate_existing.length} 件あります）`
          : '';
      onNotify(`音声素材「${res.asset.filename}」を台帳へ登録しました。${dupNote}`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setRegistering(false);
    }
  };

  const handlePickScanFolder = async () => {
    try {
      const res = await api.nativePick('directory', null, '音声素材フォルダを選択');
      if (!res.cancelled && res.path) {
        setScanFolderPath(res.path);
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleScanFolder = async () => {
    if (!scanFolderPath.trim()) {
      onNotify('フォルダパスを指定してください。', true);
      return;
    }
    setScanning(true);
    try {
      const res = await api.scanFolderAudioAssets({
        folder_path: scanFolderPath.trim(),
        character_id: scanCharId || null,
        asset_type: scanAssetType,
        storage_mode: scanStorageMode,
        category: scanCategory.trim(),
        recursive: scanRecursive,
        skip_duplicates: scanSkipDup,
      });
      setShowScanModal(false);
      await loadAssets();
      onNotify(
        `フォルダ取込完了: 登録 ${res.registered_count} 件 / スキップ ${res.skipped_count} 件 / エラー ${res.error_count} 件（検出 ${res.scanned_files} 件）`,
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setScanning(false);
    }
  };

  const handleVerifyAssets = async () => {
    setVerifying(true);
    try {
      const res = await api.verifyAudioAssets();
      setVerifyResult(res);
      await loadAssets();
      onNotify(
        `検証完了（計 ${res.total_assets} 件）: 欠損 ${res.missing_count} 件 / 重複グループ ${res.duplicate_group_count} 組`,
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setVerifying(false);
    }
  };

  const openEditAssetModal = (asset: AudioAsset) => {
    setEditAsset(asset);
    setEditCharId(asset.character_id ?? '');
    setEditAssetType(asset.asset_type);
    setEditFilePath(asset.file_path);
    setEditContentText(asset.content_text);
    setEditCategory(asset.category);
    setEditEmotion(asset.emotion);
    setEditNotes(asset.notes);
  };

  const handleRelinkPick = async () => {
    try {
      const res = await api.nativePick('audio', editFilePath || null, '再設定する音声ファイルを選択');
      if (!res.cancelled && res.path) {
        setEditFilePath(res.path);
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleSaveAssetEdit = async () => {
    if (!editAsset) return;
    setSavingAsset(true);
    try {
      const patch: Record<string, unknown> = {
        character_id: editCharId || null,
        asset_type: editAssetType,
        content_text: editContentText.trim(),
        category: editCategory.trim(),
        emotion: editEmotion.trim(),
        notes: editNotes.trim(),
      };
      if (editFilePath.trim() && editFilePath.trim() !== editAsset.file_path) {
        patch.file_path = editFilePath.trim();
      }
      await api.updateAudioAsset(editAsset.id, patch);
      setEditAsset(null);
      await loadAssets();
      onNotify('音声素材メタデータを更新しました。');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setSavingAsset(false);
    }
  };

  const handleDeleteAsset = async (asset: AudioAsset) => {
    if (
      !window.confirm(
        `台帳から「${asset.filename}」を削除しますか？\n（※ディスク上の音声ファイル本体は削除されません）`,
      )
    ) {
      return;
    }
    try {
      await api.deleteAudioAsset(asset.id);
      await loadAssets();
      onNotify(`台帳から「${asset.filename}」を削除しました（元ファイルは保持されています）。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const allPresets = useMemo(
    () =>
      characters.flatMap((c) =>
        c.presets.map((p) => ({
          id: p.id,
          label: `${c.name} / ${p.name}`,
          character_id: c.id,
        })),
      ),
    [characters],
  );

  return (
    <div className="panel" style={{ height: '100%', overflow: 'hidden' }}>
      <audio
        ref={audioElRef}
        src={playingUrl || undefined}
        onEnded={() => setPlayingKey(null)}
        onError={() => setPlayingKey(null)}
        style={{ display: 'none' }}
      />

      <div className="panel-header" style={{ flexWrap: 'wrap', gap: 10 }}>
        <div className="row" style={{ gap: 10 }}>
          <h2 className="row" style={{ gap: 6, margin: 0 }}>
            <Library size={16} /> 音声素材ライブラリ
          </h2>
          <div className="segmented-control" role="tablist" aria-label="ライブラリ種別">
            <button
              type="button"
              role="tab"
              aria-selected={subTab === 'generated'}
              className={`seg-btn ${subTab === 'generated' ? 'active' : ''}`}
              onClick={() => {
                stopAudio();
                setSubTab('generated');
              }}
            >
              <AudioLines size={13} /> 生成音声（全プロジェクト横断）
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={subTab === 'assets'}
              className={`seg-btn ${subTab === 'assets' ? 'active' : ''}`}
              onClick={() => {
                stopAudio();
                setSubTab('assets');
              }}
            >
              <Link2 size={13} /> 外部音声・参照音声台帳 ({assets.length})
            </button>
          </div>
        </div>

        <div className="row" style={{ gap: 6 }}>
          {subTab === 'generated' ? (
            <button
              type="button"
              className="small"
              disabled={libLoading}
              onClick={() => void loadLibrary()}
            >
              <RefreshCw size={12} /> 再読込
            </button>
          ) : (
            <>
              <button
                type="button"
                className="small primary"
                onClick={() => setShowRegisterModal(true)}
              >
                <Plus size={12} /> 単体ファイルを登録
              </button>
              <button type="button" className="small" onClick={() => setShowScanModal(true)}>
                <FolderPlus size={12} /> フォルダ一括登録
              </button>
              <button
                type="button"
                className="small"
                disabled={verifying}
                onClick={() => void handleVerifyAssets()}
              >
                <ShieldCheck size={12} /> 存在・重複チェック
              </button>
            </>
          )}
        </div>
      </div>

      {subTab === 'generated' ? (
        <div className="panel-body col" style={{ gap: 10, overflow: 'hidden', flex: 1 }}>
          {/* Filter Bar */}
          <div className="row" style={{ flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
            <div className="row" style={{ gap: 4, flex: '1 1 220px', maxWidth: 320 }}>
              <Search size={13} className="muted" />
              <input
                type="search"
                placeholder="セリフ本文・Caption・感情・プロジェクト検索…"
                value={libQuery}
                onChange={(e) => setLibQuery(e.target.value)}
                style={{ width: '100%' }}
              />
            </div>
            <select
              aria-label="キャラクター絞込"
              value={libCharId}
              onChange={(e) => setLibCharId(e.target.value)}
            >
              <option value="">全キャラクター</option>
              {characters.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <select
              aria-label="プロジェクト絞込"
              value={libProjectId}
              onChange={(e) => setLibProjectId(e.target.value)}
            >
              <option value="">全プロジェクト</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <select
              aria-label="カテゴリー絞込"
              value={libCategory}
              onChange={(e) => setLibCategory(e.target.value)}
            >
              <option value="">全カテゴリー</option>
              {libCategories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
            <select
              aria-label="音声種別"
              value={libAudioKind}
              onChange={(e) => setLibAudioKind(e.target.value as 'all' | 'take' | 'variant')}
            >
              <option value="all">Take＋派生音声</option>
              <option value="take">オリジナル Take のみ</option>
              <option value="variant">派生音声のみ</option>
            </select>
            <select
              aria-label="評価ステータス"
              value={libReviewStatus}
              onChange={(e) => setLibReviewStatus(e.target.value)}
            >
              <option value="">全ステータス</option>
              <option value="adopted">採用</option>
              <option value="unreviewed">未確認</option>
              <option value="hold">保留</option>
              <option value="needs_retake">要リテイク</option>
              <option value="rejected">不採用</option>
            </select>
            <label className="row" style={{ gap: 4, fontSize: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={libAdoptedOnly}
                onChange={(e) => setLibAdoptedOnly(e.target.checked)}
              />
              採用済み（★）のみ
            </label>
            <div className="row" style={{ gap: 4, fontSize: 11.5 }}>
              <span className="muted">長さ(秒):</span>
              <input
                type="number"
                step="0.5"
                min="0"
                placeholder="最小"
                value={libMinSec}
                onChange={(e) => setLibMinSec(e.target.value)}
                style={{ width: 64 }}
              />
              <span className="muted">〜</span>
              <input
                type="number"
                step="0.5"
                min="0"
                placeholder="最大"
                value={libMaxSec}
                onChange={(e) => setLibMaxSec(e.target.value)}
                style={{ width: 64 }}
              />
            </div>
            <span className="muted mono" style={{ fontSize: 11.5, marginLeft: 'auto' }}>
              {libLoading ? '検索中…' : `${libItems.length} / ${libTotal} 件`}
            </span>
          </div>

          {/* Results Table */}
          <div style={{ flex: 1, overflow: 'auto' }}>
            {libItems.length === 0 ? (
              <div className="empty-state" style={{ padding: 36 }}>
                <p className="muted">
                  {libLoading
                    ? '音声ライブラリを読み込み中…'
                    : libAdoptedOnly
                      ? '条件に一致する採用済み音声がありません。「採用済み（★）のみ」のチェックを外すとすべての Take / 派生音声を表示できます。'
                      : '条件に一致する生成音声がありません。'}
                </p>
              </div>
            ) : (
              <table className="data-table">
                <thead>
                  <tr>
                    <th style={{ width: 46 }}>試聴</th>
                    <th style={{ width: 120 }}>キャラ / 種別</th>
                    <th style={{ width: 170 }}>プロジェクト / ID</th>
                    <th>セリフ本文 / Caption・メモ</th>
                    <th style={{ width: 110 }}>長さ / 速度</th>
                    <th style={{ width: 110 }}>状態 / 再利用</th>
                    <th style={{ width: 180 }}>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {libItems.map((it) => {
                    const isPlaying = playingKey === it.item_key;
                    const streamUrl = audioStreamUrl({
                      audioType: it.audio_type,
                      audioId: it.audio_id,
                    });
                    const rev = REVIEW_STATUS_META[it.review_status] ?? {
                      label: it.review_status,
                      badgeClass: 'badge',
                      symbol: '',
                    };
                    return (
                      <tr key={it.item_key}>
                        <td>
                          <button
                            type="button"
                            className={`small icon-btn ${isPlaying ? 'primary' : ''}`}
                            disabled={!it.file_exists}
                            title={it.file_exists ? '試聴' : '音声ファイルがディスク上に見つかりません'}
                            onClick={() => togglePlay(it.item_key, streamUrl)}
                          >
                            {isPlaying ? <Pause size={13} /> : <Play size={13} />}
                          </button>
                        </td>
                        <td>
                          <div className="col" style={{ gap: 3 }}>
                            <strong style={{ fontSize: 12.5 }}>{it.character_name}</strong>
                            <div className="row" style={{ gap: 4, flexWrap: 'wrap' }}>
                              <span className="badge">
                                {it.audio_type === 'variant'
                                  ? `派生 ${it.post_speed ? `${it.post_speed.toFixed(2)}x` : ''}`
                                  : `Take #${it.take_number}`}
                              </span>
                              {it.is_adopted && (
                                <span className="badge badge-adopted">
                                  <Star size={10} /> 採用
                                </span>
                              )}
                            </div>
                          </div>
                        </td>
                        <td>
                          <div className="col" style={{ gap: 2 }}>
                            <span style={{ fontSize: 12, fontWeight: 500 }}>{it.project_name}</span>
                            <span className="mono muted" style={{ fontSize: 11 }}>
                              {it.external_id || '(IDなし)'}
                              {it.category ? ` · ${it.category}` : ''}
                            </span>
                          </div>
                        </td>
                        <td>
                          <div className="col" style={{ gap: 3 }}>
                            <div style={{ fontSize: 12.5, lineHeight: 1.45 }}>
                              <RubyText text={it.text} />
                            </div>
                            {(it.caption || it.emotion || it.notes) && (
                              <div className="muted" style={{ fontSize: 11 }}>
                                {it.emotion && <span>[{it.emotion}] </span>}
                                {it.caption && <span>Caption: {it.caption} </span>}
                                {it.notes && <span>メモ: {it.notes}</span>}
                              </div>
                            )}
                            {!it.file_exists && (
                              <span className="badge badge-failed" style={{ width: 'fit-content' }}>
                                <AlertTriangle size={11} /> ファイル欠損
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="mono" style={{ fontSize: 11.5 }}>
                          <div>{formatDurationMs(it.duration_ms)}</div>
                          <div className="muted">{it.speed.toFixed(2)}x</div>
                        </td>
                        <td>
                          <div className="col" style={{ gap: 4 }}>
                            <span className={`badge ${rev.badgeClass}`} style={{ width: 'fit-content' }}>
                              {rev.label}
                            </span>
                            {it.reuse_count > 0 && (
                              <span className="badge" style={{ width: 'fit-content' }}>
                                <Link2 size={10} /> 再利用 {it.reuse_count}件
                              </span>
                            )}
                          </div>
                        </td>
                        <td>
                          <div className="row" style={{ gap: 4, flexWrap: 'wrap' }}>
                            <button
                              type="button"
                              className="small"
                              disabled={!it.file_exists}
                              title="この音声を参照音声アセットとして登録・プリセットへ転用"
                              onClick={() => openPromoteModal(it)}
                            >
                              <Sparkles size={12} /> 参照音声へ転用
                            </button>
                            <button
                              type="button"
                              className="small icon-btn"
                              title="エクスプローラーで開く"
                              onClick={() => {
                                void api
                                  .openFolder(it.file_path)
                                  .catch((err) =>
                                    onNotify(err instanceof Error ? err.message : String(err), true),
                                  );
                              }}
                            >
                              <FolderOpen size={12} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>
        </div>
      ) : (
        /* Sub-tab 2: External & Reference Audio Asset Ledger */
        <div className="panel-body col" style={{ gap: 10, overflow: 'hidden', flex: 1 }}>
          {verifyResult && (
            <div
              className="row"
              style={{
                padding: '8px 12px',
                borderRadius: 8,
                background:
                  verifyResult.missing_count > 0
                    ? 'var(--bg-warning, rgba(245, 158, 11, 0.14))'
                    : 'var(--bg-subtle)',
                justifyContent: 'space-between',
                fontSize: 12,
              }}
            >
              <div className="row" style={{ gap: 10 }}>
                <CheckCircle2 size={14} />
                <span>
                  登録計 <strong>{verifyResult.total_assets}</strong> 件 ／ 欠損{' '}
                  <strong>{verifyResult.missing_count}</strong> 件 ／ SHA-256 重複グループ{' '}
                  <strong>{verifyResult.duplicate_group_count}</strong> 組
                </span>
              </div>
              <button
                type="button"
                className="small ghost"
                onClick={() => setVerifyResult(null)}
              >
                閉じる
              </button>
            </div>
          )}

          {/* Asset Filter Bar */}
          <div className="row" style={{ flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
            <div className="row" style={{ gap: 4, flex: '1 1 220px', maxWidth: 320 }}>
              <Search size={13} className="muted" />
              <input
                type="search"
                placeholder="ファイル名・セリフ内容・メモ検索…"
                value={assetQuery}
                onChange={(e) => setAssetQuery(e.target.value)}
                style={{ width: '100%' }}
              />
            </div>
            <select
              aria-label="キャラクター絞込"
              value={assetCharId}
              onChange={(e) => setAssetCharId(e.target.value)}
            >
              <option value="">全キャラクター</option>
              {characters.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <select
              aria-label="素材種別絞込"
              value={assetTypeFilter}
              onChange={(e) => setAssetTypeFilter(e.target.value)}
            >
              <option value="">全種別</option>
              <option value="reference">参照音声</option>
              <option value="external_voice">外部音声素材</option>
              <option value="sfx">効果音 / SE</option>
              <option value="other">その他</option>
            </select>
            <label className="row" style={{ gap: 4, fontSize: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={assetMissingOnly}
                onChange={(e) => setAssetMissingOnly(e.target.checked)}
              />
              欠損ファイルのみ
            </label>
            <span className="muted mono" style={{ fontSize: 11.5, marginLeft: 'auto' }}>
              {assetsLoading ? '読込中…' : `${assets.length} 件`}
            </span>
          </div>

          <div style={{ flex: 1, overflow: 'auto' }}>
            {assets.length === 0 ? (
              <div className="empty-state" style={{ padding: 36 }}>
                <p className="muted">
                  外部音声・参照音声アセットはまだ登録されていません。「単体ファイルを登録」または「フォルダ一括登録」から既存 WAV を管理できます（元ファイルの移動や削除は行いません）。
                </p>
              </div>
            ) : (
              <table className="data-table">
                <thead>
                  <tr>
                    <th style={{ width: 46 }}>試聴</th>
                    <th>ファイル名 / パス</th>
                    <th style={{ width: 130 }}>キャラ / 種別</th>
                    <th>内容・カテゴリー・メモ</th>
                    <th style={{ width: 100 }}>長さ / 形式</th>
                    <th style={{ width: 120 }}>状態</th>
                    <th style={{ width: 140 }}>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {assets.map((asset) => {
                    const key = `asset:${asset.id}`;
                    const isPlaying = playingKey === key;
                    return (
                      <tr key={asset.id}>
                        <td>
                          <button
                            type="button"
                            className={`small icon-btn ${isPlaying ? 'primary' : ''}`}
                            disabled={!asset.file_exists}
                            title={asset.file_exists ? '試聴' : 'ファイルが見つかりません'}
                            onClick={() => togglePlay(key, audioAssetUrl(asset.id))}
                          >
                            {isPlaying ? <Pause size={13} /> : <Play size={13} />}
                          </button>
                        </td>
                        <td>
                          <div className="col" style={{ gap: 2 }}>
                            <strong style={{ fontSize: 12.5 }}>{asset.filename}</strong>
                            <span
                              className="mono muted"
                              style={{ fontSize: 10.5, wordBreak: 'break-all' }}
                            >
                              {asset.file_path}
                            </span>
                          </div>
                        </td>
                        <td>
                          <div className="col" style={{ gap: 3 }}>
                            <span style={{ fontSize: 12 }}>
                              {asset.character_name || '(未割当)'}
                            </span>
                            <div className="row" style={{ gap: 4, flexWrap: 'wrap' }}>
                              <span className="badge">
                                {ASSET_TYPE_LABELS[asset.asset_type] ?? asset.asset_type}
                              </span>
                              <span className="badge">
                                {asset.storage_mode === 'managed' ? '管理コピー' : '参照のみ'}
                              </span>
                            </div>
                          </div>
                        </td>
                        <td>
                          <div className="col" style={{ gap: 2, fontSize: 12 }}>
                            {asset.content_text && <div>{asset.content_text}</div>}
                            <div className="muted" style={{ fontSize: 11 }}>
                              {asset.category && <span>カテゴリー: {asset.category} · </span>}
                              {asset.source_info && <span>{asset.source_info}</span>}
                              {asset.notes && <span> · {asset.notes}</span>}
                            </div>
                          </div>
                        </td>
                        <td className="mono" style={{ fontSize: 11.5 }}>
                          <div>
                            {asset.duration_ms != null ? formatDurationMs(asset.duration_ms) : '—'}
                          </div>
                          <div className="muted">
                            {asset.sample_rate ? `${Math.round(asset.sample_rate / 1000)}kHz` : ''}
                          </div>
                        </td>
                        <td>
                          <div className="col" style={{ gap: 4 }}>
                            {asset.is_missing ? (
                              <span className="badge badge-failed" style={{ width: 'fit-content' }}>
                                <AlertTriangle size={11} /> 欠損
                              </span>
                            ) : (
                              <span className="badge badge-adopted" style={{ width: 'fit-content' }}>
                                正常
                              </span>
                            )}
                            {asset.duplicate_count > 1 && (
                              <span className="badge badge-warning" style={{ width: 'fit-content' }}>
                                重複 {asset.duplicate_count}件
                              </span>
                            )}
                          </div>
                        </td>
                        <td>
                          <div className="row" style={{ gap: 4 }}>
                            <button
                              type="button"
                              className="small icon-btn"
                              title={asset.is_missing ? 'パス再設定・編集' : 'メタデータ編集'}
                              onClick={() => openEditAssetModal(asset)}
                            >
                              <Pencil size={12} />
                            </button>
                            <button
                              type="button"
                              className="small icon-btn"
                              title="フォルダを開く"
                              onClick={() => {
                                void api
                                  .openFolder(asset.file_path)
                                  .catch((err) =>
                                    onNotify(err instanceof Error ? err.message : String(err), true),
                                  );
                              }}
                            >
                              <FolderOpen size={12} />
                            </button>
                            <button
                              type="button"
                              className="small icon-btn"
                              title="台帳から削除（元ファイルは削除しません）"
                              onClick={() => void handleDeleteAsset(asset)}
                            >
                              <Trash2 size={12} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {/* Modal: Promote Take/Variant to Reference Audio */}
      <ModalDialog
        open={promoteTarget != null}
        title="生成済み音声を参照音声へ転用"
        onClose={() => setPromoteTarget(null)}
        maxWidth={520}
      >
        {promoteTarget && (
          <div className="col" style={{ gap: 12 }}>
            <div
              style={{
                padding: 10,
                borderRadius: 8,
                background: 'var(--bg-subtle)',
                fontSize: 12.5,
              }}
            >
              <div>
                <strong>{promoteTarget.character_name}</strong> · {promoteTarget.project_name}
              </div>
              <div style={{ marginTop: 4 }}>{promoteTarget.text}</div>
            </div>

            <label className="col" style={{ gap: 4 }}>
              <span className="field-label">管理方式</span>
              <select
                value={promoteStorageMode}
                onChange={(e) =>
                  setPromoteStorageMode(e.target.value as 'managed' | 'reference')
                }
              >
                <option value="managed">
                  管理コピー（user-data/assets/reference-audio/ へ安全に複製・おすすめ）
                </option>
                <option value="reference">参照のみ（元ファイルをコピーせずパス参照）</option>
              </select>
            </label>

            <label className="col" style={{ gap: 4 }}>
              <span className="field-label">同時に追加するキャラクタープリセット（任意）</span>
              <select
                value={promotePresetId}
                onChange={(e) => setPromotePresetId(e.target.value)}
              >
                <option value="">（台帳へ登録のみ・プリセットへは追加しない）</option>
                {allPresets.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="col" style={{ gap: 4 }}>
              <span className="field-label">メモ（任意）</span>
              <input
                type="text"
                value={promoteNotes}
                onChange={(e) => setPromoteNotes(e.target.value)}
                placeholder="例: 落ち着いたトーンの参照音声として転用"
              />
            </label>

            <div className="row" style={{ justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" onClick={() => setPromoteTarget(null)}>
                キャンセル
              </button>
              <button
                type="button"
                className="primary"
                disabled={promoting}
                onClick={() => void handleConfirmPromote()}
              >
                <Sparkles size={13} /> {promoting ? '転用中…' : '参照音声として登録'}
              </button>
            </div>
          </div>
        )}
      </ModalDialog>

      {/* Modal: Register Single External Asset */}
      <ModalDialog
        open={showRegisterModal}
        title="外部音声・参照音声ファイルを台帳へ登録"
        onClose={() => setShowRegisterModal(false)}
        maxWidth={540}
      >
        <div className="col" style={{ gap: 10 }}>
          <div className="col" style={{ gap: 4 }}>
            <span className="field-label">音声ファイルパス（WAV / FLAC / MP3 等）</span>
            <div className="row" style={{ gap: 6 }}>
              <input
                type="text"
                value={regFilePath}
                onChange={(e) => setRegFilePath(e.target.value)}
                placeholder="例: C:\VoiceAssets\speaker_a_ref.wav"
                style={{ flex: 1 }}
              />
              <button type="button" onClick={() => void handlePickSingleFile()}>
                ファイル選択
              </button>
            </div>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">キャラクター（任意）</span>
              <select value={regCharId} onChange={(e) => setRegCharId(e.target.value)}>
                <option value="">未割当</option>
                {characters.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">素材種別</span>
              <select value={regAssetType} onChange={(e) => setRegAssetType(e.target.value)}>
                <option value="reference">参照音声</option>
                <option value="external_voice">外部音声素材</option>
                <option value="sfx">効果音 / SE</option>
                <option value="other">その他</option>
              </select>
            </label>
          </div>
          <label className="col" style={{ gap: 4 }}>
            <span className="field-label">管理方式</span>
            <select
              value={regStorageMode}
              onChange={(e) => setRegStorageMode(e.target.value as 'reference' | 'managed')}
            >
              <option value="reference">参照のみ（元ファイルをコピーせずパスを記録）</option>
              <option value="managed">管理コピー（user-data/assets/reference-audio/ へ複製）</option>
            </select>
          </label>
          <label className="col" style={{ gap: 4 }}>
            <span className="field-label">発話内容・説明（任意）</span>
            <input
              type="text"
              value={regContentText}
              onChange={(e) => setRegContentText(e.target.value)}
              placeholder="例: なるほどね！"
            />
          </label>
          <div className="row" style={{ gap: 8 }}>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">カテゴリー（任意）</span>
              <input
                type="text"
                value={regCategory}
                onChange={(e) => setRegCategory(e.target.value)}
                placeholder="例: 相づち"
              />
            </label>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">メモ（任意）</span>
              <input
                type="text"
                value={regNotes}
                onChange={(e) => setRegNotes(e.target.value)}
              />
            </label>
          </div>
          <div className="row" style={{ justifyContent: 'flex-end', gap: 8, marginTop: 4 }}>
            <button type="button" onClick={() => setShowRegisterModal(false)}>
              キャンセル
            </button>
            <button
              type="button"
              className="primary"
              disabled={registering}
              onClick={() => void handleRegisterAsset()}
            >
              {registering ? '登録中…' : '台帳へ登録'}
            </button>
          </div>
        </div>
      </ModalDialog>

      {/* Modal: Scan Folder Bulk Register */}
      <ModalDialog
        open={showScanModal}
        title="フォルダ内の音声ファイルを一括登録"
        onClose={() => setShowScanModal(false)}
        maxWidth={540}
      >
        <div className="col" style={{ gap: 10 }}>
          <p className="muted" style={{ fontSize: 12, margin: 0 }}>
            指定フォルダ内の音声ファイル（WAV / FLAC / MP3 / M4A / OGG / OPUS）をスキャンして台帳へ登録します。元ファイルは変更・移動しません。
          </p>
          <div className="col" style={{ gap: 4 }}>
            <span className="field-label">対象フォルダ</span>
            <div className="row" style={{ gap: 6 }}>
              <input
                type="text"
                value={scanFolderPath}
                onChange={(e) => setScanFolderPath(e.target.value)}
                placeholder="例: C:\VoiceAssets\References"
                style={{ flex: 1 }}
              />
              <button type="button" onClick={() => void handlePickScanFolder()}>
                フォルダ選択
              </button>
            </div>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">キャラクター（任意）</span>
              <select value={scanCharId} onChange={(e) => setScanCharId(e.target.value)}>
                <option value="">未割当</option>
                {characters.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">素材種別</span>
              <select value={scanAssetType} onChange={(e) => setScanAssetType(e.target.value)}>
                <option value="reference">参照音声</option>
                <option value="external_voice">外部音声素材</option>
                <option value="sfx">効果音 / SE</option>
                <option value="other">その他</option>
              </select>
            </label>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">管理方式</span>
              <select
                value={scanStorageMode}
                onChange={(e) => setScanStorageMode(e.target.value as 'reference' | 'managed')}
              >
                <option value="reference">参照のみ</option>
                <option value="managed">管理コピー</option>
              </select>
            </label>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">カテゴリー（任意）</span>
              <input
                type="text"
                value={scanCategory}
                onChange={(e) => setScanCategory(e.target.value)}
              />
            </label>
          </div>
          <div className="row" style={{ gap: 16 }}>
            <label className="row" style={{ gap: 5, fontSize: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={scanRecursive}
                onChange={(e) => setScanRecursive(e.target.checked)}
              />
              サブフォルダも含める
            </label>
            <label className="row" style={{ gap: 5, fontSize: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={scanSkipDup}
                onChange={(e) => setScanSkipDup(e.target.checked)}
              />
              同一内容（SHA-256一致）の重複をスキップ
            </label>
          </div>
          <div className="row" style={{ justifyContent: 'flex-end', gap: 8, marginTop: 4 }}>
            <button type="button" onClick={() => setShowScanModal(false)}>
              キャンセル
            </button>
            <button
              type="button"
              className="primary"
              disabled={scanning}
              onClick={() => void handleScanFolder()}
            >
              {scanning ? 'スキャン中…' : '一括登録を実行'}
            </button>
          </div>
        </div>
      </ModalDialog>

      {/* Modal: Edit / Relink Asset */}
      <ModalDialog
        open={editAsset != null}
        title="音声素材メタデータ編集 / パス再設定"
        onClose={() => setEditAsset(null)}
        maxWidth={540}
      >
        {editAsset && (
          <div className="col" style={{ gap: 10 }}>
            <div className="col" style={{ gap: 4 }}>
              <span className="field-label">ファイルパス（欠損時は再指定できます）</span>
              <div className="row" style={{ gap: 6 }}>
                <input
                  type="text"
                  value={editFilePath}
                  onChange={(e) => setEditFilePath(e.target.value)}
                  style={{ flex: 1 }}
                />
                <button type="button" onClick={() => void handleRelinkPick()}>
                  ファイル再選択
                </button>
              </div>
            </div>
            <div className="row" style={{ gap: 8 }}>
              <label className="col" style={{ gap: 4, flex: 1 }}>
                <span className="field-label">キャラクター</span>
                <select value={editCharId} onChange={(e) => setEditCharId(e.target.value)}>
                  <option value="">未割当</option>
                  {characters.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="col" style={{ gap: 4, flex: 1 }}>
                <span className="field-label">素材種別</span>
                <select value={editAssetType} onChange={(e) => setEditAssetType(e.target.value)}>
                  <option value="reference">参照音声</option>
                  <option value="external_voice">外部音声素材</option>
                  <option value="sfx">効果音 / SE</option>
                  <option value="other">その他</option>
                </select>
              </label>
            </div>
            <label className="col" style={{ gap: 4 }}>
              <span className="field-label">発話内容</span>
              <input
                type="text"
                value={editContentText}
                onChange={(e) => setEditContentText(e.target.value)}
              />
            </label>
            <div className="row" style={{ gap: 8 }}>
              <label className="col" style={{ gap: 4, flex: 1 }}>
                <span className="field-label">カテゴリー</span>
                <input
                  type="text"
                  value={editCategory}
                  onChange={(e) => setEditCategory(e.target.value)}
                />
              </label>
              <label className="col" style={{ gap: 4, flex: 1 }}>
                <span className="field-label">感情</span>
                <input
                  type="text"
                  value={editEmotion}
                  onChange={(e) => setEditEmotion(e.target.value)}
                />
              </label>
            </div>
            <label className="col" style={{ gap: 4 }}>
              <span className="field-label">メモ</span>
              <input
                type="text"
                value={editNotes}
                onChange={(e) => setEditNotes(e.target.value)}
              />
            </label>
            <div className="row" style={{ justifyContent: 'flex-end', gap: 8, marginTop: 4 }}>
              <button type="button" onClick={() => setEditAsset(null)}>
                キャンセル
              </button>
              <button
                type="button"
                className="primary"
                disabled={savingAsset}
                onClick={() => void handleSaveAssetEdit()}
              >
                {savingAsset ? '保存中…' : '変更を保存'}
              </button>
            </div>
          </div>
        )}
      </ModalDialog>
    </div>
  );
}
