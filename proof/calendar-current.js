(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.87bdbb16404973e1.js","sha256":"87bdbb16404973e1230969c4bc37dfaf203f22fcec05b57fa7f94d5d242c1c67","count":2070,"publishedAt":"2026-12-01T00:10:51Z","state":"calendar-state.json","stateSha256":"1522191027d0719be65bbe3465d3f41e1f78a2505195a5cfe9da40457179a616","sourceState":"calendar-source-state.json","sourceStateSha256":"3ce54ec23f2ae3314f989426fb444d1b0c7bec98e9b9038ffbb81ddd523a2d6c"});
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
