(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.4c4d6a2f6e0178d2.js","sha256":"4c4d6a2f6e0178d286a46b07c19549524c11b176e38371ff38b3e002969d1fba","count":2128,"publishedAt":"2026-12-03T17:51:20Z","state":"calendar-state.json","stateSha256":"e208143063330c25e9d92b12ec298964a5023ecb4f1d7697984b819e4505574b","sourceState":"calendar-source-state.json","sourceStateSha256":"29747c8d9d325f93bef4e26abf1c15ddcaece37fb6a379a944ac418c8e96df05"});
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
