(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.f4c03d9fc97cdf52.js","sha256":"f4c03d9fc97cdf52c453519ea73c5f8d4f0ee25e106beacf9ab3ce81ce5a8602","count":249});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeGenreManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:genre-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:genre-data-error", {detail:{reason:"genre data unavailable"}}));
  };
  document.head.appendChild(script);
}());
