# Hệ thống Quản lý Sản phẩm & SKU Automation (Pili Fashion)

Hệ thống này được thiết kế để quản lý hàng hóa thời trang chuyên sâu, từ khâu phân loại danh mục đến tự động hóa mã SKU và tối ưu hóa tồn kho theo biến thể.

## 🌳 Hệ thống phân cấp (Hierarchy)

Dữ liệu được tổ chức theo mô hình cây từ cao xuống thấp để đảm bảo tính logic và dễ tìm kiếm:

```mermaid
graph TD
    A["Danh mục Chính (Nam/Nữ/Khám phá)"] --> B["Nhóm hàng (Áo/Quần/Phụ kiện)"]
    B --> C["Loại sản phẩm (SKU Type - Ví dụ: Áo T-shirt)"]
    C --> D["Mẫu thiết kế (SKU Model - Ví dụ: Oversize)"]
    D --> E["Sản phẩm (Product Template)"]
    E --> F["Nhóm Màu (Color Group)"]
    F --> G["Biến thể Kích cỡ (Size Variant - SKU cụ thể)"]
```

---

## 📦 Logic SKU Automation

Mã SKU được tự động sinh dựa trên các trường thông tin cấu hình, giúp định danh sản phẩm duy nhất trên toàn hệ thống.

**Công thức:** `[G.Tính][BST] - [Loại][Kiểu] - [Màu] - [Size]`

| Thành phần | Ý nghĩa | Ví dụ |
|:---|:---|:---|
| **Giới tính** | M (Nam), W (Nữ), U (Unisex) | `W` |
| **Bộ sưu tập**| Mã BST (2 ký tự) | `RS` (Retro Splash) |
| **Loại SP** | Mã loại (2 ký tự) | `TS` (T-Shirt) |
| **Kiểu dáng** | Mã kiểu (4 ký tự) | `OVSE` (Oversize) |
| **Màu sắc** | Mã màu (2 ký tự) | `DE` (Đen) |
| **Kích thước** | Mã size (1-2 ký tự) | `L` |

👉 **Kết quả:** `WRS-TSOVSE-DE-L`

---

## 🖥️ Dashboard Quản trị (Management Dashboard)

Giao diện quản lý tập trung (Control Center) cho phép thao tác nhanh mà không cần chuyển đổi nhiều màn hình.

### 1. Chế độ xem Drill-down (Phân cấp)
- **Cấp 1:** Hiển thị danh sách sản phẩm gom nhóm theo **Màu sắc**.
- **Cấp 2 (Mở rộng):** Nhấn vào dòng sản phẩm để xem chi tiết tất cả các **Kích cỡ (Size)** bên trong.
- Xem SKU và tồn kho thực tế của từng Size ngay lập tức.

### 2. Bộ lọc Nâng cao (Advanced Sidebar)
- **Theo Cây Danh mục:** Lọc sản phẩm theo cấu trúc Cha/Con.
- **Theo Kích thước:** Chọn một hoặc nhiều Size (S, M, L...) để xem nhanh hàng còn/hết.
- **Khoảng giá:** Slider lọc các sản phẩm trong ngân sách mục tiêu.

### 3. Quản lý Hình ảnh
- Tự động đồng bộ hình ảnh cho tất cả biến thể cùng màu.
- Hỗ trợ tải hình trực tiếp từ **URL (Link hình)** hoặc upload file.

---

## ⚙️ Cấu hình hệ thống

Để hệ thống chạy đúng, cần đảm bảo các thông tin sau đã được thiết lập trong menu **SKU Automation > Cấu hình**:

1. **Danh mục sản phẩm:** Thiết lập theo cấu trúc (Vd: Nam > Áo > T-Shirt).
2. **Loại sản phẩm (SKU Type):** Định nghĩa mã Loại (Vd: Áo Polos -> AP).
3. **Mẫu mã (SKU Model):** Định nghĩa mã Kiểu (Vd: Regular Fit -> REGU).
4. **Thuộc tính (Màu, Size):** Phải tick "Include in SKU" và điền "SKU Code".

---

## 📞 Thông tin hỗ trợ
- **Phiên bản:** Odoo 19.0 (Pili Management System)
- **Đơn vị phát triển:** Antigravity AI Engine
- **Liên hệ:** quochuy.software@gmail.com
