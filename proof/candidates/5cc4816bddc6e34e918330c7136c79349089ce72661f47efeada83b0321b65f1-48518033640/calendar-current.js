(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.5cc4816bddc6e34e.js","sha256":"5cc4816bddc6e34e918330c7136c79349089ce72661f47efeada83b0321b65f1","count":2148,"publishedAt":"2026-12-10T09:46:58Z","state":"calendar-state.json","stateSha256":"721bda9182794aed402391fbb856781fd86e0bb56bc992d75a03c0f7fc278dc4","sourceState":"calendar-source-state.json","sourceStateSha256":"2da7ea12797d641f06dbd5f182b497b1fcb01c9e521acb110423e820c54c7699"});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeConcertManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:concert-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:concert-data-error", {detail:{reason:"data asset unavailable"}}));
  };
  document.head.appendChild(script);
}());
