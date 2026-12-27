(() => {
  const mount = document.getElementById("react-entry-point");
  if (!mount) return;

  function randomCenter(start, end, size) {
    const inset = Math.min(size / 2, (end - start) / 2);
    return start + inset + Math.random() * (end - start - 2 * inset);
  }

  function openPosition(sticker, region, placed) {
    let best;
    let bestDistance = -Infinity;
    // Sample the area continuously and prefer the candidate with the most room around it.
    for (let attempt = 0; attempt < 48; attempt += 1) {
      const x = randomCenter(region.left, region.right, sticker.width);
      const y = randomCenter(region.top, region.bottom, sticker.height);
      let nearest = Infinity;
      for (const other of placed) {
        const horizontal = (x - other.x) / ((sticker.width + other.width) / 2 + 28);
        const vertical = (y - other.y) / ((sticker.height + other.height) / 2 + 28);
        nearest = Math.min(nearest, Math.hypot(horizontal, vertical));
      }
      if (nearest > bestDistance) {
        bestDistance = nearest;
        best = { x, y };
      }
    }
    return best;
  }

  function positionStickers(layer, heading) {
    const frame = layer.getBoundingClientRect();
    const title = heading.getBoundingClientRect();
    const mobile = window.matchMedia("(max-width: 640px)").matches;
    const titleBottom = title.bottom - frame.top;
    const titleRegion = {
      left: title.left - frame.left + (mobile ? 0 : title.width * 0.48),
      right: title.right - frame.left,
      top: mobile ? titleBottom - 70 : title.top - frame.top,
      bottom: titleBottom,
    };
    const gutter = Math.max(0, (frame.width - 1660) / 2);
    const pageRegion = {
      left: gutter,
      right: frame.width - gutter,
      top: titleBottom + 8,
      bottom: frame.height,
    };
    const stickers = Array.from(layer.children, (element) => ({
      element,
      width: element.offsetWidth,
      height: element.offsetHeight,
    }));
    const placed = [];
    for (const sticker of stickers) {
      // Reserve two phrases for the exposed part of the header.
      const region = placed.length < 2 ? titleRegion : pageRegion;
      const { x, y } = openPosition(sticker, region, placed);
      sticker.element.style.setProperty("--lyric-x", `${100 * x / frame.width}%`);
      sticker.element.style.setProperty("--lyric-y", `${100 * y / frame.height}%`);
      placed.push({ x, y, width: sticker.width, height: sticker.height });
    }
    layer.setAttribute("data-positioned", "");
  }

  function watchBackground() {
    const scene = mount.querySelector(".dashboard-scene");
    if (!scene) return;
    mountObserver.disconnect();

    const host = scene.querySelector("#background-layer");
    if (!host) return;
    const heading = scene.querySelector(".page-heading");
    let layer;
    let lastWidth = 0;
    const resizeObserver = new ResizeObserver(([entry]) => {
      const width = entry.contentRect.width;
      if (entry.target !== layer || width === lastWidth) return;
      lastWidth = width;
      if (width > 0) positionStickers(layer, heading);
    });

    function placeBackground() {
      resizeObserver.disconnect();
      const current = host.firstElementChild;
      layer = current;
      lastWidth = 0;
      if (!current) return;
      current.removeAttribute("data-positioned");
      document.fonts.ready.then(() => {
        if (layer === current) resizeObserver.observe(current);
      });
    }

    const refreshObserver = new MutationObserver(placeBackground);
    refreshObserver.observe(host, { childList: true, subtree: true, attributeFilter: ["data-refresh"] });
    placeBackground();
  }

  const mountObserver = new MutationObserver(watchBackground);
  mountObserver.observe(mount, { childList: true, subtree: true });
  watchBackground();
})();
