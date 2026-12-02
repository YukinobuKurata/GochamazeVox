import { useMemo, useState } from 'react';
import type { FlatRow } from '../components/workspace/types';
import type { Character } from '../types/api';

interface UseWorkspaceSelectionArgs {
  flatRows: FlatRow[];
  filteredRows: FlatRow[];
  characters: Character[];
}

export function useWorkspaceSelection({
  flatRows,
  filteredRows,
  characters,
}: UseWorkspaceSelectionArgs) {
  const [checkedIds, setCheckedIds] = useState<Set<string>>(new Set());

  const selectionSummary = useMemo(() => {
    const visibleIdSet = new Set(filteredRows.map((r) => r.assignment.id));
    const countByChar = new Map<string, { characterId: string; name: string; count: number }>();
    let hiddenCount = 0;
    for (const row of flatRows) {
      const a = row.assignment;
      if (!checkedIds.has(a.id)) continue;
      if (!visibleIdSet.has(a.id)) hiddenCount += 1;
      const cur = countByChar.get(a.character_id);
      if (cur) {
        cur.count += 1;
      } else {
        countByChar.set(a.character_id, {
          characterId: a.character_id,
          name: a.character_name,
          count: 1,
        });
      }
    }
    const perCharacter = characters
      .map((c) => countByChar.get(c.id))
      .filter((x): x is { characterId: string; name: string; count: number } => Boolean(x));
    return {
      total: checkedIds.size,
      hiddenCount,
      perCharacter,
    };
  }, [flatRows, filteredRows, checkedIds, characters]);

  const toggleChecked = (id: string) => {
    setCheckedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const selectByPredicate = (
    pred: (r: FlatRow) => boolean,
    scope: 'filtered' | 'all' = 'filtered',
  ) => {
    const source = scope === 'all' ? flatRows : filteredRows;
    setCheckedIds(new Set(source.filter(pred).map((r) => r.assignment.id)));
  };

  const toggleBulkChecked = (dcIds: string[], allChecked: boolean) => {
    setCheckedIds((prev) => {
      const next = new Set(prev);
      for (const id of dcIds) {
        if (allChecked) next.delete(id);
        else next.add(id);
      }
      return next;
    });
  };

  const uncheckCharacter = (characterId: string) => {
    const toRemove = new Set(
      flatRows.filter((r) => r.assignment.character_id === characterId).map((r) => r.assignment.id),
    );
    setCheckedIds((prev) => {
      const next = new Set<string>();
      for (const id of prev) {
        if (!toRemove.has(id)) next.add(id);
      }
      return next;
    });
  };

  return {
    checkedIds,
    setCheckedIds,
    selectionSummary,
    toggleChecked,
    selectByPredicate,
    toggleBulkChecked,
    uncheckCharacter,
  };
}
