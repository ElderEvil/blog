/* Rain. One full-viewport layer *behind* the text column: the column is opaque
   and paints above it, so the effect lives in the gutters — wide margins on a
   desktop, a sliver either side on a phone. That is what makes it work at every
   width; side canvases needed margins that phones do not have.

   Decorative only: off for reduced motion, off when the reader turned it off,
   paused in a hidden tab, and stepped down rather than skipped on a phone so
   the drops keep their speed instead of crawling. */
(() => {
    const STORAGE_KEY = "matrix-effect";
    const GLYPHS =
        "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン0123456789";
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const canvas = document.querySelector(".matrix-canvas");
    const toggle = document.getElementById("matrix-toggle");
    if (!canvas || !toggle) return;

    const ctx = canvas.getContext("2d");
    const label = toggle.querySelector(".matrix-toggle__label");

    let running = !prefersReduced && localStorage.getItem(STORAGE_KEY) !== "0";
    let visible = true;
    let drops = [];
    let cell = 14;
    let lastDraw = 0;

    const narrow = () => window.innerWidth < 640;

    function paintState() {
        canvas.classList.toggle("is-hidden", !running || !visible);
        toggle.setAttribute("aria-pressed", String(running));
        toggle.title = running ? "Turn rain off" : "Turn rain on";
        if (label) label.textContent = running ? "rain" : "rain on";
    }

    function size() {
        // decorative: backing store at CSS pixels, the 2x fill rate buys nothing
        canvas.width = Math.max(1, canvas.clientWidth);
        canvas.height = Math.max(1, window.innerHeight);
        cell = narrow() ? 12 : 14;
        const count = Math.max(1, Math.floor(canvas.width / cell));
        // start spread over the visible height: a curtain that fills from the top
        // reads as a loading artefact, not as rain
        drops = Array.from({ length: count }, () => Math.random() * (canvas.height / cell));
        ctx.clearRect(0, 0, canvas.width, canvas.height);
    }

    function step(ratio) {
        // fade existing glyphs toward transparency instead of painting black over
        // them: the layer is transparent, so a black fill would build a haze
        // across the whole viewport and swallow the red
        ctx.globalCompositeOperation = "destination-out";
        ctx.fillStyle = `rgba(0, 0, 0, ${Math.min(0.18, 0.06 * ratio)})`;
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.globalCompositeOperation = "source-over";
        ctx.font = `${cell}px ui-monospace, monospace`;

        for (let i = 0; i < drops.length; i++) {
            const y = drops[i] * cell;
            const alpha = Math.min(0.45, Math.max(0.08, (1 - y / canvas.height) * 0.45));
            ctx.fillStyle = `rgba(176, 34, 34, ${alpha})`;
            ctx.fillText(GLYPHS[(Math.random() * GLYPHS.length) | 0], i * cell, y);

            if (y > canvas.height && Math.random() > 0.975) drops[i] = 0;
            drops[i] += 0.32 * ratio;
        }
    }

    function frame(now) {
        requestAnimationFrame(frame);
        if (!running || !visible) {
            lastDraw = now;
            return;
        }
        // compare against the last frame we actually drew, not the previous tick —
        // tick-to-tick is ~16ms, so that comparison never clears a 33ms floor
        const gap = now - lastDraw;
        if (narrow() && gap < 33) return;
        lastDraw = now;
        // a phone holds at ~30fps; the increment is time-scaled so it looks the same
        step(Math.min(3, (gap || 16.7) / 16.7));
    }

    let resizeTimer = 0;
    window.addEventListener("resize", () => {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(size, 150);
    });

    document.addEventListener("visibilitychange", () => {
        visible = !document.hidden;
        paintState();
    });

    toggle.addEventListener("click", () => {
        running = !running;
        localStorage.setItem(STORAGE_KEY, running ? "1" : "0");
        paintState();
    });

    size();
    paintState();
    requestAnimationFrame(frame);
})();
