(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.4eacd01f84e31426.js","sha256":"4eacd01f84e31426bcf1e0a9236c542c0043897d672e27bb8e4e3c213edee916","count":2158,"publishedAt":"2026-12-16T05:59:34Z","state":"calendar-state.json","stateSha256":"21047a79d9da1763040447eb4f34e9249fdba5c578033e1c762f19c78e9390ff","sourceState":"calendar-source-state.json","sourceStateSha256":"a10a7f504fd4f0fa5d20b796eaf321708ea598ea66ea90fc812f1e1a78830707"});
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
