(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.69060535f2425753.js","sha256":"69060535f242575393a2b66a91dbfe62bd59a6d29a29afcb29352b81a349b33e","count":2191,"publishedAt":"2026-12-17T00:16:02Z","state":"calendar-state.json","stateSha256":"578172e3b6d1efdec66c6907d2d6036b9c1ac7bed27f93c01bdcb0af359a26e8","sourceState":"calendar-source-state.json","sourceStateSha256":"b1496a7f093a9e29c3af49341208dc4ff639bb7ce2b4602516721071d031a1f1"});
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
