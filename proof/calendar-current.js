(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.1efff54197833866.js","sha256":"1efff541978338664532aedc3209173c96f2f7148117d0b926b075f4c11e8a96","count":2116,"publishedAt":"2026-12-03T22:37:14Z","state":"calendar-state.json","stateSha256":"8adb6e43ca9afb4a57bdc99113db06602a376a67b27515c2d4fdac73d72b0faa","sourceState":"calendar-source-state.json","sourceStateSha256":"5bf22b18c1f3a137f6ac967b20b7639335e62f317725d3ceaf6c0648d316bac8"});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeConcertManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:concert-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:concert-data-error", {detail:{reason:"data asset unavailable"}}));
  };
  document.head.appendChild(script);
}());
