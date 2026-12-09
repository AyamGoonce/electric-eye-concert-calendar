(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.3124d9070f5327c2.js","sha256":"3124d9070f5327c2c60a524e8fb8165e9a3b5aea569842f01220ae9422151113","count":2103,"publishedAt":"2026-12-09T05:05:14Z","state":"calendar-state.json","stateSha256":"c6086e339a33bb08d805adb5c1efec85636c3feae2882286d8121bb6a55180df","sourceState":"calendar-source-state.json","sourceStateSha256":"dd8b324f6d5d90101ca54401bea10236a108a30d80df62b77ad027483e180de1"});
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
