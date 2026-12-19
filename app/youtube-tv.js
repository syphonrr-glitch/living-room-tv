(() => {
  if (location.origin !== 'https://www.youtube.com' || location.pathname.replace(/\/$/, '') !== '/tv') return;

  // YouTube's TV client probes these extra MIME parameters before offering 4K60.
  // Desktop Chrome tests the codec but ignores unsupported sizes and frame rates.
  const nativeSupport = MediaSource.isTypeSupported.bind(MediaSource);
  const limits = {width: 3840, height: 2160, framerate: 60};
  MediaSource.isTypeSupported = function (type) {
    if (!nativeSupport(type)) return false;
    for (const part of String(type).split(';').slice(1)) {
      const match = /^\s*(width|height|framerate)\s*=\s*"?([^";\s]+)"?\s*$/i.exec(part);
      if (!match) continue;
      const value = Number(match[2]);
      if (!(value > 0 && value <= limits[match[1].toLowerCase()])) return false;
    }
    return true;
  };

  let lastCheck = -Infinity;
  let selectedVideo = '';
  document.addEventListener('timeupdate', event => {
    if (!(event.target instanceof HTMLVideoElement) || performance.now() - lastCheck < 1500) return;
    lastCheck = performance.now();
    const player = event.target.closest('.html5-video-player');
    if (!player || player.classList.contains('ad-showing')) return;
    const id = player.getVideoData?.()?.video_id;
    if (!id || selectedVideo === id || !player.getAvailableQualityLevels?.()?.includes('hd2160')) return;
    if (typeof player.setPlaybackQualityRange === 'function') {
      player.setPlaybackQualityRange('hd2160', 'hd2160');
      selectedVideo = id;
    }
  }, true);
})();
