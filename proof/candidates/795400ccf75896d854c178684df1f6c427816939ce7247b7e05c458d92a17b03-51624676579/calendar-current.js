(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.795400ccf75896d8.js","sha256":"795400ccf75896d854c178684df1f6c427816939ce7247b7e05c458d92a17b03","count":2185,"publishedAt":"2026-12-24T16:29:09Z","state":"calendar-state.json","stateSha256":"2544ea97f8d067ef90f5cfd12e039c6d40ca0c90eefbd172c4163c0f333b50ed","sourceState":"calendar-source-state.json","sourceStateSha256":"8fb405780a57b1abc1c1335b7961009c98061c0ce4f0b9b3c8ad3bb8d2a4ce59"});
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
