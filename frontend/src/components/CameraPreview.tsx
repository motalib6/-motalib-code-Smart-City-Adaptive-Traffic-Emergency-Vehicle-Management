import { useEffect, useRef, useState } from 'react';
import { AlertCircle, CheckCircle2, Film, Loader2, Pause, Play, RefreshCw, Volume2, VolumeX } from 'lucide-react';
import type { Detection } from '../types';

const COLORS: Record<string, string> = {
  car: '#38BDF8',
  bus: '#FBBF24',
  motorcycle: '#A78BFA',
  truck: '#94A3B8',
};

interface CameraPreviewProps {
  detections: Detection[];
  running: boolean;
  source: string;
  videoUrl?: string | null;
  mode?: 'live-overlay' | 'annotated';
  onModeChange?: (mode: 'live-overlay' | 'annotated') => void;
  hasAnnotatedOutput?: boolean;
}

export default function CameraPreview({
  detections,
  running,
  source,
  videoUrl,
  mode = 'live-overlay',
  onModeChange,
  hasAnnotatedOutput = false,
}: CameraPreviewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);

  const [isLoading, setIsLoading] = useState(false);
  const [videoError, setVideoError] = useState<string | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [isMuted, setIsMuted] = useState(true);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [videoDims, setVideoDims] = useState<{ width: number; height: number }>({ width: 0, height: 0 });
  const [boxContainerRect, setBoxContainerRect] = useState<{
    width: number;
    height: number;
    offsetX: number;
    offsetY: number;
  }>({ width: 0, height: 0, offsetX: 0, offsetY: 0 });

  // Update layout when container or video resizes (object-fit: contain letterbox calculation)
  const updateLayout = () => {
    if (!containerRef.current || !videoRef.current) return;
    const cWidth = containerRef.current.clientWidth;
    const cHeight = containerRef.current.clientHeight;
    const vWidth = videoRef.current.videoWidth || 16;
    const vHeight = videoRef.current.videoHeight || 9;

    const containerAspect = cWidth / cHeight;
    const videoAspect = vWidth / vHeight;

    let renderW = cWidth;
    let renderH = cHeight;
    let offsetX = 0;
    let offsetY = 0;

    if (containerAspect > videoAspect) {
      renderW = cHeight * videoAspect;
      offsetX = (cWidth - renderW) / 2;
    } else {
      renderH = cWidth / videoAspect;
      offsetY = (cHeight - renderH) / 2;
    }

    setBoxContainerRect({
      width: renderW,
      height: renderH,
      offsetX,
      offsetY,
    });
  };

  useEffect(() => {
    if (!containerRef.current) return;
    const ro = new ResizeObserver(() => updateLayout());
    ro.observe(containerRef.current);
    return () => ro.disconnect();
  }, []);

  // When videoUrl changes, reset states and attempt playback
  useEffect(() => {
    if (videoUrl) {
      setIsLoading(true);
      setVideoError(null);
      if (videoRef.current) {
        videoRef.current.load();
      }
    } else {
      setIsLoading(false);
      setVideoError(null);
    }
  }, [videoUrl]);

  const handleLoadedMetadata = () => {
    if (videoRef.current) {
      const v = videoRef.current;
      setDuration(v.duration || 0);
      setVideoDims({ width: v.videoWidth, height: v.videoHeight });
      updateLayout();
    }
  };

  const handleCanPlay = () => {
    setIsLoading(false);
    setVideoError(null);
    if (running && videoRef.current && videoRef.current.paused) {
      videoRef.current.play().then(() => setIsPlaying(true)).catch(() => {
        // Autoplay may be blocked by browser policy without mute
        if (videoRef.current) {
          videoRef.current.muted = true;
          videoRef.current.play().then(() => setIsPlaying(true)).catch(() => {});
        }
      });
    }
  };

  const handleTimeUpdate = () => {
    if (videoRef.current) {
      setCurrentTime(videoRef.current.currentTime);
    }
  };

  const handlePlay = () => setIsPlaying(true);
  const handlePause = () => setIsPlaying(false);
  const handleEnded = () => {
    if (videoRef.current) {
      videoRef.current.currentTime = 0;
      videoRef.current.play().catch(() => {});
    }
  };

  const handleError = () => {
    setIsLoading(false);
    if (videoRef.current && videoRef.current.error) {
      const err = videoRef.current.error;
      let msg = 'Failed to load video stream.';
      if (err.code === MediaError.MEDIA_ERR_SRC_NOT_SUPPORTED) {
        msg = 'Video codec unsupported or file not found on server.';
      } else if (err.code === MediaError.MEDIA_ERR_DECODE) {
        msg = 'Video decode error occurred during playback.';
      } else if (err.code === MediaError.MEDIA_ERR_NETWORK) {
        msg = 'Network error while fetching video stream.';
      }
      setVideoError(msg);
    } else {
      setVideoError('Video source could not be decoded.');
    }
  };

  const togglePlay = () => {
    if (!videoRef.current) return;
    if (videoRef.current.paused) {
      videoRef.current.play().then(() => setIsPlaying(true)).catch(handleError);
    } else {
      videoRef.current.pause();
      setIsPlaying(false);
    }
  };

  const toggleMute = () => {
    if (!videoRef.current) return;
    videoRef.current.muted = !videoRef.current.muted;
    setIsMuted(videoRef.current.muted);
  };

  const formatTime = (secs: number) => {
    if (isNaN(secs) || secs < 0) return '00:00';
    const m = Math.floor(secs / 60);
    const s = Math.floor(secs % 60);
    return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
  };

  const isWebcam = source.toLowerCase().includes('webcam');

  return (
    <div className="space-y-2">
      {/* View Options Selector */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-panel px-3 py-2 text-xs">
        <div className="flex items-center gap-2">
          <span className="font-semibold uppercase tracking-wider text-slate2">Display Mode:</span>
          <div className="inline-flex rounded-md bg-panel2 p-0.5 border border-line">
            <button
              type="button"
              onClick={() => onModeChange?.('live-overlay')}
              className={`rounded px-2.5 py-1 font-medium transition-colors ${
                mode === 'live-overlay'
                  ? 'bg-teal text-ink shadow-sm'
                  : 'text-slate2 hover:text-white'
              }`}
            >
              Option A: Original Video + Live YOLO
            </button>
            <button
              type="button"
              onClick={() => onModeChange?.('annotated')}
              className={`rounded px-2.5 py-1 font-medium transition-colors ${
                mode === 'annotated'
                  ? 'bg-teal text-ink shadow-sm'
                  : 'text-slate2 hover:text-white'
              }`}
            >
              Option B: Annotated YOLO Output
            </button>
          </div>
        </div>

        <div className="flex items-center gap-2 text-slate2">
          {isWebcam ? (
            <span className="inline-flex items-center gap-1 rounded bg-rose-500/20 px-2 py-0.5 font-semibold text-rose-300">
              <span className="h-2 w-2 rounded-full bg-rose-500 animate-pulse" /> LIVE WEBCAM
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 rounded bg-teal/20 px-2 py-0.5 font-semibold text-teal">
              <Film className="h-3.5 w-3.5" /> VIDEO REPLAY
            </span>
          )}
          {hasAnnotatedOutput && (
            <span className="inline-flex items-center gap-1 text-[11px] text-green-400">
              <CheckCircle2 className="h-3 w-3" /> Annotated copy ready
            </span>
          )}
        </div>
      </div>

      {/* Main Video Viewport */}
      <div
        ref={containerRef}
        className="relative aspect-video w-full overflow-hidden rounded-xl border border-line bg-black shadow-inner"
        role="region"
        aria-label={`Camera monitoring preview, ${detections.length} vehicles detected`}
      >
        {/* Background gradient when video is inactive */}
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-slate-900 via-ink to-black" />

        {/* Real HTML5 Video Element */}
        {videoUrl ? (
          <video
            ref={videoRef}
            src={videoUrl}
            playsInline
            muted={isMuted}
            preload="auto"
            onLoadedMetadata={handleLoadedMetadata}
            onCanPlay={handleCanPlay}
            onPlay={handlePlay}
            onPause={handlePause}
            onTimeUpdate={handleTimeUpdate}
            onEnded={handleEnded}
            onError={handleError}
            className="absolute inset-0 h-full w-full object-contain z-0"
            style={{ opacity: videoError ? 0.2 : 1 }}
          />
        ) : null}

        {/* Bounding Box Overlay Layer (Option A: Live YOLO over video) */}
        {mode === 'live-overlay' && !videoError && running && boxContainerRect.width > 0 && (
          <div
            className="pointer-events-none absolute z-10"
            style={{
              left: `${boxContainerRect.offsetX}px`,
              top: `${boxContainerRect.offsetY}px`,
              width: `${boxContainerRect.width}px`,
              height: `${boxContainerRect.height}px`,
            }}
          >
            {detections.map((d, i) => {
              const borderCol = COLORS[d.label] ?? '#38BDF8';
              return (
                <div
                  key={i}
                  className="absolute rounded-sm border-2 transition-all duration-150"
                  style={{
                    left: `${Math.max(0, Math.min(100, d.x))}%`,
                    top: `${Math.max(0, Math.min(100, d.y))}%`,
                    width: `${Math.max(2, Math.min(100, d.w))}%`,
                    height: `${Math.max(2, Math.min(100, d.h))}%`,
                    borderColor: borderCol,
                    boxShadow: `0 0 6px ${borderCol}66`,
                  }}
                >
                  <span
                    className="absolute -top-5 left-0 whitespace-nowrap rounded px-1.5 py-0.5 text-[10px] font-bold text-ink shadow-sm"
                    style={{ background: borderCol }}
                  >
                    {d.label} {Math.round(d.confidence * 100)}% · {d.lane}
                  </span>
                </div>
              );
            })}
          </div>
        )}

        {/* Top Badges */}
        <div className="absolute left-3 top-3 z-20 flex flex-wrap items-center gap-2">
          <p className="rounded bg-black/75 backdrop-blur-sm px-2.5 py-1 text-xs font-medium text-white shadow-sm border border-white/10">
            {source} ·{' '}
            <span className={running ? 'text-teal font-semibold' : 'text-slate2'}>
              {running ? (mode === 'annotated' ? 'PROCESSED MP4' : 'LIVE — YOLOv8n') : 'Detector stopped'}
            </span>
          </p>
          {videoDims.width > 0 && (
            <span className="rounded bg-black/60 px-2 py-0.5 text-[11px] text-slate-300">
              {videoDims.width}x{videoDims.height}
            </span>
          )}
        </div>

        <div className="absolute right-3 top-3 z-20 flex items-center gap-2">
          <p className="rounded bg-black/75 backdrop-blur-sm px-2.5 py-1 text-xs font-semibold text-teal shadow-sm border border-white/10">
            {detections.length} vehicles detected
          </p>
        </div>

        {/* Loading Indicator */}
        {isLoading && (
          <div className="absolute inset-0 z-30 flex flex-col items-center justify-center bg-black/60 backdrop-blur-sm text-white">
            <Loader2 className="h-8 w-8 animate-spin text-teal" />
            <p className="mt-2 text-xs font-medium text-slate-300">Loading traffic video stream...</p>
          </div>
        )}

        {/* Error State Overlay */}
        {videoError && (
          <div className="absolute inset-0 z-30 flex flex-col items-center justify-center bg-black/80 px-4 text-center">
            <AlertCircle className="h-9 w-9 text-danger" />
            <p className="mt-2 text-sm font-semibold text-white">Video Playback Error</p>
            <p className="mt-1 max-w-md text-xs text-slate2">{videoError}</p>
            <button
              onClick={() => {
                if (videoRef.current) {
                  setVideoError(null);
                  setIsLoading(true);
                  videoRef.current.load();
                }
              }}
              className="mt-3 inline-flex items-center gap-1.5 rounded bg-panel px-3 py-1.5 text-xs font-semibold text-white border border-line hover:border-teal"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Retry Playback
            </button>
          </div>
        )}

        {/* Placeholder when not running and no video */}
        {!running && !videoUrl && (
          <div className="absolute inset-0 z-10 flex flex-col items-center justify-center text-center px-4">
            <Film className="h-10 w-10 text-slate2/40 mb-2" />
            <p className="text-sm font-medium text-slate2">
              Upload an MP4 traffic video or start the webcam to begin AI detection.
            </p>
            <p className="mt-1 text-xs text-slate2/70">
              Supports H.264 MP4 replay with real-time YOLOv8 vehicle tracking and lane assignment.
            </p>
          </div>
        )}

        {/* Bottom Video Controls Bar */}
        {videoUrl && (
          <div className="absolute inset-x-0 bottom-0 z-20 flex items-center justify-between bg-gradient-to-t from-black/90 via-black/60 to-transparent px-3 py-2 text-xs text-white">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={togglePlay}
                aria-label={isPlaying ? 'Pause video' : 'Play video'}
                className="rounded p-1 text-white hover:bg-white/20 transition-colors"
              >
                {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 text-teal" />}
              </button>
              <button
                type="button"
                onClick={toggleMute}
                aria-label={isMuted ? 'Unmute' : 'Mute'}
                className="rounded p-1 text-slate-300 hover:text-white hover:bg-white/20 transition-colors"
              >
                {isMuted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
              </button>
              <span className="font-mono text-[11px] text-slate-300">
                {formatTime(currentTime)} / {formatTime(duration)}
              </span>
            </div>

            <div className="flex items-center gap-2 text-[11px] text-slate-400">
              <span className="hidden sm:inline">
                {mode === 'live-overlay' ? 'Dynamic Canvas Overlay' : 'Pre-rendered YOLO BBoxes'}
              </span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
