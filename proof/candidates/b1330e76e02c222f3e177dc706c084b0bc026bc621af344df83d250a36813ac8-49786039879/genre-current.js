(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.985ef5b67b2f8e5c.js","sha256":"985ef5b67b2f8e5cebcde7b37b33a7739f387e1842dd0b66bd9106de2b223960","count":249});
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
