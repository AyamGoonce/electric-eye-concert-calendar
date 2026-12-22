(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.315fff2dd495bc76.js","sha256":"315fff2dd495bc76661e2da288670e8514a68624787600a6b1b8a3905cc3a33b","count":2178,"publishedAt":"2026-12-22T19:25:41Z","state":"calendar-state.json","stateSha256":"aa1f0954cec4984ea7471cebbf84ebb4f87589674ec75acf3809d2437008b7e3","sourceState":"calendar-source-state.json","sourceStateSha256":"32871aa4fdfe2012902ba76fd3268f7ef900ed2257effe3b1d2bc7b6a1e31cb9"});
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
