(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.acf997b6cb39133d.js","sha256":"acf997b6cb39133d94a4ac99a07402ef963af0c8ae5cdedc6e01098dce8643fc","count":2172,"publishedAt":"2026-12-20T12:31:23Z","state":"calendar-state.json","stateSha256":"b803620928d40a18439b6fe4c925b5e4b3521e4c87add03a6ff835c46cdef13d","sourceState":"calendar-source-state.json","sourceStateSha256":"64ba326b71bc16ef9a2e3a4d0cf63a964a5f50b9011f36213e860983b23cda80"});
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
