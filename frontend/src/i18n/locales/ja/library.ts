export const jaLibrary = {
  // Header & tabs
  'library.title': '音声素材ライブラリ',
  'library.tabListAria': 'ライブラリ種別',
  'library.tab.generated': '生成音声（全プロジェクト横断）',
  'library.tab.assets': '外部音声・参照音声台帳 ({count})',
  'library.action.reload': '再読込',
  'library.action.registerSingle': '単体ファイルを登録',
  'library.action.scanFolder': 'フォルダ一括登録',
  'library.action.verifyAssets': '存在・重複チェック',
  'library.action.promote': '参照音声へ転用',

  // Asset types & storage modes
  'library.assetType.reference': '参照音声',
  'library.assetType.external_voice': '外部音声素材',
  'library.assetType.sfx': '効果音 / SE',
  'library.assetType.other': 'その他',
  'library.storage.managed': '管理コピー',
  'library.storage.reference': '参照のみ',

  // Shared filter / column / field labels
  'library.filter.characterAria': 'キャラクター絞込',
  'library.filter.allCharacters': '全キャラクター',
  'library.filter.projectAria': 'プロジェクト絞込',
  'library.filter.allProjects': '全プロジェクト',
  'library.filter.categoryAria': 'カテゴリー絞込',
  'library.filter.allCategories': '全カテゴリー',
  'library.filter.audioKindAria': '音声種別',
  'library.filter.kindAll': 'Take＋派生音声',
  'library.filter.kindTake': 'オリジナル Take のみ',
  'library.filter.kindVariant': '派生音声のみ',
  'library.filter.reviewStatusAria': '評価ステータス',
  'library.filter.allStatuses': '全ステータス',
  'library.filter.adoptedOnly': '採用済み（★）のみ',
  'library.filter.durationLabel': '長さ(秒):',
  'library.filter.minSecPlaceholder': '最小',
  'library.filter.rangeSep': '〜',
  'library.filter.maxSecPlaceholder': '最大',

  'library.col.audition': '試聴',
  'library.col.characterKind': 'キャラ / 種別',
  'library.col.projectId': 'プロジェクト / ID',
  'library.col.textNotes': 'セリフ本文 / Caption・メモ',
  'library.col.durationSpeed': '長さ / 速度',
  'library.col.statusReuse': '状態 / 再利用',
  'library.col.actions': '操作',

  'library.field.storageMode': '管理方式',
  'library.field.character': 'キャラクター',
  'library.field.characterOptional': 'キャラクター（任意）',
  'library.field.unassigned': '未割当',
  'library.field.assetType': '素材種別',
  'library.field.content': '発話内容',
  'library.field.category': 'カテゴリー',
  'library.field.categoryOptional': 'カテゴリー（任意）',
  'library.field.emotion': '感情',
  'library.field.notes': 'メモ',
  'library.field.notesOptional': 'メモ（任意）',

  // Generated audio sub-tab
  'library.gen.searchPlaceholder': 'セリフ本文・Caption・感情・プロジェクト検索…',
  'library.gen.searching': '検索中…',
  'library.gen.countSummary': '{shown} / {total} 件',
  'library.gen.loading': '音声ライブラリを読み込み中…',
  'library.gen.emptyAdopted':
    '条件に一致する採用済み音声がありません。「採用済み（★）のみ」のチェックを外すとすべての Take / 派生音声を表示できます。',
  'library.gen.emptyAll': '条件に一致する生成音声がありません。',
  'library.gen.noId': '(IDなし)',
  'library.gen.notesPrefix': 'メモ: {notes}',

  // Badges & tooltips
  'library.badge.variant': '派生 ',
  'library.badge.variantSpeed': '派生 {speed}x',
  'library.badge.takeNum': 'Take #{num}',
  'library.badge.fileMissing': 'ファイル欠損',
  'library.badge.reuseCount': '再利用 {count}件',
  'library.badge.missing': '欠損',
  'library.badge.ok': '正常',
  'library.badge.duplicateCount': '重複 {count}件',
  'library.tooltip.fileNotFoundDisk': '音声ファイルがディスク上に見つかりません',
  'library.tooltip.fileNotFound': 'ファイルが見つかりません',
  'library.tooltip.promote': 'この音声を参照音声アセットとして登録・プリセットへ転用',
  'library.tooltip.relinkEdit': 'パス再設定・編集',
  'library.tooltip.editMeta': 'メタデータ編集',
  'library.tooltip.deleteAsset': '台帳から削除（元ファイルは削除しません）',

  // External & reference assets sub-tab
  'library.verify.summary':
    '登録計 {total} 件 ／ 欠損 {missing} 件 ／ SHA-256 重複グループ {groups} 組',
  'library.assets.searchPlaceholder': 'ファイル名・セリフ内容・メモ検索…',
  'library.assets.typeFilterAria': '素材種別絞込',
  'library.assets.allTypes': '全種別',
  'library.assets.missingOnly': '欠損ファイルのみ',
  'library.assets.loading': '読込中…',
  'library.assets.empty':
    '外部音声・参照音声アセットはまだ登録されていません。「単体ファイルを登録」または「フォルダ一括登録」から既存 WAV を管理できます（元ファイルの移動や削除は行いません）。',
  'library.assets.col.filePath': 'ファイル名 / パス',
  'library.assets.col.contentNotes': '内容・カテゴリー・メモ',
  'library.assets.col.durationFormat': '長さ / 形式',
  'library.assets.col.status': '状態',
  'library.assets.unassignedParen': '(未割当)',
  'library.assets.categoryPrefix': 'カテゴリー: {category} · ',

  // Promote modal
  'library.promote.title': '生成済み音声を参照音声へ転用',
  'library.promote.storageManaged':
    '管理コピー（user-data/assets/reference-audio/ へ安全に複製・おすすめ）',
  'library.promote.storageReference': '参照のみ（元ファイルをコピーせずパス参照）',
  'library.promote.presetLabel': '同時に追加するキャラクタープリセット（任意）',
  'library.promote.presetNone': '（台帳へ登録のみ・プリセットへは追加しない）',
  'library.promote.notesPlaceholder': '例: 落ち着いたトーンの参照音声として転用',
  'library.promote.submitting': '転用中…',
  'library.promote.submit': '参照音声として登録',

  // Register single asset modal
  'library.register.title': '外部音声・参照音声ファイルを台帳へ登録',
  'library.register.filePathLabel': '音声ファイルパス（WAV / FLAC / MP3 等）',
  'library.register.filePathPlaceholder': '例: C:\\VoiceAssets\\speaker_a_ref.wav',
  'library.register.pickFile': 'ファイル選択',
  'library.register.storageReference': '参照のみ（元ファイルをコピーせずパスを記録）',
  'library.register.storageManaged': '管理コピー（user-data/assets/reference-audio/ へ複製）',
  'library.register.contentLabel': '発話内容・説明（任意）',
  'library.register.contentPlaceholder': '例: なるほどね！',
  'library.register.categoryPlaceholder': '例: 相づち',
  'library.register.submitting': '登録中…',
  'library.register.submit': '台帳へ登録',

  // Scan folder modal
  'library.scan.title': 'フォルダ内の音声ファイルを一括登録',
  'library.scan.desc':
    '指定フォルダ内の音声ファイル（WAV / FLAC / MP3 / M4A / OGG / OPUS）をスキャンして台帳へ登録します。元ファイルは変更・移動しません。',
  'library.scan.folderLabel': '対象フォルダ',
  'library.scan.folderPlaceholder': '例: C:\\VoiceAssets\\References',
  'library.scan.pickFolder': 'フォルダ選択',
  'library.scan.recursive': 'サブフォルダも含める',
  'library.scan.skipDup': '同一内容（SHA-256一致）の重複をスキップ',
  'library.scan.submitting': 'スキャン中…',
  'library.scan.submit': '一括登録を実行',

  // Edit / relink asset modal
  'library.edit.title': '音声素材メタデータ編集 / パス再設定',
  'library.edit.filePathLabel': 'ファイルパス（欠損時は再指定できます）',
  'library.edit.relinkFile': 'ファイル再選択',
  'library.edit.submitting': '保存中…',
  'library.edit.submit': '変更を保存',

  // Native dialogs, confirms & toasts
  'library.dialog.pickAudio': '登録する音声ファイルを選択',
  'library.dialog.pickFolder': '音声素材フォルダを選択',
  'library.dialog.relinkAudio': '再設定する音声ファイルを選択',
  'library.confirm.deleteAsset':
    '台帳から「{filename}」を削除しますか？\n（※ディスク上の音声ファイル本体は削除されません）',
  'library.toast.promotedWithPreset':
    '参照音声として登録し、プリセット「{preset}」に追加しました。',
  'library.toast.promotedAsset': '参照音声アセット「{filename}」として登録しました。',
  'library.toast.requireFilePath': '音声ファイルパスを指定してください。',
  'library.toast.dupExistingNote': '（※同一SHA-256の登録済み素材が {count} 件あります）',
  'library.toast.registeredAsset': '音声素材「{filename}」を台帳へ登録しました。{dupNote}',
  'library.toast.requireFolderPath': 'フォルダパスを指定してください。',
  'library.toast.scanComplete':
    'フォルダ取込完了: 登録 {registered} 件 / スキップ {skipped} 件 / エラー {errors} 件（検出 {scanned} 件）',
  'library.toast.verifyComplete':
    '検証完了（計 {total} 件）: 欠損 {missing} 件 / 重複グループ {dupGroups} 組',
  'library.toast.metadataUpdated': '音声素材メタデータを更新しました。',
  'library.toast.assetDeleted':
    '台帳から「{filename}」を削除しました（元ファイルは保持されています）。',
} as const;
