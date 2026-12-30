/** How a file from the server reaches the user (diagnostics zip).
 *
 * The Home Assistant app on iOS cannot save a blob (NSURLErrorDomain -999): there the signed
 * path itself. The app on Android saves a signed path as "<untitled>", but a blob fine (the
 * cost log CSV): there, and in a browser, a blob with the server's file name. */

/** iPhone, iPad (also when it reports itself as a Mac) and iPod. */
export function isIos(
  userAgent: string,
  platform: string,
  touchPoints: number,
): boolean {
  if (/iPad|iPhone|iPod/.test(userAgent)) return true;
  return platform === "MacIntel" && touchPoints > 1;
}

/** The file name from a Content-Disposition header, else the fallback. */
export function fileName(disposition: string | null, fallback: string): string {
  return /filename="?([^";]+)"?/.exec(disposition ?? "")?.[1] ?? fallback;
}
