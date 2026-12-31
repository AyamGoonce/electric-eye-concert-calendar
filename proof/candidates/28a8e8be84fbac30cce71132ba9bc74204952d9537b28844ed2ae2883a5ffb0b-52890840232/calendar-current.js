(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.28a8e8be84fbac30.js","sha256":"28a8e8be84fbac30cce71132ba9bc74204952d9537b28844ed2ae2883a5ffb0b","count":2165,"publishedAt":"2026-12-31T03:07:20Z","state":"calendar-state.json","stateSha256":"2c06f28308a0429215eaa08be99c437c12bbeb55863e2b6f8f992cf69e749ffe","sourceState":"calendar-source-state.json","sourceStateSha256":"efdfd61c8d65e5c35bf588355a84aa55325870146d90b734d206a4dae731e9e8"});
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
