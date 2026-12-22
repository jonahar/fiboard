/** Base path when FiBoard is mounted under a reverse-proxy sub-path.
 *
 * The server injects `window.__FIBOARD_BASE__` into index.html when it
 * runs with --prefix; without a prefix nothing is injected and the base
 * is "" (app at the origin root).
 */

declare global {
  interface Window {
    __FIBOARD_BASE__?: unknown;
  }
}

/** Normalize an injected base value: "" or "/segment[/segment...]". */
export function normalizeBase(raw: unknown): string {
  if (typeof raw !== "string") return "";
  const trimmed = raw.trim().replace(/\/+$/, "");
  if (trimmed === "" || trimmed === "/") return "";
  const withSlash = trimmed.startsWith("/") ? trimmed : `/${trimmed}`;
  const segments = withSlash.slice(1).split("/");
  const valid = segments.every(
    (segment) => segment !== "" && segment !== "." && segment !== ".." &&
      /^[A-Za-z0-9._~-]+$/.test(segment),
  );
  return valid ? withSlash : "";
}

export function basePath(): string {
  return typeof window === "undefined" ? "" : normalizeBase(window.__FIBOARD_BASE__);
}

/** Prefix an absolute app path ("/api/...") with the base path. */
export function withBase(path: string, base: string = basePath()): string {
  return `${base}${path}`;
}
