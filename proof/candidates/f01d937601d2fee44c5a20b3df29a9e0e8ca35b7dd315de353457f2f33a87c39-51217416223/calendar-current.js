(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.f01d937601d2fee4.js","sha256":"f01d937601d2fee44c5a20b3df29a9e0e8ca35b7dd315de353457f2f33a87c39","count":2168,"publishedAt":"2026-12-23T01:22:25Z","state":"calendar-state.json","stateSha256":"e66641b46631e29cb14322bcb0197cc223121039446a16d69894e2406a9af461","sourceState":"calendar-source-state.json","sourceStateSha256":"cebe5f205ddf68f2d8fae0bf86d1ea748663a1ba93b47371996f614447c48ba2"});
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
