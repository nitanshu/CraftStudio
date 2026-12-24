#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const rootDir = path.resolve(import.meta.dirname, "..");
const outDir = path.join(rootDir, "output");
fs.mkdirSync(outDir, { recursive: true });

const scenePath = process.argv[2] || path.join(rootDir, "src", "sample", "scene.json");
const raw = JSON.parse(fs.readFileSync(scenePath, "utf-8"));
const propsPayload = JSON.stringify({ config: raw });

const jobs = [
  { comp: "FullVideo16x9", out: path.join(outDir, "full_video_16x9.mp4") },
  { comp: "ReelShort9x16", out: path.join(outDir, "reel_short_9x16.mp4") },
];

// Sequential render keeps 6 GB VRAM / 16 GB RAM safe from OOM
for (const job of jobs) {
  console.log(`\n[engines/remotion] Rendering ${job.comp} -> ${job.out}`);
  execFileSync(
    "npx",
    [
      "remotion",
      "render",
      "src/index.ts",
      job.comp,
      job.out,
      `--props=${propsPayload}`,
      "--gl=swangle",
      "--concurrency=2",
    ],
    { cwd: rootDir, stdio: "inherit" }
  );
}

console.log("\n[engines/remotion] Done! Outputs:");
for (const job of jobs) console.log(" -", job.out);
