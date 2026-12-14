(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.eb8d72ba38e547b2.js","sha256":"eb8d72ba38e547b2df14cd644dc71c133db0682838a1dbb0c515f65d5b20324f","count":249});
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
