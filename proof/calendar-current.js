(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.290ee2068c0cbd3d.js","sha256":"290ee2068c0cbd3d3f32379d85adf11cf66ba48992f506fd6d430a4d9e8b6ff0","count":2171,"publishedAt":"2026-12-28T09:25:30Z","state":"calendar-state.json","stateSha256":"49fa334225f761f6036d7d0833b52adf30ce91e85505dc5571bb42e9c705aa48","sourceState":"calendar-source-state.json","sourceStateSha256":"4ab2f6b08bf8c37a08d52fddfb6702411173bae8b71ba5c4a94a21407f415d47"});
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
