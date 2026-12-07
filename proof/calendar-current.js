(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.5c68695ed3d2af95.js","sha256":"5c68695ed3d2af95d9dfb1f9c29b3604da763cac19007bae17bd44857e9dc7ff","count":2086,"publishedAt":"2026-12-07T15:42:58Z","state":"calendar-state.json","stateSha256":"34bcf166487aa4cbb7dbdf8d3042f21ca5005fa720a2fdb557b43e7cf743d6e5","sourceState":"calendar-source-state.json","sourceStateSha256":"5711f0914320feb73964e94ffb3284b3d894ad0edd068f110bd37e2ea638fc31"});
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
