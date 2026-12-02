import type { DragEvent as ReactDragEvent } from 'react';
import { FolderOpen, GripVertical, Mic, Pause, Play, RefreshCw, Trash2 } from 'lucide-react';
import { mediaUrl } from '../../api/client';
import type { PlayableAudioRef } from '../../types/api';
import {
  GENERATION_STATUS_META,
  REVIEW_STATUS_META,
  STALENESS_FLAG_META,
  formatDurationMs,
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
          <th style={{ width: 24, padding: '6px 2px' }} title="ドラッグしてセリフ順を並び替え" />
          <th style={{ width: 28 }}>選</th>
          <th style={{ width: 34, textAlign: 'center' }} title="クリックで即試聴">
            聴
          </th>
          <th style={{ width: 52 }} title="並び順（ドラッグ＆ドロップで自動更新）">
            #
          </th>
          <th style={{ width: 118 }}>キャラ</th>
          <th>セリフ本文</th>
          {visibleCols.captionSpeed && <th style={{ width: 120 }}>Caption / 話速</th>}
          {visibleCols.status && <th style={{ width: 118 }}>状態 / 確認</th>}
          {visibleCols.takeCount && <th style={{ width: 38, textAlign: 'center' }}>Take</th>}
          {visibleCols.duration && <th style={{ width: 64, textAlign: 'right' }}>音声長</th>}
          <th style={{ width: 114 }}>操作</th>
        </tr>
      </thead>
      <tbody>
        {filteredRows.length === 0 ? (
          <tr>
            <td colSpan={emptyColSpan} className="muted" style={{ padding: 28, textAlign: 'center' }}>
              セリフがまだありません。上の「セリフ追加」「台本を一括貼付」または下の入力バーから追加してください。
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
              const gMeta =
                GENERATION_STATUS_META[assignment.generation_status] ??
                GENERATION_STATUS_META.not_generated;
              const rMeta =
                REVIEW_STATUS_META[assignment.review_status] ?? REVIEW_STATUS_META.unreviewed;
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
                      title="ドラッグして並び替え"
                      aria-label="ドラッグして並び替え"
                    >
                      <GripVertical size={13} />
                    </span>
                  </td>
                  <td onClick={(e) => e.stopPropagation()}>
                    <input
                      type="checkbox"
                      aria-label={`${dialogue.external_id} ${assignment.character_name} を選択`}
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
                            ? '一時停止'
                            : `この行を即試聴 (${formatDurationMs(assignment.playable_duration_ms)})`
                          : '未生成のため試聴不可'
                      }
                      aria-label={isRowPlaying ? '一時停止' : 'この行を試聴'}
                      onClick={() => onRowPlayClick(row)}
                    >
                      {isRowPlaying ? <Pause size={11} /> : <Play size={11} />}
                    </button>
                  </td>
                  <td
                    className="mono"
                    style={{ textAlign: 'center' }}
                    title={`順番 #${dialogueOrderMap.get(dialogue.id) ?? 1}（{order} = ${String(dialogueOrderMap.get(dialogue.id) ?? 1).padStart(4, '0')}） / 固定台本ID: ${dialogue.external_id || '-'}`}
                  >
                    {dialogueOrderMap.get(dialogue.id) ?? 1}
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
                        title={assignment.caption ?? 'プリセット継承'}
                      >
                        {assignment.caption || '既定Caption'}
                      </div>
                      <div className="mono" style={{ fontSize: 10.5 }}>
                        {assignment.speed ? `${assignment.speed.toFixed(2)}x` : '既定話速'}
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
                          const fMeta = STALENESS_FLAG_META[flag];
                          return (
                            <span
                              key={flag}
                              className={`badge ${fMeta?.badgeClass ?? 'badge-warn'}`}
                              title={fMeta?.description ?? flag}
                            >
                              ! {fMeta?.shortLabel ?? flag}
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
                        ? formatDurationMs(assignment.playable_duration_ms)
                        : '—'}
                    </td>
                  )}
                  <td onClick={(e) => e.stopPropagation()}>
                    <div className="row" style={{ gap: 3 }}>
                      <button
                        type="button"
                        className="small icon-btn"
                        title="この1件を新規生成（キューに追加）"
                        aria-label="この1件を新規生成"
                        onClick={() => onEnqueueRow(assignment.id)}
                      >
                        <Mic size={11} />
                      </button>
                      <button
                        type="button"
                        className="small icon-btn"
                        title="新Seedでリテイク"
                        aria-label="新Seedでリテイク"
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
                              ? '採用中Takeの保存フォルダをエクスプローラーで開く'
                              : '最新Takeの保存フォルダをエクスプローラーで開く'
                            : '未生成のため開けません'
                        }
                        aria-label="保存フォルダを開く"
                        onClick={() => onOpenFolder(assignment.playable_file_path)}
                      >
                        <FolderOpen size={11} />
                      </button>
                      <button
                        type="button"
                        className="small icon-btn danger"
                        title="削除"
                        aria-label="割当を削除"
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
