#!/usr/bin/env node
/**
 * Local headless Revideo MP4 renderer (telemetry disabled).
 *
 * Usage:
 *   DISABLE_TELEMETRY=true node render.mjs --input <scene.json> --output <out.mp4>
 */
process.env.DISABLE_TELEMETRY = "true";

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { renderVideo } from "@revideo/renderer";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function parseArgs(argv) {
  const args = {};
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === "--input") args.input = argv[++i];
    else if (argv[i] === "--output") args.output = argv[++i];
  }
  if (!args.input || !args.output) {
    throw new Error("Usage: node render.mjs --input <scene.json> --output <out.mp4>");
  }
  return args;
}

function findChromeBinary() {
  const candidates = [
    process.env.PUPPETEER_EXECUTABLE_PATH,
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ].filter(Boolean);
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  return undefined;
}

async function main() {
  const { input, output } = parseArgs(process.argv.slice(2));
  const spec = JSON.parse(fs.readFileSync(input, "utf-8"));

  process.chdir(__dirname);

  const outAbs = path.resolve(output);
  fs.mkdirSync(path.dirname(outAbs), { recursive: true });

  const publicAudioDir = path.join(__dirname, "public", "audio");
  fs.mkdirSync(publicAudioDir, { recursive: true });

  let copiedAudioFile = "";
  let audioUrl = "";
  if (spec.audioPath && fs.existsSync(spec.audioPath)) {
    const ext = path.extname(spec.audioPath) || ".wav";
    const fname = `track_${Date.now()}${ext}`;
    copiedAudioFile = path.join(publicAudioDir, fname);
    fs.copyFileSync(spec.audioPath, copiedAudioFile);
    audioUrl = `/audio/${fname}`;
  }

  const tmpOutDir = fs.mkdtempSync(path.join(os.tmpdir(), "revideo_out_"));
  const outFile = path.basename(outAbs);
  const width = Number(spec.width) || 1920;
  const height = Number(spec.height) || 1080;
  const fps = Number(spec.fps) || 30;
  const executablePath = findChromeBinary();

  try {
    const renderedPath = await renderVideo({
      projectFile: "./src/project.ts",
      variables: {
        payload: {
          ...spec,
          width,
          height,
          fps,
          audioUrl,
        },
      },
      settings: {
        outDir: tmpOutDir,
        outFile,
        workers: 1,
        logProgress: false,
        puppeteer: {
          ...(executablePath ? { executablePath } : {}),
          args: ["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"],
        },
        projectSettings: {
          size: { x: width, y: height },
          background: "#07080c",
          exporter: {
            name: "@revideo/core/ffmpeg",
            options: {
              format: "mp4",
            },
          },
        },
      },
    });
    if (!fs.existsSync(renderedPath)) {
      throw new Error(`Revideo finished without creating output at ${renderedPath}`);
    }
    fs.copyFileSync(renderedPath, outAbs);
    console.log(JSON.stringify({ ok: true, engine: "revideo", output: outAbs, width, height, fps }));
  } finally {
    fs.rmSync(tmpOutDir, { recursive: true, force: true });
    if (copiedAudioFile && fs.existsSync(copiedAudioFile)) {
      fs.unlinkSync(copiedAudioFile);
    }
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
