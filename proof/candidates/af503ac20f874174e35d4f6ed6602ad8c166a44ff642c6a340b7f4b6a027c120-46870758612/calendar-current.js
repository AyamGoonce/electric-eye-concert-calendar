(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.af503ac20f874174.js","sha256":"af503ac20f874174e35d4f6ed6602ad8c166a44ff642c6a340b7f4b6a027c120","count":2115,"publishedAt":"2026-12-02T11:28:29Z","state":"calendar-state.json","stateSha256":"e537c993a4a5dbcbae4aaaac67cd61baab057f8fb1c7e002c2661211947bb3fc","sourceState":"calendar-source-state.json","sourceStateSha256":"af2bf2a13a6f19894f7f33ee8d732ff1ce8cfd785d8c979014c3f61ea899e073"});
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
