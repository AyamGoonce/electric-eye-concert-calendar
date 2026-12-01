(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.f002b3633e5b84fb.js","sha256":"f002b3633e5b84fb76f0cfaeb5c70baef1d91f483f0f93735e1d8f8186f45b98","count":2112,"publishedAt":"2026-12-01T18:15:48Z","state":"calendar-state.json","stateSha256":"96f2c3f6fe97b9ddbed899353a38be84ade9f49219d03c53811ca6139b4187fc","sourceState":"calendar-source-state.json","sourceStateSha256":"abf89484bb18dbd7cad9bbeeb56c1d812c4084b17c514d5602b12834ce7a3282"});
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
