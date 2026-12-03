(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.0fe0bf99aad2615b.js","sha256":"0fe0bf99aad2615b1d88e089f94c77b519f086e945c68e42e5cd9c9e3862882d","count":249});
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
