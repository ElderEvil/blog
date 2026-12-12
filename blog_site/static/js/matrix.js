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
    // rows per frame at 60fps: whole rows keep the trail a stack of glyphs rather
    // than a smear
    const SPEED = 0.42;
    // trail length in rows. The trail is state, not residue: each column keeps
    // its last TRAIL glyphs and the frame is cleared and redrawn from them.
    const TRAIL = 9;

    function pick() {
        return GLYPHS[(Math.random() * GLYPHS.length) | 0];
    }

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
        drops = Array.from({ length: count }, () => {
            const y = Math.random() * (canvas.height / cell);
            return { y, row: Math.floor(y), glyphs: Array.from({ length: TRAIL }, pick) };
        });
        ctx.clearRect(0, 0, canvas.width, canvas.height);
    }

    function step(ratio) {
        // Clear and redraw every frame. Fading with destination-out only ever
        // approaches transparent, so old glyphs lingered as faint grey ghosts and
        // piled up along the whole band. Derived from state, they simply cease to
        // exist once they fall off the end of the trail.
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        // CJK-capable families first: katakana in a pure monospace stack tofus
        ctx.font = `${cell}px "Noto Sans JP", "Hiragino Kaku Gothic ProN", ui-monospace, monospace`;

        for (let i = 0; i < drops.length; i++) {
            const drop = drops[i];
            drop.y += SPEED * ratio;
            const row = Math.floor(drop.y);

            if (row !== drop.row) {
                drop.row = row;
                drop.glyphs.pop();
                drop.glyphs.unshift(pick());
            }

            const headY = row * cell;
            if (headY - TRAIL * cell > canvas.height) {
                if (Math.random() > 0.97) {
                    drop.y = -TRAIL;
                    drop.row = Math.floor(drop.y);
                    drop.glyphs = Array.from({ length: TRAIL }, pick);
                }
                continue;
            }

            const depth = Math.min(1, Math.max(0.55, 1 - headY / canvas.height + 0.55));
            for (let k = 0; k < TRAIL; k++) {
                const y = headY - k * cell;
                if (y < -cell) break;
                const shade = 1 - k / TRAIL;
                const fade = shade * shade;
                // the tail dies at 7% rather than being drawn almost-invisible:
                // those nearly-black glyphs were the grey that piled up
                if (k > 0 && fade * depth < 0.07) break;
                ctx.fillStyle =
                    k === 0
                        ? `rgba(255, 92, 92, ${0.95 * depth})`
                        : `rgba(232, 46, 46, ${(0.7 * fade * depth).toFixed(3)})`;
                ctx.fillText(drop.glyphs[k], i * cell, y);
            }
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
        // 30fps everywhere: the trail is redrawn from scratch each frame, and
        // falling text does not need 60. The step is time-scaled, so the drops
        // fall at the same speed either way.
        if (gap < 33) return;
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
