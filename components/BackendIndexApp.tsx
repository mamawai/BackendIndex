"use client";

import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { LangProvider } from "@/lib/i18n";
import { HOME, readRoute, routeUrl, type Page, type Route } from "@/lib/route";
import type { Snapshot } from "@/lib/types";
import { CompareTray } from "./CompareTray";
import { CompareView } from "./CompareView";
import { EvidenceDrawer } from "./EvidenceDrawer";
import { Footer } from "./Footer";
import { Header } from "./Header";
import { LeaderboardView } from "./LeaderboardView";
import { MethodologyView } from "./MethodologyView";
import { ParetoView } from "./ParetoView";

export function BackendIndexApp({ snapshot }: { snapshot: Snapshot }) {
  const everyone = useMemo(() => snapshot.models.map((m) => m.id), [snapshot]);
  const [route, setRoute] = useState<Route>(HOME);
  // 详情里的上一个、下一个，按点开它的那张表来走
  const [listed, setListed] = useState(everyone);
  // 详情是在站内点开的，关掉就等于后退一步；从链接直接进来的没有上一步可退
  const openedHere = useRef(false);

  // 服务器给的总是排名页，赶在露面之前按网址换好
  useLayoutEffect(() => {
    const read = () => {
      openedHere.current = false;
      const next = readRoute(window.location.search, snapshot);
      // 挑好的模型只在对比页写进网址，回到别的页面时接着留着
      setRoute((now) => (next.page === "compare" ? next : { ...next, compare: now.compare }));
    };
    read();
    window.addEventListener("popstate", read);
    return () => window.removeEventListener("popstate", read);
  }, [snapshot]);

  const go = (change: Partial<Route>, { replace = false } = {}) => {
    const next = { ...route, ...change };
    window.history[replace ? "replaceState" : "pushState"](null, "", routeUrl(next));
    setRoute(next);
    if (change.page) window.scrollTo({ top: 0 });
  };

  const open = (id: string, list = everyone) => {
    setListed(list);
    go({ model: id });
    openedHere.current = true;
  };
  const close = () => (openedHere.current ? window.history.back() : go({ model: null }, { replace: true }));
  const pick = (id: string) =>
    setRoute((now) => ({
      ...now,
      compare: now.compare.includes(id) ? now.compare.filter((x) => x !== id) : [...now.compare, id],
    }));

  const byId = (id: string | null) => snapshot.models.find((m) => m.id === id);
  const opened = byId(route.model);
  const list = opened && listed.includes(opened.id) ? listed : everyone;
  const at = list.indexOf(route.model ?? "");
  const toPage = (page: Page) => go({ page, model: null }, { replace: page === route.page });

  return (
    <LangProvider categories={snapshot.categories}>
      <Header page={route.page} onGo={toPage} generatedAt={snapshot.generated_at} />
      <main className="flex-1 pb-24">
        {route.page === "ranking" && (
          <LeaderboardView
            snapshot={snapshot}
            view={route.view}
            onView={(view) => go({ view }, { replace: true })}
            picked={route.compare}
            onPick={pick}
            onOpen={open}
          />
        )}
        {route.page === "compare" && (
          <CompareView
            snapshot={snapshot}
            ids={route.compare.length ? route.compare : everyone.slice(0, 3)}
            onChange={(compare) => go({ compare }, { replace: true })}
          />
        )}
        {route.page === "value" && <ParetoView models={snapshot.models} onOpen={open} />}
        {route.page === "method" && <MethodologyView snapshot={snapshot} />}
      </main>
      <Footer snapshot={snapshot} page={route.page} onGo={toPage} />
      {route.page === "ranking" && route.compare.length > 0 && (
        <CompareTray
          models={route.compare.map((id) => byId(id)!)}
          onRemove={pick}
          onCompare={() => toPage("compare")}
        />
      )}
      {opened && (
        <EvidenceDrawer
          model={opened}
          previous={byId(list[at - 1])}
          next={byId(list[at + 1])}
          snapshot={snapshot}
          picked={route.compare}
          onPick={pick}
          onStep={(id) => go({ model: id }, { replace: true })}
          onClose={close}
        />
      )}
    </LangProvider>
  );
}
