(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.a360980b10fcda17.js","sha256":"a360980b10fcda179cde993fd3d2c8f6ddde9a9c0ff195fd5565b177026c088b","count":2178,"publishedAt":"2026-12-11T18:05:52Z","state":"calendar-state.json","stateSha256":"994aee83ddad6d99aee231ec5ff3ae7539b504579d51ca637c1059bfbd560b7f","sourceState":"calendar-source-state.json","sourceStateSha256":"571263e652cc7fb3e763355769c2e5e621cd4117875627a31928443986864c10"});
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
