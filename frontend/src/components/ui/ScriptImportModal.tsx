import { ArrowLeft, ArrowRight, Check } from 'lucide-react';
import { useI18n } from '../../i18n';
import { ModalDialog } from './ModalDialog';
import { ImportStepMapping } from './scriptImport/ImportStepMapping';
import { ImportStepPreview } from './scriptImport/ImportStepPreview';
import { ImportStepSource } from './scriptImport/ImportStepSource';
import type { ScriptImportModalProps, WizardStep } from './scriptImport/types';
import { useScriptImportState } from './scriptImport/useScriptImportState';

export function ScriptImportModal({
  open,
  projectId,
  characters,
  onClose,
  onImported,
  onGoSettings,
  onNotify,
}: ScriptImportModalProps) {
  const { t } = useI18n();
  const s = useScriptImportState({
    open,
    projectId,
    characters,
    onClose,
    onImported,
    onNotify,
  });

  return (
    <ModalDialog
      open={open}
      title={t('modal.scriptImport.title')}
      onClose={onClose}
      maxWidth={940}
      footer={
        <>
          {s.step > 1 && (
            <button
              type="button"
              disabled={s.loadingPreview || s.committing}
              onClick={() => s.setStep((prev) => (prev === 3 ? 2 : 1))}
            >
              <ArrowLeft size={13} /> {t('common.back')}
            </button>
          )}
          <div style={{ flex: 1 }} />
          <button type="button" disabled={s.committing} onClick={onClose}>
            {t('common.cancel')}
          </button>
          {s.step === 1 && (
            <button
              type="button"
              className="primary"
              disabled={s.loadingPreview || s.fetchingSheet}
              onClick={() => void s.handleProceedFromStep1()}
            >
              {s.loadingPreview || s.fetchingSheet
                ? t('common.loading')
                : t('modal.scriptImport.toMappingBtn')}{' '}
              <ArrowRight size={13} />
            </button>
          )}
          {s.step === 2 && (
            <button
              type="button"
              className="primary"
              disabled={s.loadingPreview || !s.preview}
              onClick={() => s.setStep(3)}
            >
              {t('modal.scriptImport.toPreviewBtn')} <ArrowRight size={13} />
            </button>
          )}
          {s.step === 3 && (
            <button
              type="button"
              className="primary"
              disabled={s.committing || s.loadingPreview || !s.preview || !s.preview.can_commit}
              onClick={() => void s.handleCommit()}
            >
              <Check size={13} />{' '}
              {s.committing
                ? t('modal.scriptImport.committing')
                : t('modal.scriptImport.commitBtn', {
                    create: s.preview?.summary.create_count ?? 0,
                    update: s.preview?.summary.update_count ?? 0,
                  })}
            </button>
          )}
        </>
      }
    >
      <input
        ref={s.csvFileInputRef}
        type="file"
        accept=".csv,.tsv,.txt,text/csv,text/tab-separated-values"
        className="visually-hidden"
        onChange={s.handleCsvInputChange}
      />
      <input
        ref={s.mappingJsonInputRef}
        type="file"
        accept=".json,application/json"
        className="visually-hidden"
        onChange={async (e) => {
          const file = e.target.files?.[0];
          e.target.value = '';
          if (!file) return;
          try {
            const parsed = JSON.parse(await file.text()) as Record<string, unknown>;
            await s.applyImportedMappingJson(parsed);
          } catch (err) {
            onNotify(t('modal.scriptImport.jsonReadError', { error: String(err) }), true);
          }
        }}
      />

      {/* Stepper indicator */}
      <div className="row" style={{ gap: 8, marginBottom: 14, flexWrap: 'wrap' }}>
        {[
          { num: 1 as WizardStep, label: t('modal.scriptImport.step1') },
          { num: 2 as WizardStep, label: t('modal.scriptImport.step2') },
          { num: 3 as WizardStep, label: t('modal.scriptImport.step3') },
        ].map((st) => (
          <span
            key={st.num}
            className={`badge ${s.step === st.num ? 'badge-running' : s.step > st.num ? 'badge-ok' : 'badge-muted'}`}
            style={{ padding: '4px 10px', fontSize: 12 }}
          >
            {st.label}
          </span>
        ))}
        {s.preview && (
          <span className="muted mono" style={{ marginLeft: 'auto', fontSize: 11.5 }}>
            {t('modal.scriptImport.previewMeta', {
              format:
                s.preview.format_type === 'wide'
                  ? t('modal.scriptImport.formatWideShort')
                  : t('modal.scriptImport.formatLongShort'),
              rows: s.preview.total_input_rows,
              cols: s.preview.headers.length,
              encoding: s.preview.detected_encoding,
            })}
          </span>
        )}
      </div>

      {/* STEP 1: Source selection */}
      {s.step === 1 && (
        <ImportStepSource
          sourceTab={s.sourceTab}
          onChangeSourceTab={s.setSourceTab}
          csvFileInputRef={s.csvFileInputRef}
          csvFileName={s.csvFileName}
          csvEncoding={s.csvEncoding}
          onChangeCsvEncoding={s.setCsvEncoding}
          csvDragOver={s.csvDragOver}
          onSetCsvDragOver={s.setCsvDragOver}
          onCsvDrop={s.handleCsvDrop}
          tsvText={s.tsvText}
          onChangeTsvText={s.setTsvText}
          sheetsStatus={s.sheetsStatus}
          sheetsUrl={s.sheetsUrl}
          onChangeSheetsUrl={s.setSheetsUrl}
          sheetsInspect={s.sheetsInspect}
          selectedSheetName={s.selectedSheetName}
          onChangeSelectedSheetName={s.setSelectedSheetName}
          cellRange={s.cellRange}
          onChangeCellRange={s.setCellRange}
          inspectingSheet={s.inspectingSheet}
          fetchingSheet={s.fetchingSheet}
          sheetsHistory={s.sheetsHistory}
          onInspectSheet={s.handleInspectSheet}
          onLoadFromHistory={s.handleLoadFromHistory}
          onClose={onClose}
          onGoSettings={onGoSettings}
        />
      )}

      {/* STEP 2: Mapping & Options */}
      {s.step === 2 && s.preview && s.columnMappings && (
        <ImportStepMapping
          preview={s.preview}
          columnMappings={s.columnMappings}
          characters={characters}
          importSources={s.importSources}
          presets={s.presets}
          selectedPresetId={s.selectedPresetId}
          selectedPreset={s.selectedPreset}
          formatType={s.formatType}
          headerRowIndex={s.headerRowIndex}
          duplicatePolicy={s.duplicatePolicy}
          zeroPadNumericIds={s.zeroPadNumericIds}
          sourceMatchMode={s.sourceMatchMode}
          matchImportSourceId={s.matchImportSourceId}
          newPresetName={s.newPresetName}
          savingPreset={s.savingPreset}
          previewError={s.previewError}
          unknownCharActions={s.unknownCharActions}
          defaultCharIds={s.defaultCharIds}
          hasWideCharColumns={s.hasWideCharColumns}
          availableCharacterSlugs={s.availableCharacterSlugs}
          onChangeFormat={s.handleChangeFormat}
          onChangeHeaderRow={s.handleChangeHeaderRow}
          onChangeDuplicatePolicy={s.handleChangeDuplicatePolicy}
          onChangeZeroPadNumericIds={s.handleChangeZeroPadNumericIds}
          onChangeSourceMatchMode={s.handleChangeSourceMatchMode}
          onChangeMatchImportSourceId={s.handleChangeMatchImportSourceId}
          onApplyPreset={s.handleApplyPreset}
          onDeletePreset={s.handleDeletePreset}
          onChangeNewPresetName={s.setNewPresetName}
          onSavePreset={s.handleSavePreset}
          onExportMappingJson={s.handleExportMappingJson}
          onImportMappingJson={s.handleImportMappingJson}
          onChangeUnknownCharAction={s.handleChangeUnknownCharAction}
          onToggleDefaultChar={s.handleToggleDefaultChar}
          onUpdateColumnMapping={s.handleUpdateColumnMapping}
        />
      )}

      {/* STEP 3: Validation Preview & Commit */}
      {s.step === 3 && s.preview && (
        <ImportStepPreview
          preview={s.preview}
          filteredPreviewRows={s.filteredPreviewRows}
          previewActionFilter={s.previewActionFilter}
          previewSearch={s.previewSearch}
          onChangePreviewActionFilter={s.setPreviewActionFilter}
          onChangePreviewSearch={s.setPreviewSearch}
        />
      )}
    </ModalDialog>
  );
}
