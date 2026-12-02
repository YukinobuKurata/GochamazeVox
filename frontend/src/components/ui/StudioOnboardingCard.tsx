import { useMemo, useState } from 'react';
import { Check, FolderPlus, Sparkles, Users } from 'lucide-react';
import { api } from '../../api/client';
import { useI18n } from '../../i18n';
import type { Character, DiagnosticsResponse } from '../../types/api';
import { splitCharacters } from '../../utils/characters';

interface StudioOnboardingCardProps {
  characters: Character[];
  hasProjects: boolean;
  diagnostics: DiagnosticsResponse | null;
  onRefreshCharacters: () => Promise<void>;
  onRefreshProjects: () => Promise<void>;
  onSelectProject: (id: string) => void;
  onGoPresets: () => void;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function StudioOnboardingCard({
  characters,
  hasProjects,
  diagnostics,
  onRefreshCharacters,
  onRefreshProjects,
  onSelectProject,
  onGoPresets,
  onNotify,
}: StudioOnboardingCardProps) {
  const { t } = useI18n();
  const [projName, setProjName] = useState(() => t('onboarding.defaultProjectName'));
  const [includeSample, setIncludeSample] = useState(true);
  const [busy, setBusy] = useState(false);

  const { userCharacters, unassignedCharacter } = useMemo(
    () => splitCharacters(characters),
    [characters],
  );
  const hasChars = userCharacters.length > 0;

  const handleBootstrap = async () => {
    setBusy(true);
    try {
      const res = await api.bootstrapLocalDefaults();
      await onRefreshCharacters();
      onNotify(
        t('onboarding.toast.bootstrapped', {
          created: res.created.join(', ') || t('common.none'),
        }),
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const handleCreateFirstProject = async () => {
    if (!projName.trim()) return;
    setBusy(true);
    try {
      const created = await api.createProject({
        name: projName.trim(),
        project_type: 'video_script',
      });
      if (includeSample) {
        const c0 = userCharacters[0]?.id ?? unassignedCharacter?.id ?? null;
        const c1 = userCharacters[1]?.id ?? c0;
        await api.createDialoguesBulk(created.id, [
          {
            text: t('onboarding.sample1Text'),
            category: t('onboarding.sample1Category'),
            character_ids: c0 ? [c0] : [],
            assign_unassigned_if_empty: !c0,
          },
          {
            text: t('onboarding.sample2Text'),
            category: t('onboarding.sample2Category'),
            character_ids: c1 ? [c1] : [],
            assign_unassigned_if_empty: !c1,
          },
          {
            text: t('onboarding.sample3Text'),
            category: t('onboarding.sample3Category'),
            character_ids: c0 ? [c0] : [],
            assign_unassigned_if_empty: !c0,
          },
        ]);
      }
      await onRefreshProjects();
      onSelectProject(created.id);
      onNotify(t('project.toast.created', { name: created.name }));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="onboarding-wrap">
      <div className="onboarding-card">
        <div className="row" style={{ gap: 10, marginBottom: 6 }}>
          <span className="brand-mark" style={{ width: 32, height: 32 }}>
            <Sparkles size={17} />
          </span>
          <div>
            <h2 style={{ margin: 0, fontSize: 17 }}>{t('onboarding.title')}</h2>
            <div className="muted" style={{ fontSize: 12 }}>
              {t('onboarding.subtitle')}
            </div>
          </div>
        </div>

        {/* Step 1: Characters */}
        <div className={`onboarding-step ${hasChars ? 'done' : ''}`}>
          <span className="onboarding-num">{hasChars ? <Check size={14} /> : '1'}</span>
          <div style={{ flex: 1 }}>
            <div style={{ fontWeight: 700, marginBottom: 3 }}>
              {t('onboarding.step1Title')}
              {hasChars && (
                <span className="badge badge-ok" style={{ marginLeft: 8 }}>
                  {t('onboarding.step1Registered', { count: userCharacters.length })}
                </span>
              )}
            </div>
            <div className="muted" style={{ fontSize: 12, marginBottom: 8 }}>
              {t('onboarding.step1Desc')}
            </div>
            <div className="row-wrap">
              {diagnostics?.local_defaults_available && !hasChars && (
                <button
                  type="button"
                  className="primary"
                  disabled={busy}
                  onClick={() => void handleBootstrap()}
                >
                  <Sparkles size={13} /> {t('onboarding.bootstrapBtn')}
                </button>
              )}
              <button type="button" onClick={onGoPresets}>
                <Users size={13} /> {t('onboarding.openPresetsBtn')}
              </button>
            </div>
          </div>
        </div>

        {/* Step 2: Project */}
        <div className={`onboarding-step ${hasProjects ? 'done' : ''}`}>
          <span className="onboarding-num">{hasProjects ? <Check size={14} /> : '2'}</span>
          <div style={{ flex: 1 }}>
            <div style={{ fontWeight: 700, marginBottom: 3 }}>{t('onboarding.step2Title')}</div>
            <div className="muted" style={{ fontSize: 12, marginBottom: 8 }}>
              {t('onboarding.step2Desc')}
            </div>
            <div className="row-wrap" style={{ marginBottom: 8 }}>
              <input
                type="text"
                style={{ flex: 1, minWidth: 200 }}
                placeholder={t('onboarding.projectPlaceholder')}
                value={projName}
                onChange={(e) => setProjName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && hasChars) void handleCreateFirstProject();
                }}
              />
              <button
                type="button"
                className="primary"
                disabled={busy || !hasChars || !projName.trim()}
                onClick={() => void handleCreateFirstProject()}
              >
                <FolderPlus size={13} /> {t('onboarding.createAndStartBtn')}
              </button>
            </div>
            <label className="row" style={{ fontSize: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={includeSample}
                onChange={(e) => setIncludeSample(e.target.checked)}
              />
              <span>{t('onboarding.includeSampleLabel')}</span>
            </label>
          </div>
        </div>
      </div>
    </div>
  );
}
