(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.bab6137882878fd8.js","sha256":"bab6137882878fd80fbafb954155a0ad3f56979003c3d0dc7d2d844080e68e80","count":2171,"publishedAt":"2026-12-28T08:05:59Z","state":"calendar-state.json","stateSha256":"0e2cbd3a1b1d78722b4c0500e037027899a208b823aa400d2b5c2f8ef1a285c9","sourceState":"calendar-source-state.json","sourceStateSha256":"c7d3454fba0c1a0814e568743a1aefb069037cbd122a2ddc0d1b8b4ded230ea7"});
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
