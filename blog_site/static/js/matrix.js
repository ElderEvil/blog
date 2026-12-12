/* Side rain. Decorative only: off for reduced motion, off under 1080px,
   paused when the tab is hidden so it stops burning CPU in a background tab. */
(() => {
    const STORAGE_KEY = "matrix-effect";
    const GLYPHS = "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン0123456789";
    const FONT_SIZE = 14;
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const canvases = Array.from(document.querySelectorAll(".matrix-canvas"));
    const toggle = document.getElementById("matrix-toggle");
    if (!canvases.length || !toggle) return;

    let running = !prefersReduced && localStorage.getItem(STORAGE_KEY) !== "0";
    let visible = true;
    const columns = new Map();

    function paintState() {
        canvases.forEach((c) => c.classList.toggle("is-hidden", !running || !visible));
        toggle.setAttribute("aria-pressed", String(running));
        toggle.textContent = running ? "rain off" : "rain on";
    }

    function initCanvas(canvas) {
        const ctx = canvas.getContext("2d");
        canvas.width = canvas.offsetWidth;
        canvas.height = window.innerHeight;
        const count = Math.max(1, Math.floor(canvas.width / FONT_SIZE));
        const drops = Array.from({ length: count }, () => Math.random() * -80);
        columns.set(canvas, { ctx, drops });
    }

    function frame() {
        if (running && visible) {
            for (const [canvas, { ctx, drops }] of columns) {
                ctx.fillStyle = "rgba(0, 0, 0, 0.06)";
                ctx.fillRect(0, 0, canvas.width, canvas.height);
                ctx.font = `${FONT_SIZE}px ui-monospace, monospace`;

                for (let i = 0; i < drops.length; i++) {
                    const y = drops[i] * FONT_SIZE;
                    const alpha = Math.min(0.45, Math.max(0.08, (1 - y / canvas.height) * 0.45));
                    ctx.fillStyle = `rgba(176, 34, 34, ${alpha})`;
                    ctx.fillText(GLYPHS[(Math.random() * GLYPHS.length) | 0], i * FONT_SIZE, y);

                    if (y > canvas.height && Math.random() > 0.975) drops[i] = 0;
                    drops[i] += 0.32;
                }
            }
        }
        requestAnimationFrame(frame);
    }

    toggle.addEventListener("click", () => {
        running = !running;
        localStorage.setItem(STORAGE_KEY, running ? "1" : "0");
        if (running && !columns.size) canvases.forEach(initCanvas);
        paintState();
    });

    document.addEventListener("visibilitychange", () => {
        visible = !document.hidden;
        paintState();
    });

    window.addEventListener("resize", () => {
        columns.clear();
        if (running) canvases.forEach(initCanvas);
    });

    paintState();
    if (running) {
        canvases.forEach(initCanvas);
        requestAnimationFrame(frame);
    }
})();
