/**
 * PILI Shop — variant image transitions
 * Scope: /shop/product .o_wsale_product_images (MutationObserver)
 */
(function () {
  "use strict";
  document.addEventListener("DOMContentLoaded", function () {
    // Smooth variant image transition using MutationObserver
    var productImagesContainer = document.querySelector('.o_wsale_product_images');
    if (productImagesContainer) {
      var observer = new MutationObserver(function (mutations) {
        mutations.forEach(function (mutation) {
          if (mutation.type === 'attributes' && mutation.attributeName === 'src') {
            // An image src changed
            var target = mutation.target;
            target.style.opacity = '0';
            target.style.transition = 'none';
            setTimeout(function () {
              target.style.transition = 'opacity 0.4s ease-in-out';
              target.style.opacity = '1';
            }, 50);
          } else if (mutation.type === 'childList') {
            // DOM structure changed (e.g. carousel replaced)
            var newImages = productImagesContainer.querySelectorAll('img');
            newImages.forEach(function (img) {
              if (!img.dataset.animInitialized) {
                img.dataset.animInitialized = 'true';
                img.style.opacity = '0';
                img.style.transition = 'none';
                setTimeout(function () {
                  img.style.transition = 'opacity 0.4s ease-in-out';
                  img.style.opacity = '1';
                }, 50);
              }
            });
          }
        });
      });
      observer.observe(productImagesContainer, { attributes: true, childList: true, subtree: true });
    }
  });
})();
