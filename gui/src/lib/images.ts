/**
 * How many screenshots a plugin has in a language.
 *
 * Most plugins have one set for all languages. It counts wherever there is
 * none of its own. The backend decides the same way when it serves them.
 */
export function screenshotCount(
  language: string,
  general: number | undefined,
  byLanguage: Record<string, number> | undefined,
): number {
  return byLanguage?.[language] || (general ?? 0);
}

/** The same for a version in the store, which lists addresses. */
export function storeScreenshotCount(
  language: string,
  version: { screenshot_urls?: string[]; screenshot_urls_i18n?: Record<string, string[]> },
): number {
  return version.screenshot_urls_i18n?.[language]?.length || (version.screenshot_urls?.length ?? 0);
}
