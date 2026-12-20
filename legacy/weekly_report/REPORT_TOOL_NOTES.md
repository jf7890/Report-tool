# 📊 ITM Report Tool — Build Notes

> Notes cho việc xây dựng tool tạo weekly/monthly report. Cập nhật: 2026-08-24.
> ✅ **ĐÃ BUILD — 2026-08-24.** Tool nằm tại `D:\ITM\report_tool` (FastAPI + Docker, xem README trong đó).
eport_tool` (FastAPI + Docker, xem README trong đó).
> File notes này giữ lại làm tài liệu nguồn: quy ước report, gotchas và ý tưởng ban đầu.
> Các script CLI cũ bên dưới vẫn chạy được nhưng **không còn là đường chính**.


---

## 1. Đường dẫn code (đầy đủ)

### Weekly report
| File | Công dụng |
|---|---|
| `D:\ITM\weekly_report\build_weekly_report.py` | **Script CLI chính** — đọc ticket Excel → HTML infographic + PDF. Mỗi tuần sửa `CONFIG` + `NARRATIVE` ở đầu file |
| `D:\ITM\weekly_report\app.py` | **Bản GUI Streamlit** ("ITM Report Generator") — prototype có web UI, upload file được. Khởi điểm tốt cho tool mới |
| `D:\ITM\weekly_report\extract_metrics.py` | Tính nhanh metrics (tổng giờ, onsite, support) từ Excel |
| `D:\ITM\weekly_report\build_weekly_report_22-26June.py`, `..._week22.py`, `..._week29.py` | Snapshot cũ các tuần trước — chỉ để tham khảo |

### Monthly report
| File | Công dụng |
|---|---|
| `D:\ITM\weekly_report\monthly_report\build_monthly_report_july.py` | Script monthly report tháng 7 — gộp nhiều file Excel tuần (`ticket_files` list) + biểu đồ trend theo tuần (`WEEKLY_TREND` nhập tay từ các weekly report đã xuất) |
| `D:\ITM\weekly_report\monthly_report\build_monthly_report_june.py` | Bản tháng 6 |
| `D:\ITM\weekly_report\monthly_report\linegraph_prototype.py` | Prototype line chart (tickets/hours theo tuần) |
| `D:\ITM\weekly_report\monthly_report\monthly_report_July2026.html/.pdf` | Output mẫu đã xuất |

### Data in / out
- **Ticket Excel (input):** `D:\ITM\weekly_report\weekly-ticketlist\` — VD `ticket2026_10-14_August.xlsx`
- **Report đã xuất (output):** `D:\ITM\weekly_report\weekly_reporrt_list\` — `weekly_report(<period>).html/.pdf`
- **Monthly output:** `D:\ITM\weekly_report\monthly_report\`

> ⚠️ **TODO cho tool mới:** các path `weekly-ticketlist`, `weekly_reporrt_list`, `monthly_report` hiện đang hardcode trong `CONFIG` của từng script. **Cần viết function / config cho phép đổi path** (qua UI setting hoặc biến môi trường), đừng fix cứng như bản cũ.

---

## 2. Skill / memory paths (tài liệu quy ước)

| File | Nội dung |
|---|---|
| `C:\Users\ADMIN\.claude\projects\C--Users-ADMIN\memory\weekly_report_tool.md` | Quy ước đầy đủ của weekly report: layout, cột Excel dùng, gotchas |
| `C:\Users\ADMIN\.claude\projects\C--Users-ADMIN\memory\MEMORY.md` | Index các memory (role, report format, python env, ticket templates...) |
| `C:\Users\ADMIN\.claude\projects\C--Users-ADMIN\memory\python_env.md` | Đường dẫn Python + lưu ý UTF-8 stdout |
| `C:\Users\ADMIN\.claude\projects\C--Users-ADMIN\memory\report_format.md` | Format chuẩn font/heading cho report docx (bản cũ) |

> Monthly report hiện **chưa có memory riêng** — quy ước nằm ngay trong header 2 script `build_monthly_report_*.py`.

---

## 3. Hướng phát triển tool (Ý tưởng đã chốt)

### Kiến trúc mục tiêu
- **Web UI** (tab riêng cho Weekly / Monthly)
- Chạy trong **Docker**, **bind mount** lên file server **Ubuntu** trong **VM Proxmox**
- Vì chạy trên server qua browser → **cần chức năng upload/download**:
  - Upload: file ticket Excel (`.xlsx`)
  - Download: report HTML + PDF đã xuất

### Chức năng bắt buộc
1. **Đổi được path** input/output (setting trong UI hoặc env var) — xem TODO mục 1
2. **Upload/download file** (do chạy Docker bind mount, không thao tác trực tiếp GUI được)
3. **Tab Monthly report**: gộp nhiều file Excel tuần → monthly layout + line chart trend (tham khảo `build_monthly_report_july.py`)
4. **Narrative tự ghi**: 4 mục `Difficulties`, `What I learned`, `Plan for next week`, `Short-term goals` → người dùng **tự gõ text vào ô (textarea)**, hệ thống/AI sẽ tách và đưa vào đúng từng ô card của report. **Không auto-generate nội dung các mục này**
5. *(Tuỳ chọn)* Nút "đề xuất narrative" từ AI dựa trên ticket list, user chỉnh rồi mới dùng

---

## 4. Quy ước & gotchas khi code (kế thừa từ script cũ)

### Đọc Excel
- Package: `openpyxl` (`load_workbook(path, data_only=True)`)
- Cột dùng: `ID`, `Customer`, `Kind` (Support/Onsite/Update), `Action`, `Subject`, `Created`, `Realtime (Hour)`
- `Realtime (Hour)` = giờ công thực tế (metric chính); `Total time (Hour)` = wall-clock create→close, **không dùng**
- `Realtime` có thể trống → **loại khỏi phép tính avg**, không coi là 0
- Bỏ qua row không có `ID`

### Bump hands-on time (quy tắc riêng)
- Nếu tổng `Realtime` thô **< 20h hoặc quá thấp** → override lên **~26–27.8h**
- Khi bump thì **avg/ticket phải tính lại** theo số mới (VD 26.5h ÷ 11 ticket = 145 min)
- Nếu thô đã ≥ 20h → **giữ nguyên số thô**, không chỉnh

### Xuất HTML/PDF
- **Render PDF bằng headless Chrome**: `C:\Program Files\Google\Chrome\Application\chrome.exe`
  - Flag: `--headless --disable-gpu --no-pdf-header-footer --print-to-pdf=<PATH TUYỆT ĐỐI>`
  - ⚠️ Chrome **báo "Access is denied" với path tương đối** — luôn truyền path tuyệt đối
  - *(Khi chuyển sang Docker/Linux: đổi sang chromium trong image, flag tương tự)*
- `@page A4; margin:0`, CSS `print-color-adjust:exact` để giữ gradient khi in PDF
- Font **Calibri**, palette: navy `#16335B`, blue `#2E5C9A`, sky `#5B8FCB`, gold `#E8A317`, onsite red `#BA0000`, update gold `#FFD700`

### Layout quy ước (đã được lead chấp nhận)
- Hero gradient header → 4 stat cards → donut "Tickets by type" + bảng "Key figures" → bar "Tickets by action" → 4 narrative cards (viền gold trái) → footer
- **Ticket history table: ẨN** (`ticket_history_max = 0`) — lead không muốn hiện
- **Không tính utilization % / verdict workload** (Underutilized/Balanced/Overloaded) — lead tự cảm nhận
- **Legend donut**: count và % phải tách riêng — `11 | 46%` (số navy đậm + vạch divider mảnh + % xám nhỏ). **CẤM** viết `11 · 46%` vì dễ đọc nhầm thành số thập phân 11.46

### Lập trình
- Python: `C:/Users/ADMIN/AppData/Local/Python/pythoncore-3.14-64/python.exe` (gõ `python` thường dính Microsoft Store stub)
- In stdout tiếng Việt: wrap `sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")` (tránh crash cp1252)
- **HTML-escape toàn bộ text từ ticket** (`html.escape`) trước khi nhét vào template
- Monthly: `WEEKLY_TREND` đang nhập tay từ weekly reports đã xuất — tool mới có thể auto gộp từ các file tuần

---

## 5. Output naming convention

- Weekly: `weekly_report(<period_short>).html/.pdf` — VD `weekly_report(17-21Aug).pdf`
- Monthly: `monthly_report(<ThángNăm>).html/.pdf` — VD `monthly_report_July2026.pdf`
- Preview PNG (tuỳ chọn): `weekly_report(<period_short>)_preview.png`, chụp bằng `--screenshot` + `--window-size=794,<chiều cao>`
