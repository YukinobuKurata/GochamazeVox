import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { api } from '../api/client';
import { useDialogueDragReorder } from '../hooks/useDialogueDragReorder';
import { useVirtualRows } from '../hooks/useVirtualRows';
import { useWorkspaceActions } from '../hooks/useWorkspaceActions';
import { useWorkspaceFilters } from '../hooks/useWorkspaceFilters';
import { useWorkspaceGeneration } from '../hooks/useWorkspaceGeneration';
import { useWorkspaceInspector } from '../hooks/useWorkspaceInspector';
import { useWorkspacePlayback } from '../hooks/useWorkspacePlayback';
import { useWorkspaceSelection } from '../hooks/useWorkspaceSelection';
import { useWorkspaceShortcuts } from '../hooks/useWorkspaceShortcuts';
import { useI18n } from '../i18n';
import type { Dialogue } from '../types/api';
import { extractRubyPairs } from '../utils/format';
import { BottomTransportDock } from './ui/BottomTransportDock';
import { CharacterMatrixTable } from './ui/CharacterMatrixTable';
import { StudioOnboardingCard } from './ui/StudioOnboardingCard';
import { DialogueListTable } from './workspace/DialogueListTable';
import { QuickAddBar } from './workspace/QuickAddBar';
import { WorkspaceInspector } from './workspace/WorkspaceInspector';
import { WorkspaceModals } from './workspace/WorkspaceModals';
import { WorkspaceStatusStrips } from './workspace/WorkspaceStatusStrips';
import { WorkspaceToolbar } from './workspace/WorkspaceToolbar';
import type { PostSpeedModalState, WorkspaceViewProps } from './workspace/types';

export function WorkspaceView({
  projects,
  selectedProjectId,
  onSelectProject,
  onRefreshProjects,
  onRefreshCharacters,
  onGoPresets,
  onGoSettings,
  characters,
  diagnostics,
  queueSummary,
  queueRevision,
  onNotify,
}: WorkspaceViewProps) {
  const { t } = useI18n();
  const [dialogues, setDialogues] = useState<Dialogue[]>([]);
  const [activeDcId, setActiveDcId] = useState<string | null>(null);
  const [skipLoraOnce, setSkipLoraOnce] = useState(false);
  const tableScrollRef = useRef<HTMLDivElement | null>(null);

  // Modal open flags
  const [showAddModal, setShowAddModal] = useState(false);
  const [showBulkModal, setShowBulkModal] = useState(false);
  const [showImportModal, setShowImportModal] = useState(false);
  const [showReadingModal, setShowReadingModal] = useState(false);
  const [showReuseModal, setShowReuseModal] = useState(false);
  const [showCompareModal, setShowCompareModal] = useState(false);
  const [showBulkEditModal, setShowBulkEditModal] = useState(false);
  const [showShortcutHelpModal, setShowShortcutHelpModal] = useState(false);
  const [showAudioExportModal, setShowAudioExportModal] = useState(false);
  const [showImpactModal, setShowImpactModal] = useState(false);
  const [showStalenessModal, setShowStalenessModal] = useState(false);
  const [postSpeedModal, setPostSpeedModal] = useState<PostSpeedModalState>({
    open: false,
    mode: 'single',
    sourceTake: null,
  });

  const onNotifyRef = useRef(onNotify);
  onNotifyRef.current = onNotify;
  const prevProjectIdRef = useRef<string | null>(selectedProjectId);

  const loadDialogues = useCallback(async (pid: string | null) => {
    if (!pid) {
      setDialogues([]);
      return;
    }
    try {
      setDialogues(await api.listDialogues(pid));
    } catch (err) {
      onNotifyRef.current(err instanceof Error ? err.message : String(err), true);
    }
  }, []);

  const filters = useWorkspaceFilters({ projects, selectedProjectId, characters, dialogues });
  const selection = useWorkspaceSelection({
    flatRows: filters.flatRows,
    filteredRows: filters.filteredRows,
    characters,
  });

  const activeRow = useMemo(
    () => filters.flatRows.find((r) => r.assignment.id === activeDcId) ?? null,
    [filters.flatRows, activeDcId],
  );
  const activeRowRubyPairs = useMemo(
    () => (activeRow ? extractRubyPairs(activeRow.dialogue.text) : []),
    [activeRow],
  );
  const activeFilteredIdx = useMemo(
    () => filters.filteredRows.findIndex((r) => r.assignment.id === activeDcId),
    [filters.filteredRows, activeDcId],
  );

  const inspector = useWorkspaceInspector({
    selectedProjectId,
    activeDcId,
    activeRow,
    queueRevision,
    skipLoraOnce,
    loadDialogues,
    onNotify,
  });

  const playback = useWorkspacePlayback({
    activeDcId,
    setActiveDcId,
    setInspectorTab: inspector.setInspectorTab,
    flatRows: filters.flatRows,
    filteredRows: filters.filteredRows,
    activeRow,
    activeFilteredIdx,
    takes: inspector.takes,
    variants: inspector.variants,
    flushPendingSave: inspector.flushPendingSave,
  });

  const generation = useWorkspaceGeneration({
    selectedProjectId,
    characters,
    checkedIds: selection.checkedIds,
    ungeneratedIds: filters.ungeneratedIds,
    retakeCandidates: inspector.retakeCandidates,
    skipLoraOnce,
    flushPendingSave: inspector.flushPendingSave,
    loadDialogues,
    loadInspector: inspector.loadInspector,
    onRefreshCharacters,
    onNotify,
  });

  const actions = useWorkspaceActions({
    selectedProjectId,
    characters,
    activeDcId,
    setActiveDcId,
    setInspectorTab: inspector.setInspectorTab,
    availableCategories: filters.availableCategories,
    categoryFilter: filters.categoryFilter,
    setCategoryFilter: filters.setCategoryFilter,
    isDirtyRef: inspector.isDirtyRef,
    bufferRef: inspector.bufferRef,
    editCategory: inspector.editCategory,
    setEditCategory: inspector.setEditCategory,
    loadDialogues,
    onNotify,
  });

  const dragReorder = useDialogueDragReorder({
    selectedProjectId,
    dialogues,
    setDialogues,
    loadDialogues,
    onNotify,
  });

  useEffect(() => {
    if (prevProjectIdRef.current !== selectedProjectId) {
      prevProjectIdRef.current = selectedProjectId;
      selection.setCheckedIds(new Set());
      setActiveDcId(null);
      playback.setPlayingAudio(null);
      if (selectedProjectId) {
        void api
          .scanProjectStaleness(selectedProjectId, { sync_flags: true, include_acknowledged: false })
          .then((res) => {
            if (res.stale_count > 0) void loadDialogues(selectedProjectId);
          })
          .catch(() => {});
      }
    }
    void loadDialogues(selectedProjectId);
  }, [selectedProjectId, loadDialogues]);

  useEffect(() => {
    if (selectedProjectId) void loadDialogues(selectedProjectId);
  }, [queueRevision, selectedProjectId, loadDialogues]);

  const listVirtual = useVirtualRows(
    tableScrollRef,
    filters.viewMode === 'list' ? filters.filteredRows.length : 0,
    { rowHeight: 68, overscan: 14, threshold: 600 },
  );
  const matrixVirtual = useVirtualRows(
    tableScrollRef,
    filters.viewMode === 'matrix' ? filters.matrixRows.length : 0,
    { rowHeight: 82, overscan: 12, threshold: 600 },
  );

  useWorkspaceShortcuts({
    selectedProjectId,
    activeRow,
    playingAudio: playback.playingAudio,
    isAudioPlaying: playback.isAudioPlaying,
    takes: inspector.takes,
    variants: inspector.variants,
    setPlayingAudio: playback.setPlayingAudio,
    setPlayCommand: playback.setPlayCommand,
    setToggleCommandSeq: playback.setToggleCommandSeq,
    setShowCompareModal,
    setShowShortcutHelpModal,
    stepRow: playback.stepRow,
    handleAdoptTake: generation.handleAdoptTake,
    handleAdoptVariant: generation.handleAdoptVariant,
    handleRetake: generation.handleRetake,
    loadDialogues,
    loadInspector: inspector.loadInspector,
    onNotify,
  });

  // Zero-friction Onboarding when no characters or no projects exist yet
  // (MUST stay after ALL hook calls to satisfy Rules of Hooks!)
  if (characters.length === 0 || projects.length === 0) {
    return (
      <StudioOnboardingCard
        characters={characters}
        hasProjects={projects.length > 0}
        diagnostics={diagnostics}
        onRefreshCharacters={onRefreshCharacters}
        onRefreshProjects={onRefreshProjects}
        onSelectProject={onSelectProject}
        onGoPresets={onGoPresets}
        onNotify={onNotify}
      />
    );
  }

  const activeChar = activeRow
    ? characters.find((c) => c.id === activeRow.assignment.character_id) ?? null
    : null;

  return (
    <div className="pane" style={{ flex: 1 }}>
      <WorkspaceToolbar
        selectedProjectId={selectedProjectId}
        characters={characters}
        viewMode={filters.viewMode}
        onSetViewMode={filters.handleSetViewMode}
        search={filters.search}
        onSearchChange={filters.setSearch}
        charFilter={filters.charFilter}
        onCharFilterChange={filters.setCharFilter}
        availableCategories={filters.availableCategories}
        categoryFilter={filters.categoryFilter}
        onCategoryFilterChange={filters.setCategoryFilter}
        onOpenCategoryRename={actions.openCategoryRenameModal}
        statusFilter={filters.statusFilter}
        onStatusFilterChange={filters.setStatusFilter}
        showAdvancedFilters={filters.showAdvancedFilters}
        onToggleAdvancedFilters={() => filters.setShowAdvancedFilters((v) => !v)}
        sceneFilter={filters.sceneFilter}
        onSceneFilterChange={filters.setSceneFilter}
        tagFilter={filters.tagFilter}
        onTagFilterChange={filters.setTagFilter}
        reviewFilter={filters.reviewFilter}
        onReviewFilterChange={filters.setReviewFilter}
        dictEnabledFilter={filters.dictEnabledFilter}
        onDictEnabledFilterChange={filters.setDictEnabledFilter}
        stalenessFlagFilter={filters.stalenessFlagFilter}
        onStalenessFlagFilterChange={filters.setStalenessFlagFilter}
        onResetAdvancedFilters={filters.resetAdvancedFilters}
        sortBy={filters.sortBy}
        onSortByChange={filters.setSortBy}
        colMenuOpen={filters.colMenuOpen}
        onToggleColMenu={() => filters.setColMenuOpen((v) => !v)}
        visibleCols={filters.visibleCols}
        onToggleVisibleCol={filters.toggleVisibleCol}
        onOpenShortcutHelp={() => setShowShortcutHelpModal(true)}
        checkedCount={selection.checkedIds.size}
        filteredRowsCount={filters.filteredRows.length}
        flatRowsCount={filters.flatRows.length}
        ungeneratedCount={filters.ungeneratedIds.length}
        staleCount={filters.staleCount}
        onSelectByPredicate={selection.selectByPredicate}
        onClearChecked={() => selection.setCheckedIds(new Set())}
        onOpenAddModal={() => setShowAddModal(true)}
        onOpenBulkModal={() => setShowBulkModal(true)}
        onOpenImportModal={() => setShowImportModal(true)}
        onExportCsv={(fmt) => void actions.handleExportCsv(fmt)}
        onOpenAudioExportModal={() => setShowAudioExportModal(true)}
        onOpenStalenessModal={() => setShowStalenessModal(true)}
        skipLoraOnce={skipLoraOnce}
        onSkipLoraOnceChange={setSkipLoraOnce}
        orderStrategy={generation.orderStrategy}
        onOrderStrategyChange={generation.setOrderStrategy}
        batchCandidates={generation.batchCandidates}
        onBatchCandidatesChange={generation.setBatchCandidates}
        onOpenBulkEditModal={() => setShowBulkEditModal(true)}
        onOpenBatchPostSpeedModal={() =>
          setPostSpeedModal({ open: true, mode: 'batch', sourceTake: null })
        }
        onEnqueueSelected={() => void generation.handleEnqueueSelected()}
        onEnqueueUngenerated={() => void generation.handleEnqueueSelected(filters.ungeneratedIds)}
      />

      <div
        className="split-workspace"
        style={{ '--inspector-width': `${inspector.inspectorWidth}px` } as CSSProperties}
      >
        <div className="pane">
          <div
            ref={tableScrollRef}
            className="scroll-area"
            style={{ padding: 0 }}
            onScroll={() => {
              if (filters.viewMode === 'matrix') matrixVirtual.onScroll();
              else listVirtual.onScroll();
            }}
          >
            {filters.viewMode === 'matrix' ? (
              <CharacterMatrixTable
                rows={filters.matrixRows}
                visibleCharacters={filters.matrixVisibleCharacters}
                dialogueOrderMap={filters.dialogueOrderMap}
                activeDcId={activeDcId}
                checkedIds={selection.checkedIds}
                isAudioPlaying={playback.isAudioPlaying}
                playingAudio={playback.playingAudio}
                dragDialogueId={dragReorder.dragDialogueId}
                dropTarget={dragReorder.dropTarget}
                virtualWindow={matrixVirtual.virtualized ? matrixVirtual : undefined}
                onSelectCell={(dcId) => playback.selectRow(dcId)}
                onToggleCellChecked={selection.toggleChecked}
                onToggleRowChecked={selection.toggleBulkChecked}
                onToggleColumnChecked={selection.toggleBulkChecked}
                onPlayCell={(dialogue, assignment) =>
                  playback.handleRowPlayClick({ dialogue, assignment })
                }
                onGenerateCell={(dcId) => void generation.handleEnqueueSelected([dcId])}
                onRetakeCell={(dcId) => void generation.handleRetake(dcId, 'new')}
                onAssignCell={(dialogueId, characterId) =>
                  void actions.handleAssignCell(dialogueId, characterId)
                }
                onBulkAssignColumn={(characterId, dialogueIds) =>
                  void actions.handleBulkAssignColumn(characterId, dialogueIds)
                }
                onRowDragStart={dragReorder.handleRowDragStart}
                onRowDragOver={dragReorder.handleRowDragOver}
                onRowDragLeave={dragReorder.clearDropTargetFor}
                onRowDrop={(e, dialogueId) => void dragReorder.handleRowDrop(e, dialogueId)}
                onRowDragEnd={dragReorder.resetDrag}
              />
            ) : (
              <DialogueListTable
                filteredRows={filters.filteredRows}
                dialogueOrderMap={filters.dialogueOrderMap}
                visibleCols={filters.visibleCols}
                listVirtual={listVirtual}
                activeDcId={activeDcId}
                checkedIds={selection.checkedIds}
                isAudioPlaying={playback.isAudioPlaying}
                playingAudio={playback.playingAudio}
                dragDialogueId={dragReorder.dragDialogueId}
                dropTarget={dragReorder.dropTarget}
                onSelectRow={(dcId) => playback.selectRow(dcId)}
                onToggleChecked={selection.toggleChecked}
                onRowPlayClick={playback.handleRowPlayClick}
                onEnqueueRow={(dcId) => void generation.handleEnqueueSelected([dcId])}
                onRetakeRow={(dcId) => void generation.handleRetake(dcId, 'new')}
                onOpenFolder={(fp) => void actions.handleOpenFolder(fp)}
                onDeleteAssignment={actions.handleDeleteAssignment}
                onRowDragStart={dragReorder.handleRowDragStart}
                onRowDragOver={dragReorder.handleRowDragOver}
                onRowDragLeave={dragReorder.clearDropTargetFor}
                onRowDrop={(e, dialogueId) => void dragReorder.handleRowDrop(e, dialogueId)}
                onRowDragEnd={dragReorder.resetDrag}
              />
            )}
          </div>

          <QuickAddBar
            selectedProjectId={selectedProjectId}
            characters={characters}
            diagnostics={diagnostics}
            onCreated={async (firstAssignmentId) => {
              await loadDialogues(selectedProjectId);
              if (firstAssignmentId) {
                setActiveDcId(firstAssignmentId);
                inspector.setInspectorTab('settings');
              }
            }}
            onNotify={onNotify}
          />
        </div>

        <div
          className={`split-resizer ${inspector.resizing ? 'dragging' : ''}`}
          role="separator"
          aria-orientation="vertical"
          aria-label={t('workspace.resizer.aria')}
          title={t('workspace.resizer.title')}
          onPointerDown={inspector.startResize}
        />

        <WorkspaceInspector
          selectedProjectId={selectedProjectId}
          activeRow={activeRow}
          activeChar={activeChar}
          activeRowRubyPairsCount={activeRowRubyPairs.length}
          dialogues={dialogues}
          dialogueOrderMap={filters.dialogueOrderMap}
          availableCategories={filters.availableCategories}
          categoryCounts={filters.categoryCounts}
          diagnostics={diagnostics}
          skipLoraOnce={skipLoraOnce}
          inspector={inspector}
          isAudioPlaying={playback.isAudioPlaying}
          playingAudio={playback.playingAudio}
          effectiveTransportAudio={playback.effectiveTransportAudio}
          onSetPlayingAudio={playback.setPlayingAudio}
          onSetPlayCommand={playback.setPlayCommand}
          onTogglePlayCommand={playback.setToggleCommandSeq}
          onRetake={generation.handleRetake}
          onEnqueueSelected={generation.handleEnqueueSelected}
          onAdoptTake={generation.handleAdoptTake}
          onAdoptVariant={generation.handleAdoptVariant}
          onClearReuse={generation.handleClearReuse}
          onPromoteTakeToRef={generation.handlePromoteTakeToRef}
          onNormalizeDialogueIds={actions.handleNormalizeDialogueIds}
          onOpenReadingModal={() => setShowReadingModal(true)}
          onOpenReuseModal={() => setShowReuseModal(true)}
          onOpenCompareModal={() => setShowCompareModal(true)}
          onOpenStalenessModal={() => setShowStalenessModal(true)}
          onOpenSinglePostSpeedModal={(sourceTake) =>
            setPostSpeedModal({ open: true, mode: 'single', sourceTake })
          }
          onOpenFolder={actions.handleOpenFolder}
          loadDialogues={loadDialogues}
          onNotify={onNotify}
        />
      </div>

      <WorkspaceStatusStrips
        selectionSummary={selection.selectionSummary}
        onUncheckCharacter={selection.uncheckCharacter}
        onClearSelection={() => selection.setCheckedIds(new Set())}
        queueSummary={queueSummary}
      />

      <BottomTransportDock
        audioRef={playback.effectiveTransportAudio}
        title={
          activeRow
            ? playback.transportVariantObj
              ? t('workspace.transport.titleVariant', {
                  order: filters.dialogueOrderMap.get(activeRow.dialogue.id) ?? 1,
                  character: activeRow.assignment.character_name,
                  speed: playback.transportVariantObj.post_speed?.toFixed(2) ?? '',
                  sourceTake: String(
                    playback.transportVariantObj.source_take_number ?? 1,
                  ).padStart(3, '0'),
                })
              : playback.transportTakeObj
                ? t('workspace.transport.titleTake', {
                    order: filters.dialogueOrderMap.get(activeRow.dialogue.id) ?? 1,
                    character: activeRow.assignment.character_name,
                    take: String(playback.transportTakeObj.take_number).padStart(3, '0'),
                  })
                : `#${filters.dialogueOrderMap.get(activeRow.dialogue.id) ?? 1} ${activeRow.assignment.character_name}`
            : t('workspace.transport.emptyTitle')
        }
        subtitle={
          activeRow ? activeRow.dialogue.text : t('workspace.transport.emptySubtitle')
        }
        isAdopted={playback.transportIsAdopted}
        canActOnRow={Boolean(activeRow)}
        canOpenFolder={Boolean(playback.transportFilePath)}
        hasPrev={activeFilteredIdx > 0}
        hasNext={activeFilteredIdx !== -1 && activeFilteredIdx < filters.filteredRows.length - 1}
        continuousPlay={playback.continuousPlay}
        playbackRate={playback.playbackRate}
        playCommand={playback.playCommand}
        toggleCommandSeq={playback.toggleCommandSeq}
        onPlayingChange={playback.setIsAudioPlaying}
        onToggleContinuous={() => playback.setContinuousPlay((v) => !v)}
        onPlaybackRateChange={playback.setPlaybackRate}
        onPrev={() => playback.stepRow(-1, playback.isAudioPlaying)}
        onNext={() => playback.stepRow(1, playback.isAudioPlaying)}
        onEndedContinuous={playback.advanceContinuousPlay}
        onAdopt={() => {
          if (activeRow && playback.effectiveTransportAudio) {
            if (playback.effectiveTransportAudio.audioType === 'variant') {
              void generation.handleAdoptVariant(
                activeRow.assignment.id,
                playback.effectiveTransportAudio.audioId,
                playback.transportVariantObj?.post_speed,
              );
            } else {
              void generation.handleAdoptTake(
                activeRow.assignment.id,
                playback.effectiveTransportAudio.audioId,
                playback.transportTakeObj?.take_number,
              );
            }
          }
        }}
        onRetake={() => {
          if (activeRow) void generation.handleRetake(activeRow.assignment.id, 'new');
        }}
        onFixReading={() => {
          if (activeRow) setShowReadingModal(true);
        }}
        onOpenFolder={() => {
          void actions.handleOpenFolder(playback.transportFilePath);
        }}
      />

      <WorkspaceModals
        selectedProjectId={selectedProjectId}
        characters={characters}
        diagnostics={diagnostics}
        activeRow={activeRow}
        checkedIds={selection.checkedIds}
        takes={inspector.takes}
        variants={inspector.variants}
        availableCategories={filters.availableCategories}
        categoryCounts={filters.categoryCounts}
        showAddModal={showAddModal}
        onCloseAddModal={() => setShowAddModal(false)}
        showBulkModal={showBulkModal}
        onCloseBulkModal={() => setShowBulkModal(false)}
        showImportModal={showImportModal}
        onCloseImportModal={() => setShowImportModal(false)}
        showReadingModal={showReadingModal}
        onCloseReadingModal={() => setShowReadingModal(false)}
        showReuseModal={showReuseModal}
        onCloseReuseModal={() => setShowReuseModal(false)}
        showCompareModal={showCompareModal}
        onCloseCompareModal={() => setShowCompareModal(false)}
        showBulkEditModal={showBulkEditModal}
        onCloseBulkEditModal={() => setShowBulkEditModal(false)}
        showShortcutHelpModal={showShortcutHelpModal}
        onCloseShortcutHelpModal={() => setShowShortcutHelpModal(false)}
        showAudioExportModal={showAudioExportModal}
        onCloseAudioExportModal={() => setShowAudioExportModal(false)}
        showImpactModal={showImpactModal}
        onCloseImpactModal={() => setShowImpactModal(false)}
        showStalenessModal={showStalenessModal}
        onCloseStalenessModal={() => setShowStalenessModal(false)}
        postSpeedModal={postSpeedModal}
        onClosePostSpeedModal={() => setPostSpeedModal((s) => ({ ...s, open: false }))}
        showCategoryRenameModal={actions.showCategoryRenameModal}
        renameCatOld={actions.renameCatOld}
        renameCatNew={actions.renameCatNew}
        renamingCategory={actions.renamingCategory}
        onChangeRenameCatOld={actions.setRenameCatOld}
        onChangeRenameCatNew={actions.setRenameCatNew}
        onConfirmRenameCategory={actions.handleRenameCategory}
        onCloseCategoryRenameModal={() => actions.setShowCategoryRenameModal(false)}
        onSelectCreatedAssignment={(dcId) => {
          setActiveDcId(dcId);
          inspector.setInspectorTab('settings');
        }}
        loadDialogues={loadDialogues}
        loadInspector={inspector.loadInspector}
        onRefreshCharacters={onRefreshCharacters}
        onRefreshProjects={onRefreshProjects}
        onGoSettings={onGoSettings}
        onNotify={onNotify}
      />
    </div>
  );
}
