(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.8c7184a470779d40.js","sha256":"8c7184a470779d40f78f79bda04fbbe6bd04e6ac4b2630d8292702fb0b5d3ae2","count":247});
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
