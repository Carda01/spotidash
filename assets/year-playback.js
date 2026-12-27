(() => {
  const duration = 760;
  const easing = "cubic-bezier(0.25, 0.1, 0.25, 1)";
  const pathNumber = /-?(?:\d*\.\d+|\d+)(?:e[+-]?\d+)?/gi;
  const pendingPlots = new Set();
  let motionEndsAt = 0;
  let motionCleanups = [];

  function cancelMotion() {
    for (const cleanup of motionCleanups) cleanup();
    motionCleanups = [];
    motionEndsAt = 0;
  }

  function motion(node, frames, options = {}) {
    const timing = { duration, delay: 0, easing, fill: "backwards", ...options };
    const animation = node.animate(frames, timing);
    motionEndsAt = Math.max(motionEndsAt, window.performance.now() + timing.duration + timing.delay);
    motionCleanups.push(() => animation.cancel());
    return animation;
  }

  function move(node, transform, origin = "center", options) {
    const box = { transformBox: "fill-box", transformOrigin: origin };
    motion(node, [{ ...box, transform }, { ...box, transform: "none" }], options);
  }

  function localBox(node, bounds) {
    const { left, top, width, height } = node.getBoundingClientRect();
    return { x: left - bounds.left, y: top - bounds.top, width, height };
  }

  function bubbleSnapshot(plot) {
    const container = plot.closest(".bubble-chart");
    const bounds = container.getBoundingClientRect();
    const bubbles = new Map();

    for (const [index, node] of [...plot.querySelectorAll(".scatterlayer .trace")].entries()) {
      const trace = plot.data[index];
      const meta = trace?.meta;
      const fill = node.querySelector(".js-fill");
      if (!meta?.identity || !fill) continue;
      const label = plot.querySelector(`.infolayer .annotation[data-index="${meta.annotation}"]`);
      const text = label?.querySelector(".annotation-text");
      const lines = [...(text?.querySelectorAll(".line") ?? [])];
      const stops = trace.fillgradient?.colorscale?.map(([point, color]) => `${color} ${point * 100}%`);
      bubbles.set(JSON.stringify(meta.identity), {
        node,
        label,
        box: localBox(fill, bounds),
        text: lines.length ? lines.map(line => line.textContent).join("\n") : text?.textContent,
        fontSize: text ? getComputedStyle(text).fontSize : null,
        background: stops ? `radial-gradient(circle closest-side, ${stops.join(", ")})` : trace.fillcolor,
      });
    }
    return { container, width: bounds.width, bubbles };
  }

  function edgeOffset(box, width) {
    return box.x + box.width / 2 < width / 2 ? -box.x - box.width - 12 : width - box.x + 12;
  }

  function depart(container, width, bubble) {
    const { box, text, fontSize, background } = bubble;
    const exit = document.createElement("span");
    exit.className = "departing-bubble";
    exit.setAttribute("aria-hidden", "true");
    Object.assign(exit.style, {
      left: `${box.x}px`, top: `${box.y}px`, width: `${box.width}px`, height: `${box.height}px`, background,
    });
    if (text) {
      exit.textContent = text;
      exit.style.fontSize = fontSize;
    }
    container.append(exit);
    const animation = motion(exit, [
      { transform: "none" },
      { transform: `translateX(${edgeOffset(box, width)}px)` },
    ], { duration: 520, fill: "both" });
    animation.onfinish = () => exit.remove();
    motionCleanups.push(() => exit.remove());
  }

  function animateBubbles(plot, previous) {
    const { container, width, bubbles } = bubbleSnapshot(plot);
    for (const [key, bubble] of previous.bubbles) {
      if (!bubbles.has(key)) depart(container, width, bubble);
    }
    for (const [key, bubble] of bubbles) {
      const { node, label, box } = bubble;
      const prior = previous.bubbles.get(key);
      if (!prior) {
        const from = `translateX(${edgeOffset(box, width)}px)`;
        const options = { delay: 300, duration: 600 };
        move(node, from, "center", options);
        if (label) move(label, from, "center", options);
        continue;
      }

      const x = prior.box.x + prior.box.width / 2 - box.x - box.width / 2;
      const y = prior.box.y + prior.box.height / 2 - box.y - box.height / 2;
      const offset = `translate(${x}px, ${y}px)`;
      move(node, `${offset} scale(${box.width ? prior.box.width / box.width : 1})`);
      if (label) move(label, offset);
    }
  }

  function bars(plot) {
    const bounds = plot.getBoundingClientRect();
    return [...plot.querySelectorAll(".barlayer .point path")].map(node => ({ node, box: localBox(node, bounds) }));
  }

  function animateBars(plot, previous) {
    for (const [index, { node, box }] of bars(plot).entries()) {
      if (box.height === 0) continue;
      const prior = previous[index]?.box;
      const start = prior?.height ? prior : { ...box, y: box.y + box.height, height: 0 };
      const x = start.x + start.width / 2 - box.x - box.width / 2;
      const y = start.y + start.height - box.y - box.height;
      move(node, `translate(${x}px, ${y}px) scaleY(${start.height / box.height})`, "center bottom");
    }
  }

  function ridgePaths(plot) {
    return [...plot.querySelectorAll(".scatterlayer .js-fill, .scatterlayer .js-line")];
  }

  function animateRidges(plot, previous) {
    const paths = [];
    for (const [index, node] of ridgePaths(plot).entries()) {
      const target = node.getAttribute("d");
      const source = previous[index];
      if (!source || !target || source === target || source.replace(pathNumber, "#") !== target.replace(pathNumber, "#")) continue;
      paths.push({ node, target, from: source.match(pathNumber).map(Number), current: target });
    }
    if (!paths.length) return;

    let request;
    const start = window.performance.now();
    function draw(time) {
      const progress = Math.max(0, Math.min(1, (time - start) / duration));
      const fraction = progress ** 2 * (3 - 2 * progress);
      for (const path of paths) {
        if (path.node.getAttribute("d") !== path.current) continue;
        let index = 0;
        const current = progress === 1 ? path.target : path.target.replace(pathNumber, end => {
          const begin = path.from[index++];
          return (begin + (Number(end) - begin) * fraction).toFixed(2);
        });
        path.node.setAttribute("d", current);
        path.current = current;
      }
      if (progress < 1) request = window.requestAnimationFrame(draw);
    }
    motionEndsAt = Math.max(motionEndsAt, start + duration);
    draw(start);
    motionCleanups.push(() => {
      window.cancelAnimationFrame(request);
      for (const path of paths) {
        if (path.node.getAttribute("d") === path.current) path.node.setAttribute("d", path.target);
      }
    });
  }

  function animateNextFrame(year) {
    cancelMotion();
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const charts = [
      ["top-listening-chart", bubbleSnapshot, animateBubbles],
      ["listening-hours", plot => ridgePaths(plot).map(path => path.getAttribute("d")), animateRidges],
      ["monthly-listening", bars, animateBars],
    ];
    for (const [id, snapshot, animate] of charts) {
      const plot = document.querySelector(`#${id} .js-plotly-plot`);
      if (!plot?.on) continue;
      const previous = snapshot(plot);
      pendingPlots.add(plot);
      function stop() {
        window.clearTimeout(timeout);
        plot.removeListener("plotly_afterplot", afterPlot);
        pendingPlots.delete(plot);
      }
      function afterPlot() {
        if (plot.layout?.meta?.story_frame !== year) return;
        stop();
        animate(plot, previous);
      }
      const timeout = window.setTimeout(stop, 5000);
      plot.on("plotly_afterplot", afterPlot);
      motionCleanups.push(stop);
    }
  }

  function sameRange(a, b) {
    return a[0] === b[0] && a[1] === b[1];
  }

  function advance(_clicks, _ticks, years, first, last, stopped, paused, rendered) {
    const { callback_context, no_update } = window.dash_clientside;
    const trigger = callback_context.triggered_id;

    if (trigger === "year-range") {
      cancelMotion();
      return [no_update, true, "Play", false, null];
    }

    if (trigger === "year-playback-button") {
      if (!stopped) return [no_update, true, "Resume", true, no_update];
      if (paused) return [no_update, false, "Pause", false, no_update];
      cancelMotion();
      const opening = [first, first + 1];
      return [sameRange(years, opening) ? no_update : opening, false, "Pause", false, opening[1]];
    }

    if (stopped || !sameRange(years, rendered) || pendingPlots.size || window.performance.now() < motionEndsAt) {
      return [no_update, no_update, no_update, no_update, no_update];
    }

    const next = [first, Math.min(years[1] + 1, last)];
    const finished = next[1] === last;
    animateNextFrame(next[1]);
    return [next, finished, finished ? "Replay" : "Pause", false, next[1]];
  }

  window.dash_clientside = window.dash_clientside || {};
  window.dash_clientside.year_playback = { advance };
})();
