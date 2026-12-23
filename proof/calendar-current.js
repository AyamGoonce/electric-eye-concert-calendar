(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.5e7f68e48ac3c017.js","sha256":"5e7f68e48ac3c0175b835f9e6e9db2805df2f53ad0c6e73c55072599b6d625bd","count":2170,"publishedAt":"2026-12-23T10:20:13Z","state":"calendar-state.json","stateSha256":"2d3a2485e6daf52338e948f5134e51eb095dc36ac41ecebfb75eb44ef88ba049","sourceState":"calendar-source-state.json","sourceStateSha256":"56a27b5c0234c424d269734fcdbf756a27881678bd5b50713b2baaa5e34bf4e7"});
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
