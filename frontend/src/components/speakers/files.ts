import { ApiError } from '../../api/client'

const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp']

export async function squareSpeakerImage(file: File): Promise<Blob> {
  const invalid = new ApiError('character_image_invalid', 422)
  if (!IMAGE_TYPES.includes(file.type)) throw invalid
  const bitmap = await createImageBitmap(file).catch(() => { throw invalid })
  try {
    const size = Math.min(bitmap.width, bitmap.height)
    const canvas = document.createElement('canvas')
    canvas.width = 256
    canvas.height = 256
    const context = canvas.getContext('2d')
    if (!context) throw invalid
    context.drawImage(bitmap, (bitmap.width - size) / 2, (bitmap.height - size) / 2, size, size, 0, 0, 256, 256)
    return await new Promise<Blob>((resolve, reject) => canvas.toBlob((blob) => blob ? resolve(blob) : reject(invalid), 'image/png'))
  } finally {
    bitmap.close()
  }
}

export async function referenceDuration(file: File): Promise<number> {
  const invalid = new ApiError('character_audio_invalid', 422)
  if (file.size > 64 * 1024 * 1024) throw new ApiError('character_file_too_large', 413)
  const context = new OfflineAudioContext(1, 1, 44100)
  try {
    const audio = await context.decodeAudioData(await file.arrayBuffer())
    return audio.duration
  } catch {
    throw invalid
  }
}

export function adapterUpload(files: File[]): Blob {
  const rootFiles = files.filter((file) => file.webkitRelativePath.split('/').length === 2)
  const byName = new Map(rootFiles.map((file) => [file.name, file]))
  const config = byName.get('adapter_config.json')
  const metadata = byName.get('irodori_lora_metadata.json')
  const weights = byName.get('adapter_model.safetensors')
  if (!config || !metadata || !weights) {
    throw new ApiError('character_lora_invalid', 422)
  }
  const header = new DataView(new ArrayBuffer(8))
  header.setUint32(0, config.size)
  header.setUint32(4, metadata.size)
  return new Blob([header.buffer, config, metadata, weights])
}
