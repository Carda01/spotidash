(() => {
  const animations = new WeakMap();

  function prepareEnergyGauge() {
    const gauge = document.querySelector(".daily-energy-gauge");
    const arcs = gauge?.querySelectorAll(
      ".scatterlayer .trace:nth-child(2) .js-line, .scatterlayer .trace:nth-child(3) .js-line"
    );
    if (arcs?.length !== 2) return;

    // Both halves of the SVG arc use the same normalized stroke length.
    for (const arc of arcs) {
      if (!arc.hasAttribute("pathLength")) arc.setAttribute("pathLength", "100");
    }

    const source = gauge.dataset.energyPositions;
    if (animations.get(gauge) === source) return;
    animations.set(gauge, source);

    const positions = JSON.parse(source);
    const last = positions.length - 1;
    if (!last) return;

    const labels = gauge.dataset.energyLabels.split("|");
    const reading = gauge.querySelector(".daily-energy-reading");
    function render(position) {
      gauge.style.setProperty("--energy-position", position);
      const label = labels[Math.round((position + 1) * (labels.length - 1) / 2)];
      if (reading.textContent !== label) reading.textContent = label;
    }

    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      render(positions[last]);
      return;
    }

    render(positions[0]);
    let start;
    function frame(time) {
      if (!gauge.isConnected || animations.get(gauge) !== source) return;
      start ??= time;
      const fraction = Math.min(1, (time - start) / 1200);
      const cursor = (1 - (1 - fraction) ** 2) * last;
      const index = Math.floor(cursor);
      const next = positions[Math.min(index + 1, last)];
      render(positions[index] + (next - positions[index]) * (cursor - index));
      if (fraction < 1) window.requestAnimationFrame(frame);
    }
    window.requestAnimationFrame(frame);
  }

  // Plotly draws the paths asynchronously and may replace them after a replot.
  const observer = new MutationObserver(prepareEnergyGauge);
  observer.observe(document.documentElement, { childList: true, subtree: true });
  prepareEnergyGauge();
})();
