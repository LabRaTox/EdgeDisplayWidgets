/**
 * How often a plugin was downloaded, all versions together.
 *
 * The catalog names only the latest version, and its number starts at zero
 * with every release. `null` means the versions are not known yet; then no
 * number is better than one that is too small.
 */
export function totalDownloads(versions: { downloads: number }[] | null | undefined): number | null {
  if (!versions?.length) return null;
  return versions.reduce((sum, version) => sum + version.downloads, 0);
}
