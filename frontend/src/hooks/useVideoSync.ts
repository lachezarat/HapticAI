import { useRef, useCallback, useEffect, useState } from 'react';

export function useVideoSync() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const rafRef = useRef<number>(0);
  const lastEmitted = useRef<number>(0);
  const [currentTimeMs, setCurrentTimeMs] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [duration, setDuration] = useState(0);

  useEffect(() => {
    const FRAME_MS = 42; // ~24fps threshold — skip re-renders for sub-frame changes
    const loop = () => {
      if (videoRef.current) {
        const ms = Math.round(videoRef.current.currentTime * 1000);
        if (Math.abs(ms - lastEmitted.current) >= FRAME_MS) {
          lastEmitted.current = ms;
          setCurrentTimeMs(ms);
        }
      }
      rafRef.current = requestAnimationFrame(loop);
    };

    rafRef.current = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(rafRef.current);
  }, []);

  const onPlay = useCallback(() => setIsPlaying(true), []);
  const onPause = useCallback(() => setIsPlaying(false), []);
  const onLoadedMetadata = useCallback(() => {
    if (videoRef.current) {
      setDuration(videoRef.current.duration * 1000);
    }
  }, []);

  const seekTo = useCallback((ms: number) => {
    if (videoRef.current) {
      videoRef.current.currentTime = ms / 1000;
      const rounded = Math.round(ms);
      lastEmitted.current = rounded;
      setCurrentTimeMs(rounded);
    }
  }, []);

  const stepFrame = useCallback((direction: 1 | -1) => {
    if (!videoRef.current) return;
    videoRef.current.pause();
    const frameDuration = 1 / 24;
    const newTime = Math.max(0, videoRef.current.currentTime + direction * frameDuration);
    videoRef.current.currentTime = Math.min(newTime, videoRef.current.duration || newTime);
    const rounded = Math.round(newTime * 1000);
    lastEmitted.current = rounded;
    setCurrentTimeMs(rounded);
  }, []);

  const togglePlay = useCallback(() => {
    if (!videoRef.current) return;
    if (videoRef.current.paused) {
      videoRef.current.play();
    } else {
      videoRef.current.pause();
    }
  }, []);

  return {
    videoRef,
    currentTimeMs,
    isPlaying,
    duration,
    seekTo,
    stepFrame,
    togglePlay,
    onPlay,
    onPause,
    onLoadedMetadata,
  };
}
