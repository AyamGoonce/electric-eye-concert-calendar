(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.dd02c76ee0126f0a.js","sha256":"dd02c76ee0126f0acd69209384b45cba8c369a8f4aa37d47eda7221d516f5360","count":247});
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
