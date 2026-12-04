(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.70cc7214295a5432.js","sha256":"70cc7214295a543218f1f2ea22fb301d04d3ce7403cae8e72f19ec0c8bbcf7e3","count":2148,"publishedAt":"2026-12-04T22:33:39Z","state":"calendar-state.json","stateSha256":"9f64ec99cf2386da61967aceee6e66c96029db5f92b145fb4120d58393ebc316","sourceState":"calendar-source-state.json","sourceStateSha256":"b60f37208bbf044d0416012f8dca151f964832929ba7623a08360c6a4e6c2ad1"});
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
