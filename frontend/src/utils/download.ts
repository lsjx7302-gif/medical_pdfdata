export function fileNameFromDisposition(
  disposition: string | undefined,
  fallback: string
): string {
  if (!disposition) {
    return fallback
  }
  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(disposition)
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim())
    } catch {
      // fall through to the ASCII form
    }
  }
  const asciiMatch = /filename="?([^";]+)"?/i.exec(disposition)
  return asciiMatch?.[1]?.trim() || fallback
}

export function saveBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
