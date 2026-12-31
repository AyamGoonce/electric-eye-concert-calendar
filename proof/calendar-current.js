(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.662950cadde33b67.js","sha256":"662950cadde33b67cabc7fb59544bf3718824f0e7883ca80cbe36925fcb999e7","count":2165,"publishedAt":"2026-12-31T01:50:26Z","state":"calendar-state.json","stateSha256":"91c0f7166fff9d2522eb6871c420beb87036543c814762b723fe2df1a17b63de","sourceState":"calendar-source-state.json","sourceStateSha256":"3aac095b6200b505fb96c3a017f2a9b1cf7e309f222a4ad5a753fd6312e85f68"});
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
