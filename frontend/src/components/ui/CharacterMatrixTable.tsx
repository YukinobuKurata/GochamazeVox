import { type DragEvent as ReactDragEvent } from 'react';
import {
  AlertTriangle,
  GripVertical,
  Mic,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Users,
} from 'lucide-react';
import { mediaUrl } from '../../api/client';
import { useI18n } from '../../i18n';
import type { Character, Dialogue, DialogueAssignment, PlayableAudioRef } from '../../types/api';
import {
  formatDurationMs,
  getGenerationStatusMeta,
  getReviewStatusMeta,
  getStalenessFlagMeta,
} from '../../utils/format';
import { RubyText } from './RubyText';

export interface MatrixVisibleDialogue {
  dialogue: Dialogue;
  assignmentsByCharId: Map<string, DialogueAssignment>;
}

interface CharacterMatrixTableProps {
  rows: MatrixVisibleDialogue[];
  visibleCharacters: Character[];
  dialogueOrderMap: Map<string, number>;
  activeDcId: string | null;
  checkedIds: Set<string>;
  isAudioPlaying: boolean;
  playingAudio: PlayableAudioRef | null;
  dragDialogueId: string | null;
  dropTarget: { dialogueId: string; position: 'above' | 'below' } | null;
  onSelectCell: (dcId: string) => void;
  onToggleCellChecked: (dcId: string) => void;
  onToggleRowChecked: (dcIds: string[], allChecked: boolean) => void;
  onToggleColumnChecked: (dcIds: string[], allChecked: boolean) => void;
  onPlayCell: (dialogue: Dialogue, assignment: DialogueAssignment) => void;
  onGenerateCell: (dcId: string) => void;
  onRetakeCell: (dcId: string) => void;
  onAssignCell: (dialogueId: string, characterId: string) => void;
  onBulkAssignColumn: (characterId: string, dialogueIds: string[]) => void;
  onRowDragStart: (e: ReactDragEvent<HTMLTableRowElement>, dialogueId: string) => void;
  onRowDragOver: (e: ReactDragEvent<HTMLTableRowElement>, dialogueId: string) => void;
  onRowDragLeave: (dialogueId: string) => void;
  onRowDrop: (e: ReactDragEvent<HTMLTableRowElement>, dialogueId: string) => void;
  onRowDragEnd: () => void;
  virtualWindow?: {
    startIndex: number;
    endIndex: number;
    topSpacerHeight: number;
    bottomSpacerHeight: number;
  };
}

export function CharacterMatrixTable({
  rows,
  visibleCharacters,
  dialogueOrderMap,
  activeDcId,
  checkedIds,
  isAudioPlaying,
  playingAudio,
  dragDialogueId,
  dropTarget,
  onSelectCell,
  onToggleCellChecked,
  onToggleRowChecked,
  onToggleColumnChecked,
  onPlayCell,
  onGenerateCell,
  onRetakeCell,
  onAssignCell,
  onBulkAssignColumn,
  onRowDragStart,
  onRowDragOver,
  onRowDragLeave,
  onRowDrop,
  onRowDragEnd,
  virtualWindow,
}: CharacterMatrixTableProps) {
  const { locale, t } = useI18n();
  const visibleSlice = virtualWindow
    ? rows.slice(virtualWindow.startIndex, virtualWindow.endIndex)
    : rows;
  const colCount = 4 + visibleCharacters.length;
  return (
    <table className="data-table matrix-table">
      <thead>
          <tr>
            <th
              className="matrix-sticky-col matrix-col-drag"
              title={t('workspace.table.dragReorderTitle')}
            />
            <th
              className="matrix-sticky-col matrix-col-rowsel"
              title={t('workspace.matrix.rowSelectTitle')}
            >
              {t('workspace.matrix.colRow')}
            </th>
            <th
              className="matrix-sticky-col matrix-col-order"
              title={t('workspace.table.colOrderTitle')}
            >
              #
            </th>
            <th className="matrix-sticky-col matrix-col-text">
              {t('workspace.matrix.colDialogueId')}
            </th>
            {visibleCharacters.map((char) => {
              const colDcIds: string[] = [];
              const unassignedDlgIds: string[] = [];
              let colCheckedCount = 0;
              for (const row of rows) {
                const a = row.assignmentsByCharId.get(char.id);
                if (a) {
                  colDcIds.push(a.id);
                  if (checkedIds.has(a.id)) colCheckedCount += 1;
                } else {
                  unassignedDlgIds.push(row.dialogue.id);
                }
              }
              const allChecked = colDcIds.length > 0 && colCheckedCount === colDcIds.length;

              return (
                <th key={char.id} className="matrix-char-header">
                  <div className="matrix-char-header-inner">
                    <label
                      className="row"
                      style={{ gap: 5, cursor: colDcIds.length > 0 ? 'pointer' : 'default' }}
                      title={t('workspace.matrix.colSelectTitle', {
                        character: char.name,
                        count: colDcIds.length,
                      })}
                    >
                      <input
                        type="checkbox"
                        aria-label={t('workspace.matrix.colSelectAria', { character: char.name })}
                        disabled={colDcIds.length === 0}
                        checked={allChecked}
                        onChange={() => onToggleColumnChecked(colDcIds, allChecked)}
                      />
                      {char.thumbnail_path && (
                        <img
                          className="avatar-sm"
                          src={mediaUrl(char.thumbnail_path)}
                          alt={char.name}
                        />
                      )}
                      <span className="matrix-char-name">{char.name}</span>
                    </label>
                    <div className="row" style={{ gap: 4, justifyContent: 'space-between' }}>
                      <span className="mono muted" style={{ fontSize: 10.5 }}>
                        {t('workspace.matrix.colSelectedCount', {
                          checked: colCheckedCount,
                          total: colDcIds.length,
                        })}
                      </span>
                      {unassignedDlgIds.length > 0 && (
                        <button
                          type="button"
                          className="matrix-micro-btn"
                          title={t('workspace.matrix.bulkAssignColTitle', {
                            count: unassignedDlgIds.length,
                            character: char.name,
                          })}
                          onClick={() => onBulkAssignColumn(char.id, unassignedDlgIds)}
                        >
                          <Users size={10} />{' '}
                          {t('workspace.matrix.bulkAssignColButton', {
                            count: unassignedDlgIds.length,
                          })}
                        </button>
                      )}
                    </div>
                  </div>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td
                colSpan={colCount}
                className="muted"
                style={{ padding: 28, textAlign: 'center' }}
              >
                {t('workspace.matrix.empty')}
              </td>
            </tr>
          ) : (
            <>
            {virtualWindow && virtualWindow.topSpacerHeight > 0 && (
              <tr aria-hidden="true">
                <td colSpan={colCount} style={{ height: virtualWindow.topSpacerHeight, padding: 0, border: 0 }} />
              </tr>
            )}
            {visibleSlice.map(({ dialogue, assignmentsByCharId }) => {
              const rowDcIds: string[] = [];
              let rowCheckedCount = 0;
              for (const char of visibleCharacters) {
                const a = assignmentsByCharId.get(char.id);
                if (a) {
                  rowDcIds.push(a.id);
                  if (checkedIds.has(a.id)) rowCheckedCount += 1;
                }
              }
              const rowAllChecked = rowDcIds.length > 0 && rowCheckedCount === rowDcIds.length;
              const isDragging = dragDialogueId === dialogue.id;
              const dropClass =
                dropTarget?.dialogueId === dialogue.id
                  ? dropTarget.position === 'above'
                    ? 'drag-over-above'
                    : 'drag-over-below'
                  : '';
              const orderNum = dialogueOrderMap.get(dialogue.id) ?? 1;

              return (
                <tr
                  key={dialogue.id}
                  draggable
                  className={`matrix-row ${isDragging ? 'dragging' : ''} ${dropClass}`}
                  onDragStart={(e) => onRowDragStart(e, dialogue.id)}
                  onDragOver={(e) => onRowDragOver(e, dialogue.id)}
                  onDragLeave={() => onRowDragLeave(dialogue.id)}
                  onDrop={(e) => onRowDrop(e, dialogue.id)}
                  onDragEnd={onRowDragEnd}
                >
                  <td
                    className="matrix-sticky-col matrix-col-drag"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <span
                      className="drag-handle"
                      title={t('workspace.table.dragHandle')}
                      aria-label={t('workspace.table.dragHandle')}
                    >
                      <GripVertical size={13} />
                    </span>
                  </td>
                  <td
                    className="matrix-sticky-col matrix-col-rowsel"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <input
                      type="checkbox"
                      aria-label={t('workspace.matrix.rowSelectAria', { order: orderNum })}
                      disabled={rowDcIds.length === 0}
                      checked={rowAllChecked}
                      title={t('workspace.matrix.rowSelectCheckboxTitle', {
                        count: rowDcIds.length,
                      })}
                      onChange={() => onToggleRowChecked(rowDcIds, rowAllChecked)}
                    />
                  </td>
                  <td
                    className="matrix-sticky-col matrix-col-order mono"
                    title={t('workspace.matrix.orderCellTitle', {
                      order: orderNum,
                      externalId: dialogue.external_id || '-',
                    })}
                  >
                    <div>{orderNum}</div>
                    {dialogue.external_id && (
                      <div className="muted" style={{ fontSize: 10 }}>
                        {dialogue.external_id}
                      </div>
                    )}
                  </td>
                  <td className="matrix-sticky-col matrix-col-text">
                    <div className="matrix-dialogue-text">
                      <RubyText text={dialogue.text} />
                    </div>
                    {dialogue.category && (
                      <span className="muted" style={{ fontSize: 10.5 }}>
                        [{dialogue.category}]
                      </span>
                    )}
                  </td>
                  {visibleCharacters.map((char) => {
                    const a = assignmentsByCharId.get(char.id);
                    if (!a) {
                      return (
                        <td key={char.id} className="matrix-cell matrix-cell-empty">
                          <button
                            type="button"
                            className="matrix-assign-btn"
                            title={t('workspace.matrix.assignCellTitle', { character: char.name })}
                            onClick={() => onAssignCell(dialogue.id, char.id)}
                          >
                            <Plus size={11} /> {t('workspace.matrix.assignCellButton')}
                          </button>
                        </td>
                      );
                    }

                    const gMeta = getGenerationStatusMeta(a.generation_status, locale);
                    const rMeta = getReviewStatusMeta(a.review_status, locale);
                    const isActive = activeDcId === a.id;
                    const isChecked = checkedIds.has(a.id);
                    const playableType = a.playable_audio_type ?? (a.playable_take_id ? 'take' : null);
                    const playableId = a.playable_audio_id ?? a.playable_take_id ?? null;
                    const canPlay = Boolean(playableType && playableId);
                    const isPlaying =
                      isAudioPlaying &&
                      canPlay &&
                      playingAudio?.audioType === playableType &&
                      playingAudio?.audioId === playableId;
                    const isStale = (a.staleness_flags?.length ?? 0) > 0;

                    return (
                      <td
                        key={char.id}
                        className={`matrix-cell ${isActive ? 'matrix-cell-active' : ''} ${isChecked ? 'matrix-cell-checked' : ''}`}
                        onClick={() => onSelectCell(a.id)}
                      >
                        <div className="matrix-cell-top">
                          <input
                            type="checkbox"
                            aria-label={t('workspace.table.selectRowAria', {
                              id: dialogue.external_id || orderNum,
                              character: char.name,
                            })}
                            checked={isChecked}
                            onClick={(e) => e.stopPropagation()}
                            onChange={() => onToggleCellChecked(a.id)}
                          />
                          <span
                            className={`badge ${gMeta.badgeClass}`}
                            style={{ fontSize: 10, padding: '1px 5px' }}
                            title={gMeta.label}
                          >
                            {gMeta.symbol} {gMeta.label}
                          </span>
                          {a.review_status !== 'unreviewed' && (
                            <span
                              className={`badge ${rMeta.badgeClass}`}
                              style={{ fontSize: 10, padding: '1px 4px' }}
                              title={rMeta.label}
                            >
                              {rMeta.symbol}
                            </span>
                          )}
                          {isStale && (
                            <span
                              title={t('workspace.matrix.staleTooltip', {
                                flags: a.staleness_flags
                                  .map((flag) => getStalenessFlagMeta(flag, locale).shortLabel)
                                  .join(', '),
                              })}
                              style={{ color: 'var(--warn)', display: 'inline-flex' }}
                            >
                              <AlertTriangle size={11} />
                            </span>
                          )}
                        </div>
                        <div className="matrix-cell-bottom">
                          <span className="mono muted" style={{ fontSize: 10.5 }}>
                            {a.take_count > 0 ? `${a.take_count}T` : '0T'}
                            {a.selected_audio_type === 'variant' && a.selected_variant_post_speed
                              ? t('workspace.matrix.variantSpeedSuffix', {
                                  speed: a.selected_variant_post_speed.toFixed(2),
                                })
                              : ''}
                            {a.playable_duration_ms
                              ? ` · ${formatDurationMs(a.playable_duration_ms, locale)}`
                              : ''}
                          </span>
                          <div
                            className="row"
                            style={{ gap: 3 }}
                            onClick={(e) => e.stopPropagation()}
                          >
                            <button
                              type="button"
                              className={`matrix-icon-btn ${isPlaying ? 'playing' : ''}`}
                              disabled={!canPlay}
                              title={
                                canPlay ? t('workspace.audition') : t('status.gen.not_generated')
                              }
                              aria-label={t('workspace.matrix.playCellAria', {
                                character: char.name,
                              })}
                              onClick={() => onPlayCell(dialogue, a)}
                            >
                              {isPlaying ? <Pause size={10} /> : <Play size={10} />}
                            </button>
                            <button
                              type="button"
                              className="matrix-icon-btn"
                              title={
                                a.take_count > 0
                                  ? t('workspace.retakeNewSeed')
                                  : t('workspace.table.generateRowTitle')
                              }
                              aria-label={
                                a.take_count > 0
                                  ? t('workspace.inspector.shortcutRetake')
                                  : t('workspace.matrix.generateAria')
                              }
                              onClick={() =>
                                a.take_count > 0 ? onRetakeCell(a.id) : onGenerateCell(a.id)
                              }
                            >
                              {a.take_count > 0 ? <RefreshCw size={10} /> : <Mic size={10} />}
                            </button>
                          </div>
                        </div>
                      </td>
                    );
                  })}
                </tr>
              );
            })}
            {virtualWindow && virtualWindow.bottomSpacerHeight > 0 && (
              <tr aria-hidden="true">
                <td colSpan={colCount} style={{ height: virtualWindow.bottomSpacerHeight, padding: 0, border: 0 }} />
              </tr>
            )}
            </>
          )}
        </tbody>
      </table>
  );
}
