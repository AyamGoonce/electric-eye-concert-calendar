(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.5aeb92836c03e6de.js","sha256":"5aeb92836c03e6de77e656ef1839d3d08114ffaddc06d482b42c57c569c49f9e","count":2163,"publishedAt":"2026-12-30T12:31:14Z","state":"calendar-state.json","stateSha256":"2f6f79971244dc97b79b22d303092d49a561649a39a2bdba46323e66069be80a","sourceState":"calendar-source-state.json","sourceStateSha256":"320bc4b35c123aa38d217ed5774ddd2831635ab155f877f1e88e75ccbb63ab15"});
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
