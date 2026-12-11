(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.b9bed3ef17135390.js","sha256":"b9bed3ef1713539051ad224995d6678a8e0dc2a047c5409d65deaace9d3b61ae","count":2162,"publishedAt":"2026-12-11T02:00:35Z","state":"calendar-state.json","stateSha256":"692f4dc5b212934e022847edd1edd1c97532679defb8115f96df9f01c1d4fae3","sourceState":"calendar-source-state.json","sourceStateSha256":"f84ead5ee31848375e5bb38c0c2759a356f31e8ffaca1dc41e85cb58a48df03b"});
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
