(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.0625993ab04e845b.js","sha256":"0625993ab04e845b532294fa1048caf6b86eed854094197f998bf4898a6203d3","count":2132,"publishedAt":"2026-12-14T14:23:36Z","state":"calendar-state.json","stateSha256":"58348bdddfe2ebdacc3c9512bf51e3438e848a55236dc32b97f3e835976207d5","sourceState":"calendar-source-state.json","sourceStateSha256":"0b64ce7330e6d334f8434e83399e74a5e2804d5267913d01b12281afe2f40bd2"});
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
