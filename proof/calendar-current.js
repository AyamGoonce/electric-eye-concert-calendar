(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.2744460a4766e079.js","sha256":"2744460a4766e079cf9605f7409d043d92d109aa2ef49dce2edfad224c571939","count":2185,"publishedAt":"2026-12-26T10:14:12Z","state":"calendar-state.json","stateSha256":"55d63441a866661e738962870471bbe3d59d02d6708b35979f0ef0bd245672cb","sourceState":"calendar-source-state.json","sourceStateSha256":"3c1e4a9f7cf257502ab21f1dbeb8f3fdb8803fb78e6e4b0b07b238743b821cbb"});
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
