import React from "react";
import type { ChannelProjectVideo } from "../../types/studio";
import { fmtLibraryDate } from "../../utils/format";

export const VideoSettingsPills: React.FC<{ video: ChannelProjectVideo }> = ({ video }) => {
  const s = video.settings || {};
  const pills: Array<[string, string, string]> = [];
  if (s.aspect_ratio) pills.push(["Aspect", s.aspect_ratio, "text-sky-300 border-sky-500/30 bg-sky-500/10"]);
  if (s.engine) pills.push(["Engine", s.engine, "text-teal-300 border-teal-500/30 bg-teal-500/10"]);
  if (s.template_name || s.template_id) {
    pills.push(["Template", String(s.template_name || s.template_id), "text-violet-300 border-violet-500/30 bg-violet-500/10"]);
  }
  if (s.camera_fov) pills.push(["Camera", s.camera_fov, "text-amber-300 border-amber-500/30 bg-amber-500/10"]);
  if (s.story_mode) pills.push(["Mode", s.story_mode, "text-emerald-300 border-emerald-500/30 bg-emerald-500/10"]);
  if (s.voice) pills.push(["Voice", s.voice, "text-zinc-200 border-white/10 bg-white/5"]);
  if (s.voice_style) pills.push(["Tone", s.voice_style, "text-zinc-300 border-white/10 bg-white/5"]);
  if (video.updated_at) {
    pills.push(["Updated", fmtLibraryDate(video.updated_at), "text-zinc-400 border-white/10 bg-white/[0.03]"]);
  }

  return (
    <div className="flex flex-wrap gap-1.5">
      {pills.map(([lbl, val, cls]) => (
        <span key={lbl} className={`px-2 py-0.5 rounded border text-[10px] ${cls}`}>
          <span className="opacity-70">{lbl}:</span> <strong>{val}</strong>
        </span>
      ))}
    </div>
  );
};
