"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { LANG_STORAGE_KEY, pickLang, type Lang } from "./lang-detect";
import type { BoardView, CategoryId, CategoryMeta } from "./types";

interface LangContextValue {
  lang: Lang;
  toggleLang: () => void;
  viewLabel: (view: BoardView) => string;
  tx: (zh: string, en: string) => string;
}

const LangContext = createContext<LangContextValue | null>(null);

const TITLE: Record<Lang, string> = {
  zh: "Backend.Index 后端能力模型榜",
  en: "Backend.Index: which AI model is best at backend work",
};

export function LangProvider({
  categories,
  children,
}: {
  categories: Record<CategoryId, CategoryMeta>;
  children: ReactNode;
}) {
  const [lang, setLang] = useState<Lang>("zh");

  // 赶在露面之前切好语言
  useLayoutEffect(() => {
    let saved: string | null = null;
    try {
      saved = window.localStorage.getItem(LANG_STORAGE_KEY);
    } catch {
      // 隐私模式下读不到，按浏览器语言走
    }
    setLang(pickLang(saved, navigator.languages));
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang === "en" ? "en" : "zh-CN";
    // 语言和页面都换好了，露面
    delete document.documentElement.dataset.switching;
  }, [lang]);

  const toggleLang = useCallback(() => {
    const next: Lang = lang === "zh" ? "en" : "zh";
    setLang(next);
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, next);
    } catch {
      // 隐私模式下存不了，只在本次访问生效
    }
  }, [lang]);

  const value = useMemo<LangContextValue>(
    () => ({
      lang,
      toggleLang,
      viewLabel: (view) => (view === "overall" ? (lang === "en" ? "Overall" : "综合") : categories[view][lang]),
      tx: (zh, en) => (lang === "en" ? en : zh),
    }),
    [lang, toggleLang, categories]
  );

  return (
    <LangContext.Provider value={value}>
      {/* React 会把它放进 head，切语言时标题跟着变 */}
      <title>{TITLE[lang]}</title>
      {children}
    </LangContext.Provider>
  );
}

export function useLang(): LangContextValue {
  return useContext(LangContext)!;
}
