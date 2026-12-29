import { VideoAnalysis } from "@/features/video-analysis/video-analysis";

export default function Page() {
  return <VideoAnalysis maxMB={Number(process.env.PARKVISION_VIDEO_MAX_MB ?? 100)}
    maxSeconds={Number(process.env.PARKVISION_VIDEO_MAX_SECONDS ?? 120)}/>;
}
