(function () {
    var root = document.documentElement;
    var toggle = document.getElementById("theme-toggle");
    if (!toggle) return;
    function label() {
        var dark = root.getAttribute("data-theme") === "dark";
        toggle.setAttribute("aria-pressed", String(dark));
        toggle.querySelector(".theme-toggle__label").textContent = dark ? "dark" : "light";
        toggle.title = dark ? "Switch to light theme" : "Switch to dark theme";
    }
    label();
    toggle.addEventListener("click", function () {
        var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
        root.setAttribute("data-theme", next);
        localStorage.setItem("theme", next);
        label();
    });
})();
