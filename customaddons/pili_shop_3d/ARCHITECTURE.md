# pili_shop_3d — Frontend architecture

Odoo 19 module tùy biến storefront PILI: `/shop` → cart → checkout → payment.  
Chỉ sửa trong `customaddons/pili_shop_3d/`. Không đụng `odoo/`, `addons/`, `pili_home_3d/`.

## Cấu trúc thư mục

```
pili_shop_3d/
├── ARCHITECTURE.md          ← file này
├── __manifest__.py          ← thứ tự load assets (đọc file này trước)
├── views/
│   ├── layout/              header, footer, fonts CDN
│   ├── shop/                hero carousel, product card template
│   └── checkout/            cart → wizard → summary → layout
└── static/src/
    ├── css/
    │   ├── base/            tokens + global Bootstrap overrides
    │   ├── layout/          site header, footer
    │   ├── shop/            /shop listing, hero, product grid
    │   ├── product/         /shop/product + quick view modal
    │   └── checkout/        từng bước checkout (xem bảng dưới)
    └── js/
        ├── shop/            tương tác shop (QV, menu, scroll…)
        └── checkout/        class body checkout, back link
```

## Luồng trang

```
/shop              views/shop/* + css/shop/*
/shop/product/<id> css/product/detail.css
Quick View         views/shop/hero.xml (modal) + product/quick_view.css + js/shop/quick_view.js
/shop/cart         views/checkout/cart_*.xml + css/checkout/cart.css
/shop/checkout     + address.css, shipping.css (GoShip)
/shop/payment      + payment.css, summary.css
```

Header: Odoo `header#top` + `css/layout/odoo_header.css` (không replace trên home — 3D dùng `.topbar` trong `#wrap`).  
Footer: `views/layout/header_footer.xml` thay `#footer` (ẩn khi `footer_visible=False`, ví dụ trang chủ).

## Thứ tự load CSS (cascade)

Khai báo trong `__manifest__.py` → `web.assets_frontend`:

1. **base/** — `tokens.css` (biến `--pili-*`) rồi `global.css`
2. **layout/** — odoo_header.css (header#top), footer
3. **shop/** — layout → hero → products → overrides
4. **product/** — detail → quick_view
5. **checkout/** — shell → wizard → cards → cart → address → shipping → payment → summary → actions → components → responsive → **refinements** (cuối cùng)

File load sau override file trước. Rule polish / `!important` nặng → `checkout/refinements.css`.

## Checkout CSS — file nào sửa gì

| File | Trách nhiệm |
|------|-------------|
| `shell.css` | Nền trang, ẩn footer checkout, container grid |
| `wizard.css` | `.pili-thread-wizard`, `.pili-stitch` |
| `cards.css` | Khung card address / shipping / payment |
| `cart.css` | Dòng sản phẩm trong giỏ |
| `address.css` | Danh sách & form địa chỉ |
| `shipping.css` | GoShip rate cards |
| `payment.css` | Phương thức thanh toán |
| `summary.css` | Sidebar tóm tắt đơn |
| `actions.css` | Nút CTA chính |
| `components.css` | Class từ `shared.xml` (`pili-flow-*`) |
| `responsive.css` | `@media` chung |
| `refinements.css` | Override cuối (cart grid, summary labels) |

## Views checkout — snippet dùng chung

`views/checkout/shared.xml` — gọi bằng `t-call`:

| Template ID | Dùng cho |
|-------------|----------|
| `pili_flow_page_header` | Tiêu đề trang + số SP trong giỏ |
| `pili_flow_back_link` | Link "Tiếp tục mua sắm" |
| `pili_flow_summary_secure` | Badge bảo mật summary |
| `pili_flow_mobile_nav` | Bottom nav mobile |

## Naming classes

| Prefix | Vùng |
|--------|------|
| `header#top`, `#o_main_nav` | Header Odoo (`layout/odoo_header.css`) |
| `pili-footer-*` | Footer site |
| `pili-flow-*` | Component checkout (shared.xml) |
| `pili-thread-*`, `pili-stitch-*` | Step wizard |
| `ps-*` | Product card / shop listing (legacy, giữ nhất quán) |

Checkout CSS **luôn** scope:

```css
body.o_website_sale_checkout #wrapwrap .your-class { }
```

## JavaScript

| File | Trách nhiệm |
|------|-------------|
| `shop/dom_fixes.js` | Decode HTML escaped (mô tả SP, cart line) |

| `shop/variant_images.js` | Fade ảnh khi đổi variant (trang SP) |
| `shop/quick_view.js` | Modal quick view + add to cart |
| `shop/lenis_scroll.js` | Smooth scroll (tắt trong editor) |
| `checkout/nav_button.js` | Body class checkout + back link |

**Không** inject DOM/CSS bằng JS. Markup nằm trong XML.

## Phụ thuộc module

- `pili_home_3d` — ảnh hero shop (URL only); rule ẩn header trên `.pili-home-page`
- `pili_goship_connector` — checkout address/shipping
- `care_customer_dashboard` — loyalty slot `#pili_cart_loyalty_slot` (template cart_summary)

## Thêm tính năng — checklist

1. Đúng folder (`shop/` vs `checkout/` vs `product/`)?
2. Khai báo file mới trong `__manifest__.py` đúng thứ tự?
3. Header comment đầu file (Markup / Scope / JS)?
4. Dùng `var(--pili-*)` thay magic number?
5. Upgrade: `./odoo-bin -d <db> -u pili_shop_3d --dev=assets`
6. Test: shop → QV → cart → checkout → payment

## Module liên quan (không copy CSS vào đây)

- `care_customer_dashboard` — loyalty card trên cart
- `pili_goship_connector` — GoShip form + rates (checkout)