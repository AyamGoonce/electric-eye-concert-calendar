(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.f752c8023c9d9f08.js","sha256":"f752c8023c9d9f0896b011488376b306c12df6828c1982dc634c8dac2396e368","count":2183,"publishedAt":"2026-12-27T23:44:10Z","state":"calendar-state.json","stateSha256":"45f6e19ffd26f460cbc2a233318f289e987dfcd0111cf31c0379bd43d5f37fe0","sourceState":"calendar-source-state.json","sourceStateSha256":"754f13f6314d275873f737b00115882c48a72f0660ced91f12f260f2a526d780"});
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
