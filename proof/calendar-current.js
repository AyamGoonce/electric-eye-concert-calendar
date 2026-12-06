(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.5d46780a87ba8524.js","sha256":"5d46780a87ba8524272880051aab5282f9322eb372e4bd730e02f369ee3d270b","count":2087,"publishedAt":"2026-12-06T17:57:34Z","state":"calendar-state.json","stateSha256":"df01f51712467081b1b74d4cc496f94a9465207149db6c8fee14ceb6572da20d","sourceState":"calendar-source-state.json","sourceStateSha256":"db689374e4539525ddddc5e369df94aafd1b13784725ef98cd822268d156add5"});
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
