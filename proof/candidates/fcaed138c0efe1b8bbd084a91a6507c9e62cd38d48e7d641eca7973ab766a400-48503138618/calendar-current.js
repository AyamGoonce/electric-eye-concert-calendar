(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.fcaed138c0efe1b8.js","sha256":"fcaed138c0efe1b8bbd084a91a6507c9e62cd38d48e7d641eca7973ab766a400","count":2145,"publishedAt":"2026-12-10T08:17:31Z","state":"calendar-state.json","stateSha256":"02e070ee85a787d5fbe55454000f13b57aa54f8a4ba4b9264dacb22eebedde82","sourceState":"calendar-source-state.json","sourceStateSha256":"bde8e1eccc39c3c55c9a9a4a4f56074f14f67d66221b35d3250a5d74755c1bd8"});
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
