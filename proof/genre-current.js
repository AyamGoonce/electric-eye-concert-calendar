(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.e7062a4ccd4fc3cb.js","sha256":"e7062a4ccd4fc3cbe75f37b3eca2406464b53dd6ebc2b7560bf61c4d70d3a366","count":247});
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
