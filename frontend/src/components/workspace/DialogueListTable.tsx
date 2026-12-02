import type { DragEvent as ReactDragEvent } from 'react';
import { FolderOpen, GripVertical, Mic, Pause, Play, RefreshCw, Trash2 } from 'lucide-react';
import { mediaUrl } from '../../api/client';
import { useI18n } from '../../i18n';
import type { PlayableAudioRef } from '../../types/api';
import {
  formatDurationMs,
  getGenerationStatusMeta,
  getReviewStatusMeta,
  getStalenessFlagMeta,
} from '../../utils/format';
import { RubyText } from '../ui/RubyText';
import {
  getRowPlayableRef,
  type DropTargetState,
  type FlatRow,
  type VisibleCols,
} from './types';

interface VirtualWindow {
  virtualized: boolean;
  startIndex: number;
  endIndex: number;
  topSpacerHeight: number;
  bottomSpacerHeight: number;
}

interface DialogueListTableProps {
  filteredRows: FlatRow[];
  dialogueOrderMap: Map<string, number>;
  visibleCols: VisibleCols;
  listVirtual: VirtualWindow;
  activeDcId: string | null;
  checkedIds: Set<string>;
  isAudioPlaying: boolean;
  playingAudio: PlayableAudioRef | null;
  dragDialogueId: string | null;
  dropTarget: DropTargetState | null;
  onSelectRow: (dcId: string) => void;
  onToggleChecked: (dcId: string) => void;
  onRowPlayClick: (row: FlatRow) => void;
  onEnqueueRow: (dcId: string) => void;
  onRetakeRow: (dcId: string) => void;
  onOpenFolder: (filePath: string | null | undefined) => void;
  onDeleteAssignment: (dcId: string) => Promise<void>;
  onRowDragStart: (e: ReactDragEvent<HTMLTableRowElement>, dialogueId: string) => void;
  onRowDragOver: (e: ReactDragEvent<HTMLTableRowElement>, dialogueId: string) => void;
  onRowDragLeave: (dialogueId: string) => void;
  onRowDrop: (e: ReactDragEvent<HTMLTableRowElement>, dialogueId: string) => void;
  onRowDragEnd: () => void;
}

export function DialogueListTable({
  filteredRows,
  dialogueOrderMap,
  visibleCols,
  listVirtual,
  activeDcId,
  checkedIds,
  isAudioPlaying,
  playingAudio,
  dragDialogueId,
  dropTarget,
  onSelectRow,
  onToggleChecked,
  onRowPlayClick,
  onEnqueueRow,
  onRetakeRow,
  onOpenFolder,
  onDeleteAssignment,
  onRowDragStart,
  onRowDragOver,
  onRowDragLeave,
  onRowDrop,
  onRowDragEnd,
}: DialogueListTableProps) {
  const { locale, t } = useI18n();
  const emptyColSpan =
    7 +
    (visibleCols.captionSpeed ? 1 : 0) +
    (visibleCols.status ? 1 : 0) +
    (visibleCols.takeCount ? 1 : 0) +
    (visibleCols.duration ? 1 : 0);

  return (
    <table className="data-table">
      <thead>
        <tr>
          <th style={{ width: 24, padding: '6px 2px' }} title={t('workspace.table.dragReorderTitle')} />
          <th style={{ width: 28 }}>{t('workspace.table.colSelect')}</th>
          <th style={{ width: 34, textAlign: 'center' }} title={t('workspace.table.colPlayTitle')}>
            {t('workspace.table.colPlay')}
          </th>
          <th style={{ width: 52 }} title={t('workspace.table.colOrderTitle')}>
            #
          </th>
          <th style={{ width: 118 }}>{t('workspace.table.colCharacter')}</th>
          <th>{t('workspace.table.colText')}</th>
          {visibleCols.captionSpeed && <th style={{ width: 120 }}>{t('workspace.table.colCaptionSpeed')}</th>}
          {visibleCols.status && <th style={{ width: 118 }}>{t('workspace.table.colStatus')}</th>}
          {visibleCols.takeCount && <th style={{ width: 38, textAlign: 'center' }}>{t('workspace.table.colTake')}</th>}
          {visibleCols.duration && <th style={{ width: 64, textAlign: 'right' }}>{t('workspace.table.colDuration')}</th>}
          <th style={{ width: 114 }}>{t('workspace.table.colActions')}</th>
        </tr>
      </thead>
      <tbody>
        {filteredRows.length === 0 ? (
          <tr>
            <td colSpan={emptyColSpan} className="muted" style={{ padding: 28, textAlign: 'center' }}>
              {t('workspace.table.empty')}
            </td>
          </tr>
        ) : (
          <>
            {listVirtual.virtualized && listVirtual.topSpacerHeight > 0 && (
              <tr aria-hidden="true">
                <td
                  colSpan={11}
                  style={{ height: listVirtual.topSpacerHeight, padding: 0, border: 0 }}
                />
              </tr>
            )}
            {(listVirtual.virtualized
              ? filteredRows.slice(listVirtual.startIndex, listVirtual.endIndex)
              : filteredRows
            ).map((row) => {
              const { dialogue, assignment } = row;
              const gMeta = getGenerationStatusMeta(assignment.generation_status, locale);
              const rMeta = getReviewStatusMeta(assignment.review_status, locale);
              const isSelected = activeDcId === assignment.id;
              const rowPlayRef = getRowPlayableRef(assignment);
              const canPlay = Boolean(rowPlayRef);
              const isRowPlaying =
                isAudioPlaying &&
                canPlay &&
                playingAudio?.audioType === rowPlayRef?.audioType &&
                playingAudio?.audioId === rowPlayRef?.audioId;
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
                  key={assignment.id}
                  draggable
                  className={`${isSelected ? 'selected' : ''} ${isDragging ? 'dragging' : ''} ${dropClass}`}
                  onDragStart={(e) => onRowDragStart(e, dialogue.id)}
                  onDragOver={(e) => onRowDragOver(e, dialogue.id)}
                  onDragLeave={() => onRowDragLeave(dialogue.id)}
                  onDrop={(e) => onRowDrop(e, dialogue.id)}
                  onDragEnd={onRowDragEnd}
                  onClick={() => onSelectRow(assignment.id)}
                >
                  <td
                    style={{ padding: '4px 2px', textAlign: 'center' }}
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
                  <td onClick={(e) => e.stopPropagation()}>
                    <input
                      type="checkbox"
                      aria-label={t('workspace.table.selectRowAria', {
                        id: dialogue.external_id,
                        character: assignment.character_name,
                      })}
                      checked={checkedIds.has(assignment.id)}
                      onChange={() => onToggleChecked(assignment.id)}
                    />
                  </td>
                  <td style={{ textAlign: 'center' }} onClick={(e) => e.stopPropagation()}>
                    <button
                      type="button"
                      className={`row-play-btn ${isRowPlaying ? 'playing' : canPlay ? 'ready' : ''}`}
                      disabled={!canPlay}
                      title={
                        canPlay
                          ? isRowPlaying
                            ? t('audio.pause')
                            : t('workspace.table.playRowTitle', {
                                duration: formatDurationMs(assignment.playable_duration_ms, locale),
                              })
                          : t('workspace.table.cannotPlayTitle')
                      }
                      aria-label={isRowPlaying ? t('audio.pause') : t('workspace.table.playRowAria')}
                      onClick={() => onRowPlayClick(row)}
                    >
                      {isRowPlaying ? <Pause size={11} /> : <Play size={11} />}
                    </button>
                  </td>
                  <td
                    className="mono"
                    style={{ textAlign: 'center' }}
                    title={t('workspace.table.orderCellTitle', {
                      num: orderNum,
                      padded: String(orderNum).padStart(4, '0'),
                      externalId: dialogue.external_id || '-',
                    })}
                  >
                    {orderNum}
                  </td>
                  <td>
                    <div className="row" style={{ gap: 5 }}>
                      {assignment.character_thumbnail_path && (
                        <img
                          className="avatar-sm"
                          src={mediaUrl(assignment.character_thumbnail_path)}
                          alt={assignment.character_name}
                        />
                      )}
                      <span style={{ fontWeight: 500 }}>{assignment.character_name}</span>
                    </div>
                  </td>
                  <td>
                    <div>
                      <RubyText text={dialogue.text} />
                    </div>
                    {dialogue.category && (
                      <span className="muted" style={{ fontSize: 10.5 }}>
                        [{dialogue.category}]
                      </span>
                    )}
                  </td>
                  {visibleCols.captionSpeed && (
                    <td className="muted" style={{ fontSize: 11 }}>
                      <div
                        style={{
                          maxWidth: 118,
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                        }}
                        title={assignment.caption ?? t('workspace.table.captionInherited')}
                      >
                        {assignment.caption || t('workspace.table.defaultCaption')}
                      </div>
                      <div className="mono" style={{ fontSize: 10.5 }}>
                        {assignment.speed
                          ? `${assignment.speed.toFixed(2)}x`
                          : t('workspace.table.defaultSpeed')}
                      </div>
                    </td>
                  )}
                  {visibleCols.status && (
                    <td>
                      <div className="row-wrap" style={{ gap: 3 }}>
                        <span className={`badge ${gMeta.badgeClass}`}>
                          <span aria-hidden="true">{gMeta.symbol}</span> {gMeta.label}
                        </span>
                        {assignment.review_status !== 'unreviewed' && (
                          <span className={`badge ${rMeta.badgeClass}`}>
                            <span aria-hidden="true">{rMeta.symbol}</span> {rMeta.label}
                          </span>
                        )}
                        {(assignment.staleness_flags ?? []).map((flag) => {
                          const fMeta = getStalenessFlagMeta(flag, locale);
                          return (
                            <span
                              key={flag}
                              className={`badge ${fMeta.badgeClass}`}
                              title={fMeta.description || flag}
                            >
                              ! {fMeta.shortLabel}
                            </span>
                          );
                        })}
                      </div>
                    </td>
                  )}
                  {visibleCols.takeCount && (
                    <td className="mono" style={{ textAlign: 'center' }}>
                      {assignment.take_count}
                    </td>
                  )}
                  {visibleCols.duration && (
                    <td className="mono muted" style={{ textAlign: 'right', fontSize: 11 }}>
                      {assignment.playable_duration_ms
                        ? formatDurationMs(assignment.playable_duration_ms, locale)
                        : '—'}
                    </td>
                  )}
                  <td onClick={(e) => e.stopPropagation()}>
                    <div className="row" style={{ gap: 3 }}>
                      <button
                        type="button"
                        className="small icon-btn"
                        title={t('workspace.table.generateRowTitle')}
                        aria-label={t('workspace.table.generateRowAria')}
                        onClick={() => onEnqueueRow(assignment.id)}
                      >
                        <Mic size={11} />
                      </button>
                      <button
                        type="button"
                        className="small icon-btn"
                        title={t('workspace.retakeNewSeed')}
                        aria-label={t('workspace.retakeNewSeed')}
                        onClick={() => onRetakeRow(assignment.id)}
                      >
                        <RefreshCw size={11} />
                      </button>
                      <button
                        type="button"
                        className="small icon-btn"
                        disabled={!assignment.playable_file_path}
                        title={
                          assignment.playable_file_path
                            ? assignment.selected_audio_id
                              ? t('workspace.table.openAdoptedFolderTitle')
                              : t('workspace.table.openLatestFolderTitle')
                            : t('workspace.table.cannotOpenFolderTitle')
                        }
                        aria-label={t('workspace.openFolderAria')}
                        onClick={() => onOpenFolder(assignment.playable_file_path)}
                      >
                        <FolderOpen size={11} />
                      </button>
                      <button
                        type="button"
                        className="small icon-btn danger"
                        title={t('common.delete')}
                        aria-label={t('workspace.table.deleteAssignmentAria')}
                        onClick={() => void onDeleteAssignment(assignment.id)}
                      >
                        <Trash2 size={11} />
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
            {listVirtual.virtualized && listVirtual.bottomSpacerHeight > 0 && (
              <tr aria-hidden="true">
                <td
                  colSpan={11}
                  style={{ height: listVirtual.bottomSpacerHeight, padding: 0, border: 0 }}
                />
              </tr>
            )}
          </>
        )}
      </tbody>
    </table>
  );
}
