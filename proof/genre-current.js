(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.894cbf5b104f44e4.js","sha256":"894cbf5b104f44e4aa1eb3e01d35cd514d07cacfb4fc935d3964cb065f085985","count":247});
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
