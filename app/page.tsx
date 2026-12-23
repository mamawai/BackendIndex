import fs from "node:fs";
import path from "node:path";
import { BackendIndexApp } from "@/components/BackendIndexApp";
import type { Snapshot } from "@/lib/types";

export default function HomePage() {
  const raw = fs.readFileSync(path.join(process.cwd(), "data", "snapshot.json"), "utf-8");
  return <BackendIndexApp snapshot={JSON.parse(raw) as Snapshot} />;
}
