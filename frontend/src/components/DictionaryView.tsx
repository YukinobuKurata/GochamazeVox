import { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Copy,
  Download,
  FileSpreadsheet,
  Mic,
  Pencil,
  Plus,
  Save,
  Search,
  Trash2,
  Upload,
} from 'lucide-react';
import { api, mediaUrl } from '../api/client';
import type {
  Character,
  DictionaryApplyResult,
  DictionaryConflictResponse,
  DictionaryEntry,
  DictionaryInfo,
  Project,
} from '../types/api';
import {
  buildDictionarySegments,
  buildTimestampedExportFilename,
  downloadJsonFile,
} from '../utils/format';
import { DictionaryImpactModal } from './ui/DictionaryImpactModal';
import { DictionaryImportModal } from './ui/DictionaryImportModal';
import { ModalDialog } from './ui/ModalDialog';
import { StudioAudioPlayer } from './ui/StudioAudioPlayer';

interface DictionaryViewProps {
  characters: Character[];
  projects?: Project[];
  selectedProjectId?: string | null;
  onNotify: (msg: string, isError?: boolean, action?: { label: string; onClick: () => void }) => void;
}

const SCOPE_LABELS: Record<string, string> = {
  global: '共通辞書 (全プロジェクト)',
  domain: '分野別辞書 (割当先のみ)',
  character: 'キャラ専用辞書 (プリセット割当)',
  project: 'プロジェクト専用辞書',
};

const SCOPE_SHORT: Record<string, string> = {
  global: '共通',
  domain: '分野別',
  character: 'キャラ専用',
  project: 'PJ専用',
};

function downloadTextFile(content: string, filename: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function DictionaryView({
  characters,
  projects = [],
  selectedProjectId = null,
  onNotify,
}: DictionaryViewProps) {
  const [dicts, setDicts] = useState<DictionaryInfo[]>([]);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [activeDictId, setActiveDictId] = useState<string | null>(null);
  const [entries, setEntries] = useState<DictionaryEntry[]>([]);

  // Quick-add entry form
  const [surface, setSurface] = useState('');
  const [reading, setReading] = useState('');
  const [category, setCategory] = useState('');
  const [matchType, setMatchType] = useState<'exact' | 'word_boundary' | 'case_insensitive'>('exact');
  const [priority, setPriority] = useState('100');
  const [notes, setNotes] = useState('');

  // Entry search, filters & bulk selection
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [checkedEntryIds, setCheckedEntryIds] = useState<Set<string>>(new Set());

  // Preview & context
  const [sampleText, setSampleText] = useState(
    '役小角は修験道の開祖とされ、上手の鏡板やLoRA・CUDAについて解説します。',
  );
  const [previewContextMode, setPreviewContextMode] = useState<'active_dict' | 'project_preset'>(
    'active_dict',
  );
  const [previewProjectId, setPreviewProjectId] = useState<string>(selectedProjectId ?? '');
  const [previewPresetId, setPreviewPresetId] = useState<string>('');
  const [previewResult, setPreviewResult] = useState<DictionaryApplyResult | null>(null);
  const [conflictInfo, setConflictInfo] = useState<DictionaryConflictResponse | null>(null);
  const [previewAudio, setPreviewAudio] = useState<string | null>(null);
  const [synthBusy, setSynthBusy] = useState(false);

  // Impact banner & modals
  const [pendingAffectedCount, setPendingAffectedCount] = useState(0);
  const [showImpactModal, setShowImpactModal] = useState(false);
  const [showImportModal, setShowImportModal] = useState(false);

  // Create / Edit dictionary modal
  const [dictModalMode, setDictModalMode] = useState<'create' | 'edit' | null>(null);
  const [dictFormName, setDictFormName] = useState('');
  const [dictFormScope, setDictFormScope] = useState<'global' | 'domain' | 'character' | 'project'>(
    'domain',
  );
  const [dictFormDesc, setDictFormDesc] = useState('');
  const [dictFormPriority, setDictFormPriority] = useState('100');
  const [dictFormEnabled, setDictFormEnabled] = useState(true);
  const [dictFormAssignProjectId, setDictFormAssignProjectId] = useState<string>('');
  const [dictFormAssignPresetId, setDictFormAssignPresetId] = useState<string>('');
  const [savingDict, setSavingDict] = useState(false);

  // Edit entry modal
  const [editingEntry, setEditingEntry] = useState<DictionaryEntry | null>(null);
  const [editSurface, setEditSurface] = useState('');
  const [editReading, setEditReading] = useState('');
  const [editCategory, setEditCategory] = useState('');
  const [editTagsText, setEditTagsText] = useState('');
  const [editPriority, setEditPriority] = useState('100');
  const [editMatchType, setEditMatchType] = useState<
    'exact' | 'word_boundary' | 'case_insensitive'
  >('exact');
  const [editNotes, setEditNotes] = useState('');
  const [editSource, setEditSource] = useState('');
  const [editSourceUrl, setEditSourceUrl] = useState('');
  const [editEnabled, setEditEnabled] = useState(true);
  const [savingEdit, setSavingEdit] = useState(false);

  const activeDict = dicts.find((d) => d.id === activeDictId) ?? null;

  const loadDicts = async (keepActive = true) => {
    const list = await api.listDictionaries(includeArchived);
    setDicts(list);
    if ((!keepActive || !activeDictId || !list.some((d) => d.id === activeDictId)) && list.length > 0) {
      setActiveDictId(list[0].id);
    }
  };

  const loadEntries = async (dictId: string | null) => {
    if (!dictId) {
      setEntries([]);
      return;
    }
    setEntries(await api.listDictionaryEntries(dictId));
    setCheckedEntryIds(new Set());
  };

  const runPreviewAndConflicts = async () => {
    try {
      const previewOpts =
        previewContextMode === 'project_preset'
          ? {
              project_id: previewProjectId || null,
              preset_id: previewPresetId || null,
            }
          : {
              dictionary_ids: activeDictId ? [activeDictId] : null,
            };
      const [prev, conf] = await Promise.all([
        api.previewDictionary(sampleText, true, previewOpts),
        api.listDictionaryConflicts(
          previewContextMode === 'project_preset'
            ? { project_id: previewProjectId || null, preset_id: previewPresetId || null }
            : { dictionary_id: activeDictId },
        ),
      ]);
      setPreviewResult(prev);
      setConflictInfo(conf);
    } catch {
      // ignore transient preview errors
    }
  };

  useEffect(() => {
    void loadDicts();
  }, [includeArchived]);

  useEffect(() => {
    void loadEntries(activeDictId);
  }, [activeDictId]);

  useEffect(() => {
    void runPreviewAndConflicts();
  }, [sampleText, entries, activeDictId, previewContextMode, previewProjectId, previewPresetId]);

  useEffect(() => {
    if (!previewPresetId && characters[0]?.presets[0]) {
      setPreviewPresetId(characters[0].presets[0].id);
    }
  }, [characters]);

  useEffect(() => {
    if (!previewProjectId && (selectedProjectId || projects[0]?.id)) {
      setPreviewProjectId(selectedProjectId ?? projects[0]?.id ?? '');
    }
  }, [selectedProjectId, projects]);

  const entryCategories = useMemo(() => {
    const set = new Set<string>();
    for (const e of entries) {
      if (e.category?.trim()) set.add(e.category.trim());
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b, 'ja'));
  }, [entries]);

  const filteredEntries = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return entries.filter((e) => {
      if (categoryFilter !== 'all' && (e.category || '').trim() !== categoryFilter) {
        return false;
      }
      if (!q) return true;
      return (
        e.surface.toLowerCase().includes(q) ||
        e.reading.toLowerCase().includes(q) ||
        (e.category || '').toLowerCase().includes(q) ||
        (e.notes || '').toLowerCase().includes(q) ||
        (e.tags || []).some((t) => t.toLowerCase().includes(q))
      );
    });
  }, [entries, searchQuery, categoryFilter]);

  const maybeUpdateImpactBanner = (affectedCount?: number) => {
    if (typeof affectedCount === 'number') {
      setPendingAffectedCount(affectedCount);
    }
  };

  // Create / Edit Dictionary
  const openCreateDictModal = () => {
    setDictModalMode('create');
    setDictFormName('');
    setDictFormScope('domain');
    setDictFormDesc('');
    setDictFormPriority('100');
    setDictFormEnabled(true);
    setDictFormAssignProjectId(selectedProjectId ?? '');
    setDictFormAssignPresetId(characters[0]?.presets[0]?.id ?? '');
  };

  const openEditDictModal = (d: DictionaryInfo) => {
    setDictModalMode('edit');
    setDictFormName(d.name);
    setDictFormScope(d.scope);
    setDictFormDesc(d.description);
    setDictFormPriority(String(d.priority));
    setDictFormEnabled(d.enabled);
  };

  const handleSaveDictModal = async () => {
    if (!dictFormName.trim()) {
      onNotify('辞書名を入力してください。', true);
      return;
    }
    setSavingDict(true);
    try {
      if (dictModalMode === 'create') {
        const created = await api.createDictionary({
          name: dictFormName.trim(),
          scope: dictFormScope,
          description: dictFormDesc.trim(),
          priority: Number(dictFormPriority) || 100,
          enabled: dictFormEnabled,
          assign_project_id:
            (dictFormScope === 'domain' || dictFormScope === 'project') && dictFormAssignProjectId
              ? dictFormAssignProjectId
              : null,
          assign_preset_id:
            dictFormScope === 'character' && dictFormAssignPresetId ? dictFormAssignPresetId : null,
        });
        await loadDicts();
        setActiveDictId(created.id);
        setDictModalMode(null);
        onNotify(`辞書「${created.name}」を作成しました。`);
      } else if (dictModalMode === 'edit' && activeDict) {
        const updated = await api.updateDictionary(activeDict.id, {
          name: dictFormName.trim(),
          scope: dictFormScope,
          description: dictFormDesc.trim(),
          priority: Number(dictFormPriority) || 100,
          enabled: dictFormEnabled,
        });
        maybeUpdateImpactBanner(updated.impact_summary?.affected_count);
        await loadDicts();
        setDictModalMode(null);
        onNotify(`辞書「${updated.name}」を更新しました。`);
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setSavingDict(false);
    }
  };

  const handleDuplicateDict = async () => {
    if (!activeDict) return;
    try {
      const dup = await api.duplicateDictionary(activeDict.id);
      await loadDicts();
      setActiveDictId(dup.id);
      onNotify(`辞書を複製しました（「${dup.name}」）。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleDeleteDict = async () => {
    if (!activeDict) return;
    if (!window.confirm(`辞書「${activeDict.name}」（${activeDict.entry_count}項目）を削除しますか？`)) {
      return;
    }
    try {
      await api.deleteDictionary(activeDict.id);
      await loadDicts(false);
      onNotify(`辞書「${activeDict.name}」を削除しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  // Entry CRUD & Bulk
  const openEditEntryModal = (entry: DictionaryEntry) => {
    setEditingEntry(entry);
    setEditSurface(entry.surface);
    setEditReading(entry.reading);
    setEditCategory(entry.category ?? '');
    setEditTagsText((entry.tags ?? []).join(', '));
    setEditPriority(String(entry.priority ?? 100));
    setEditMatchType(entry.match_type);
    setEditNotes(entry.notes ?? '');
    setEditSource(entry.source ?? '');
    setEditSourceUrl(entry.source_url ?? '');
    setEditEnabled(entry.enabled);
  };

  const handleSaveEditEntry = async () => {
    if (!editingEntry) return;
    if (!editSurface.trim() || !editReading.trim()) {
      onNotify('変換対象の表記と読み上げ用表記を入力してください。', true);
      return;
    }
    setSavingEdit(true);
    try {
      const updated = await api.updateDictionaryEntry(editingEntry.id, {
        surface: editSurface.trim(),
        reading: editReading.trim(),
        category: editCategory.trim(),
        tags: editTagsText
          .split(/[,、;]+/)
          .map((t) => t.trim())
          .filter(Boolean),
        priority: Number(editPriority) || 100,
        match_type: editMatchType,
        notes: editNotes.trim(),
        source: editSource.trim(),
        source_url: editSourceUrl.trim(),
        enabled: editEnabled,
      });
      maybeUpdateImpactBanner(updated.impact_summary?.affected_count);
      setEditingEntry(null);
      await loadEntries(activeDictId);
      await loadDicts();
      onNotify('辞書項目を更新しました。');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setSavingEdit(false);
    }
  };

  const handleAddEntry = async () => {
    if (!activeDictId || !surface.trim() || !reading.trim()) {
      onNotify('変換対象の表記と読み上げ用表記を入力してください。', true);
      return;
    }
    try {
      const created = await api.createDictionaryEntry(activeDictId, {
        surface: surface.trim(),
        reading: reading.trim(),
        category: category.trim(),
        priority: Number(priority) || 100,
        match_type: matchType,
        notes: notes.trim(),
      });
      maybeUpdateImpactBanner(created.impact_summary?.affected_count);
      setSurface('');
      setReading('');
      setNotes('');
      await loadEntries(activeDictId);
      await loadDicts();
      onNotify('辞書項目を登録しました。');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleBulkEntryAction = async (action: 'enable' | 'disable' | 'delete') => {
    if (!activeDictId || checkedEntryIds.size === 0) return;
    if (action === 'delete' && !window.confirm(`選択した ${checkedEntryIds.size} 件の辞書項目を削除しますか？`)) {
      return;
    }
    try {
      const res = await api.bulkUpdateDictionaryEntries(activeDictId, {
        entry_ids: Array.from(checkedEntryIds),
        action,
      });
      maybeUpdateImpactBanner(res.impact_summary?.affected_count);
      await loadEntries(activeDictId);
      await loadDicts();
      onNotify(`選択した ${res.updated_count} 件を一括処理しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleSynthesizePreview = async () => {
    if (!sampleText.trim()) return;
    setSynthBusy(true);
    try {
      const res = await api.previewSynthesize({
        text: sampleText,
        preset_id: previewPresetId || null,
        apply_dictionary: true,
      });
      setPreviewAudio(res.file_path);
      onNotify(`辞書適用テキストで試し読み音声を生成しました（${(res.duration_ms / 1000).toFixed(2)}秒）。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setSynthBusy(false);
    }
  };

  const handleExportDictionaryJson = async (all: boolean) => {
    try {
      const data = all
        ? await api.exportAllDictionaries()
        : activeDictId
          ? await api.exportDictionary(activeDictId)
          : null;
      if (!data) return;
      const filename = buildTimestampedExportFilename(
        all ? 'all-dictionaries' : (activeDict?.name ?? 'dictionary'),
        '.irodori-dictionary.json',
        all ? 'all-dictionaries' : 'dictionary',
      );
      try {
        const res = await api.saveJsonDialog(
          'dictionaries',
          filename,
          data,
          all ? '全読み上げ辞書 JSON を保存' : '読み上げ辞書 JSON を保存',
        );
        if (res.cancelled) return;
        onNotify(
          `読み上げ辞書 JSON を保存しました（${res.saved_path}）。`,
          false,
          res.saved_path
            ? {
                label: 'フォルダを開く',
                onClick: () => {
                  void api.openFolder(res.saved_path!).catch((err) => {
                    onNotify(err instanceof Error ? err.message : String(err), true);
                  });
                },
              }
            : undefined,
        );
      } catch {
        downloadJsonFile(data, filename);
        onNotify(`読み上げ辞書をエクスポートしました（${filename}）。`);
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleExportTabular = async (format: 'csv' | 'tsv', onlySelected = false) => {
    if (!activeDictId) return;
    try {
      const res = await api.exportDictionaryTabular(activeDictId, {
        format_type: format,
        category: !onlySelected && categoryFilter !== 'all' ? categoryFilter : null,
        entry_ids: onlySelected ? Array.from(checkedEntryIds) : null,
        use_native_dialog: true,
      });
      if (res.cancelled) return;
      if (res.saved_path) {
        onNotify(
          `辞書を ${format.toUpperCase()} で保存しました（${res.entry_count}項目: ${res.filename}）。`,
          false,
          {
            label: 'フォルダを開く',
            onClick: () => {
              void api.openFolder(res.saved_path!).catch((err) => {
                onNotify(err instanceof Error ? err.message : String(err), true);
              });
            },
          },
        );
      } else if (res.content) {
        downloadTextFile(
          res.content,
          res.filename ?? `dictionary.${format}`,
          format === 'tsv' ? 'text/tab-separated-values;charset=utf-8' : 'text/csv;charset=utf-8',
        );
        onNotify(`辞書を ${format.toUpperCase()} で出力しました（${res.entry_count}項目）。`);
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  return (
    <div className="two-col-page">
      <div className="sidebar-list" style={{ width: 270 }}>
        <div className="toolbar" style={{ justifyContent: 'space-between' }}>
          <strong>読み上げ辞書</strong>
          <button type="button" className="small primary" onClick={openCreateDictModal}>
            <Plus size={12} /> 新規辞書
          </button>
        </div>
        <div className="toolbar" style={{ gap: 4, padding: '5px 8px', flexWrap: 'wrap' }}>
          <button
            type="button"
            className="small"
            title="CSV / TSV / Google Sheets / JSON から読み上げ辞書をインポート"
            onClick={() => setShowImportModal(true)}
          >
            <Upload size={11} /> インポート
          </button>
          <button
            type="button"
            className="small"
            disabled={!activeDictId}
            title="選択中の辞書を CSV で保存（カテゴリー絞り込みにも連動）"
            onClick={() => void handleExportTabular('csv', false)}
          >
            <FileSpreadsheet size={11} /> CSV出力
          </button>
          <button
            type="button"
            className="small"
            disabled={!activeDictId}
            title="選択中の辞書を JSON で保存"
            onClick={() => void handleExportDictionaryJson(false)}
          >
            <Download size={11} /> JSON
          </button>
          <button
            type="button"
            className="small"
            disabled={dicts.length === 0}
            title="すべての辞書をまとめて JSON で保存"
            onClick={() => void handleExportDictionaryJson(true)}
          >
            全JSON
          </button>
        </div>
        <div className="toolbar" style={{ justifyContent: 'space-between', padding: '4px 8px' }}>
          <button
            type="button"
            className={`small ${pendingAffectedCount > 0 ? 'primary' : ''}`}
            onClick={() => setShowImpactModal(true)}
          >
            <AlertTriangle size={11} /> 影響範囲を確認
            {pendingAffectedCount > 0 ? ` (${pendingAffectedCount})` : ''}
          </button>
          <label className="row" style={{ fontSize: 11, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={includeArchived}
              onChange={(e) => setIncludeArchived(e.target.checked)}
            />
            アーカイブ
          </label>
        </div>
        <div className="scroll-area" style={{ padding: 0 }}>
          {dicts.map((d) => {
            const assignBadge =
              d.scope === 'global'
                ? '全PJ適用'
                : (d.assigned_project_count ?? 0) + (d.assigned_preset_count ?? 0) > 0
                  ? `割当 ${(d.assigned_project_count ?? 0) + (d.assigned_preset_count ?? 0)}件`
                  : '未割当';
            return (
              <div
                key={d.id}
                className={`list-item ${activeDictId === d.id ? 'active' : ''}`}
                onClick={() => setActiveDictId(d.id)}
              >
                <div className="row" style={{ justifyContent: 'space-between', gap: 4 }}>
                  <span
                    style={{
                      fontWeight: 600,
                      opacity: d.enabled ? 1 : 0.55,
                      textDecoration: d.enabled ? 'none' : 'line-through',
                    }}
                  >
                    {d.name}
                  </span>
                  <span className="badge badge-muted" style={{ fontSize: 10 }}>
                    {SCOPE_SHORT[d.scope] ?? d.scope}
                  </span>
                </div>
                <div
                  className="row muted mono"
                  style={{ fontSize: 10.5, justifyContent: 'space-between', marginTop: 2 }}
                >
                  <span>
                    {d.entry_count}項目 ・ 優先{d.priority}
                  </span>
                  <span>{assignBadge}</span>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      <div className="pane">
        <div className="scroll-area">
          {/* Active Dictionary Header Bar */}
          {activeDict && (
            <div className="card" style={{ padding: '10px 12px' }}>
              <div className="row-wrap" style={{ justifyContent: 'space-between', gap: 8 }}>
                <div className="row-wrap" style={{ gap: 8 }}>
                  <strong style={{ fontSize: 14 }}>{activeDict.name}</strong>
                  <span className="badge badge-info">
                    {SCOPE_LABELS[activeDict.scope] ?? activeDict.scope}
                  </span>
                  <span className="mono muted" style={{ fontSize: 11.5 }}>
                    優先度 {activeDict.priority} ・ v{activeDict.version}
                  </span>
                  <label className="row" style={{ cursor: 'pointer', fontSize: 12 }}>
                    <input
                      type="checkbox"
                      checked={activeDict.enabled}
                      onChange={async (e) => {
                        const res = await api.updateDictionary(activeDict.id, {
                          enabled: e.target.checked,
                        });
                        maybeUpdateImpactBanner(res.impact_summary?.affected_count);
                        await loadDicts();
                      }}
                    />
                    有効
                  </label>
                </div>
                <div className="row" style={{ gap: 4 }}>
                  <button
                    type="button"
                    className="small"
                    onClick={() => openEditDictModal(activeDict)}
                  >
                    <Pencil size={11} /> 辞書設定
                  </button>
                  <button
                    type="button"
                    className="small"
                    onClick={() => void handleDuplicateDict()}
                  >
                    <Copy size={11} /> 複製
                  </button>
                  <button
                    type="button"
                    className="small danger"
                    onClick={() => void handleDeleteDict()}
                  >
                    <Trash2 size={11} /> 削除
                  </button>
                </div>
              </div>
              {activeDict.description && (
                <div className="muted" style={{ fontSize: 11.5, marginTop: 4 }}>
                  {activeDict.description}
                </div>
              )}
              {activeDict.scope !== 'global' &&
                (activeDict.assigned_project_count ?? 0) === 0 &&
                (activeDict.assigned_preset_count ?? 0) === 0 && (
                  <div className="muted" style={{ fontSize: 11, marginTop: 4, color: 'var(--warn)' }}>
                    ※ この辞書は現在どのプロジェクト／プリセットにも割り当てられていません（方針 2：割り当てたプロジェクト／プリセットでのみ適用されます）。プロジェクト編集またはプリセット画面から割り当ててください。
                  </div>
                )}
            </div>
          )}

          {/* Impact alert banner when dictionary mutations affect generated Takes */}
          {pendingAffectedCount > 0 && (
            <div
              className="card"
              style={{
                borderColor: 'var(--warn)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 8,
                padding: '8px 12px',
              }}
            >
              <span style={{ fontSize: 12 }}>
                <AlertTriangle size={13} style={{ verticalAlign: -2, color: 'var(--warn)' }} />{' '}
                辞書の変更により、生成済み音声 <strong>{pendingAffectedCount} 件</strong>{' '}
                の読み上げ文が変化しました（変更がない音声は影響対象外です）。
              </span>
              <button
                type="button"
                className="small primary"
                onClick={() => setShowImpactModal(true)}
              >
                影響範囲を確認して再生成
              </button>
            </div>
          )}

          {/* Conflict / Duplicate Warning Card */}
          {conflictInfo && (conflictInfo.conflict_count > 0 || conflictInfo.duplicate_count > 0) && (
            <div className="card" style={{ padding: '8px 12px', borderColor: conflictInfo.conflict_count > 0 ? 'var(--danger)' : 'var(--border)' }}>
              <div className="row-wrap" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
                <strong style={{ fontSize: 12 }}>
                  {conflictInfo.conflict_count > 0
                    ? `⚠ 同一優先度の読み競合が ${conflictInfo.conflict_count} 件あります`
                    : `同表記の重複登録（優先順位で解決済み）: ${conflictInfo.duplicate_count} 件`}
                </strong>
                <span className="muted" style={{ fontSize: 11 }}>
                  項目の「優先度」（小さいほど優先）を変更すると競合を解消できます
                </span>
              </div>
              <div className="row-wrap" style={{ gap: 6 }}>
                {conflictInfo.duplicates.slice(0, 8).map((dup) => (
                  <span
                    key={dup.surface}
                    className={`badge ${dup.is_conflict ? 'badge-danger' : 'badge-warn'}`}
                    style={{ cursor: 'pointer' }}
                    title={dup.entries
                      .map((e) => `${e.dictionary_name}: ${e.reading} (T${e.tier}/P${e.priority})`)
                      .join(' / ')}
                    onClick={() => setSearchQuery(dup.surface)}
                  >
                    {dup.surface} → {dup.winner_reading}
                    {dup.is_conflict ? ' [競合]' : ` (${dup.entries.length}件)`}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Quick-Add Entry Card */}
          <div className="card">
            <div className="card-title">辞書項目の追加（字幕本文は書き換えず読み上げ用テキストのみ変換）</div>
            <div className="row-wrap">
              <input
                placeholder="表記（例: 役小角）"
                value={surface}
                onChange={(e) => setSurface(e.target.value)}
                style={{ width: 140 }}
              />
              <input
                placeholder="読み（例: えんのおづぬ）"
                value={reading}
                onChange={(e) => setReading(e.target.value)}
                style={{ width: 170 }}
              />
              <input
                placeholder="カテゴリー"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                style={{ width: 105 }}
              />
              <select
                value={matchType}
                onChange={(e) =>
                  setMatchType(e.target.value as 'exact' | 'word_boundary' | 'case_insensitive')
                }
              >
                <option value="exact">完全一致</option>
                <option value="word_boundary">英単語境界</option>
                <option value="case_insensitive">大小文字無視</option>
              </select>
              <input
                type="number"
                title="適用優先度（小さいほど優先）"
                placeholder="優先度"
                value={priority}
                onChange={(e) => setPriority(e.target.value)}
                style={{ width: 64 }}
              />
              <input
                placeholder="メモ"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                style={{ flex: 1, minWidth: 100 }}
              />
              <button type="button" className="primary small" onClick={() => void handleAddEntry()}>
                <Plus size={12} /> 登録
              </button>
            </div>
          </div>

          {/* Context-Aware Preview & Synthesis Card */}
          <div className="card">
            <div className="row-wrap" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
              <span className="card-title" style={{ marginBottom: 0 }}>
                辞書適用プレビュー＆試し読み
              </span>
              <div className="row-wrap" style={{ gap: 6 }}>
                <select
                  aria-label="プレビュー適用コンテキスト"
                  value={previewContextMode}
                  onChange={(e) =>
                    setPreviewContextMode(e.target.value as 'active_dict' | 'project_preset')
                  }
                >
                  <option value="active_dict">選択中の辞書＋共通辞書で試す</option>
                  <option value="project_preset">プロジェクト×プリセット（6段階実適用）</option>
                </select>
                {previewContextMode === 'project_preset' && projects.length > 0 && (
                  <select
                    aria-label="プレビュー対象プロジェクト"
                    value={previewProjectId}
                    onChange={(e) => setPreviewProjectId(e.target.value)}
                  >
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        PJ: {p.name}
                      </option>
                    ))}
                  </select>
                )}
              </div>
            </div>
            <textarea
              rows={2}
              style={{ width: '100%' }}
              value={sampleText}
              onChange={(e) => setSampleText(e.target.value)}
            />
            {previewResult && (
              <div style={{ marginTop: 8 }}>
                <div className="form-label" style={{ marginBottom: 4 }}>
                  変換結果（適用 {previewResult.applied.length} 件 / 競合{' '}
                  {previewResult.conflicts.length} 件）
                </div>
                <div className="dict-preview-box">
                  {buildDictionarySegments(previewResult.source_text, previewResult.applied).map(
                    (seg, idx) =>
                      seg.replaced ? (
                        <span
                          key={idx}
                          className="dict-highlight"
                          title={`${seg.replaced.surface} → ${seg.replaced.reading} (${seg.replaced.dictionary_name} / Tier ${seg.replaced.tier})`}
                        >
                          {seg.text}
                        </span>
                      ) : (
                        <span key={idx}>{seg.text}</span>
                      ),
                  )}
                </div>
              </div>
            )}
            <div className="row" style={{ marginTop: 10 }}>
              <select
                value={previewPresetId}
                onChange={(e) => setPreviewPresetId(e.target.value)}
              >
                <option value="">既定モデル（参照なし）</option>
                {characters.flatMap((c) =>
                  c.presets.map((p) => (
                    <option key={p.id} value={p.id}>
                      {c.name} / {p.name}
                    </option>
                  )),
                )}
              </select>
              <button
                type="button"
                className="primary small"
                disabled={synthBusy}
                onClick={() => void handleSynthesizePreview()}
              >
                <Mic size={12} /> {synthBusy ? '生成中...' : '辞書適用で試し読み'}
              </button>
            </div>
            {previewAudio && (
              <div style={{ marginTop: 8 }}>
                <StudioAudioPlayer src={mediaUrl(previewAudio)} autoPlay compact />
              </div>
            )}
          </div>

          {/* Entry Search, Filter & Bulk Actions Bar */}
          <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
            <div className="toolbar" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
              <div className="row-wrap" style={{ gap: 6 }}>
                <div className="row" style={{ gap: 4 }}>
                  <Search size={12} className="muted" />
                  <input
                    type="search"
                    placeholder="表記・読み・タグ・メモを検索..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    style={{ width: 210 }}
                  />
                </div>
                <select
                  aria-label="カテゴリー絞り込み"
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                >
                  <option value="all">全カテゴリー ({entries.length})</option>
                  {entryCategories.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
                <span className="muted mono" style={{ fontSize: 11 }}>
                  表示 {filteredEntries.length} / {entries.length} 件
                </span>
              </div>
              {checkedEntryIds.size > 0 && (
                <div className="row-wrap" style={{ gap: 4 }}>
                  <span className="badge badge-info">選択 {checkedEntryIds.size}件</span>
                  <button
                    type="button"
                    className="small"
                    onClick={() => void handleBulkEntryAction('enable')}
                  >
                    一括有効
                  </button>
                  <button
                    type="button"
                    className="small"
                    onClick={() => void handleBulkEntryAction('disable')}
                  >
                    一括無効
                  </button>
                  <button
                    type="button"
                    className="small"
                    onClick={() => void handleExportTabular('csv', true)}
                  >
                    選択CSV出力
                  </button>
                  <button
                    type="button"
                    className="small danger"
                    onClick={() => void handleBulkEntryAction('delete')}
                  >
                    一括削除
                  </button>
                </div>
              )}
            </div>

            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 28 }}>
                    <input
                      type="checkbox"
                      aria-label="表示中項目を全選択"
                      checked={
                        filteredEntries.length > 0 &&
                        filteredEntries.every((e) => checkedEntryIds.has(e.id))
                      }
                      onChange={(ev) => {
                        if (ev.target.checked) {
                          setCheckedEntryIds(new Set(filteredEntries.map((e) => e.id)));
                        } else {
                          setCheckedEntryIds(new Set());
                        }
                      }}
                    />
                  </th>
                  <th style={{ width: 42 }}>有効</th>
                  <th>表記</th>
                  <th>読み上げ用表記</th>
                  <th style={{ width: 100 }}>カテゴリー</th>
                  <th style={{ width: 54 }}>優先</th>
                  <th style={{ width: 105 }}>一致方式</th>
                  <th>メモ</th>
                  <th style={{ width: 96 }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {filteredEntries.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="muted" style={{ padding: 20, textAlign: 'center' }}>
                      {entries.length === 0
                        ? 'まだ辞書項目が登録されていません。'
                        : '検索条件に一致する辞書項目がありません。'}
                    </td>
                  </tr>
                ) : (
                  filteredEntries.map((e) => (
                    <tr
                      key={e.id}
                      title="ダブルクリックで編集"
                      onDoubleClick={() => openEditEntryModal(e)}
                    >
                      <td onDoubleClick={(ev) => ev.stopPropagation()}>
                        <input
                          type="checkbox"
                          checked={checkedEntryIds.has(e.id)}
                          onChange={(ev) => {
                            setCheckedEntryIds((prev) => {
                              const next = new Set(prev);
                              if (ev.target.checked) next.add(e.id);
                              else next.delete(e.id);
                              return next;
                            });
                          }}
                        />
                      </td>
                      <td onDoubleClick={(ev) => ev.stopPropagation()}>
                        <input
                          type="checkbox"
                          checked={e.enabled}
                          onChange={async (ev) => {
                            const updated = await api.updateDictionaryEntry(e.id, {
                              enabled: ev.target.checked,
                            });
                            maybeUpdateImpactBanner(updated.impact_summary?.affected_count);
                            await loadEntries(activeDictId);
                          }}
                        />
                      </td>
                      <td>
                        <strong>{e.surface}</strong>
                      </td>
                      <td className="mono">{e.reading}</td>
                      <td className="muted">{e.category}</td>
                      <td className="mono muted">{e.priority}</td>
                      <td className="mono muted">{e.match_type}</td>
                      <td className="muted">{e.notes}</td>
                      <td onDoubleClick={(ev) => ev.stopPropagation()}>
                        <div className="row" style={{ gap: 3 }}>
                          <button
                            type="button"
                            className="small icon-btn"
                            title="この辞書項目を編集"
                            aria-label="編集"
                            onClick={() => openEditEntryModal(e)}
                          >
                            <Pencil size={12} />
                          </button>
                          <button
                            type="button"
                            className="small icon-btn"
                            title="この辞書項目を複製"
                            aria-label="複製"
                            onClick={async () => {
                              await api.duplicateDictionaryEntry(e.id);
                              await loadEntries(activeDictId);
                              await loadDicts();
                            }}
                          >
                            <Copy size={12} />
                          </button>
                          <button
                            type="button"
                            className="small icon-btn danger"
                            title="この辞書項目を削除"
                            aria-label="削除"
                            onClick={async () => {
                              const res = await api.deleteDictionaryEntry(e.id);
                              maybeUpdateImpactBanner(res.impact_summary?.affected_count);
                              await loadEntries(activeDictId);
                              await loadDicts();
                            }}
                          >
                            <Trash2 size={12} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Create / Edit Dictionary Modal */}
      <ModalDialog
        open={dictModalMode !== null}
        title={dictModalMode === 'create' ? '新しい読み上げ辞書を作成' : '辞書設定を編集'}
        onClose={() => setDictModalMode(null)}
        maxWidth={520}
        footer={
          <>
            <button type="button" disabled={savingDict} onClick={() => setDictModalMode(null)}>
              キャンセル
            </button>
            <button
              type="button"
              className="primary"
              disabled={savingDict || !dictFormName.trim()}
              onClick={() => void handleSaveDictModal()}
            >
              <Save size={12} /> {savingDict ? '保存中...' : '保存'}
            </button>
          </>
        }
      >
        <div className="form-grid">
          <span className="form-label">辞書名 *</span>
          <input
            autoFocus
            type="text"
            placeholder="例：能楽辞書 / 歴史・民俗学辞書 / AI・IT辞書"
            value={dictFormName}
            onChange={(e) => setDictFormName(e.target.value)}
          />

          <span className="form-label">適用スコープ</span>
          <div>
            <select
              value={dictFormScope}
              onChange={(e) =>
                setDictFormScope(e.target.value as 'global' | 'domain' | 'character' | 'project')
              }
            >
              <option value="domain">分野別辞書（割り当てたプロジェクト／プリセットで適用）</option>
              <option value="project">プロジェクト専用辞書（分野別より優先）</option>
              <option value="character">キャラ専用辞書（割り当てたプリセットで適用）</option>
              <option value="global">共通辞書（全プロジェクトで常に適用）</option>
            </select>
            <div className="muted" style={{ fontSize: 11, marginTop: 3 }}>
              優先順位：個別指定 ＞ プロジェクト専用 ＞ キャラ専用 ＞ 分野別 ＞ 共通辞書
            </div>
          </div>

          {dictModalMode === 'create' &&
            (dictFormScope === 'domain' || dictFormScope === 'project') &&
            projects.length > 0 && (
              <>
                <span className="form-label">作成と同時に割当</span>
                <select
                  value={dictFormAssignProjectId}
                  onChange={(e) => setDictFormAssignProjectId(e.target.value)}
                >
                  <option value="">（あとから割り当てる）</option>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      プロジェクト「{p.name}」へ割り当てる
                    </option>
                  ))}
                </select>
              </>
            )}

          {dictModalMode === 'create' && dictFormScope === 'character' && characters.length > 0 && (
            <>
              <span className="form-label">作成と同時に割当</span>
              <select
                value={dictFormAssignPresetId}
                onChange={(e) => setDictFormAssignPresetId(e.target.value)}
              >
                <option value="">（あとから割り当てる）</option>
                {characters.flatMap((c) =>
                  c.presets.map((p) => (
                    <option key={p.id} value={p.id}>
                      {c.name} / {p.name}
                    </option>
                  )),
                )}
              </select>
            </>
          )}

          <span className="form-label">優先度</span>
          <input
            type="number"
            value={dictFormPriority}
            onChange={(e) => setDictFormPriority(e.target.value)}
            style={{ width: 90 }}
          />

          <span className="form-label">説明</span>
          <textarea
            rows={2}
            value={dictFormDesc}
            onChange={(e) => setDictFormDesc(e.target.value)}
          />

          <span className="form-label">状態</span>
          <label className="row" style={{ cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={dictFormEnabled}
              onChange={(e) => setDictFormEnabled(e.target.checked)}
            />
            <span>この辞書を有効にする</span>
          </label>
        </div>
      </ModalDialog>

      {/* Edit Entry Modal */}
      <ModalDialog
        open={Boolean(editingEntry)}
        title="辞書項目を編集"
        onClose={() => setEditingEntry(null)}
        maxWidth={540}
        footer={
          <>
            <button type="button" disabled={savingEdit} onClick={() => setEditingEntry(null)}>
              キャンセル
            </button>
            <button
              type="button"
              className="primary"
              disabled={savingEdit || !editSurface.trim() || !editReading.trim()}
              onClick={() => void handleSaveEditEntry()}
            >
              <Save size={12} /> {savingEdit ? '保存中...' : '変更を保存'}
            </button>
          </>
        }
      >
        <div className="form-grid">
          <span className="form-label">表記 *</span>
          <input
            autoFocus
            type="text"
            value={editSurface}
            onChange={(e) => setEditSurface(e.target.value)}
          />

          <span className="form-label">読み上げ用表記 *</span>
          <input
            type="text"
            value={editReading}
            onChange={(e) => setEditReading(e.target.value)}
          />

          <span className="form-label">カテゴリー</span>
          <input
            type="text"
            value={editCategory}
            onChange={(e) => setEditCategory(e.target.value)}
          />

          <span className="form-label">タグ（カンマ区切り）</span>
          <input
            type="text"
            placeholder="例：能楽, 舞台, 固有名詞"
            value={editTagsText}
            onChange={(e) => setEditTagsText(e.target.value)}
          />

          <span className="form-label">優先度（小さいほど優先）</span>
          <input
            type="number"
            style={{ width: 90 }}
            value={editPriority}
            onChange={(e) => setEditPriority(e.target.value)}
          />

          <span className="form-label">一致方式</span>
          <select
            value={editMatchType}
            onChange={(e) =>
              setEditMatchType(e.target.value as 'exact' | 'word_boundary' | 'case_insensitive')
            }
          >
            <option value="exact">完全一致（日本語標準）</option>
            <option value="word_boundary">英単語境界（AI/LoRA向け）</option>
            <option value="case_insensitive">大小文字無視</option>
          </select>

          <span className="form-label">メモ</span>
          <input
            type="text"
            value={editNotes}
            onChange={(e) => setEditNotes(e.target.value)}
          />

          <span className="form-label">出典・根拠</span>
          <input
            type="text"
            placeholder="任意：辞書・資料名"
            value={editSource}
            onChange={(e) => setEditSource(e.target.value)}
          />

          <span className="form-label">参考URL</span>
          <input
            type="url"
            placeholder="任意：https://..."
            value={editSourceUrl}
            onChange={(e) => setEditSourceUrl(e.target.value)}
          />

          <span className="form-label">状態</span>
          <label className="row" style={{ cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={editEnabled}
              onChange={(e) => setEditEnabled(e.target.checked)}
            />
            <span>この辞書項目を有効にする</span>
          </label>
        </div>
      </ModalDialog>

      {/* Unified Dictionary Import Modal (CSV / TSV / Google Sheets / JSON) */}
      <DictionaryImportModal
        open={showImportModal}
        dictionaries={dicts}
        activeDictionaryId={activeDictId}
        onClose={() => setShowImportModal(false)}
        onImported={async (dictId, affectedCount) => {
          await loadDicts();
          if (dictId) {
            setActiveDictId(dictId);
            await loadEntries(dictId);
          }
          maybeUpdateImpactBanner(affectedCount);
        }}
        onNotify={onNotify}
      />

      {/* Dictionary Change Impact Report Modal */}
      <DictionaryImpactModal
        open={showImpactModal}
        onClose={() => setShowImpactModal(false)}
        onChanged={async () => {
          const scan = await api.scanDictionaryImpact({
            sync_flags: true,
            include_acknowledged: false,
          });
          setPendingAffectedCount(scan.affected_count);
        }}
        onNotify={onNotify}
      />
    </div>
  );
}
