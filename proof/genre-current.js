(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.82d07ad08514e55a.js","sha256":"82d07ad08514e55a925776943040829deed9360457a59e4770966ba8c42679a4","count":280});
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
