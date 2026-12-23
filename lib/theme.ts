export const THEME_STORAGE_KEY = "bi-theme";

/** 切换深浅色并记住选择，返回切换后的状态 */
export function toggleTheme(): boolean {
  const dark = document.documentElement.classList.toggle("dark");
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, dark ? "dark" : "light");
  } catch {
    // 隐私模式下存不了，只在本次访问生效
  }
  return dark;
}
