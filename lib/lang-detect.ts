export type Lang = "zh" | "en";

export const LANG_STORAGE_KEY = "bi-lang";

/** 自己选过的优先；没选过就看浏览器的语言偏好，中文和英文谁在前用谁，都没有就用英文 */
export function pickLang(saved: string | null, preferred: readonly string[]): Lang {
  if (saved === "zh" || saved === "en") return saved;
  const first = preferred.find((tag) => /^(zh|cmn|en)\b/i.test(tag));
  return first && !/^en/i.test(first) ? "zh" : "en";
}
