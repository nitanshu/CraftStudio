import { z } from "zod";

export const StatusColorSchema = z.enum(["cyan", "emerald", "red", "amber"]);

export const NodeSchema = z.object({
  id: z.string(),
  kind: z.enum(["server", "database", "client"]).default("server"),
  label: z.string(),
  sublabel: z.string().default(""),
  position: z.tuple([z.number(), z.number(), z.number()]),
  status: StatusColorSchema.default("cyan"),
  failAtSec: z.number().optional(),
  promoteAtSec: z.number().optional(),
});

export const BeamSchema = z.object({
  id: z.string(),
  fromId: z.string(),
  toId: z.string(),
  color: StatusColorSchema.default("cyan"),
  startSec: z.number().default(0),
  endSec: z.number().optional(),
  speed: z.number().default(0.65),
  failOnSec: z.number().optional(),
});

export const ShieldSchema = z.object({
  id: z.string(),
  targetNodeId: z.string(),
  startSec: z.number().default(0),
  endSec: z.number().optional(),
});

export const HudStageSchema = z.object({
  startSec: z.number(),
  endSec: z.number(),
  title: z.string(),
  badge: z.string().default("SYSTEM DESIGN"),
});

export const CaptionWordSchema = z.object({
  word: z.string(),
  startSec: z.number(),
  endSec: z.number(),
});

export const SceneConfigSchema = z.object({
  meta: z.object({
    title: z.string(),
    subtitle: z.string().default(""),
    fps: z.number().int().positive().default(30),
    durationInSeconds: z.number().positive().default(10),
  }),
  nodes: z.array(NodeSchema),
  beams: z.array(BeamSchema).default([]),
  shields: z.array(ShieldSchema).default([]),
  hudStages: z.array(HudStageSchema).default([]),
  captions: z.array(CaptionWordSchema).default([]),
  camera: z
    .object({
      radius16x9: z.number().default(11.5),
      radius9x16: z.number().default(21.5),
      height: z.number().default(5.2),
      orbitRadians: z.number().default(0.45),
    })
    .default({}),
});

export type SceneConfig = z.infer<typeof SceneConfigSchema>;
export type SceneNode = z.infer<typeof NodeSchema>;
export type SceneBeam = z.infer<typeof BeamSchema>;
export type SceneShield = z.infer<typeof ShieldSchema>;
export type HudStage = z.infer<typeof HudStageSchema>;
export type CaptionWord = z.infer<typeof CaptionWordSchema>;

export const THEME_COLORS: Record<z.infer<typeof StatusColorSchema>, string> = {
  cyan: "#66fcf1",
  emerald: "#10b981",
  red: "#f43f5e",
  amber: "#f59e0b",
};
