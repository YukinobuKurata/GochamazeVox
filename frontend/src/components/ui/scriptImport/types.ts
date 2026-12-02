import type { Character, ColumnMappingRule } from '../../../types/api';

export interface ScriptImportModalProps {
  open: boolean;
  projectId: string | null;
  characters: Character[];
  onClose: () => void;
  onImported: () => Promise<void>;
  onGoSettings?: () => void;
  onNotify: (msg: string, isError?: boolean, action?: { label: string; onClick: () => void }) => void;
}

export type SourceTab = 'csv' | 'tsv' | 'google_sheets';
export type WizardStep = 1 | 2 | 3;
export type CsvEncoding = 'auto' | 'utf-8' | 'utf-8-sig' | 'cp932';
export type FormatType = 'auto' | 'wide' | 'long';
export type DuplicatePolicy = 'skip_existing' | 'update_existing' | 'append_new';
export type SourceMatchMode = 'prefer_same_source' | 'strict_source' | 'any_in_project';
export type PreviewActionFilter = 'all' | 'create' | 'update' | 'skip';

export interface LoadedSource {
  sourceType: SourceTab;
  sourceIdentifier: string;
  rawText?: string;
  fileContentBase64?: string;
  rows?: string[][];
  sheetName?: string | null;
  sheetGid?: number | null;
  cellRange?: string | null;
  metadata?: Record<string, unknown>;
}

export function arrayBufferToBase64(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let binary = '';
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunkSize));
  }
  return btoa(binary);
}

export function encodeMappingValue(rule: ColumnMappingRule): string {
  if (rule.target === 'character_field' && rule.character_slug && rule.character_field) {
    return `char:${rule.character_slug}:${rule.character_field}`;
  }
  return rule.target;
}

export function decodeMappingValue(value: string, existing: ColumnMappingRule): ColumnMappingRule {
  if (value.startsWith('char:')) {
    const parts = value.split(':');
    return {
      ...existing,
      target: 'character_field',
      character_slug: parts[1] || '',
      character_field: parts[2] || 'caption',
      extra_key: null,
    };
  }
  if (value === 'extra_metadata') {
    return {
      ...existing,
      target: 'extra_metadata',
      character_slug: null,
      character_field: null,
      extra_key: existing.extra_key || existing.header || `col_${existing.column_index + 1}`,
    };
  }
  return {
    ...existing,
    target: value,
    character_slug: null,
    character_field: null,
    extra_key: null,
  };
}
