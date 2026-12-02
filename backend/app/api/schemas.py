"""Pydantic request schemas for REST API."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    project_type: str = Field(default="video_script", pattern="^(video_script|voice_library)$")
    thumbnail_path: str | None = None
    tags: list[str] = Field(default_factory=list)
    default_settings: dict[str, Any] = Field(default_factory=dict)
    output_dir: str | None = None
    notes: str = ""


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    project_type: str | None = None
    thumbnail_path: str | None = None
    tags: list[str] | None = None
    default_settings: dict[str, Any] | None = None
    output_dir: str | None = None
    archived: bool | None = None
    notes: str | None = None


class CharacterCreate(BaseModel):
    slug: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=120)
    thumbnail_path: str | None = None
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    notes: str = ""
    create_default_preset: bool = True


class CharacterUpdate(BaseModel):
    slug: str | None = Field(default=None, min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str | None = Field(default=None, min_length=1, max_length=120)
    thumbnail_path: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    notes: str | None = None
    archived: bool | None = None


class PresetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    is_default: bool = False
    base_model: str = "Aratako/Irodori-TTS-v4.1-Small"
    model_precision: str = "fp32"
    speaker_mode: str = "no_ref"
    ref_audio_paths: list[str] = Field(default_factory=list)
    ref_latent_paths: list[str] = Field(default_factory=list)
    speaker_inversion_path: str | None = None
    lora_adapter_path: str | None = None
    lora_enabled: bool = True
    base_caption: str = ""
    duration_mode: str = "auto"
    default_speed: float = 1.0
    target_seconds: float | None = None
    seed_mode: str = "random"
    fixed_seed: int | None = None
    inference_params: dict[str, Any] = Field(default_factory=dict)
    dictionary_ids: list[str] = Field(default_factory=list)
    notes: str = ""


class PresetUpdate(BaseModel):
    name: str | None = None
    is_default: bool | None = None
    base_model: str | None = None
    model_precision: str | None = None
    speaker_mode: str | None = None
    ref_audio_paths: list[str] | None = None
    ref_latent_paths: list[str] | None = None
    speaker_inversion_path: str | None = None
    lora_adapter_path: str | None = None
    lora_enabled: bool | None = None
    base_caption: str | None = None
    duration_mode: str | None = None
    default_speed: float | None = None
    target_seconds: float | None = None
    seed_mode: str | None = None
    fixed_seed: int | None = None
    inference_params: dict[str, Any] | None = None
    dictionary_ids: list[str] | None = None
    notes: str | None = None
    archived: bool | None = None


class DialogueCreate(BaseModel):
    external_id: str | None = None
    category: str = ""
    original_text: str = ""
    text: str = Field(min_length=1)
    tts_text: str | None = None
    original_speaker: str = ""
    scene_id: str = ""
    cut_id: str = ""
    sort_order: int | None = None
    common_caption: str | None = None
    common_speed: float | None = None
    source: str = ""
    source_url: str = ""
    notes: str = ""
    tags: list[str] = Field(default_factory=list)
    character_ids: list[str] = Field(default_factory=list)
    assign_unassigned_if_empty: bool = False
    initial_caption: str | None = None
    initial_speed: float | None = None


class DialogueUpdate(BaseModel):
    external_id: str | None = None
    category: str | None = None
    original_text: str | None = None
    text: str | None = None
    tts_text: str | None = None
    original_speaker: str | None = None
    scene_id: str | None = None
    cut_id: str | None = None
    sort_order: int | None = None
    common_caption: str | None = None
    common_speed: float | None = None
    notes: str | None = None
    tags: list[str] | None = None


class AssignCharacterRequest(BaseModel):
    character_id: str
    preset_id: str | None = None
    caption: str | None = None
    speed: float | None = None


class BulkAssignCharactersRequest(BaseModel):
    dialogue_ids: list[str] = Field(min_length=1, max_length=2000)
    character_ids: list[str] = Field(min_length=1, max_length=100)


class DialogueCharacterUpdate(BaseModel):
    preset_id: str | None = None
    tts_text: str | None = None
    apply_dictionary_to_manual_tts: bool | None = None
    dictionary_enabled: bool | None = None
    caption_mode: str | None = None
    caption: str | None = None
    emotion: str | None = None
    acting_instruction: str | None = None
    duration_mode: str | None = None
    speed: float | None = None
    target_seconds: float | None = None
    post_speed: float | None = None
    seed: int | None = None
    enabled: bool | None = None
    output_filename: str | None = None
    review_status: str | None = None


class EnqueueRequest(BaseModel):
    dialogue_character_ids: list[str] = Field(min_length=1)
    num_candidates: int = Field(default=1, ge=1, le=8)
    priority: int = 100
    skip_invalid: bool = False
    use_lora: bool | None = None
    order_strategy: str = Field(
        default="script_order", pattern="^(script_order|optimize_model_lora|by_character)$"
    )


class JobUpdateRequest(BaseModel):
    priority: int = Field(ge=1, le=1000)


class JobReorderRequest(BaseModel):
    job_ids: list[str] = Field(min_length=1)


class BulkEditRequest(BaseModel):
    dialogue_character_ids: list[str] = Field(min_length=1)
    # Assignment-level optional updates
    set_preset_id: bool = False
    preset_id: str | None = None
    caption_mode: str | None = Field(
        default=None,
        pattern="^(preset_only|preset_plus_dialogue|preset_plus_character_line|override|none)$",
    )
    caption_action: str = Field(default="none", pattern="^(none|replace|append|clear)$")
    caption_value: str = Field(default="", max_length=1000)
    set_duration_mode: bool = False
    duration_mode: str | None = Field(default=None, pattern="^(auto|speed|seconds)$")
    set_speed: bool = False
    speed: float | None = Field(default=None, ge=0.25, le=4.0)
    set_target_seconds: bool = False
    target_seconds: float | None = Field(default=None, gt=0.0, le=300.0)
    dictionary_enabled: bool | None = None
    enabled: bool | None = None
    set_emotion: bool = False
    emotion: str = Field(default="", max_length=200)
    set_acting_instruction: bool = False
    acting_instruction: str = Field(default="", max_length=500)
    # Dialogue-level optional updates
    set_category: bool = False
    category: str = Field(default="", max_length=120)
    set_scene_id: bool = False
    scene_id: str = Field(default="", max_length=120)
    tags_action: str = Field(default="none", pattern="^(none|add|replace|remove)$")
    tags_value: list[str] = Field(default_factory=list)


class RetakeRequest(BaseModel):
    base_take_id: str | None = None
    seed_mode: str = Field(default="new", pattern="^(new|same|fixed)$")
    fixed_seed: int | None = None
    use_latest_preset: bool = True
    caption_override: str | None = None
    tts_text_override: str | None = None
    duration_mode: str | None = Field(default=None, pattern="^(auto|speed|seconds)$")
    speed_override: float | None = None
    target_seconds_override: float | None = Field(default=None, gt=0.0, le=60.0)
    num_candidates: int = Field(default=1, ge=1, le=8)
    use_lora: bool | None = None


class TakeReviewUpdate(BaseModel):
    review_status: str | None = None
    issue_tags: list[str] | None = None
    notes: str | None = None


class CreateSpeedVariantRequest(BaseModel):
    post_speed: float = Field(ge=0.25, le=4.0)
    notes: str = Field(default="", max_length=500)
    adopt_after: bool = False


class BatchSpeedVariantRequest(BaseModel):
    dialogue_character_ids: list[str] = Field(min_length=1, max_length=1000)
    post_speed: float = Field(ge=0.25, le=4.0)
    source_mode: str = Field(default="adopted_or_latest", pattern="^(adopted_or_latest|latest_only)$")
    adopt_after: bool = False
    notes: str = Field(default="", max_length=500)


class VariantReviewUpdate(BaseModel):
    review_status: str | None = None
    issue_tags: list[str] | None = None
    notes: str | None = None


class PreviewSynthesisRequest(BaseModel):
    text: str = Field(min_length=1)
    preset_id: str | None = None
    caption: str | None = None
    duration_mode: str | None = Field(default=None, pattern="^(auto|speed|seconds)$")
    speed: float = Field(default=1.0, gt=0.1, le=4.0)
    target_seconds: float | None = Field(default=None, gt=0.0, le=60.0)
    apply_dictionary: bool = True
    seed: int | None = None


class DictionaryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scope: str = Field(default="domain", pattern="^(global|domain|character|project)$")
    description: str = ""
    enabled: bool = True
    priority: int = 100
    assign_project_id: str | None = None
    assign_preset_id: str | None = None


class DictionaryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    scope: str | None = Field(default=None, pattern="^(global|domain|character|project)$")
    description: str | None = None
    enabled: bool | None = None
    priority: int | None = None
    archived: bool | None = None


class DictionaryDuplicateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=120)


class DictionaryEntryBulkRequest(BaseModel):
    entry_ids: list[str] = Field(min_length=1, max_length=5000)
    action: str = Field(pattern="^(enable|disable|delete|set_category)$")
    category: str | None = None


class DictionaryAssignmentItem(BaseModel):
    dictionary_id: str
    priority: int = 100
    enabled: bool = True


class DictionaryAssignmentsUpdate(BaseModel):
    assignments: list[DictionaryAssignmentItem] = Field(default_factory=list)


class DictionaryEntryCreate(BaseModel):
    surface: str = Field(min_length=1, max_length=200)
    reading: str = Field(min_length=1, max_length=400)
    category: str = ""
    tags: list[str] = Field(default_factory=list)
    priority: int = 100
    match_type: str = Field(default="exact", pattern="^(exact|word_boundary|case_insensitive)$")
    enabled: bool = True
    notes: str = ""
    source: str = ""
    source_url: str = ""


class DictionaryEntryUpdate(BaseModel):
    surface: str | None = None
    reading: str | None = None
    category: str | None = None
    tags: list[str] | None = None
    priority: int | None = None
    match_type: str | None = None
    enabled: bool | None = None
    notes: str | None = None
    source: str | None = None
    source_url: str | None = None


class DictionaryPreviewRequest(BaseModel):
    text: str
    enabled: bool = True
    project_id: str | None = None
    preset_id: str | None = None
    dictionary_ids: list[str] | None = None


class BrowseFilesRequest(BaseModel):
    directory: str | None = None
    kind: str = Field(default="any", pattern="^(any|audio|speaker_inversion|lora|image|model)$")


class NativePickRequest(BaseModel):
    kind: str = Field(
        default="any",
        pattern="^(any|audio|audio_multi|speaker_inversion|lora|image|model|directory|open_json|open_csv|open_zip)$",
    )
    title: str = ""
    initial_dir: str | None = None


class BulkDialogueCreate(BaseModel):
    items: list[DialogueCreate] = Field(min_length=1, max_length=500)


class DialogueReorderRequest(BaseModel):
    dialogue_ids: list[str] = Field(min_length=1)


class ProjectImportRequest(BaseModel):
    payload: dict[str, Any]
    name_override: str | None = Field(default=None, max_length=200)


class ProjectDuplicateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=200)


class PresetImportRequest(BaseModel):
    payload: dict[str, Any]


class DictionaryImportRequest(BaseModel):
    payload: dict[str, Any]
    target_dictionary_id: str | None = None
    mode: str = Field(default="merge_skip", pattern="^(merge_skip|merge_overwrite|create_new)$")


class SaveJsonDialogRequest(BaseModel):
    category: str = Field(pattern="^(projects|presets|dictionaries|settings|mappings)$")
    suggested_filename: str = Field(min_length=1, max_length=200)
    payload: dict[str, Any]
    title: str = ""


class OpenJsonDialogRequest(BaseModel):
    category: str = Field(pattern="^(projects|presets|dictionaries|settings|mappings)$")
    title: str = ""


class SettingsImportRequest(BaseModel):
    payload: dict[str, Any]
    include_naming: bool = True
    include_engine: bool = True
    include_paths: bool = True


class AudioExportRequest(BaseModel):
    selection_mode: str = Field(default="adopted_only", pattern="^(adopted_only|adopted_or_latest)$")
    character_ids: list[str] | None = None
    categories: list[str] | None = None
    dialogue_character_ids: list[str] | None = None
    filename_template: str | None = None
    output_dir: str | None = None
    include_json_manifest: bool = True
    include_csv_manifest: bool = True
    escape_csv_formulas: bool = False


class ReadingOverrideCreate(BaseModel):
    override_type: str = Field(default="replace", pattern="^(replace|exclude_entry)$")
    surface: str = Field(default="", max_length=200)
    reading: str = Field(default="", max_length=400)
    scope: str = Field(
        default="dialogue_character",
        pattern="^(global|dictionary|dialogue|dialogue_character)$",
    )
    dictionary_id: str | None = None
    excluded_entry_id: str | None = None
    match_type: str = Field(default="exact", pattern="^(exact|word_boundary|case_insensitive)$")


class OpenFolderRequest(BaseModel):
    file_path: str


class ColumnMappingRule(BaseModel):
    column_index: int = Field(ge=0)
    header: str | None = None
    target: str = Field(min_length=1, max_length=64)
    character_slug: str | None = None
    character_field: str | None = None
    extra_key: str | None = None


class ImportSourceMeta(BaseModel):
    source_type: str = Field(pattern="^(csv|tsv|google_sheets)$")
    source_identifier: str = Field(min_length=1, max_length=500)
    sheet_name: str | None = None
    sheet_gid: int | None = None
    cell_range: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TabularImportPreviewRequest(BaseModel):
    raw_text: str | None = None
    file_content_base64: str | None = None
    rows: list[list[Any]] | None = None
    encoding: str = Field(default="auto", pattern="^(auto|utf-8|utf-8-sig|cp932|shift_jis)$")
    delimiter: str = Field(default="auto", pattern="^(auto|csv|tsv|comma|tab|,|\t)$")
    format_type: str = Field(default="auto", pattern="^(auto|wide|long)$")
    header_row_index: int | None = Field(default=0, ge=0)
    column_mappings: list[ColumnMappingRule] | None = None
    preset_id: str | None = None
    duplicate_policy: str = Field(
        default="skip_existing",
        pattern="^(skip_existing|update_existing|append_new)$",
    )
    unknown_character_actions: dict[str, dict[str, Any]] = Field(default_factory=dict)
    default_character_ids: list[str] = Field(default_factory=list)
    zero_pad_numeric_ids: bool = True
    source_meta: ImportSourceMeta | None = None
    match_import_source_id: str | None = None
    source_match_mode: str = Field(
        default="prefer_same_source",
        pattern="^(prefer_same_source|any_in_project|strict_source)$",
    )


class TabularImportCommitRequest(TabularImportPreviewRequest):
    pass


class ExportCsvRequest(BaseModel):
    format_type: str = Field(default="wide", pattern="^(wide|long)$")
    use_native_dialog: bool = False
    suggested_filename: str | None = None
    escape_csv_formulas: bool = False


class ImportMappingCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    format_type: str = Field(default="wide", pattern="^(wide|long)$")
    mapping: dict[str, Any] = Field(default_factory=dict)


class GoogleSheetsCredentialsRequest(BaseModel):
    file_path: str | None = None
    use_native_dialog: bool = False


class GoogleSheetsInspectRequest(BaseModel):
    url_or_id: str = Field(min_length=1, max_length=1000)


class GoogleSheetsFetchRequest(BaseModel):
    url_or_id: str = Field(min_length=1, max_length=1000)
    sheet_name: str | None = None
    cell_range: str | None = None
    project_id: str | None = None


class CategoryRenameRequest(BaseModel):
    old_category: str = Field(min_length=1, max_length=200)
    new_category: str = Field(default="", max_length=200)


class CharacterReorderRequest(BaseModel):
    character_ids: list[str]


class DictionaryImpactScanRequest(BaseModel):
    project_id: str | None = None
    sync_flags: bool = True
    include_acknowledged: bool = True


class AcknowledgeStalenessRequest(BaseModel):
    flag: str | None = Field(default="dictionary_changed", min_length=1, max_length=64)
    flags: list[str] | None = None


class StalenessScanRequest(BaseModel):
    sync_flags: bool = True
    include_acknowledged: bool = True


class DictionaryTabularColumnMapping(BaseModel):
    column_index: int = Field(ge=0)
    header: str | None = None
    target: str = Field(min_length=1, max_length=32)


class DictionaryTabularImportPreviewRequest(BaseModel):
    raw_text: str | None = None
    file_content_base64: str | None = None
    rows: list[list[Any]] | None = None
    encoding: str = Field(default="auto", pattern="^(auto|utf-8|utf-8-sig|cp932|shift_jis)$")
    delimiter: str = Field(default="auto", pattern="^(auto|csv|tsv|comma|tab|,|\t)$")
    header_row_index: int | None = Field(default=0, ge=0)
    column_mappings: list[DictionaryTabularColumnMapping] | None = None
    target_dictionary_id: str | None = None
    mode: str = Field(default="merge_skip", pattern="^(merge_skip|merge_overwrite|create_new)$")


class DictionaryTabularImportCommitRequest(DictionaryTabularImportPreviewRequest):
    new_dictionary_name: str | None = Field(default=None, max_length=120)
    new_dictionary_scope: str = Field(default="domain", pattern="^(global|domain|character|project)$")


class DictionaryExportTabularRequest(BaseModel):
    format_type: str = Field(default="csv", pattern="^(csv|tsv)$")
    category: str | None = None
    entry_ids: list[str] | None = None
    use_native_dialog: bool = False
    suggested_filename: str | None = None
    escape_csv_formulas: bool = False


class ReuseAudioRequest(BaseModel):
    source_type: str = Field(pattern="^(take|variant|asset)$")
    source_id: str = Field(min_length=1, max_length=120)
    notes: str = Field(default="", max_length=500)


class AudioAssetCreateRequest(BaseModel):
    file_path: str = Field(min_length=1, max_length=1000)
    character_id: str | None = None
    asset_type: str = Field(default="reference", pattern="^(reference|voice_clip|external_voice|sfx|other)$")
    storage_mode: str = Field(default="reference", pattern="^(reference|managed)$")
    content_text: str = Field(default="", max_length=1000)
    category: str = Field(default="", max_length=120)
    emotion: str = Field(default="", max_length=120)
    acting_instruction: str = Field(default="", max_length=500)
    source_info: str = Field(default="", max_length=300)
    tags: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=1000)


class AudioAssetScanFolderRequest(BaseModel):
    folder_path: str = Field(min_length=1, max_length=1000)
    character_id: str | None = None
    asset_type: str = Field(default="reference", pattern="^(reference|voice_clip|external_voice|sfx|other)$")
    storage_mode: str = Field(default="reference", pattern="^(reference|managed)$")
    category: str = Field(default="", max_length=120)
    recursive: bool = False
    skip_duplicates: bool = True


class AudioAssetUpdateRequest(BaseModel):
    file_path: str | None = None
    character_id: str | None = None
    asset_type: str | None = Field(default=None, pattern="^(reference|voice_clip|external_voice|sfx|other)$")
    content_text: str | None = None
    category: str | None = None
    emotion: str | None = None
    acting_instruction: str | None = None
    source_info: str | None = None
    tags: list[str] | None = None
    notes: str | None = None


class PromoteReferenceAssetRequest(BaseModel):
    source_type: str = Field(pattern="^(take|variant)$")
    source_id: str = Field(min_length=1, max_length=120)
    storage_mode: str = Field(default="managed", pattern="^(reference|managed)$")
    apply_to_preset_id: str | None = None
    notes: str = Field(default="", max_length=500)


class _ProcessedVariantParams(BaseModel):
    post_speed: float | None = Field(default=None, ge=0.25, le=4.0)
    gain_db: float | None = Field(default=None, ge=-24.0, le=24.0)
    normalize_lufs: float | None = Field(default=None, ge=-30.0, le=-6.0)
    trim_silence: bool = False
    trim_threshold_db: float = Field(default=-45.0, ge=-70.0, le=-15.0)
    pad_start_ms: int = Field(default=0, ge=0, le=5000)
    pad_end_ms: int = Field(default=0, ge=0, le=5000)
    target_sample_rate: int | None = None
    notes: str = Field(default="", max_length=500)
    adopt_after: bool = False


class CreateProcessedVariantRequest(_ProcessedVariantParams):
    pass


class BatchProcessedVariantRequest(_ProcessedVariantParams):
    dialogue_character_ids: list[str] = Field(min_length=1)
    source_mode: str = Field(default="adopted_or_latest", pattern="^(adopted_or_latest|latest_only)$")


class _BackupCreateRequestBase(BaseModel):
    include_audio: bool = False
    note: str = Field(default="", max_length=300)
    destination_dir: str | None = None


class FullBackupRequest(_BackupCreateRequestBase):
    pass


class ProjectBackupRequest(_BackupCreateRequestBase):
    pass


class InspectBackupRequest(BaseModel):
    zip_path: str | None = None
    use_native_dialog: bool = False


class RestoreFullBackupRequest(BaseModel):
    zip_path: str = Field(min_length=1, max_length=1000)
    confirm: bool = False


class RestoreProjectBackupRequest(BaseModel):
    zip_path: str = Field(min_length=1, max_length=1000)
    name_override: str | None = Field(default=None, max_length=200)


class CacheCleanupRequest(BaseModel):
    previews: bool = True
    waveforms: bool = True
    orphan_tmp: bool = True


class QuickSynthesizeRequest(BaseModel):
    text: str = Field(min_length=1)
    caption: str | None = None
    preset_id: str | None = None
    base_model: str | None = None
    model_precision: str | None = None
    duration_mode: str | None = None
    speed: float = 1.0
    target_seconds: float | None = None
    apply_dictionary: bool = True
    seed: int | None = None


class QuickPromoteProjectRequest(BaseModel):
    project_id: str = Field(min_length=1)
    character_id: str | None = None
    category: str = ""


class QuickPromoteReferenceRequest(BaseModel):
    character_id: str | None = None
    apply_to_preset_id: str | None = None
    new_character_slug: str | None = Field(default=None, min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    new_character_name: str | None = Field(default=None, min_length=1, max_length=120)
    notes: str = ""
