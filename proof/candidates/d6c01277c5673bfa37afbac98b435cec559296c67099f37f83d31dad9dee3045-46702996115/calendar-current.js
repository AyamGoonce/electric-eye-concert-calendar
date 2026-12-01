(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.d6c01277c5673bfa.js","sha256":"d6c01277c5673bfa37afbac98b435cec559296c67099f37f83d31dad9dee3045","count":2112,"publishedAt":"2026-12-01T17:30:13Z","state":"calendar-state.json","stateSha256":"794ccd70520fbe6e551d7d7e25214489401215335362ec620c3228b56ce5967c","sourceState":"calendar-source-state.json","sourceStateSha256":"c81864469fc9e0fca96ea9557b73cab70f1929daf333831010fdb2b21c0f20ea"});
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
