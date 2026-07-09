/**
 * PILI Shop — quick view modal
 * Markup: views/shop/hero.xml #psQuickViewModal
 * Styles: css/product/quick_view.css
 */
(function () {
  "use strict";
  // Registered immediately: this file ships in web.assets_frontend_lazy, which
  // loads after DOMContentLoaded, so we must not wait for that event.
  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest(".ps-quick-view-btn");
    if (!btn) return;

    var qvModalEl = document.getElementById("psQuickViewModal");
    var qvContentEl = document.getElementById("psQuickViewContent");
    if (!qvModalEl || !qvContentEl) return;

    ev.preventDefault();
    ev.stopPropagation();

    var productId = btn.getAttribute("data-product-id");
    var productUrl = btn.getAttribute("data-product-url") || (productId ? "/shop/product/" + productId : "");
    if (!productUrl) return;

          // 1. Show the Bootstrap modal (defensively checking bootstrap and jQuery)
          var backdrop = null;
          var isManualModal = false;

          // Show spinner first
          qvContentEl.innerHTML =
            '<div class="col-12 d-flex justify-content-center align-items-center ps-quick-view-modal__loader">' +
            '<div class="spinner-border text-dark" role="status">' +
            '<span class="visually-hidden">Loading...</span>' +
            '</div>' +
            '</div>';

          if (typeof bootstrap !== "undefined" && typeof bootstrap.Modal !== "undefined") {
            var modal = bootstrap.Modal.getInstance(qvModalEl) || new bootstrap.Modal(qvModalEl);
            modal.show();
          } else if (typeof $ !== "undefined" && typeof $.fn.modal !== "undefined") {
            $(qvModalEl).modal("show");
          } else {
            // Native fallback if Bootstrap JS assets are not bound to global window yet
            isManualModal = true;
            qvModalEl.classList.add("show");
            qvModalEl.style.display = "block";
            document.body.classList.add("modal-open");
            backdrop = document.createElement("div");
            backdrop.className = "modal-backdrop fade show";
            document.body.appendChild(backdrop);

            // Add click listener to close modal manually in fallback state
            var closeBtn = qvModalEl.querySelector('[data-bs-dismiss="modal"]');
            if (closeBtn) {
              var closeHandler = function () {
                qvModalEl.classList.remove("show");
                qvModalEl.style.display = "none";
                document.body.classList.remove("modal-open");
                if (backdrop && backdrop.parentNode) {
                  backdrop.parentNode.removeChild(backdrop);
                }
                closeBtn.removeEventListener("click", closeHandler);
              };
              closeBtn.addEventListener("click", closeHandler);
            }
          }

          // 2. Fetch the product details page (Odoo 19 canonical /shop/<slug> URL)
          fetch(productUrl, { credentials: "same-origin" })
            .then(function (res) {
              if (!res.ok) throw new Error("Product fetch failed");
              return res.text();
            })
            .then(function (html) {
              var parser = new DOMParser();
              var doc = parser.parseFromString(html, "text/html");

              var imagesCol = doc.querySelector(".o_wsale_product_images");
              var detailsCol = doc.querySelector("#product_details");

              if (imagesCol && detailsCol) {
                // Remove breadcrumbs and other cluttered wrapper elements inside product_details
                var breadcrumb = detailsCol.querySelector(".breadcrumb");
                if (breadcrumb) breadcrumb.remove();

                // Extract product name
                var productName = doc.querySelector(".o_product_name") ? doc.querySelector(".o_product_name").innerText.trim() : (doc.querySelector("h1") ? doc.querySelector("h1").innerText.trim() : "Sản phẩm PILI");

                // Extract description text
                var descHtml = "";
                var descEl = doc.querySelector(".o_shop_description") || doc.querySelector("[itemprop='description']") || doc.querySelector(".oe_structure");
                if (descEl) {
                  var text = descEl.innerText.trim();
                  if (text && text.length > 20) {
                    if (text.length > 180) {
                      text = text.substring(0, 180) + "...";
                    }
                    descHtml = '<p class="ps-qv-desc">' + text + '</p>';
                  }
                }
                if (!descHtml) {
                  descHtml = '<p class="ps-qv-desc">Sản phẩm cao cấp thuộc bộ sưu tập mới nhất từ PILI. Thiết kế sang trọng tối giản, chất liệu chọn lọc thân thiện với môi trường, mang lại cảm giác thoáng mát dễ chịu.</p>';
                }

                var productDetailUrl = productUrl;

                // Remove original title and description from detailsCol so they don't duplicate
                var origH1s = detailsCol.querySelectorAll("h1");
                origH1s.forEach(function (el) { el.remove(); });
                var origDesc = detailsCol.querySelector(".o_shop_description") || detailsCol.querySelector("[itemprop='description']");
                if (origDesc) origDesc.remove();

                // Prevent ID collisions with the main shop page variants
                var qvSuffix = "_qv_" + Math.floor(Math.random() * 10000);
                detailsCol.querySelectorAll("input.js_variant_change, select.js_variant_change").forEach(function (input) {
                  if (input.id) {
                    var oldId = input.id;
                    var newId = oldId + qvSuffix;
                    input.id = newId;
                    var labels = detailsCol.querySelectorAll('label[for="' + oldId + '"]');
                    labels.forEach(function (l) { l.setAttribute("for", newId); });
                  }
                });

                // Extract individual images from carousel for vertical layout
                var allImages = [];
                imagesCol.querySelectorAll('.carousel-item img, .o_wsale_product_img img, img[itemprop="image"]').forEach(function (img) {
                  var src = img.getAttribute("src") || img.getAttribute("data-src") || "";
                  if (src && !allImages.includes(src)) {
                    allImages.push(src);
                  }
                });
                // Fallback: grab any images
                if (allImages.length === 0) {
                  imagesCol.querySelectorAll("img").forEach(function (img) {
                    var src = img.getAttribute("src") || "";
                    if (src && !src.includes("placeholder") && !allImages.includes(src)) {
                      allImages.push(src);
                    }
                  });
                }

                function qvEscapeHtml(value) {
                  return String(value || "").replace(/[&<>"']/g, function (char) {
                    return {
                      "&": "&amp;",
                      "<": "&lt;",
                      ">": "&gt;",
                      '"': "&quot;",
                      "'": "&#39;",
                    }[char];
                  });
                }

                function qvNormalizeImages(images) {
                  var normalized = [];
                  images.forEach(function (src) {
                    if (src && !src.includes("placeholder") && !normalized.includes(src)) {
                      normalized.push(src);
                    }
                  });
                  return normalized;
                }

                function qvBuildThumbButtons(images, activeIndex) {
                  return images.map(function (src, index) {
                    return '<button type="button" class="ps-qv-thumb ' + (index === activeIndex ? 'active' : '') + '" data-image-index="' + index + '" aria-label="Ảnh sản phẩm ' + (index + 1) + '">' +
                      '<img src="' + qvEscapeHtml(src) + '" alt="' + qvEscapeHtml(productName) + ' ' + (index + 1) + '" loading="lazy"/>' +
                      '</button>';
                  }).join("");
                }

                function qvBuildThumbRail(images, activeIndex) {
                  if (images.length <= 1) {
                    return "";
                  }
                  return '<div class="ps-qv-thumb-rail" role="tablist" aria-label="Product images">' +
                    qvBuildThumbButtons(images, activeIndex) +
                    '</div>';
                }

                var galleryImages = qvNormalizeImages(allImages);
                if (galleryImages.length === 0) {
                  galleryImages = [imagesCol.querySelector("img")?.getAttribute("src") || "/web/image"];
                }
                var firstImageSrc = galleryImages[0];
                var safeProductName = qvEscapeHtml(productName);

                var contentHtml =
                  '<div class="col-md-6 p-0 ps-qv-images-col">' +
                  '<div class="ps-qv-gallery">' +
                  qvBuildThumbRail(galleryImages, 0) +
                  '<div class="ps-qv-images-wrapper" id="psQvImagesScroll" style="overflow: hidden;">' +
                  '<div class="ps-qv-inner-images">' +
                  '<div class="ps-qv-single-image-slide slide-active">' +
                  '<img src="' + qvEscapeHtml(firstImageSrc) + '" alt="' + safeProductName + '" loading="lazy"/>' +
                  '</div>' +
                  '</div>' +
                  '</div>' +
                  '</div>' +
                  '</div>' +
                  '<div class="col-md-6 p-4 d-flex flex-column justify-content-start bg-white" style="position: relative; max-height: 85vh; overflow-y: auto;">' +
                  '<div class="ps-qv-details-wrapper w-100" id="product_details">' +
                  '<h1 class="ps-qv-title">' + safeProductName + '</h1>' +
                  '<span class="ps-qv-category">PILI Sportswear</span>' +
                  '<div class="ps-qv-description-block">' +
                  descHtml +
                  '<a href="' + productDetailUrl + '" class="ps-qv-read-more">READ MORE ▸</a>' +
                  '</div>' +
                  detailsCol.innerHTML +
                  '</div>' +
                  '</div>';

                qvContentEl.innerHTML = contentHtml;

                qvContentEl.querySelectorAll("#product_details .css_quantity input[name='add_qty'], #product_details .css_quantity input.quantity").forEach(function (qtyInput) {
                  if (!qtyInput.value || parseInt(qtyInput.value, 10) < 1) {
                    qtyInput.value = "1";
                    qtyInput.setAttribute("value", "1");
                  }
                  qtyInput.classList.add("quantity");
                  qtyInput.style.color = "#1A1E24";
                  qtyInput.style.webkitTextFillColor = "#1A1E24";
                });

                function qvUpdateCartBadge(cartQuantity) {
                  if (cartQuantity === undefined || cartQuantity === null) return;
                  try {
                    window.sessionStorage.setItem("website_sale_cart_quantity", cartQuantity);
                  } catch (e) {
                    // Session storage can be unavailable in strict browser modes.
                  }
                  document.querySelectorAll(".my_cart_quantity").forEach(function (el) {
                    if (cartQuantity) {
                      el.textContent = cartQuantity;
                      el.classList.remove("d-none");
                      el.classList.add("o_mycart_zoom_animation");
                      setTimeout(function () {
                        el.classList.remove("o_mycart_zoom_animation");
                      }, 350);
                    } else {
                      el.classList.add("d-none");
                    }
                  });
                  var cartNavItem = document.querySelector("li.o_wsale_my_cart");
                  if (cartNavItem && cartQuantity) {
                    cartNavItem.classList.remove("d-none");
                  }
                }

                function qvCloseModal() {
                  if (typeof bootstrap !== "undefined" && typeof bootstrap.Modal !== "undefined") {
                    var modal = bootstrap.Modal.getInstance(qvModalEl);
                    if (modal) {
                      modal.hide();
                      return;
                    }
                  }
                  if (typeof $ !== "undefined" && typeof $.fn.modal !== "undefined") {
                    $(qvModalEl).modal("hide");
                    return;
                  }
                  qvModalEl.classList.remove("show");
                  qvModalEl.style.display = "none";
                  document.body.classList.remove("modal-open");
                  document.querySelectorAll(".modal-backdrop").forEach(function (backdropEl) {
                    backdropEl.remove();
                  });
                }

                if (!qvContentEl._piliQuickCartBound) {
                  qvContentEl._piliQuickCartBound = true;

                  qvContentEl.addEventListener("click", function (ev) {
                    var qtyButton = ev.target.closest(".css_quantity .js_add_cart_json");
                    if (!qtyButton) return;
                    ev.preventDefault();
                    ev.stopPropagation();

                    var qtyWrap = qtyButton.closest(".css_quantity");
                    var qtyInput = qtyWrap ? qtyWrap.querySelector("input[name='add_qty'], input.quantity") : null;
                    if (!qtyInput) return;

                    var currentQty = parseInt(qtyInput.value, 10) || 1;
                    var nextQty = qtyButton.getAttribute("name") === "remove_one"
                      ? Math.max(1, currentQty - 1)
                      : currentQty + 1;
                    qtyInput.value = nextQty;
                    qtyInput.dispatchEvent(new Event("change", { bubbles: true }));
                  });

                  qvContentEl.addEventListener("click", function (ev) {
                    var addButton = ev.target.closest("#add_to_cart");
                    if (!addButton) return;
                    ev.preventDefault();
                    ev.stopPropagation();
                    if (addButton.classList.contains("disabled") || addButton.dataset.qvAdding === "1") return;

                    var productDetails = qvContentEl.querySelector("#product_details") || qvContentEl;
                    var productTemplateInput = productDetails.querySelector("input[name='product_template_id']");
                    var productInput = productDetails.querySelector("input[name='product_id'], .product_id");
                    var quantityInput = productDetails.querySelector("input[name='add_qty'], input.quantity");
                    var productTemplateId = parseInt(productTemplateInput && productTemplateInput.value, 10);
                    var selectedProductId = parseInt(productInput && productInput.value, 10);
                    var quantity = Math.max(1, parseInt(quantityInput && quantityInput.value, 10) || 1);

                    if (!productTemplateId || !selectedProductId) {
                      addButton.classList.add("disabled");
                      addButton.textContent = "CHỌN PHÂN LOẠI";
                      setTimeout(function () {
                        addButton.classList.remove("disabled");
                        addButton.innerHTML = '<i class="fa fa-shopping-cart me-2"/> ADD TO CART';
                      }, 1600);
                      return;
                    }

                    addButton.dataset.qvAdding = "1";
                    addButton.classList.add("disabled");
                    var originalButtonHtml = addButton.innerHTML;
                    addButton.textContent = "ĐANG THÊM...";

                    fetch("/shop/cart/add", {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify({
                        jsonrpc: "2.0",
                        method: "call",
                        params: {
                          product_template_id: productTemplateId,
                          product_id: selectedProductId,
                          quantity: quantity
                        }
                      })
                    })
                      .then(function (response) {
                        if (!response.ok) throw new Error("Add to cart failed");
                        return response.json();
                      })
                      .then(function (payload) {
                        var result = payload && payload.result;
                        if (!result) throw new Error("Missing add to cart result");
                        qvUpdateCartBadge(result.cart_quantity);
                        addButton.textContent = "ĐÃ THÊM";
                        setTimeout(qvCloseModal, 450);
                      })
                      .catch(function (error) {
                        console.warn("[QV] add to cart error:", error);
                        addButton.textContent = "THỬ LẠI";
                      })
                      .finally(function () {
                        setTimeout(function () {
                          addButton.dataset.qvAdding = "0";
                          addButton.classList.remove("disabled");
                          if (addButton.textContent === "THỬ LẠI") {
                            addButton.innerHTML = originalButtonHtml;
                          }
                        }, 900);
                      });
                  });
                }

                // Fix Wishlist Button in Quick View
                var qvWishlistBtn = qvContentEl.querySelector(".o_add_wishlist, .o_add_wishlist_dyn");
                if (qvWishlistBtn) {
                  qvWishlistBtn.addEventListener("click", function (e) {
                    e.preventDefault();
                    if (this.classList.contains("disabled")) return;

                    var originalBtn = document.querySelector('.ps-product-card [data-product-template-id="' + productId + '"].o_add_wishlist');
                    if (originalBtn) {
                      originalBtn.click();
                    } else {
                      var pId = this.getAttribute("data-product-product-id") || (this.closest("form") && this.closest("form").querySelector("input[name='product_id']")?.value);
                      if (pId) {
                        fetch('/shop/wishlist/add', {
                          method: 'POST',
                          headers: { 'Content-Type': 'application/json' },
                          body: JSON.stringify({ jsonrpc: "2.0", method: "call", params: { product_id: parseInt(pId) } })
                        });
                      }
                    }
                    this.classList.add("disabled");
                    var icon = this.querySelector(".fa");
                    if (icon) {
                      icon.classList.remove("fa-heart-o");
                      icon.classList.add("fa-heart");
                    }
                  });
                }

                var qvGalleryImages = galleryImages.slice();
                var qvActiveImageIndex = 0;
                var qvIsSliding = false;
                var qvPendingSlide = null;

                function qvSetActiveThumb(index) {
                  qvContentEl.querySelectorAll(".ps-qv-thumb").forEach(function (thumb) {
                    thumb.classList.toggle("active", parseInt(thumb.getAttribute("data-image-index"), 10) === index);
                  });
                  var activeThumb = qvContentEl.querySelector('.ps-qv-thumb[data-image-index="' + index + '"]');
                  if (activeThumb) {
                    activeThumb.scrollIntoView({ block: "nearest", inline: "nearest" });
                  }
                }

                function qvSlideToImage(targetSrc, targetIndex) {
                  if (!targetSrc) return;
                  var innerWrapper = qvContentEl.querySelector(".ps-qv-inner-images");
                  if (!innerWrapper) return;
                  var nextIndex = typeof targetIndex === "number" ? targetIndex : 0;

                  if (qvIsSliding) {
                    qvPendingSlide = { src: targetSrc, index: nextIndex };
                    qvSetActiveThumb(nextIndex);
                    return;
                  }

                  var currentSlide = innerWrapper.querySelector(".slide-active") || innerWrapper.querySelector(".ps-qv-single-image-slide");
                  var currentImg = currentSlide ? currentSlide.querySelector("img") : null;

                  if (currentImg && currentImg.getAttribute("src") === targetSrc) {
                    qvActiveImageIndex = nextIndex;
                    qvSetActiveThumb(nextIndex);
                    return;
                  }

                  qvIsSliding = true;
                  var isForward = nextIndex >= qvActiveImageIndex;
                  var enterClass = isForward ? "slide-in-up" : "slide-in-down";
                  var exitClass = isForward ? "slide-out-up" : "slide-out-down";
                  qvSetActiveThumb(nextIndex);

                  var preload = new Image();
                  preload.onload = preload.onerror = function () {
                    var newSlideHtml = '<div class="ps-qv-single-image-slide ' + enterClass + '">' +
                      '<img src="' + qvEscapeHtml(targetSrc) + '" alt="' + safeProductName + '" loading="lazy"/>' +
                      '</div>';
                    innerWrapper.querySelectorAll(".ps-qv-single-image-slide:not(.slide-active)").forEach(function (slide) {
                      slide.remove();
                    });
                    innerWrapper.insertAdjacentHTML("beforeend", newSlideHtml);
                    var newSlide = innerWrapper.lastElementChild;

                    qvActiveImageIndex = nextIndex;

                    requestAnimationFrame(function () {
                      requestAnimationFrame(function () {
                        if (currentSlide) {
                          currentSlide.classList.remove("slide-active", "slide-in-up", "slide-in-down", "slide-out-up", "slide-out-down");
                          currentSlide.classList.add(exitClass);
                        }
                        newSlide.classList.remove(enterClass);
                        newSlide.classList.add("slide-active");

                        setTimeout(function () {
                          if (currentSlide && currentSlide.parentNode) currentSlide.remove();
                          qvIsSliding = false;
                          if (qvPendingSlide) {
                            var pending = qvPendingSlide;
                            qvPendingSlide = null;
                            qvSlideToImage(pending.src, pending.index);
                          }
                        }, 520);
                      });
                    });
                  };
                  preload.src = targetSrc;
                }

                function qvUpdateGalleryImages(images) {
                  var normalized = qvNormalizeImages(images);
                  if (normalized.length === 0) return;
                  qvGalleryImages = normalized;

                  var gallery = qvContentEl.querySelector(".ps-qv-gallery");
                  var currentRail = qvContentEl.querySelector(".ps-qv-thumb-rail");
                  var nextRailHtml = qvBuildThumbRail(qvGalleryImages, 0);
                  if (currentRail) {
                    if (nextRailHtml) {
                      currentRail.outerHTML = nextRailHtml;
                    } else {
                      currentRail.remove();
                    }
                  } else if (gallery && nextRailHtml) {
                    gallery.insertAdjacentHTML("afterbegin", nextRailHtml);
                  }

                  qvSlideToImage(qvGalleryImages[0], 0);
                }

                var qvGalleryEl = qvContentEl.querySelector(".ps-qv-gallery");
                if (qvGalleryEl) {
                  qvGalleryEl.addEventListener("click", function (ev) {
                    var thumb = ev.target.closest(".ps-qv-thumb");
                    if (!thumb) return;
                    ev.preventDefault();
                    ev.stopPropagation();

                    var imageIndex = parseInt(thumb.getAttribute("data-image-index"), 10);
                    var targetSrc = qvGalleryImages[imageIndex];
                    qvSlideToImage(targetSrc, imageIndex);
                  });
                }

                // ── Quick View variant handling ──
                // Odoo 19 uses <section class="oe_website_sale">, NOT a <form>.
                // The variant inputs live inside .js_product (or .js_main_product).
                // We find that container to locate hidden inputs like product_template_id.
                var variantContainer = qvContentEl.querySelector(".js_product")
                  || qvContentEl.querySelector("[name='product_template_id']")?.closest("div")
                  || qvContentEl;
                var ptIdInput = qvContentEl.querySelector('input[name="product_template_id"]');
                if (ptIdInput) {

                  function qvShouldUpdateImages(el) {
                    var variantAttribute = el && typeof el.closest === "function"
                      ? el.closest(".variant_attribute")
                      : null;
                    if (!variantAttribute) return false;
                    var displayType = variantAttribute.getAttribute("data-attribute-display-type");
                    return displayType === "color" || displayType === "image";
                  }

                  // Helper: gather checked variant values & call Odoo RPC
                  function qvFetchCombination(updateImages) {
                    var productTemplateId = parseInt(ptIdInput.value);
                    var combination = [];
                    qvContentEl.querySelectorAll('input.js_variant_change:checked, select.js_variant_change').forEach(function (el) {
                      if (el.tagName === 'SELECT') {
                        combination.push(parseInt(el.value));
                      } else {
                        combination.push(parseInt(el.value));
                      }
                    });

                    var addQtyInput = qvContentEl.querySelector('input[name="add_qty"]');
                    var addQty = addQtyInput ? parseInt(addQtyInput.value) || 1 : 1;

                    fetch('/website_sale/get_combination_info', {
                      method: 'POST',
                      headers: { 'Content-Type': 'application/json' },
                      body: JSON.stringify({
                        jsonrpc: "2.0",
                        method: "call",
                        params: {
                          product_template_id: productTemplateId,
                          product_id: false,
                          combination: combination,
                          add_qty: addQty
                        }
                      })
                    })
                      .then(function (r) { return r.json(); })
                      .then(function (data) {
                        if (!data.result) return;
                        var res = data.result;

                        // Update product_id hidden input
                        var pidInput = qvContentEl.querySelector('.product_id') || qvContentEl.querySelector('input[name="product_id"]');
                        if (pidInput) pidInput.value = res.product_id || 0;

                        // Update price display
                        var priceEl = qvContentEl.querySelector('.oe_price .oe_currency_value');
                        if (priceEl && res.price != null) {
                          priceEl.textContent = res.price.toLocaleString('vi-VN');
                        }

                        // Update images with smooth animation
                        if (updateImages && res.carousel) {
                          var carouselDoc = parser.parseFromString(res.carousel, "text/html");
                          var newImgs = [];
                          carouselDoc.querySelectorAll('.carousel-item img, img[itemprop="image"], img').forEach(function (img) {
                            var s = img.getAttribute("src") || img.getAttribute("data-src") || "";
                            if (s && !newImgs.includes(s)) newImgs.push(s);
                          });
                          qvUpdateGalleryImages(newImgs);
                        }
                      })
                      .catch(function (e) { console.warn("[QV] combination fetch error:", e); });
                  }

                  var qvCombinationFetchQueued = false;
                  var qvCombinationFetchUpdateImages = false;
                  function qvScheduleCombination(updateImages) {
                    qvCombinationFetchUpdateImages = qvCombinationFetchUpdateImages || !!updateImages;
                    if (qvCombinationFetchQueued) return;
                    qvCombinationFetchQueued = true;
                    setTimeout(function () {
                      qvCombinationFetchQueued = false;
                      var shouldUpdateImages = qvCombinationFetchUpdateImages;
                      qvCombinationFetchUpdateImages = false;
                      qvFetchCombination(shouldUpdateImages);
                    }, 0);
                  }

                  // 1) PILLS (Size): click on <li class="o_variant_pills">
                  qvContentEl.addEventListener("click", function (ev) {
                    var pill = ev.target.closest(".o_variant_pills");
                    if (!pill) return;
                    // Check the hidden radio inside this pill
                    var radio = pill.querySelector("input[type='radio']");
                    if (radio && !radio.checked) {
                      radio.checked = true;
                    }
                    // Update visual active state for ALL pills in same attribute group
                    var parentList = pill.closest("ul, .js_product");
                    if (parentList) {
                      parentList.querySelectorAll(".o_variant_pills").forEach(function (p) {
                        var r = p.querySelector("input[type='radio']");
                        if (r && r.checked) {
                          p.classList.add("active", "border-primary", "text-primary-emphasis", "bg-primary-subtle");
                        } else {
                          p.classList.remove("active", "border-primary", "text-primary-emphasis", "bg-primary-subtle");
                        }
                      });
                    }
                    qvScheduleCombination(false);
                  });

                  // 2) COLOR SWATCHES: click on <label class="css_attribute_color">
                  qvContentEl.addEventListener("click", function (ev) {
                    var colorLabel = ev.target.closest(".css_attribute_color");
                    if (!colorLabel) return;
                    // Check the hidden radio
                    var radio = colorLabel.querySelector("input[type='radio']");
                    if (radio && !radio.checked) {
                      radio.checked = true;
                    }
                    // Update active state for all color swatches in same group
                    var parentList = colorLabel.closest("ul");
                    if (parentList) {
                      parentList.querySelectorAll(".css_attribute_color").forEach(function (lbl) {
                        var r = lbl.querySelector("input[type='radio']");
                        if (r && r.checked) {
                          lbl.classList.add("active");
                        } else {
                          lbl.classList.remove("active");
                        }
                      });
                    }
                    // Update color name text
                    var attrValueEl = colorLabel.closest(".variant_attribute");
                    if (attrValueEl) {
                      var nameSpan = attrValueEl.querySelector(".attribute_value");
                      if (nameSpan && radio) {
                        nameSpan.textContent = radio.getAttribute("data-value-name") || radio.title || "";
                      }
                    }
                    qvScheduleCombination(qvShouldUpdateImages(colorLabel));
                  });

                  // 3) IMAGE variant selectors
                  qvContentEl.addEventListener("click", function (ev) {
                    var imgLabel = ev.target.closest('label[name="o_wsale_attribute_image_selector"]');
                    if (!imgLabel) return;
                    var radio = imgLabel.querySelector("input[type='radio']");
                    if (radio && !radio.checked) {
                      radio.checked = true;
                    }
                    var parentList = imgLabel.closest("ul");
                    if (parentList) {
                      parentList.querySelectorAll('label[name="o_wsale_attribute_image_selector"]').forEach(function (lbl) {
                        var r = lbl.querySelector("input[type='radio']");
                        lbl.classList.toggle("active", r && r.checked);
                      });
                    }
                    qvScheduleCombination(qvShouldUpdateImages(imgLabel));
                  });

                  // 4) SELECT dropdown variant (fallback display type)
                  qvContentEl.addEventListener("change", function (ev) {
                    if (ev.target.matches("select.js_variant_change")) {
                      qvScheduleCombination(qvShouldUpdateImages(ev.target));
                    }
                  });

                  // 5) RADIO display type (e.g. size as radio buttons with form-check)
                  //    and catch-all for ANY input.js_variant_change that gets checked
                  //    via native label-for behavior
                  qvContentEl.addEventListener("change", function (ev) {
                    if (ev.target.matches("input.js_variant_change")) {
                      // Update visual state for radio form-check items
                      var formCheck = ev.target.closest(".form-check");
                      if (formCheck) {
                        var attrList = ev.target.closest("ul");
                        if (attrList) {
                          attrList.querySelectorAll(".form-check-input").forEach(function (inp) {
                            var parentLi = inp.closest("li");
                            if (parentLi) {
                              parentLi.classList.toggle("active", inp.checked);
                            }
                          });
                        }
                      }
                      qvScheduleCombination(qvShouldUpdateImages(ev.target));
                    }
                  });

                  // 6) Click on form-check labels (radio display type)
                  //    Ensures the radio is checked and fetch is triggered
                  qvContentEl.addEventListener("click", function (ev) {
                    var formCheck = ev.target.closest(".form-check");
                    if (!formCheck) return;
                    // Only handle if inside our variant section
                    var jsProduct = formCheck.closest(".js_product");
                    if (!jsProduct) return;
                    var radio = formCheck.querySelector("input.js_variant_change[type='radio']");
                    if (radio && !radio.checked) {
                      radio.checked = true;
                      qvScheduleCombination(qvShouldUpdateImages(formCheck));
                    }
                  });
                }
              } else {
                qvContentEl.innerHTML =
                  '<div class="col-12 p-5 text-center">Sản phẩm không có chi tiết hoặc không tìm thấy.</div>';
              }
            })
            .catch(function (err) {
              console.error(err);
              qvContentEl.innerHTML =
                '<div class="col-12 p-5 text-center text-danger">Có lỗi xảy ra khi tải thông tin sản phẩm. Vui lòng thử lại.</div>';
            });
  });
})();
