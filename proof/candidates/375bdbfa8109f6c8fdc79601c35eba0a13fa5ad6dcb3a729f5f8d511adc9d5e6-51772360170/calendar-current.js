(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.375bdbfa8109f6c8.js","sha256":"375bdbfa8109f6c8fdc79601c35eba0a13fa5ad6dcb3a729f5f8d511adc9d5e6","count":2185,"publishedAt":"2026-12-25T10:45:15Z","state":"calendar-state.json","stateSha256":"3d5193204f9528f21f13cf93d325e27534ce163db036610786b5118e68ca2566","sourceState":"calendar-source-state.json","sourceStateSha256":"99bb0f2280cb4c9c18b2fe70474a3664658ee4ae14ad3348ada47607ed13a6f3"});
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
