(function () {
    var attempts = 0;
    function highlight() {
        if (window.Prism && Prism.highlightAll) {
            Prism.highlightAll();
            return;
        }
        if (++attempts < 30) setTimeout(highlight, 100);
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", highlight);
    } else {
        highlight();
    }
})();
