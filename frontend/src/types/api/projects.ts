export interface Project {
  id: string;
  name: string;
  description: string;
  project_type: 'video_script' | 'voice_library';
  thumbnail_path: string | null;
  tags: string[];
  default_settings: Record<string, unknown>;
  output_dir: string | null;
  archived: boolean;
  notes: string;
  created_at: string;
  updated_at: string;
  dialogue_count?: number;
  pair_count?: number;
  generated_count?: number;
}
