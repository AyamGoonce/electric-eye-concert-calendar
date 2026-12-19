(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.e4b478cf310b9ca6.js","sha256":"e4b478cf310b9ca601fe4dda8d12b94f9821c90e095c900b2a22e7f82130b609","count":2188,"publishedAt":"2026-12-19T12:32:06Z","state":"calendar-state.json","stateSha256":"d09c23f255d59270551453cf35e96210757266b77178d00dbe214db6f0f08a45","sourceState":"calendar-source-state.json","sourceStateSha256":"746e8ac87c8a026c99a7a4c9a0e4fe3c3408fa237ca1ad7f5eea87e1e03a082d"});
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
