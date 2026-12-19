(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.aa2c0ef7077c1025.js","sha256":"aa2c0ef7077c1025ab3d4b44b2b04d59fcb8fd5ec0e7c323d37edb5a90f4fedf","count":2186,"publishedAt":"2026-12-19T10:44:23Z","state":"calendar-state.json","stateSha256":"ff43d6671ff25166ebd0248fd9ace4a6b12fa4a87d2e7d1cac8f5b7b8f10b5f4","sourceState":"calendar-source-state.json","sourceStateSha256":"56b611c47361c56af92f6666f9dd070d43023b24426d90351c84a8d82d0f8019"});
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
