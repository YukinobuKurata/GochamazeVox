import { describe, expect, it } from 'vitest';
import {
  buildDictionarySegments,
  buildTimestampedExportFilename,
  extractRubyPairs,
  formatDurationMs,
  formatLocalTimestamp,
  inferIrodoriModelFamily,
  parseRubySegments,
  renderFilenameTemplatePreview,
  speedToDurationScale,
} from './format';

describe('format helpers', () => {
  it('converts speed to inverse duration_scale safely', () => {
    expect(speedToDurationScale(1.0)).toBe(1.0);
    expect(speedToDurationScale(1.25)).toBe(0.8);
    expect(speedToDurationScale(0)).toBe(1.0);
  });

  it('formats duration in seconds', () => {
    expect(formatDurationMs(0)).toBe('-');
    expect(formatDurationMs(3450)).toBe('3.45秒');
  });

  it('builds highlighted dictionary replacement segments', () => {
    const segs = buildDictionarySegments('役小角は修験道の開祖です', [
      {
        entry_id: 'e1',
        dictionary_id: 'd1',
        dictionary_name: '共通辞書',
        surface: '役小角',
        matched_text: '役小角',
        reading: 'えんのおづぬ',
        start: 0,
        end: 3,
        tier: 6,
      },
      {
        entry_id: 'e2',
        dictionary_id: 'd1',
        dictionary_name: '共通辞書',
        surface: '修験道',
        matched_text: '修験道',
        reading: 'しゅげんどう',
        start: 4,
        end: 7,
        tier: 6,
      },
    ]);
    expect(segs.map((s) => s.text).join('')).toBe('えんのおづぬはしゅげんどうの開祖です');
    expect(segs.filter((s) => s.replaced)).toHaveLength(2);
  });

  it('parses inline ruby segments accurately', () => {
    const segs = parseRubySegments('今日は|赤い花《レッドフラワー》と漢字《かんじ》と《引用》です');
    expect(segs).toEqual([
      { type: 'text', text: '今日は' },
      { type: 'ruby', text: '赤い花', reading: 'レッドフラワー' },
      { type: 'text', text: 'と' },
      { type: 'ruby', text: '漢字', reading: 'かんじ' },
      { type: 'text', text: 'と《引用》です' },
    ]);
  });

  it('renders filename template previews with {order}, {YYMMDD}, and other placeholders', () => {
    expect(renderFilenameTemplatePreview('{order}_{character}_{take}.wav')).toBe(
      '0001_speaker_a_take001.wav',
    );
    expect(renderFilenameTemplatePreview('{order_num}-{line_id}_{character}')).toBe(
      '1-0003_speaker_a.wav',
    );
    expect(renderFilenameTemplatePreview('{YYMMDD}_{order}_{character}_{take}.wav')).toBe(
      '261130_0001_speaker_a_take001.wav',
    );
    expect(renderFilenameTemplatePreview('{yymmdd}_{order}_{character}.wav')).toBe(
      '261130_0001_speaker_a.wav',
    );
    expect(
      renderFilenameTemplatePreview('{YYMMDD}_{order}_{character}{Speaker Inversion}{LoRA}_{take}.wav'),
    ).toBe('261130_0001_speaker_a_SI_LoRA_take001.wav');
    expect(
      renderFilenameTemplatePreview('{YYMMDD}_{project_id}_{order}_{take}_{character}_{text}.wav'),
    ).toBe('261130_a1b2c3d4_0001_take001_speaker_a_逆にハイセンス.wav');
    expect(renderFilenameTemplatePreview('{order}_{character}_{text:4}.wav')).toBe(
      '0001_speaker_a_逆にハイ.wav',
    );
    expect(
      renderFilenameTemplatePreview('{order}_{character}{target_seconds}{variant}.wav'),
    ).toBe('0001_speaker_a_3.5s_speed115.wav');
  });

  it('extracts deduplicated ruby pairs for quick dictionary registration', () => {
    expect(
      extractRubyPairs('能舞台の|老松《おいまつ》と鏡板《かがみいた》、また｜老松《おいまつ》だよ'),
    ).toEqual([
      { surface: '老松', reading: 'おいまつ' },
      { surface: '鏡板', reading: 'かがみいた' },
    ]);
  });

  it('formats local YYMMDD_HHMMSS timestamps for export filenames', () => {
    const dt = new Date(2026, 10, 30, 16, 52, 9);
    expect(formatLocalTimestamp(dt)).toBe('261130_165209');
    expect(
      buildTimestampedExportFilename('鏡板 能舞台', '.irodori-project.json', 'project', dt),
    ).toBe('鏡板_能舞台_261130_165209.irodori-project.json');
  });

  it('infers Small vs Large Irodori model family', () => {
    expect(inferIrodoriModelFamily('Aratako/Irodori-TTS-v4.1-Small')).toBe('small');
    expect(inferIrodoriModelFamily('Aratako/Irodori-TTS-v4-Large')).toBe('large');
    expect(inferIrodoriModelFamily('local/custom.safetensors')).toBe('unknown');
  });
});
