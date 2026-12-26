(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.e1f18696b79348fd.js","sha256":"e1f18696b79348fda62797fb62a982cb92ac96fb49cd0d1db5b10d95dab2e296","count":2185,"publishedAt":"2026-12-26T08:38:54Z","state":"calendar-state.json","stateSha256":"e4e75f220c47ae6987c47fac85c0a090f473fa8e92610bc784fcb413308fa9de","sourceState":"calendar-source-state.json","sourceStateSha256":"6d89acd4bb5ddbbfc783deca660561c550feea98cfcb2300d0f03fc58fb87082"});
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
