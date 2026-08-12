/** Похоже ли введённое на ссылку — по этому решается, куда вести из поля поиска. */
export function looksLikeUrl(value: string): boolean {
  const text = value.trim()
  if (!text || /\s/.test(text)) return false
  if (/^https?:\/\//i.test(text)) return true
  // «animego.org/anime/...» без схемы тоже считается ссылкой
  return /^[a-z0-9-]+(\.[a-z0-9-]+)+\/.+/i.test(text) || /^[a-z0-9-]+(\.[a-z]{2,})+$/i.test(text)
}

export function normalizeUrl(value: string): string {
  const text = value.trim()
  if (!text) return ''
  return /^https?:\/\//i.test(text) ? text : `https://${text}`
}

export function hostOf(value: string): string {
  try {
    return new URL(normalizeUrl(value)).hostname.replace(/^www\./, '')
  } catch {
    return ''
  }
}
