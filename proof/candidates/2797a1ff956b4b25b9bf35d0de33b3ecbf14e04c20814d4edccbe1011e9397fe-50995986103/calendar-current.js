(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.2797a1ff956b4b25.js","sha256":"2797a1ff956b4b25b9bf35d0de33b3ecbf14e04c20814d4edccbe1011e9397fe","count":2164,"publishedAt":"2026-12-22T07:03:01Z","state":"calendar-state.json","stateSha256":"5ed60e5c9fff7b60254beca7b26feff535c0b2baebc142d9c5c71d74e872c3d1","sourceState":"calendar-source-state.json","sourceStateSha256":"985a3b26d49e7cb65702aae73fe9874d4090981ca94c794e7d82be27e3c6b8f3"});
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
