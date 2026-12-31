(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.5d2a61f1b7dfc652.js","sha256":"5d2a61f1b7dfc652801d2c092a0c4ee749deee68f2d9a6e54a371d095b0ccd8a","count":2162,"publishedAt":"2026-12-31T21:56:46Z","state":"calendar-state.json","stateSha256":"26a47297c8e42392409555283ab695223361f68c718b71c988c09d7b9a75d33d","sourceState":"calendar-source-state.json","sourceStateSha256":"96bf352ad4f2d0a7b3c24b5e875c1480fdd480684a3f7c7a040d718b1c637d04"});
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
