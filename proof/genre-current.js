(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.e1f49e8bd8f93963.js","sha256":"e1f49e8bd8f939635ef7d9f682450cc5f465b313ec2aa0ad6647c2ec79bdc2fd","count":274});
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
