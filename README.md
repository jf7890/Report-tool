# ITM Unified Report Studio

Website thống nhất gộp 3 công cụ báo cáo **Weekly**, **Monthly**, và **Quarterly** từ `report_tool` và `weekly_report`.

## Chức năng chính

- **Weekly Activity Report** (`/weekly/new`)
  - Nhập số liệu thô trực tiếp (tổng ticket, giờ, Support/Onsite/Update, khách hàng, Actions) **hoặc** thêm/sửa bảng ticket chi tiết.
  - Import file Excel theo mẫu `weekly-ticketlist` (`.xlsx`) để tự động điền số liệu & ngày kỳ báo cáo từ cột `Created`.
  - Xem trước bản in PDF (A4) trực tiếp từ dữ liệu chưa lưu, sau đó xuất PDF theo đúng mẫu gốc đã duyệt.
- **Monthly Activity Report** (`/monthly/new`)
  - Gộp nhiều file Excel tuần (`.xlsx`), tự động lọc trùng Ticket ID và tách theo tháng `Created`.
  - Hoặc tự nhập bảng xu hướng theo tuần (Weekly Trend) và phân loại Kind/Actions.
  - Xem trước & xuất PDF A4 giữ nguyên layout gốc.
- **Quarterly Performance & Development Report** (`/quarterly/new`, kèm dữ liệu Q3 2026 tại `/quarterly/q3-2026/edit`)
  - Import file Excel quý 1–2 sheet (như `third_quarter_2026.xlsx`: `TicketExport` + `Project`) **hoặc** gộp nhiều file `weekly-ticketlist` **hoặc** nhập tay toàn bộ chỉ số, bảng theo tháng, tuần ISO, dự án hạ tầng, reflection & email.
  - Xem trước PDF, tạo nhanh nội dung email và xuất PDF/HTML/JSON/TXT.
- **Cài đặt** (`/settings`)
  - Chỉnh tên kỹ thuật viên, chức vụ mặc định và mapping cột Excel nếu sau này file export đổi header.
- **AI Narrative Draft** *(tùy chọn)*
  - Đặt `ANTHROPIC_API_KEY` trong `.env` để bật nút viết lại ghi chú tiếng Việt thành bullet tiếng Anh.

## Cấu trúc thư mục

```text
Project-web-report/
├── run.py                  # Launcher (tự chọn port trống nếu 8080 bận)
├── start.ps1               # Chạy nhanh trên Windows
├── app/
│   ├── main.py             # FastAPI app thống nhất
│   ├── config.py           # Đường dẫn dữ liệu & cấu hình
│   ├── routers/            # dashboard, weekly, monthly, quarterly, api
│   ├── services/           # excel, metrics, narrative, pdf, storage, ai
│   ├── renderers/          # theme + mẫu in PDF weekly / monthly / quarterly
│   ├── templates/          # Giao diện web & template PDF quarterly
│   └── static/             # CSS/JS giao diện + CSS in ấn quarterly
├── data/                   # Dữ liệu copied từ 2 folder cũ (ticketlist, weekly, monthly, quarterly)
└── legacy/                 # Lưu tham khảo các script gốc riêng lẻ
```

## Cách chạy & Deploy

### Trên Ubuntu Server (khuyên dùng)

```bash
chmod +x deploy.sh

# Kiểm tra Python >= 3.10, tạo .venv, cài thư viện thiếu, kiểm tra Chromium và chạy foreground
./deploy.sh

# Hoặc chạy nền (nohup, lưu log ở .run/app.log)
./deploy.sh --bg

# Các lệnh hữu ích khác
./deploy.sh --check       # Chỉ kiểm tra môi trường & thư viện
./deploy.sh --status      # Kiểm tra trạng thái + /health
./deploy.sh --stop        # Dừng server chạy nền
./deploy.sh --systemd     # Tạo file service systemd để tự chạy khi boot
```

### Cấu hình IP / Port (`.env`)

Mặc định web bind ở **`0.0.0.0:3636`**.

> Lưu ý: **`.venv`** chỉ chứa Python & thư viện đã cài, **không dùng để lưu cấu hình port**. Để đổi port/IP, chỉnh trong file **`.env`** (script `deploy.sh` tự copy từ `.env.example` nếu chưa có):

```env
HOST=0.0.0.0
PORT=3636
DATA_DIR=./data
```

Hoặc truyền trực tiếp qua biến môi trường / tham số CLI:
```bash
PORT=4000 ./deploy.sh
python run.py --host 0.0.0.0 --port 4000
```

### Trên Windows

```powershell
python run.py
# hoặc
.\start.ps1
```

Mở trình duyệt tại `http://<IP-server>:3636` (hoặc `http://127.0.0.1:3636` trên máy local).

> Xuất PDF tự động dùng Google Chrome / Microsoft Edge / Chromium cài sẵn trên máy, hoặc Playwright Chromium do `deploy.sh` tự cài.
