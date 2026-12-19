(() => {
  if (!['www.netflix.com', 'www.disneyplus.com', 'www.primevideo.com', 'tv.apple.com'].includes(location.hostname)) return;
  if (window !== window.top || location.protocol !== 'https:') return;

  // Keep the sites' own sign-in, catalogue and video elements.
  function sizeForTV() {
    // Roughly a 1600px layout at full screen, with a cap for small browser windows.
    if (document.documentElement) {
      document.documentElement.style.zoom = Math.max(1, Math.min(2.4, innerWidth / 1600));
    }
  }
  // Netflix's profile picker relies on its own viewport sizing.
  if (location.hostname !== 'www.netflix.com') {
    sizeForTV();
    addEventListener('DOMContentLoaded', sizeForTV, {once:true});
    addEventListener('resize', sizeForTV);
  }

  const selector = 'a[href],button,input:not([type=hidden]),select,textarea,[role=button],[role=link],[role=tab],[role=option],[tabindex]';
  const directions = {ArrowUp: [0,-1], ArrowDown: [0,1], ArrowLeft: [-1,0], ArrowRight: [1,0]};
  const textInput = 'input:not([type=button]):not([type=submit]):not([type=checkbox]):not([type=radio])';
  const editing = 'select,textarea,[contenteditable=true],[role=slider],[role=combobox][aria-expanded=true],video';
  let focused;
  let previousOutline;

  function clearOutline() {
    if (!focused) return;
    for (const [property, value, priority] of previousOutline) {
      focused.style.setProperty(property, value, priority);
    }
    focused = undefined;
  }

  function showFocus(element) {
    clearOutline();
    focused = element;
    previousOutline = ['outline', 'outline-offset'].map(property =>
      [property, element.style.getPropertyValue(property), element.style.getPropertyPriority(property)]);
    element.style.setProperty('outline', '3px solid white', 'important');
    element.style.setProperty('outline-offset', '-3px', 'important');
  }

  function visibleControls() {
    const candidates = [...document.querySelectorAll(selector)].flatMap(element => {
      if (element.matches(':disabled,[aria-disabled=true]') || element.closest('[inert],[aria-hidden=true]')) return [];
      const rect = element.getBoundingClientRect();
      if (rect.width < 8 || rect.height < 8 || rect.bottom <= 0 || rect.top >= innerHeight ||
          rect.right <= 0 || rect.left >= innerWidth || !element.checkVisibility({visibilityProperty:true})) return [];
      const x = Math.min(innerWidth - 1, Math.max(0, rect.x + rect.width / 2));
      const y = Math.min(innerHeight - 1, Math.max(0, rect.y + rect.height / 2));
      const painted = document.elementFromPoint(x, y);
      return painted && element.contains(painted) ? [{element, x, y}] : [];
    });
    const modal = candidates.find(({element}) => element.closest('dialog[open],[role=dialog][aria-modal=true]'))
      ?.element.closest('dialog[open],[role=dialog][aria-modal=true]');
    return modal ? candidates.filter(({element}) => modal.contains(element)) : candidates;
  }

  function videoHasScreen() {
    const video = document.querySelector('video');
    if (!video || !video.videoWidth) return false;
    const rect = video.getBoundingClientRect();
    return rect.width > innerWidth * .86 && rect.height > innerHeight * .75;
  }

  addEventListener('pointerdown', clearOutline, true);
  addEventListener('focusout', event => { if (event.target === focused) clearOutline(); });
  addEventListener('keydown', event => {
    const direction = directions[event.key];
    const active = document.activeElement;
    if (!direction || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
        active?.closest(editing) || document.fullscreenElement || videoHasScreen()) return;
    if (direction[0] && active?.matches(textInput)) return;

    const candidates = visibleControls();
    const current = candidates.find(candidate => candidate.element === active);
    let ordered;
    if (!current) {
      ordered = candidates.sort((a,b) => a.y - b.y + (a.x - b.x) * .1);
    } else {
      const [dx, dy] = direction;
      ordered = candidates.flatMap(item => {
        const x = item.x - current.x;
        const y = item.y - current.y;
        const forward = x * dx + y * dy;
        const sideways = Math.abs(x * dy - y * dx);
        return forward >= 4 && sideways <= forward * 2 ? [{...item, score:forward + sideways * 3}] : [];
      }).sort((a,b) => a.score - b.score);
    }
    // At the edge, keep native scrolling so the next row can come into view.
    for (const {element} of ordered) {
      element.focus({preventScroll:true});
      if (document.activeElement !== element) continue;
      showFocus(element);
      event.preventDefault();
      event.stopImmediatePropagation();
      break;
    }
  }, true);
})();
