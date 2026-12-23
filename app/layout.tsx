import { Analytics } from "@vercel/analytics/next";
import type { Metadata, Viewport } from "next";
import { Red_Hat_Display, Red_Hat_Text } from "next/font/google";
import { LANG_STORAGE_KEY } from "@/lib/lang-detect";
import { THEME_STORAGE_KEY } from "@/lib/theme";
import "./globals.css";

const display = Red_Hat_Display({ subsets: ["latin"], weight: "variable", variable: "--font-rh-display" });
const text = Red_Hat_Text({ subsets: ["latin"], weight: "variable", variable: "--font-rh-text" });

export const metadata: Metadata = {
  description: "写后端，哪个 AI 最强？只用独立实测的成绩，给现役大模型排名。",
};

/** 手机浏览器顶上那一条，跟首屏的夜空同色 */
export const viewport: Viewport = { themeColor: "#050824" };

// 首屏画出来之前就定好主题。服务器给的总是中文排名页，要换语言或换页面的先藏一下，换好再露面
const boot = `(function(){var d=document.documentElement,t=null,l=null;
try{t=localStorage.getItem("${THEME_STORAGE_KEY}");l=localStorage.getItem("${LANG_STORAGE_KEY}")}catch(e){}
if(t?t==="dark":matchMedia("(prefers-color-scheme: dark)").matches)d.classList.add("dark");
if(location.search||(l?l==="en":!/^(zh|cmn)/i.test(navigator.language)))d.dataset.switching=""})()`;

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-CN" className={`${display.variable} ${text.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: boot }} />
      </head>
      <body>
        {children}
        <Analytics />
      </body>
    </html>
  );
}
