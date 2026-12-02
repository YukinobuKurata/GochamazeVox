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
import { useI18n } from '../i18n';
import type {
  AudioAsset,
  AudioAssetVerifyResponse,
  Character,
  LibraryAudioItem,
  Project,
} from '../types/api';
import { formatDurationMs, getReviewStatusMeta } from '../utils/format';
import { ModalDialog } from './ui/ModalDialog';
import { RubyText } from './ui/RubyText';

interface LibraryViewProps {
  projects: Project[];
  characters: Character[];
  onRefreshCharacters: () => Promise<void>;
  onNotify: (msg: string, isError?: boolean, action?: { label: string; onClick: () => void }) => void;
}

export function LibraryView({
  projects,
  characters,
  onRefreshCharacters,
  onNotify,
}: LibraryViewProps) {
  const { locale, t, td } = useI18n();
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
          ? t('library.toast.promotedWithPreset', { preset: res.updated_preset.name })
          : t('library.toast.promotedAsset', { filename: res.asset.filename }),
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
      const res = await api.nativePick('audio', null, t('library.dialog.pickAudio'));
      if (!res.cancelled && res.path) {
        setRegFilePath(res.path);
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleRegisterAsset = async () => {
    if (!regFilePath.trim()) {
      onNotify(t('library.toast.requireFilePath'), true);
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
          ? t('library.toast.dupExistingNote', { count: res.duplicate_existing.length })
          : '';
      onNotify(
        t('library.toast.registeredAsset', { filename: res.asset.filename, dupNote }),
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setRegistering(false);
    }
  };

  const handlePickScanFolder = async () => {
    try {
      const res = await api.nativePick('directory', null, t('library.dialog.pickFolder'));
      if (!res.cancelled && res.path) {
        setScanFolderPath(res.path);
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleScanFolder = async () => {
    if (!scanFolderPath.trim()) {
      onNotify(t('library.toast.requireFolderPath'), true);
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
        t('library.toast.scanComplete', {
          registered: res.registered_count,
          skipped: res.skipped_count,
          errors: res.error_count,
          scanned: res.scanned_files,
        }),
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
        t('library.toast.verifyComplete', {
          total: res.total_assets,
          missing: res.missing_count,
          dupGroups: res.duplicate_group_count,
        }),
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
      const res = await api.nativePick(
        'audio',
        editFilePath || null,
        t('library.dialog.relinkAudio'),
      );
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
      onNotify(t('library.toast.metadataUpdated'));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setSavingAsset(false);
    }
  };

  const handleDeleteAsset = async (asset: AudioAsset) => {
    if (!window.confirm(t('library.confirm.deleteAsset', { filename: asset.filename }))) {
      return;
    }
    try {
      await api.deleteAudioAsset(asset.id);
      await loadAssets();
      onNotify(t('library.toast.assetDeleted', { filename: asset.filename }));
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
            <Library size={16} /> {t('library.title')}
          </h2>
          <div className="segmented-control" role="tablist" aria-label={t('library.tabListAria')}>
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
              <AudioLines size={13} /> {t('library.tab.generated')}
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
              <Link2 size={13} /> {t('library.tab.assets', { count: assets.length })}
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
              <RefreshCw size={12} /> {t('library.action.reload')}
            </button>
          ) : (
            <>
              <button
                type="button"
                className="small primary"
                onClick={() => setShowRegisterModal(true)}
              >
                <Plus size={12} /> {t('library.action.registerSingle')}
              </button>
              <button type="button" className="small" onClick={() => setShowScanModal(true)}>
                <FolderPlus size={12} /> {t('library.action.scanFolder')}
              </button>
              <button
                type="button"
                className="small"
                disabled={verifying}
                onClick={() => void handleVerifyAssets()}
              >
                <ShieldCheck size={12} /> {t('library.action.verifyAssets')}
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
                placeholder={t('library.gen.searchPlaceholder')}
                value={libQuery}
                onChange={(e) => setLibQuery(e.target.value)}
                style={{ width: '100%' }}
              />
            </div>
            <select
              aria-label={t('library.filter.characterAria')}
              value={libCharId}
              onChange={(e) => setLibCharId(e.target.value)}
            >
              <option value="">{t('library.filter.allCharacters')}</option>
              {characters.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <select
              aria-label={t('library.filter.projectAria')}
              value={libProjectId}
              onChange={(e) => setLibProjectId(e.target.value)}
            >
              <option value="">{t('library.filter.allProjects')}</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <select
              aria-label={t('library.filter.categoryAria')}
              value={libCategory}
              onChange={(e) => setLibCategory(e.target.value)}
            >
              <option value="">{t('library.filter.allCategories')}</option>
              {libCategories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
            <select
              aria-label={t('library.filter.audioKindAria')}
              value={libAudioKind}
              onChange={(e) => setLibAudioKind(e.target.value as 'all' | 'take' | 'variant')}
            >
              <option value="all">{t('library.filter.kindAll')}</option>
              <option value="take">{t('library.filter.kindTake')}</option>
              <option value="variant">{t('library.filter.kindVariant')}</option>
            </select>
            <select
              aria-label={t('library.filter.reviewStatusAria')}
              value={libReviewStatus}
              onChange={(e) => setLibReviewStatus(e.target.value)}
            >
              <option value="">{t('library.filter.allStatuses')}</option>
              <option value="adopted">{t('status.review.adopted')}</option>
              <option value="unreviewed">{t('status.review.unreviewed')}</option>
              <option value="hold">{t('status.review.hold')}</option>
              <option value="needs_retake">{t('status.review.needs_retake')}</option>
              <option value="rejected">{t('status.review.rejected')}</option>
            </select>
            <label className="row" style={{ gap: 4, fontSize: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={libAdoptedOnly}
                onChange={(e) => setLibAdoptedOnly(e.target.checked)}
              />
              {t('library.filter.adoptedOnly')}
            </label>
            <div className="row" style={{ gap: 4, fontSize: 11.5 }}>
              <span className="muted">{t('library.filter.durationLabel')}</span>
              <input
                type="number"
                step="0.5"
                min="0"
                placeholder={t('library.filter.minSecPlaceholder')}
                value={libMinSec}
                onChange={(e) => setLibMinSec(e.target.value)}
                style={{ width: 64 }}
              />
              <span className="muted">{t('library.filter.rangeSep')}</span>
              <input
                type="number"
                step="0.5"
                min="0"
                placeholder={t('library.filter.maxSecPlaceholder')}
                value={libMaxSec}
                onChange={(e) => setLibMaxSec(e.target.value)}
                style={{ width: 64 }}
              />
            </div>
            <span className="muted mono" style={{ fontSize: 11.5, marginLeft: 'auto' }}>
              {libLoading
                ? t('library.gen.searching')
                : t('library.gen.countSummary', { shown: libItems.length, total: libTotal })}
            </span>
          </div>

          {/* Results Table */}
          <div style={{ flex: 1, overflow: 'auto' }}>
            {libItems.length === 0 ? (
              <div className="empty-state" style={{ padding: 36 }}>
                <p className="muted">
                  {libLoading
                    ? t('library.gen.loading')
                    : libAdoptedOnly
                      ? t('library.gen.emptyAdopted')
                      : t('library.gen.emptyAll')}
                </p>
              </div>
            ) : (
              <table className="data-table">
                <thead>
                  <tr>
                    <th style={{ width: 46 }}>{t('library.col.audition')}</th>
                    <th style={{ width: 120 }}>{t('library.col.characterKind')}</th>
                    <th style={{ width: 170 }}>{t('library.col.projectId')}</th>
                    <th>{t('library.col.textNotes')}</th>
                    <th style={{ width: 110 }}>{t('library.col.durationSpeed')}</th>
                    <th style={{ width: 110 }}>{t('library.col.statusReuse')}</th>
                    <th style={{ width: 180 }}>{t('library.col.actions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {libItems.map((it) => {
                    const isPlaying = playingKey === it.item_key;
                    const streamUrl = audioStreamUrl({
                      audioType: it.audio_type,
                      audioId: it.audio_id,
                    });
                    const rev = getReviewStatusMeta(it.review_status, locale);
                    return (
                      <tr key={it.item_key}>
                        <td>
                          <button
                            type="button"
                            className={`small icon-btn ${isPlaying ? 'primary' : ''}`}
                            disabled={!it.file_exists}
                            title={
                              it.file_exists
                                ? t('library.col.audition')
                                : t('library.tooltip.fileNotFoundDisk')
                            }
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
                                  ? it.post_speed
                                    ? t('library.badge.variantSpeed', {
                                        speed: it.post_speed.toFixed(2),
                                      })
                                    : t('library.badge.variant')
                                  : t('library.badge.takeNum', { num: it.take_number })}
                              </span>
                              {it.is_adopted && (
                                <span className="badge badge-adopted">
                                  <Star size={10} /> {t('status.review.adopted')}
                                </span>
                              )}
                            </div>
                          </div>
                        </td>
                        <td>
                          <div className="col" style={{ gap: 2 }}>
                            <span style={{ fontSize: 12, fontWeight: 500 }}>{it.project_name}</span>
                            <span className="mono muted" style={{ fontSize: 11 }}>
                              {it.external_id || t('library.gen.noId')}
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
                                {it.notes && (
                                  <span>{t('library.gen.notesPrefix', { notes: it.notes })}</span>
                                )}
                              </div>
                            )}
                            {!it.file_exists && (
                              <span className="badge badge-failed" style={{ width: 'fit-content' }}>
                                <AlertTriangle size={11} /> {t('library.badge.fileMissing')}
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="mono" style={{ fontSize: 11.5 }}>
                          <div>{formatDurationMs(it.duration_ms, locale)}</div>
                          <div className="muted">{it.speed.toFixed(2)}x</div>
                        </td>
                        <td>
                          <div className="col" style={{ gap: 4 }}>
                            <span className={`badge ${rev.badgeClass}`} style={{ width: 'fit-content' }}>
                              {rev.label}
                            </span>
                            {it.reuse_count > 0 && (
                              <span className="badge" style={{ width: 'fit-content' }}>
                                <Link2 size={10} />{' '}
                                {t('library.badge.reuseCount', { count: it.reuse_count })}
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
                              title={t('library.tooltip.promote')}
                              onClick={() => openPromoteModal(it)}
                            >
                              <Sparkles size={12} /> {t('library.action.promote')}
                            </button>
                            <button
                              type="button"
                              className="small icon-btn"
                              title={t('audio.openInExplorer')}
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
                  {t('library.verify.summary', {
                    total: verifyResult.total_assets,
                    missing: verifyResult.missing_count,
                    groups: verifyResult.duplicate_group_count,
                  })}
                </span>
              </div>
              <button
                type="button"
                className="small ghost"
                onClick={() => setVerifyResult(null)}
              >
                {t('common.close')}
              </button>
            </div>
          )}

          {/* Asset Filter Bar */}
          <div className="row" style={{ flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
            <div className="row" style={{ gap: 4, flex: '1 1 220px', maxWidth: 320 }}>
              <Search size={13} className="muted" />
              <input
                type="search"
                placeholder={t('library.assets.searchPlaceholder')}
                value={assetQuery}
                onChange={(e) => setAssetQuery(e.target.value)}
                style={{ width: '100%' }}
              />
            </div>
            <select
              aria-label={t('library.filter.characterAria')}
              value={assetCharId}
              onChange={(e) => setAssetCharId(e.target.value)}
            >
              <option value="">{t('library.filter.allCharacters')}</option>
              {characters.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <select
              aria-label={t('library.assets.typeFilterAria')}
              value={assetTypeFilter}
              onChange={(e) => setAssetTypeFilter(e.target.value)}
            >
              <option value="">{t('library.assets.allTypes')}</option>
              <option value="reference">{t('library.assetType.reference')}</option>
              <option value="external_voice">{t('library.assetType.external_voice')}</option>
              <option value="sfx">{t('library.assetType.sfx')}</option>
              <option value="other">{t('library.assetType.other')}</option>
            </select>
            <label className="row" style={{ gap: 4, fontSize: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={assetMissingOnly}
                onChange={(e) => setAssetMissingOnly(e.target.checked)}
              />
              {t('library.assets.missingOnly')}
            </label>
            <span className="muted mono" style={{ fontSize: 11.5, marginLeft: 'auto' }}>
              {assetsLoading
                ? t('library.assets.loading')
                : t('common.countItems', { count: assets.length })}
            </span>
          </div>

          <div style={{ flex: 1, overflow: 'auto' }}>
            {assets.length === 0 ? (
              <div className="empty-state" style={{ padding: 36 }}>
                <p className="muted">{t('library.assets.empty')}</p>
              </div>
            ) : (
              <table className="data-table">
                <thead>
                  <tr>
                    <th style={{ width: 46 }}>{t('library.col.audition')}</th>
                    <th>{t('library.assets.col.filePath')}</th>
                    <th style={{ width: 130 }}>{t('library.col.characterKind')}</th>
                    <th>{t('library.assets.col.contentNotes')}</th>
                    <th style={{ width: 100 }}>{t('library.assets.col.durationFormat')}</th>
                    <th style={{ width: 120 }}>{t('library.assets.col.status')}</th>
                    <th style={{ width: 140 }}>{t('library.col.actions')}</th>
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
                            title={
                              asset.file_exists
                                ? t('library.col.audition')
                                : t('library.tooltip.fileNotFound')
                            }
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
                              {asset.character_name || t('library.assets.unassignedParen')}
                            </span>
                            <div className="row" style={{ gap: 4, flexWrap: 'wrap' }}>
                              <span className="badge">
                                {td(`library.assetType.${asset.asset_type}`, asset.asset_type)}
                              </span>
                              <span className="badge">
                                {asset.storage_mode === 'managed'
                                  ? t('library.storage.managed')
                                  : t('library.storage.reference')}
                              </span>
                            </div>
                          </div>
                        </td>
                        <td>
                          <div className="col" style={{ gap: 2, fontSize: 12 }}>
                            {asset.content_text && <div>{asset.content_text}</div>}
                            <div className="muted" style={{ fontSize: 11 }}>
                              {asset.category && (
                                <span>
                                  {t('library.assets.categoryPrefix', { category: asset.category })}
                                </span>
                              )}
                              {asset.source_info && <span>{asset.source_info}</span>}
                              {asset.notes && <span> · {asset.notes}</span>}
                            </div>
                          </div>
                        </td>
                        <td className="mono" style={{ fontSize: 11.5 }}>
                          <div>
                            {asset.duration_ms != null
                              ? formatDurationMs(asset.duration_ms, locale)
                              : '—'}
                          </div>
                          <div className="muted">
                            {asset.sample_rate ? `${Math.round(asset.sample_rate / 1000)}kHz` : ''}
                          </div>
                        </td>
                        <td>
                          <div className="col" style={{ gap: 4 }}>
                            {asset.is_missing ? (
                              <span className="badge badge-failed" style={{ width: 'fit-content' }}>
                                <AlertTriangle size={11} /> {t('library.badge.missing')}
                              </span>
                            ) : (
                              <span className="badge badge-adopted" style={{ width: 'fit-content' }}>
                                {t('library.badge.ok')}
                              </span>
                            )}
                            {asset.duplicate_count > 1 && (
                              <span className="badge badge-warning" style={{ width: 'fit-content' }}>
                                {t('library.badge.duplicateCount', { count: asset.duplicate_count })}
                              </span>
                            )}
                          </div>
                        </td>
                        <td>
                          <div className="row" style={{ gap: 4 }}>
                            <button
                              type="button"
                              className="small icon-btn"
                              title={
                                asset.is_missing
                                  ? t('library.tooltip.relinkEdit')
                                  : t('library.tooltip.editMeta')
                              }
                              onClick={() => openEditAssetModal(asset)}
                            >
                              <Pencil size={12} />
                            </button>
                            <button
                              type="button"
                              className="small icon-btn"
                              title={t('common.openFolder')}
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
                              title={t('library.tooltip.deleteAsset')}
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
        title={t('library.promote.title')}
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
              <span className="field-label">{t('library.field.storageMode')}</span>
              <select
                value={promoteStorageMode}
                onChange={(e) =>
                  setPromoteStorageMode(e.target.value as 'managed' | 'reference')
                }
              >
                <option value="managed">{t('library.promote.storageManaged')}</option>
                <option value="reference">{t('library.promote.storageReference')}</option>
              </select>
            </label>

            <label className="col" style={{ gap: 4 }}>
              <span className="field-label">{t('library.promote.presetLabel')}</span>
              <select
                value={promotePresetId}
                onChange={(e) => setPromotePresetId(e.target.value)}
              >
                <option value="">{t('library.promote.presetNone')}</option>
                {allPresets.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="col" style={{ gap: 4 }}>
              <span className="field-label">{t('library.field.notesOptional')}</span>
              <input
                type="text"
                value={promoteNotes}
                onChange={(e) => setPromoteNotes(e.target.value)}
                placeholder={t('library.promote.notesPlaceholder')}
              />
            </label>

            <div className="row" style={{ justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" onClick={() => setPromoteTarget(null)}>
                {t('common.cancel')}
              </button>
              <button
                type="button"
                className="primary"
                disabled={promoting}
                onClick={() => void handleConfirmPromote()}
              >
                <Sparkles size={13} />{' '}
                {promoting ? t('library.promote.submitting') : t('library.promote.submit')}
              </button>
            </div>
          </div>
        )}
      </ModalDialog>

      {/* Modal: Register Single External Asset */}
      <ModalDialog
        open={showRegisterModal}
        title={t('library.register.title')}
        onClose={() => setShowRegisterModal(false)}
        maxWidth={540}
      >
        <div className="col" style={{ gap: 10 }}>
          <div className="col" style={{ gap: 4 }}>
            <span className="field-label">{t('library.register.filePathLabel')}</span>
            <div className="row" style={{ gap: 6 }}>
              <input
                type="text"
                value={regFilePath}
                onChange={(e) => setRegFilePath(e.target.value)}
                placeholder={t('library.register.filePathPlaceholder')}
                style={{ flex: 1 }}
              />
              <button type="button" onClick={() => void handlePickSingleFile()}>
                {t('library.register.pickFile')}
              </button>
            </div>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">{t('library.field.characterOptional')}</span>
              <select value={regCharId} onChange={(e) => setRegCharId(e.target.value)}>
                <option value="">{t('library.field.unassigned')}</option>
                {characters.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">{t('library.field.assetType')}</span>
              <select value={regAssetType} onChange={(e) => setRegAssetType(e.target.value)}>
                <option value="reference">{t('library.assetType.reference')}</option>
                <option value="external_voice">{t('library.assetType.external_voice')}</option>
                <option value="sfx">{t('library.assetType.sfx')}</option>
                <option value="other">{t('library.assetType.other')}</option>
              </select>
            </label>
          </div>
          <label className="col" style={{ gap: 4 }}>
            <span className="field-label">{t('library.field.storageMode')}</span>
            <select
              value={regStorageMode}
              onChange={(e) => setRegStorageMode(e.target.value as 'reference' | 'managed')}
            >
              <option value="reference">{t('library.register.storageReference')}</option>
              <option value="managed">{t('library.register.storageManaged')}</option>
            </select>
          </label>
          <label className="col" style={{ gap: 4 }}>
            <span className="field-label">{t('library.register.contentLabel')}</span>
            <input
              type="text"
              value={regContentText}
              onChange={(e) => setRegContentText(e.target.value)}
              placeholder={t('library.register.contentPlaceholder')}
            />
          </label>
          <div className="row" style={{ gap: 8 }}>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">{t('library.field.categoryOptional')}</span>
              <input
                type="text"
                value={regCategory}
                onChange={(e) => setRegCategory(e.target.value)}
                placeholder={t('library.register.categoryPlaceholder')}
              />
            </label>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">{t('library.field.notesOptional')}</span>
              <input
                type="text"
                value={regNotes}
                onChange={(e) => setRegNotes(e.target.value)}
              />
            </label>
          </div>
          <div className="row" style={{ justifyContent: 'flex-end', gap: 8, marginTop: 4 }}>
            <button type="button" onClick={() => setShowRegisterModal(false)}>
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className="primary"
              disabled={registering}
              onClick={() => void handleRegisterAsset()}
            >
              {registering ? t('library.register.submitting') : t('library.register.submit')}
            </button>
          </div>
        </div>
      </ModalDialog>

      {/* Modal: Scan Folder Bulk Register */}
      <ModalDialog
        open={showScanModal}
        title={t('library.scan.title')}
        onClose={() => setShowScanModal(false)}
        maxWidth={540}
      >
        <div className="col" style={{ gap: 10 }}>
          <p className="muted" style={{ fontSize: 12, margin: 0 }}>
            {t('library.scan.desc')}
          </p>
          <div className="col" style={{ gap: 4 }}>
            <span className="field-label">{t('library.scan.folderLabel')}</span>
            <div className="row" style={{ gap: 6 }}>
              <input
                type="text"
                value={scanFolderPath}
                onChange={(e) => setScanFolderPath(e.target.value)}
                placeholder={t('library.scan.folderPlaceholder')}
                style={{ flex: 1 }}
              />
              <button type="button" onClick={() => void handlePickScanFolder()}>
                {t('library.scan.pickFolder')}
              </button>
            </div>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">{t('library.field.characterOptional')}</span>
              <select value={scanCharId} onChange={(e) => setScanCharId(e.target.value)}>
                <option value="">{t('library.field.unassigned')}</option>
                {characters.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">{t('library.field.assetType')}</span>
              <select value={scanAssetType} onChange={(e) => setScanAssetType(e.target.value)}>
                <option value="reference">{t('library.assetType.reference')}</option>
                <option value="external_voice">{t('library.assetType.external_voice')}</option>
                <option value="sfx">{t('library.assetType.sfx')}</option>
                <option value="other">{t('library.assetType.other')}</option>
              </select>
            </label>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">{t('library.field.storageMode')}</span>
              <select
                value={scanStorageMode}
                onChange={(e) => setScanStorageMode(e.target.value as 'reference' | 'managed')}
              >
                <option value="reference">{t('library.storage.reference')}</option>
                <option value="managed">{t('library.storage.managed')}</option>
              </select>
            </label>
            <label className="col" style={{ gap: 4, flex: 1 }}>
              <span className="field-label">{t('library.field.categoryOptional')}</span>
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
              {t('library.scan.recursive')}
            </label>
            <label className="row" style={{ gap: 5, fontSize: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={scanSkipDup}
                onChange={(e) => setScanSkipDup(e.target.checked)}
              />
              {t('library.scan.skipDup')}
            </label>
          </div>
          <div className="row" style={{ justifyContent: 'flex-end', gap: 8, marginTop: 4 }}>
            <button type="button" onClick={() => setShowScanModal(false)}>
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className="primary"
              disabled={scanning}
              onClick={() => void handleScanFolder()}
            >
              {scanning ? t('library.scan.submitting') : t('library.scan.submit')}
            </button>
          </div>
        </div>
      </ModalDialog>

      {/* Modal: Edit / Relink Asset */}
      <ModalDialog
        open={editAsset != null}
        title={t('library.edit.title')}
        onClose={() => setEditAsset(null)}
        maxWidth={540}
      >
        {editAsset && (
          <div className="col" style={{ gap: 10 }}>
            <div className="col" style={{ gap: 4 }}>
              <span className="field-label">{t('library.edit.filePathLabel')}</span>
              <div className="row" style={{ gap: 6 }}>
                <input
                  type="text"
                  value={editFilePath}
                  onChange={(e) => setEditFilePath(e.target.value)}
                  style={{ flex: 1 }}
                />
                <button type="button" onClick={() => void handleRelinkPick()}>
                  {t('library.edit.relinkFile')}
                </button>
              </div>
            </div>
            <div className="row" style={{ gap: 8 }}>
              <label className="col" style={{ gap: 4, flex: 1 }}>
                <span className="field-label">{t('library.field.character')}</span>
                <select value={editCharId} onChange={(e) => setEditCharId(e.target.value)}>
                  <option value="">{t('library.field.unassigned')}</option>
                  {characters.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="col" style={{ gap: 4, flex: 1 }}>
                <span className="field-label">{t('library.field.assetType')}</span>
                <select value={editAssetType} onChange={(e) => setEditAssetType(e.target.value)}>
                  <option value="reference">{t('library.assetType.reference')}</option>
                  <option value="external_voice">{t('library.assetType.external_voice')}</option>
                  <option value="sfx">{t('library.assetType.sfx')}</option>
                  <option value="other">{t('library.assetType.other')}</option>
                </select>
              </label>
            </div>
            <label className="col" style={{ gap: 4 }}>
              <span className="field-label">{t('library.field.content')}</span>
              <input
                type="text"
                value={editContentText}
                onChange={(e) => setEditContentText(e.target.value)}
              />
            </label>
            <div className="row" style={{ gap: 8 }}>
              <label className="col" style={{ gap: 4, flex: 1 }}>
                <span className="field-label">{t('library.field.category')}</span>
                <input
                  type="text"
                  value={editCategory}
                  onChange={(e) => setEditCategory(e.target.value)}
                />
              </label>
              <label className="col" style={{ gap: 4, flex: 1 }}>
                <span className="field-label">{t('library.field.emotion')}</span>
                <input
                  type="text"
                  value={editEmotion}
                  onChange={(e) => setEditEmotion(e.target.value)}
                />
              </label>
            </div>
            <label className="col" style={{ gap: 4 }}>
              <span className="field-label">{t('library.field.notes')}</span>
              <input
                type="text"
                value={editNotes}
                onChange={(e) => setEditNotes(e.target.value)}
              />
            </label>
            <div className="row" style={{ justifyContent: 'flex-end', gap: 8, marginTop: 4 }}>
              <button type="button" onClick={() => setEditAsset(null)}>
                {t('common.cancel')}
              </button>
              <button
                type="button"
                className="primary"
                disabled={savingAsset}
                onClick={() => void handleSaveAssetEdit()}
              >
                {savingAsset ? t('library.edit.submitting') : t('library.edit.submit')}
              </button>
            </div>
          </div>
        )}
      </ModalDialog>
    </div>
  );
}
