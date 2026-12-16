(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.a7b3074bee4c4544.js","sha256":"a7b3074bee4c454462f4597ed846c57389bf547968b8719899e8f3bff0f2aa9c","count":274});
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
