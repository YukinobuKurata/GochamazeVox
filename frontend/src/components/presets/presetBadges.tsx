import type { AssetCheckStatus, CharacterPreset, LoraCompatStatus } from '../../types/api';

export const SPEAKER_MODE_CARDS: Array<{
  value: CharacterPreset['speaker_mode'];
  title: string;
  desc: string;
}> = [
  { value: 'ref_wav', title: '参照音声 (単一WAV)', desc: '1本の参照音声から声質を再現' },
  { value: 'ref_wavs', title: '複数参照音声', desc: '複数WAVを順序結合して再現' },
  { value: 'ref_embed', title: 'Speaker Inversion', desc: '.speaker.safetensors を使用' },
  { value: 'no_ref', title: '参照なし（Caption のみ）', desc: 'Caption のみで生成（LoRA は下のスイッチ）' },
  { value: 'ref_latent', title: 'Reference Latent', desc: '事前抽出 .pt を使用' },
  { value: 'ref_latents', title: '複数 Latent', desc: '複数 .pt を使用' },
];

export function renderAssetStatusBadge(
  status: AssetCheckStatus | undefined,
  currentValue: string | null | undefined,
  savedValue: string | null | undefined,
  kind: 'audio' | 'speaker_inversion' | 'lora',
) {
  const cur = (currentValue ?? '').trim();
  const saved = (savedValue ?? '').trim();
  if (!cur) {
    const tip =
      kind === 'lora'
        ? 'LoRA アダプターは未設定です（未使用の場合は空欄で問題ありません）'
        : kind === 'speaker_inversion'
          ? 'Speaker Inversion ファイルは未設定です（参照音声モード等では空欄で問題ありません）'
          : '参照音声ファイルが未設定です';
    return (
      <span className="badge badge-muted" title={tip}>
        未設定
      </span>
    );
  }
  if (cur !== saved) {
    return (
      <span
        className="badge badge-info"
        title="パスが変更されました。「プリセットを保存」すると存在確認が更新されます"
      >
        ● 未保存
      </span>
    );
  }
  if (status === 'ok') {
    const label = kind === 'lora' ? '✓ LoRA確認済' : '✓ ファイル確認済';
    const tip =
      kind === 'lora'
        ? '指定フォルダ内に adapter_config.json が存在することを確認済みです'
        : '指定パスにファイルが実在することを確認済みです';
    return (
      <span className="badge badge-ok" title={tip}>
        {label}
      </span>
    );
  }
  if (status === 'invalid_format') {
    return (
      <span
        className="badge badge-danger"
        title="フォルダは存在しますが adapter_config.json が見つかりません（PEFT LoRA フォルダを選択してください）"
      >
        ✕ 設定ファイルなし
      </span>
    );
  }
  return (
    <span
      className="badge badge-danger"
      title="指定パスが見つかりません。移動・削除されていないか確認してください"
    >
      ✕ 未発見
    </span>
  );
}

export function renderLoraStatusBadge(
  fileStatus: AssetCheckStatus | undefined,
  compat: LoraCompatStatus | undefined,
  currentValue: string | null | undefined,
  savedValue: string | null | undefined,
  enabled: boolean,
) {
  const cur = (currentValue ?? '').trim();
  if (!cur) {
    return (
      <span className="badge badge-muted" title="LoRA アダプターは未設定です（未使用の場合は空欄で問題ありません）">
        未設定
      </span>
    );
  }
  if (!enabled) {
    return (
      <span className="badge badge-muted" title="パスは保持していますが、生成時には LoRA を送りません">
        オフ（パス保持）
      </span>
    );
  }
  if (cur !== (savedValue ?? '').trim()) {
    return (
      <span className="badge badge-info" title="パスが変更されました。「保存」すると存在確認・互換性検査が更新されます">
        ● 未保存
      </span>
    );
  }
  if (compat === 'mismatch') {
    return (
      <span className="badge badge-danger" title="ベースモデルと LoRA の次元（Small 1280 / Large 2048）が一致しません">
        ✕ モデル不一致
      </span>
    );
  }
  return renderAssetStatusBadge(fileStatus, currentValue, savedValue, 'lora');
}
