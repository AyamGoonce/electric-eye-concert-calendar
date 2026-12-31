(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.e51e63770e0cad5e.js","sha256":"e51e63770e0cad5e35bf16a35b4dce4d3c6b2e06641c86b7557ce6d54a440f11","count":2165,"publishedAt":"2026-12-31T15:57:41Z","state":"calendar-state.json","stateSha256":"4ec1bc0b535c024a803c129a451b2f2610673f3658f588ec4e10d5b4d206d207","sourceState":"calendar-source-state.json","sourceStateSha256":"64125b15866f65ee1fcc97eb190d576135e38443fc17396c2defce9fee10ec6d"});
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
