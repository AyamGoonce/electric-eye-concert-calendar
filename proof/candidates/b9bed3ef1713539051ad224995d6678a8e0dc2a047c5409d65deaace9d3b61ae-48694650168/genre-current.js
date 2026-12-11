(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.bf453eb480dc789f.js","sha256":"bf453eb480dc789faa8a0f7bf5e51e02f33ba3e804787700f22e37e6890a4c64","count":247});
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
