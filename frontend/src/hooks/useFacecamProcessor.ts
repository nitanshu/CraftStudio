import { useEffect, useRef, useState } from "react";
import { FilesetResolver, ImageSegmenter } from "@mediapipe/tasks-vision";

export type FacecamBgMode =
  | "none"
  | "blur_soft"
  | "blur_strong"
  | "studio_dark"
  | "tech_glow"
  | "warm_office"
  | "custom";

export type FacecamShape = "circle" | "rounded";
export type FacecamPosition = "bottom_left" | "bottom_right";
export type FacecamSegStatus = "idle" | "loading" | "ready" | "fallback";

const OUT_SIZE = 512;
const WASM_BASE_URL = "/static/dist/mediapipe/wasm";
const MODEL_URL = "/static/dist/mediapipe/selfie_segmenter.tflite";

interface UseFacecamProcessorOptions {
  enabled: boolean;
  bgMode: FacecamBgMode;
  customBgUrl: string | null;
}

interface UseFacecamProcessorResult {
  processedStream: MediaStream | null;
  cameraReady: boolean;
  cameraError: string;
  segStatus: FacecamSegStatus;
}

function drawVirtualBackground(
  ctx: CanvasRenderingContext2D,
  mode: FacecamBgMode,
  size: number,
  customImg: HTMLImageElement | null
) {
  if (mode === "custom" && customImg && customImg.complete && customImg.naturalWidth > 0) {
    const iw = customImg.naturalWidth;
    const ih = customImg.naturalHeight;
    const scale = Math.max(size / iw, size / ih);
    const dw = iw * scale;
    const dh = ih * scale;
    const dx = (size - dw) / 2;
    const dy = (size - dh) / 2;
    ctx.drawImage(customImg, dx, dy, dw, dh);
    return;
  }

  if (mode === "tech_glow") {
    const grad = ctx.createLinearGradient(0, 0, size, size);
    grad.addColorStop(0, "#0b1120");
    grad.addColorStop(0.55, "#111c3a");
    grad.addColorStop(1, "#1e1b4b");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);

    // Subtle studio grid
    ctx.save();
    ctx.strokeStyle = "rgba(56, 189, 248, 0.08)";
    ctx.lineWidth = 1;
    const step = 32;
    for (let x = 0; x <= size; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, size);
      ctx.stroke();
    }
    for (let y = 0; y <= size; y += step) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(size, y);
      ctx.stroke();
    }
    ctx.restore();

    const g1 = ctx.createRadialGradient(size * 0.2, size * 0.25, 10, size * 0.2, size * 0.25, size * 0.52);
    g1.addColorStop(0, "rgba(56, 189, 248, 0.34)");
    g1.addColorStop(1, "rgba(56, 189, 248, 0)");
    ctx.fillStyle = g1;
    ctx.fillRect(0, 0, size, size);

    const g2 = ctx.createRadialGradient(size * 0.85, size * 0.78, 12, size * 0.85, size * 0.78, size * 0.55);
    g2.addColorStop(0, "rgba(139, 92, 246, 0.32)");
    g2.addColorStop(1, "rgba(139, 92, 246, 0)");
    ctx.fillStyle = g2;
    ctx.fillRect(0, 0, size, size);
    return;
  }

  if (mode === "warm_office") {
    const grad = ctx.createLinearGradient(0, 0, 0, size);
    grad.addColorStop(0, "#31241c");
    grad.addColorStop(0.55, "#1f1612");
    grad.addColorStop(1, "#120d0a");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);

    const orbs = [
      { x: 0.2, y: 0.28, r: 0.28, c: "rgba(251, 191, 36, 0.18)" },
      { x: 0.78, y: 0.22, r: 0.22, c: "rgba(245, 158, 11, 0.16)" },
      { x: 0.65, y: 0.62, r: 0.35, c: "rgba(234, 88, 12, 0.13)" },
      { x: 0.15, y: 0.78, r: 0.26, c: "rgba(253, 224, 71, 0.10)" },
    ];
    for (const o of orbs) {
      const g = ctx.createRadialGradient(
        size * o.x,
        size * o.y,
        6,
        size * o.x,
        size * o.y,
        size * o.r
      );
      g.addColorStop(0, o.c);
      g.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, size, size);
    }
    return;
  }

  // Default / studio_dark (also fallback while custom image loads)
  const bg = ctx.createRadialGradient(size * 0.5, size * 0.32, 24, size * 0.5, size * 0.5, size * 0.72);
  bg.addColorStop(0, "#243247");
  bg.addColorStop(0.58, "#111827");
  bg.addColorStop(1, "#06090f");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, size, size);

  const rim = ctx.createRadialGradient(size * 0.82, size * 0.16, 8, size * 0.82, size * 0.16, size * 0.45);
  rim.addColorStop(0, "rgba(45, 212, 191, 0.22)");
  rim.addColorStop(1, "rgba(45, 212, 191, 0)");
  ctx.fillStyle = rim;
  ctx.fillRect(0, 0, size, size);
}

function drawCroppedBlur(
  ctx: CanvasRenderingContext2D,
  video: HTMLVideoElement,
  sx: number,
  sy: number,
  sSize: number,
  outSize: number,
  blurPx: number,
  overscan: number
) {
  const pad = (overscan - 1) * outSize * 0.5;
  ctx.save();
  ctx.filter = `blur(${blurPx}px)`;
  ctx.drawImage(video, sx, sy, sSize, sSize, -pad, -pad, outSize * overscan, outSize * overscan);
  ctx.restore();
}

export function useFacecamProcessor({
  enabled,
  bgMode,
  customBgUrl,
}: UseFacecamProcessorOptions): UseFacecamProcessorResult {
  const [processedStream, setProcessedStream] = useState<MediaStream | null>(null);
  const [cameraReady, setCameraReady] = useState(false);
  const [cameraError, setCameraError] = useState("");
  const [segStatus, setSegStatus] = useState<FacecamSegStatus>("idle");

  // Mutable refs so switching backgrounds never restarts the camera or interrupts recording
  const bgModeRef = useRef<FacecamBgMode>(bgMode);
  const customImgRef = useRef<HTMLImageElement | null>(null);
  const segmenterRef = useRef<ImageSegmenter | null>(null);
  const segLoadingRef = useRef(false);
  const segFailedRef = useRef(false);
  const lastSegTsRef = useRef(0);

  useEffect(() => {
    bgModeRef.current = bgMode;
  }, [bgMode]);

  useEffect(() => {
    if (!customBgUrl) {
      customImgRef.current = null;
      return;
    }
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      customImgRef.current = img;
    };
    img.onerror = () => {
      customImgRef.current = null;
    };
    img.src = customBgUrl;
    return () => {
      img.onload = null;
      img.onerror = null;
    };
  }, [customBgUrl]);

  // Lazily load MediaPipe ImageSegmenter the first time a non-"none" background mode is selected
  useEffect(() => {
    if (!enabled || bgMode === "none" || segmenterRef.current || segLoadingRef.current || segFailedRef.current) {
      return;
    }
    let cancelled = false;
    segLoadingRef.current = true;
    setSegStatus("loading");

    const loadSegmenter = async () => {
      try {
        const vision = await FilesetResolver.forVisionTasks(WASM_BASE_URL);
        let seg: ImageSegmenter | null = null;
        try {
          seg = await ImageSegmenter.createFromOptions(vision, {
            baseOptions: { modelAssetPath: MODEL_URL, delegate: "GPU" },
            runningMode: "VIDEO",
            outputConfidenceMasks: true,
            outputCategoryMask: false,
          });
        } catch {
          seg = await ImageSegmenter.createFromOptions(vision, {
            baseOptions: { modelAssetPath: MODEL_URL, delegate: "CPU" },
            runningMode: "VIDEO",
            outputConfidenceMasks: true,
            outputCategoryMask: false,
          });
        }
        if (cancelled) {
          seg.close();
          return;
        }
        segmenterRef.current = seg;
        setSegStatus("ready");
      } catch {
        segFailedRef.current = true;
        if (!cancelled) setSegStatus("fallback");
      } finally {
        segLoadingRef.current = false;
      }
    };

    void loadSegmenter();
    return () => {
      cancelled = true;
    };
  }, [enabled, bgMode]);

  useEffect(() => {
    if (!enabled) {
      setProcessedStream(null);
      setCameraReady(false);
      setCameraError("");
      if (segmenterRef.current) {
        try {
          segmenterRef.current.close();
        } catch {}
        segmenterRef.current = null;
      }
      segFailedRef.current = false;
      segLoadingRef.current = false;
      setSegStatus("idle");
      return;
    }

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraError("Camera preview is unavailable in this browser context.");
      return;
    }

    let cancelled = false;
    let readyEmitted = false;
    let rafId: number | null = null;
    let rawStream: MediaStream | null = null;
    let canvasStream: MediaStream | null = null;
    let sourceVideo: HTMLVideoElement | null = null;
    let maskImageData: ImageData | null = null;

    const outCanvas = document.createElement("canvas");
    outCanvas.width = OUT_SIZE;
    outCanvas.height = OUT_SIZE;
    const outCtx = outCanvas.getContext("2d");

    const fgCanvas = document.createElement("canvas");
    fgCanvas.width = OUT_SIZE;
    fgCanvas.height = OUT_SIZE;
    const fgCtx = fgCanvas.getContext("2d");

    const maskCanvas = document.createElement("canvas");
    const maskCtx = maskCanvas.getContext("2d");

    setCameraError("");
    setCameraReady(false);

    const startCamera = async () => {
      try {
        rawStream = await navigator.mediaDevices.getUserMedia({
          video: {
            width: { ideal: 720 },
            height: { ideal: 720 },
            facingMode: "user",
          },
          audio: false,
        });
        if (cancelled) {
          rawStream.getTracks().forEach((t) => t.stop());
          return;
        }

        const vid = document.createElement("video");
        vid.muted = true;
        vid.playsInline = true;
        vid.autoplay = true;
        vid.srcObject = rawStream;
        sourceVideo = vid;
        await vid.play().catch(() => {});

        if (cancelled) {
          rawStream.getTracks().forEach((t) => t.stop());
          vid.srcObject = null;
          return;
        }

        if (typeof outCanvas.captureStream === "function") {
          canvasStream = outCanvas.captureStream(30);
          setProcessedStream(canvasStream);
        } else {
          setProcessedStream(rawStream);
        }

        const renderFrame = () => {
          if (cancelled || !sourceVideo || !outCtx || !fgCtx || !maskCtx) return;

          const vw = sourceVideo.videoWidth;
          const vh = sourceVideo.videoHeight;
          if (vw > 0 && vh > 0 && sourceVideo.readyState >= 2) {
            if (!readyEmitted) {
              readyEmitted = true;
              setCameraReady(true);
            }

            const sSize = Math.min(vw, vh);
            const sx = (vw - sSize) / 2;
            const sy = (vh - sSize) / 2;
            const mode = bgModeRef.current;

            if (mode === "none") {
              outCtx.drawImage(sourceVideo, sx, sy, sSize, sSize, 0, 0, OUT_SIZE, OUT_SIZE);
            } else {
              const seg = segmenterRef.current;
              let appliedMask = false;

              if (seg) {
                const nowTs = Math.max(lastSegTsRef.current + 1, Math.round(performance.now()));
                lastSegTsRef.current = nowTs;
                let result: ReturnType<ImageSegmenter["segmentForVideo"]> | null = null;
                try {
                  result = seg.segmentForVideo(sourceVideo, nowTs);
                  const masks = result?.confidenceMasks;
                  if (masks && masks.length > 0) {
                    // Verified from selfie_segmenter.tflite labels.txt: single mask ["selfie"] (index 0 = person).
                    // If a multi-class model ever returns 2+ masks, index 1 is person.
                    const personMask = masks.length === 1 ? masks[0] : masks[1];
                    const mw = personMask.width;
                    const mh = personMask.height;
                    const floats = personMask.getAsFloat32Array();

                    if (maskCanvas.width !== mw || maskCanvas.height !== mh || !maskImageData) {
                      maskCanvas.width = mw;
                      maskCanvas.height = mh;
                      maskImageData = maskCtx.createImageData(mw, mh);
                    }
                    const dst = maskImageData.data;
                    for (let i = 0; i < floats.length; i++) {
                      const norm = (floats[i] - 0.18) / 0.64;
                      const alpha = norm <= 0 ? 0 : norm >= 1 ? 255 : Math.round(norm * 255);
                      const p = i * 4;
                      dst[p] = 255;
                      dst[p + 1] = 255;
                      dst[p + 2] = 255;
                      dst[p + 3] = alpha;
                    }
                    maskCtx.putImageData(maskImageData, 0, 0);

                    // 1. Draw selected background onto outCanvas
                    if (mode === "blur_soft") {
                      drawCroppedBlur(outCtx, sourceVideo, sx, sy, sSize, OUT_SIZE, 10, 1.06);
                    } else if (mode === "blur_strong") {
                      drawCroppedBlur(outCtx, sourceVideo, sx, sy, sSize, OUT_SIZE, 20, 1.1);
                    } else {
                      drawVirtualBackground(outCtx, mode, OUT_SIZE, customImgRef.current);
                    }

                    // 2. Cut foreground person smoothly onto fgCanvas
                    fgCtx.globalCompositeOperation = "source-over";
                    fgCtx.clearRect(0, 0, OUT_SIZE, OUT_SIZE);
                    fgCtx.drawImage(sourceVideo, sx, sy, sSize, sSize, 0, 0, OUT_SIZE, OUT_SIZE);

                    const mSize = Math.min(mw, mh);
                    const msx = (mw - mSize) / 2;
                    const msy = (mh - mSize) / 2;
                    fgCtx.save();
                    fgCtx.globalCompositeOperation = "destination-in";
                    fgCtx.filter = "blur(1.5px)";
                    fgCtx.drawImage(maskCanvas, msx, msy, mSize, mSize, 0, 0, OUT_SIZE, OUT_SIZE);
                    fgCtx.restore();

                    // 3. Composite person cleanly over background
                    outCtx.drawImage(fgCanvas, 0, 0);
                    appliedMask = true;
                  }
                } catch {
                  // Fallback gracefully below if a single frame throws
                } finally {
                  if (result) {
                    try {
                      result.close();
                    } catch {}
                  }
                }
              }

              if (!appliedMask) {
                if ((mode === "blur_soft" || mode === "blur_strong") && segFailedRef.current) {
                  // Soft radial focus fallback if WASM/WebGL segmentation is unavailable
                  drawCroppedBlur(outCtx, sourceVideo, sx, sy, sSize, OUT_SIZE, mode === "blur_strong" ? 14 : 8, 1.06);
                  fgCtx.globalCompositeOperation = "source-over";
                  fgCtx.clearRect(0, 0, OUT_SIZE, OUT_SIZE);
                  fgCtx.drawImage(sourceVideo, sx, sy, sSize, sSize, 0, 0, OUT_SIZE, OUT_SIZE);
                  fgCtx.save();
                  fgCtx.globalCompositeOperation = "destination-in";
                  const rg = fgCtx.createRadialGradient(
                    OUT_SIZE * 0.5,
                    OUT_SIZE * 0.45,
                    OUT_SIZE * 0.16,
                    OUT_SIZE * 0.5,
                    OUT_SIZE * 0.48,
                    OUT_SIZE * 0.42
                  );
                  rg.addColorStop(0, "rgba(255,255,255,1)");
                  rg.addColorStop(1, "rgba(255,255,255,0)");
                  fgCtx.fillStyle = rg;
                  fgCtx.fillRect(0, 0, OUT_SIZE, OUT_SIZE);
                  fgCtx.restore();
                  outCtx.drawImage(fgCanvas, 0, 0);
                } else {
                  // Smooth raw frame while segmenter finishes initial load
                  outCtx.drawImage(sourceVideo, sx, sy, sSize, sSize, 0, 0, OUT_SIZE, OUT_SIZE);
                }
              }
            }
          }

          rafId = window.requestAnimationFrame(renderFrame);
        };

        rafId = window.requestAnimationFrame(renderFrame);
      } catch (err: any) {
        if (cancelled) return;
        const msg =
          err?.name === "NotAllowedError"
            ? "Camera access denied. Allow webcam permission in your browser to preview and record Facecam."
            : err?.name === "NotFoundError"
            ? "No webcam detected on this device."
            : `Could not open camera: ${err?.message || "Unknown error"}`;
        setCameraError(msg);
        setProcessedStream(null);
        setCameraReady(false);
      }
    };

    void startCamera();

    return () => {
      cancelled = true;
      if (rafId !== null) window.cancelAnimationFrame(rafId);
      if (canvasStream) {
        canvasStream.getTracks().forEach((t) => t.stop());
      }
      if (rawStream) {
        rawStream.getTracks().forEach((t) => t.stop());
      }
      if (sourceVideo) {
        sourceVideo.srcObject = null;
      }
      if (segmenterRef.current) {
        try {
          segmenterRef.current.close();
        } catch {}
        segmenterRef.current = null;
      }
      setProcessedStream(null);
      setCameraReady(false);
    };
  }, [enabled]);

  return { processedStream, cameraReady, cameraError, segStatus };
}
