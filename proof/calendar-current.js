(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.ba37a566d14e40eb.js","sha256":"ba37a566d14e40eb2edbc039e374719c69a322c9a576a4a5997c9bf892c42aaa","count":2158,"publishedAt":"2026-12-27T02:35:09Z","state":"calendar-state.json","stateSha256":"011323676c372a8e6c0d16ab662ab9c81f8ba6b5a993d0a10ba918e3668bd911","sourceState":"calendar-source-state.json","sourceStateSha256":"8948844d07edec3b9a230fecd66d08f5cc8421915d149a9a58fd23dd7d45e0f1"});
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
