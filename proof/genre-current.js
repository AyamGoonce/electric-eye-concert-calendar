(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.0fcb744d29828e8f.js","sha256":"0fcb744d29828e8f3898bdeeddd18b3ea7940141d853a2848fd3a48e4ac94351","count":274});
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
