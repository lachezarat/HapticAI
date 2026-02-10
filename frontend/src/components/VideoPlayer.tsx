import type { RefObject } from 'react';

interface Props {
  videoUrl: string;
  videoRef: RefObject<HTMLVideoElement | null>;
  onPlay: () => void;
  onPause: () => void;
  onLoadedMetadata: () => void;
}

export function VideoPlayer({ videoUrl, videoRef, onPlay, onPause, onLoadedMetadata }: Props) {
  return (
    <div className="relative w-full h-full bg-black rounded-xl overflow-hidden">
      <video
        ref={videoRef}
        src={videoUrl}
        controls
        className="w-full h-full object-contain"
        onPlay={onPlay}
        onPause={onPause}
        onLoadedMetadata={onLoadedMetadata}
      />
    </div>
  );
}
