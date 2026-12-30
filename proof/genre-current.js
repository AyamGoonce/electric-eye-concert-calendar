(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.3c6704c78ef9d367.js","sha256":"3c6704c78ef9d36711c75c1b26fc9ce5cabaf1c9f466101e57a04a5a5279107a","count":275});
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
