(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.6629601d70e6fbcf.js","sha256":"6629601d70e6fbcf793b0e5e6e6a2d2696cd61fe330d66aa6a0a4c61430846fd","count":2187,"publishedAt":"2026-12-25T16:35:45Z","state":"calendar-state.json","stateSha256":"f1f83c10db4595fc817e85bf8853997acbff728244ea964b19efcd0a5e7ad598","sourceState":"calendar-source-state.json","sourceStateSha256":"91125b335e79f9af0460cf561a601f49c14246583fe7711a0fe778c8cef619c9"});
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
