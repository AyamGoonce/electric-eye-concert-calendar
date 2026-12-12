(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.ad69f8751af071ea.js","sha256":"ad69f8751af071ea2588a280171b90fdd2145df40fe5a40eb46bb9849df0fab0","count":168});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeVenueManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:venue-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:venue-data-error", {detail:{reason:"venue data unavailable"}}));
  };
  document.head.appendChild(script);
}());
