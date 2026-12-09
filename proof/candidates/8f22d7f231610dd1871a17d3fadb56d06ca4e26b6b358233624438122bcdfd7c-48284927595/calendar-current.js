(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.8f22d7f231610dd1.js","sha256":"8f22d7f231610dd1871a17d3fadb56d06ca4e26b6b358233624438122bcdfd7c","count":2115,"publishedAt":"2026-12-09T10:49:10Z","state":"calendar-state.json","stateSha256":"478ed7c1c22c45d0c8e265fcaf7ac6a7274040e809635f7717436ba89da40ef5","sourceState":"calendar-source-state.json","sourceStateSha256":"670ccf360727eef2b4586a8c943f02261afee78b7e27a0f16cf373296938053c"});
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
