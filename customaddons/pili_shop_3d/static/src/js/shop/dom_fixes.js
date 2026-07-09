/**
 * PILI Shop — DOM fixes
 * Decodes escaped HTML in product descriptions and cart line text.
 * Trigger: DOMContentLoaded on /shop and /shop/cart
 */
(function () {
  "use strict";
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".ps-product-description[data-raw-html]").forEach(function (el) {
      el.innerHTML = el.getAttribute("data-raw-html");
      el.removeAttribute("data-raw-html");
    });

    // Fix raw HTML tags in cart lines description
    document.querySelectorAll('.o_cart_product .text-muted.small span.d-block, .oe_cart .text-muted.small').forEach(function (el) {
      var content = el.innerText || el.textContent || '';
      if (content.indexOf('<p>') !== -1 || content.indexOf('&lt;p&gt;') !== -1 || content.indexOf('<br') !== -1) {
        // It's already escaped text containing tags, so setting innerHTML parses it!
        el.innerHTML = el.textContent;
      }
    });
  });
})();
