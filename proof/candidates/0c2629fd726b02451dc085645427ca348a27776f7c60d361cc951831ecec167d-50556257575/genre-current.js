(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.7375970c3666ef53.js","sha256":"7375970c3666ef535849d6067b2bd7e0fc7b5fa75348b606b5b299ddbb4baee2","count":275});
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
