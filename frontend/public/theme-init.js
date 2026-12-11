(function () {

  var preference = "SYSTEM";

  try {

    var saved = localStorage.getItem(
      "docflow.theme.v22"
    );

    if (
      ["LIGHT", "DARK", "SYSTEM"].includes(saved)
    ) {

      preference = saved;

    }

  } catch (_) {

    // Storage is not available.

  }


  var dark =

    preference === "DARK"

    || (

      preference === "SYSTEM"

      && window.matchMedia

      && window.matchMedia(
        "(prefers-color-scheme: dark)"
      ).matches

    );


  document.documentElement.dataset.theme =

    dark

      ? "dark"

      : "light";

})();
