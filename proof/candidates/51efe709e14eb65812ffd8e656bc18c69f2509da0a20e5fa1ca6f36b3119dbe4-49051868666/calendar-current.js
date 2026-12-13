(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.51efe709e14eb658.js","sha256":"51efe709e14eb65812ffd8e656bc18c69f2509da0a20e5fa1ca6f36b3119dbe4","count":2124,"publishedAt":"2026-12-13T01:35:31Z","state":"calendar-state.json","stateSha256":"948d531acb78ea2e8bf8d9ad8193bac44782297aabb62277f5a038ebb70d3aba","sourceState":"calendar-source-state.json","sourceStateSha256":"18e8507c14e963cefe8f4c879add88b4a928194d31a91908a914eb267a5b05ba"});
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
