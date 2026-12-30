(function () {
  var preference = "SYSTEM";
  var lang = "en";

  try {
    var saved = localStorage.getItem("docflow.theme.v22");
    if (saved === "LIGHT" || saved === "DARK" || saved === "SYSTEM") {
      preference = saved;
    }
    var savedLang = localStorage.getItem("docflow.language.v1");
    if (savedLang === "ar") {
      lang = "ar";
    }
  } catch (_) {
    // Storage may be unavailable.
  }

  var dark =
    preference === "DARK" ||
    (preference === "SYSTEM" &&
      window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches);

  document.documentElement.dataset.theme = dark ? "dark" : "light";
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
})();
