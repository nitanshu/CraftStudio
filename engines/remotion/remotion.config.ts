import { Config } from "@remotion/cli/config";

// Conservative defaults for AMD Ryzen 5 / 16 GB RAM / 6 GB VRAM (Ubuntu 24.04)
Config.setVideoImageFormat("jpeg");
Config.setOverwriteOutput(true);
Config.setConcurrency(2);
Config.setChromiumOpenGlRenderer("swangle");
Config.setPixelFormat("yuv420p");
Config.setCodec("h264");
