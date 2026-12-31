(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.a985cee1e3b0b22c.js","sha256":"a985cee1e3b0b22c0c3d24711d06f17bd720a732aeadebea0d67dd4257ece77e","count":275});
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
