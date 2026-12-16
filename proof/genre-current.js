(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.a41bf2cd75566aa4.js","sha256":"a41bf2cd75566aa4a366cd8534df5abda0338a807f6bd6218afe70ab2ff3f2f7","count":274});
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
