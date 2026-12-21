(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.3ad8a62a8e0b6b1a.js","sha256":"3ad8a62a8e0b6b1a336158bd3d7e87ca5886a4dfc6db5a890b9cb6fa99a1471d","count":2162,"publishedAt":"2026-12-21T00:27:37Z","state":"calendar-state.json","stateSha256":"f554cc871cf4785f8950b02dab340cefa4686bb7e6f01497f97af6c4175fdea3","sourceState":"calendar-source-state.json","sourceStateSha256":"f8bb637a4e351f9d7337a818e2ea6d6fe2147b93ded16e0ee23f4422a54a44c2"});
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
