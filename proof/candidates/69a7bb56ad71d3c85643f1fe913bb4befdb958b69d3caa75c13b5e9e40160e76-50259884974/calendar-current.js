(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.69a7bb56ad71d3c8.js","sha256":"69a7bb56ad71d3c85643f1fe913bb4befdb958b69d3caa75c13b5e9e40160e76","count":2190,"publishedAt":"2026-12-18T08:47:33Z","state":"calendar-state.json","stateSha256":"6cf49a6501e8532cc4f8b21df3458c6926ee992231ce290b138f4cccdc0c90bb","sourceState":"calendar-source-state.json","sourceStateSha256":"5a4cf01c51c7c03b37432ca8ac4dca38986dea00a3961d964a0aad84827ff49f"});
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
