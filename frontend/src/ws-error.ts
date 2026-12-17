// REVIEW-audit-consistentie A3/A4: a websocket error in the panel's own language. The backend sends a
// `translation_key` (with placeholders) next to its English message; the panel has the same texts
// under `ws_errors`. Without a key, or a key the panel does not know, the message stays.
import { t, type Lang } from "./i18n";
import en from "./locales/en.json";

interface WsError {
  message?: string;
  translation_key?: string;
  translation_placeholders?: Record<string, string | number> | null;
}

const KNOWN = new Set(
  Object.keys((en as { ws_errors?: object }).ws_errors ?? {}),
);

export function wsErrorText(err: unknown, lang: Lang): string {
  const e = (err ?? {}) as WsError;
  const key = typeof e.translation_key === "string" ? e.translation_key : "";
  if (key && KNOWN.has(key))
    return t(lang, `ws_errors.${key}`, e.translation_placeholders ?? {});
  return e.message ?? String(err);
}
